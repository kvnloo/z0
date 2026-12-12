"""urn:z0:research-wires:v1: the canonical contract package, its vocabulary, and cross-repo parity.

Consumer repos are found through env vars (a missing one is a skip, never a pass):
  WIRES_STOA, WIRES_LIMITLESS, WIRES_FLOW_DIRECTOR, WIRES_OPEN_HEALTHSPAN = checkout paths.
Parity means: each consumer carries byte-identical vendored copies of the canonical files, and its own
suite runs the shared golden vectors green.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

from tests.onboard.support import require_yaml

ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "contracts" / "research-wires" / "v1"
sys.path.insert(0, str(V1))
import band_adapter  # noqa: E402
import wire_check  # noqa: E402

VECTORS = json.loads((V1 / "vectors.json").read_text())["vectors"]
SHARED = ("schema.json", "vectors.json", "wire_check.py", "wire_check.mjs", "band_adapter.py")
# where each consumer vendors the files, and which of them it needs
CONSUMERS = {
    "WIRES_STOA": ("contracts/research-wires/v1", ("schema.json", "vectors.json", "wire_check.py")),
    "WIRES_LIMITLESS": ("contracts/research-wires/v1", ("schema.json", "vectors.json", "wire_check.py", "band_adapter.py")),
    "WIRES_FLOW_DIRECTOR": ("contracts/research-wires/v1", ("schema.json", "vectors.json", "wire_check.mjs")),
}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


class Canonical(unittest.TestCase):
    def test_every_vector_matches_its_expected_verdict(self):
        for v in VECTORS:
            with self.subTest(v["name"]):
                errs = wire_check.errors(v["message"])
                if v["contract"]:
                    errs += wire_check.contract_errors(v["message"], v["contract"])
                self.assertEqual(not errs, v["valid"], errs)

    def test_each_contract_has_valid_and_invalid_vectors(self):
        for c in wire_check.CONTRACTS:
            rows = [v for v in VECTORS if v["contract"] == c]
            self.assertTrue(any(r["valid"] for r in rows), c)
            self.assertGreaterEqual(sum(not r["valid"] for r in rows), 3, c)

    def test_every_object_is_closed(self):
        schema = wire_check.load_schema()
        for name in ("publicEvidence", "publicQuery", "stateLabels", "assignment", "label"):
            d = schema["$defs"][name]
            self.assertIs(d["additionalProperties"], False, name)
            self.assertEqual(sorted(d["required"]) if name != "label" else sorted(d["required"]),
                             sorted(d["required"]))
            self.assertTrue(set(d["required"]) <= set(d["properties"]), name)

    def test_null_label_is_never_usual(self):
        base = next(v["message"] for v in VECTORS if v["name"] == "labels ok")
        for bad in ("usual", "moderate"):
            msg = json.loads(json.dumps(base))
            msg["sleep_context"] = {"value": bad, "modality": "imported", "age_h": 40, "evidence_grade": "unknown", "reason": "stale"}
            self.assertTrue(wire_check.errors(msg))

    def test_query_carries_exactly_the_four_allowed_outbound_fields(self):
        props = wire_check.load_schema()["$defs"]["publicQuery"]["properties"]
        self.assertEqual(sorted(props), ["contract", "scope", "sensitivity", "topic"])

    def test_oracle_agrees_when_jsonschema_is_installed(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema not installed")
        jv = jsonschema.Draft202012Validator(wire_check.load_schema())
        for v in VECTORS:
            with self.subTest(v["name"]):
                self.assertEqual(jv.is_valid(v["message"]), v["valid"])


@require_yaml
class Vocabulary(unittest.TestCase):
    """The wire enums use the z0 classification vocabulary (registry/classification.yaml)."""

    def setUp(self):
        from z0 import registry
        self.spec = registry._load("classification.yaml")["classification"]
        self.schema = wire_check.load_schema()

    def test_sensitivity_consts_are_declared_axis_values(self):
        order = self.spec["sensitivity"]["order"]
        for name in ("publicEvidence", "publicQuery", "stateLabels", "assignment"):
            self.assertIn(self.schema["$defs"][name]["properties"]["sensitivity"]["const"], order)

    def test_public_contracts_are_public_and_personal_ones_restricted(self):
        d = self.schema["$defs"]
        self.assertEqual(d["publicQuery"]["properties"]["sensitivity"]["const"], "public")
        self.assertEqual(d["publicEvidence"]["properties"]["sensitivity"]["const"], "public")
        self.assertEqual(d["stateLabels"]["properties"]["sensitivity"]["const"], "restricted")
        self.assertEqual(d["assignment"]["properties"]["sensitivity"]["const"], "restricted")

    def test_label_evidence_grade_enum_is_the_registry_axis(self):
        enum = self.schema["$defs"]["label"]["properties"]["evidence_grade"]["enum"]
        self.assertEqual(sorted(enum), sorted(self.spec["evidence_grade"]))

    def test_no_bare_tier_anywhere_in_the_schema(self):
        self.assertNotRegex(json.dumps(self.schema), r'"T[0-9]"')


class BandAdapter(unittest.TestCase):
    def test_floors_to_five_point_bands(self):
        self.assertEqual(band_adapter.plan_completion_band(2, 1, goals_planned=1), {"goals_planned": 1, "progress_band": 65})
        self.assertEqual(band_adapter.plan_completion_band(7, 0, goals_planned=3)["progress_band"], 100)
        self.assertEqual(band_adapter.plan_completion_band(0, 4)["progress_band"], 0)

    def test_unknown_never_counts_and_open_weeks_give_nothing(self):
        self.assertEqual(band_adapter.plan_completion_band(2, 1, unknown=9)["progress_band"], 65)
        self.assertIsNone(band_adapter.plan_completion_band(3, 0, pending=1))
        self.assertIsNone(band_adapter.plan_completion_band(0, 0, unknown=4))

    def test_output_is_only_the_two_coarse_fields(self):
        self.assertEqual(tuple(band_adapter.plan_completion_band(1, 1)), band_adapter.FIELDS)

    def test_rejects_non_counts(self):
        for args in ((True, 1), (1.5, 1), (-1, 2), ("3", 1)):
            with self.assertRaises(ValueError):
                band_adapter.plan_completion_band(*args)
        with self.assertRaises(ValueError):
            band_adapter.plan_completion_band(1, 1, goals_planned=8)

    @unittest.skipUnless(os.environ.get("WIRES_OPEN_HEALTHSPAN") and shutil.which("node"), "needs WIRES_OPEN_HEALTHSPAN and node")
    def test_matches_open_healthspan_for_every_small_week(self):
        ohs = Path(os.environ["WIRES_OPEN_HEALTHSPAN"])
        script = (
            "import {weeklyProgress} from %r; import {progressBand} from %r;"
            "const out=[];for(let r=1;r<=49;r++)for(let d=0;d<=r;d++){"
            "const st=[...Array(d).fill('done'),...Array(r-d).fill('missed')];"
            "const goals=[];for(let i=0;i<st.length;i+=7)goals.push({id:'g'+i,opportunities:st.slice(i,i+7)});"
            "const p=weeklyProgress({week:'2026-W47',goals});"
            "out.push([d,r-d,progressBand(p.percent)]);}"
            "console.log(JSON.stringify(out))" % ((ohs / "src/progress.js").as_uri(), (ohs / "src/share.js").as_uri())
        )
        res = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr)
        rows = json.loads(res.stdout)
        self.assertEqual(len(rows), sum(r + 1 for r in range(1, 50)))
        for done, missed, band in rows:
            self.assertEqual(band_adapter.plan_completion_band(done, missed)["progress_band"], band, (done, missed))


class ConsumerParity(unittest.TestCase):
    def consumer(self, var):
        path = os.environ.get(var)
        if not path or not Path(path).is_dir():
            self.skipTest(f"{var} not set")
        return Path(path)

    def test_vendored_copies_are_byte_identical(self):
        for var, (rel, files) in CONSUMERS.items():
            repo = self.consumer(var)
            for f in files:
                with self.subTest(f"{var}:{f}"):
                    self.assertEqual(sha(repo / rel / f), sha(V1 / f))

    def _run(self, var, cmd):
        repo = self.consumer(var)
        res = subprocess.run(cmd, cwd=repo, capture_output=True, text=True, timeout=300, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(res.returncode, 0, res.stdout[-2000:] + res.stderr[-2000:])

    def test_stoa_suite(self):
        self._run("WIRES_STOA", [sys.executable, "-m", "unittest", "tests.test_wire_contract"])

    def test_limitless_suite(self):
        self._run("WIRES_LIMITLESS", [sys.executable, "-I", "-m", "unittest", "discover", "-s", "tests", "-p", "test_wire_contract.py"])

    def test_flow_director_suite(self):
        if not shutil.which("node"):
            self.skipTest("node missing")
        self._run("WIRES_FLOW_DIRECTOR", ["node", "--test", "test/wire.test.js"])


if __name__ == "__main__":
    unittest.main()
