"""Validate registry/classification.yaml and the classification fields used elsewhere.

Fails on: an unknown axis value, a legacy label with no namespace (a bare T0), a legacy
entry that lowers sensitivity below the raw limitless tiers, and any registry value that
uses a bare tier where an axis value belongs.
"""
from __future__ import annotations

import re
from typing import Any

from z0 import registry

AXES = ("sensitivity", "representation", "evidence_grade")
BARE_TIER = re.compile(r"^T[0-9]$")
# Legacy namespaces whose T0 is raw biometric data: never mappable to public.
RESTRICTED_LEGACY = {"limitless:T0", "limitless:T1"}


def _walk(node: Any, where: str):
    if isinstance(node, dict):
        for key, val in node.items():
            yield from _walk(val, f"{where}.{key}")
            if key in AXES or key == "tier":
                yield where, key, val
    elif isinstance(node, list):
        for i, val in enumerate(node):
            yield from _walk(val, f"{where}[{i}]")


def errors() -> list[str]:
    out: list[str] = []
    spec = registry._load("classification.yaml").get("classification") or {}
    sens = list((spec.get("sensitivity") or {}).get("order") or [])
    pending = set((spec.get("sensitivity") or {}).get("pending_review") or [])
    reps = set(spec.get("representation") or [])
    grades = set(spec.get("evidence_grade") or [])
    if not sens or not reps or not grades:
        return ["classification.yaml: sensitivity.order, representation and evidence_grade are required"]
    allowed = {"sensitivity": set(sens), "representation": reps, "evidence_grade": grades}

    for key, row in (spec.get("legacy") or {}).items():
        ns, sep, label = str(key).partition(":")
        if not sep or not ns or not BARE_TIER.match(label):
            out.append(f"classification legacy {key!r}: must be '<namespace>:T<n>' (a bare tier is ambiguous)")
            continue
        for axis, value in (row or {}).items():
            if axis not in AXES:
                out.append(f"classification legacy {key}: unknown axis {axis!r}")
            elif axis == "sensitivity" and value == "inherit":
                continue
            elif value not in allowed[axis]:
                out.append(f"classification legacy {key}: {axis}={value!r} is not a declared value")
        mapped = (row or {}).get("sensitivity")
        if key in RESTRICTED_LEGACY and mapped in sens and sens.index(mapped) < sens.index("restricted"):
            out.append(f"classification legacy {key}: raw biometric tiers cannot map below restricted")

    for fname, root in (("components.yaml", registry.components()), ("representations.yaml", registry.representations())):
        for where, key, val in _walk(root, fname):
            for item in (val if isinstance(val, list) else [val]):
                if isinstance(item, str) and BARE_TIER.match(item):
                    out.append(f"{where}.{key}: bare tier {item!r} is ambiguous; use the three axes")
                elif key in allowed and isinstance(item, str) and item not in allowed[key] \
                        and not (key == "sensitivity" and item in pending):
                    out.append(f"{where}.{key}: {item!r} is not a declared {key} value")
    return out
