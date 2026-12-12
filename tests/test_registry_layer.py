"""Every registry component carries exactly one boundary layer (MINE-T2a).

`layer` is the single source of truth for the 5-layer boundary: L1 hermes core,
L2P plugin, L2S sister repo, L3 OS-native, L5 home-reject. A component with no
layer, or an unknown one, is what a classifier reports as HELD.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

from z0 import registry  # noqa: E402

LAYERS = ("L1", "L2P", "L2S", "L3", "L5")


def layer_errors(comps: dict) -> list[str]:
    errors = []
    for cid, meta in comps.items():
        layer = meta.get("layer")
        if layer is None:
            errors.append(f"{cid}: missing layer")
        elif not isinstance(layer, str) or layer not in LAYERS:
            errors.append(f"{cid}: invalid layer {layer!r}")
    return errors


def held(comps: dict) -> list[str]:
    return [cid for cid, meta in comps.items() if meta.get("layer") not in LAYERS]


class LayerValidator(unittest.TestCase):
    def test_missing_layer_is_rejected(self):
        self.assertEqual(layer_errors({"x": {"kind": "plugin"}}), ["x: missing layer"])

    def test_invalid_layer_is_rejected(self):
        for bad in ("L4", "l2p", "HELD", "", ["L2P"]):
            with self.subTest(bad=bad):
                self.assertEqual(len(layer_errors({"x": {"layer": bad}})), 1)

    def test_valid_layers_pass(self):
        self.assertEqual(layer_errors({c: {"layer": c} for c in LAYERS}), [])


class LiveRegistry(unittest.TestCase):
    def test_all_components_have_one_valid_layer(self):
        comps = registry.components()
        self.assertEqual(len(comps), 23)
        self.assertEqual(layer_errors(comps), [])

    def test_no_component_is_held(self):
        self.assertEqual(held(registry.components()), [])

    def test_owner_decision_provisional_values(self):
        comps = registry.components()
        self.assertEqual(comps["hermes-rsi"]["layer"], "L2P")
        self.assertEqual(comps["z0live"]["layer"], "L2S")


if __name__ == "__main__":
    unittest.main()
