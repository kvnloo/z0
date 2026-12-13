"""The three-axis classification registry: green on the live files, red on each ambiguity."""
from __future__ import annotations

import copy
import unittest
from unittest import mock

from tests.onboard.support import require_yaml


@require_yaml
class Classification(unittest.TestCase):
    def setUp(self):
        from z0 import classification, registry
        self.c, self.r = classification, registry
        self.spec = registry._load("classification.yaml")

    def errors_with(self, spec=None, components=None):
        real_load = self.r._load
        def load(name):
            if name == "classification.yaml" and spec is not None:
                return spec
            return real_load(name)
        with mock.patch.object(self.r, "_load", load):
            if components is not None:
                with mock.patch.object(self.r, "components", lambda: components):
                    return self.c.errors()
            return self.c.errors()

    def test_green(self):
        self.assertEqual(self.c.errors(), [])

    def test_inverted_t0_to_public_in_limitless_namespace_fails(self):
        spec = copy.deepcopy(self.spec)
        spec["classification"]["legacy"]["limitless:T0"] = {"sensitivity": "public"}
        self.assertTrue(any("cannot map below restricted" in e for e in self.errors_with(spec)))

    def test_bare_legacy_label_fails(self):
        spec = copy.deepcopy(self.spec)
        spec["classification"]["legacy"]["T0"] = {"sensitivity": "public"}
        self.assertTrue(any("bare tier is ambiguous" in e for e in self.errors_with(spec)))

    def test_bare_tier_value_in_component_fails(self):
        comps = {"x": {"sensitivity": "T0"}}
        self.assertTrue(any("bare tier 'T0'" in e for e in self.errors_with(components=comps)))

    def test_unknown_axis_value_fails(self):
        comps = {"x": {"evidence_grade": "vibes"}}
        self.assertTrue(any("not a declared evidence_grade" in e for e in self.errors_with(components=comps)))

    def test_masked_does_not_lower_sensitivity(self):
        legacy = self.spec["classification"]["legacy"]["limitless:T2"]
        self.assertEqual(legacy["sensitivity"], "inherit")

    def test_layer_values_and_boundary_test_on_health_components(self):
        comps = self.r.components()
        for cid in ("limitless", "flow-director", "stoa", "open-healthspan", "noop"):
            self.assertIn(comps[cid].get("layer"), {"L1", "L2P", "L2S", "L3", "L4", "L5"}, cid)
            self.assertTrue(comps[cid].get("boundary_test"), cid)
            self.assertTrue(comps[cid]["boundaries"]["owns"] and comps[cid]["boundaries"]["not_here"], cid)


if __name__ == "__main__":
    unittest.main()
