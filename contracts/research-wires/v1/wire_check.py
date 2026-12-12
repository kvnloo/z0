"""Closed-schema checker for urn:z0:research-wires:v1 (stdlib only, vendored byte-for-byte into each consumer).

Implements exactly the JSON Schema 2020-12 keywords schema.json uses: $ref, oneOf, allOf, if/then/else, not,
type, const, enum, pattern, required, properties, additionalProperties:false, minimum, maximum.
Use `errors(message)` -> list of strings (empty = valid). It checks shape only; the runtime checks the
schema cannot express (source ids vs provider records, digest vs manifest, ledger order, freshness,
consent) stay with the caller. Null is never converted to "usual" anywhere in this contract.
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
CONTRACTS = ("stoa.query.v1", "stoa.evidence.v1", "limitless.labels.v1", "metron.assignment.v1")


def load_schema(path=None):
    with open(path or os.path.join(HERE, "schema.json"), encoding="utf-8") as fh:
        return json.load(fh)


def _is(v, t):
    if t == "null":
        return v is None
    if t == "boolean":
        return isinstance(v, bool)
    if t == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if t == "string":
        return isinstance(v, str)
    if t == "object":
        return isinstance(v, dict)
    return False


def _same(a, b):
    if _is(a, "number") and _is(b, "number"):
        return a == b
    return type(a) is type(b) and a == b


def _check(v, s, root, at, out):
    if "$ref" in s:
        node = root
        for part in s["$ref"][2:].split("/"):
            node = node[part]
        return _check(v, node, root, at, out)
    if "const" in s and not _same(v, s["const"]):
        out.append(f"{at}: must be {s['const']!r}")
    if "enum" in s and not any(_same(v, e) for e in s["enum"]):
        out.append(f"{at}: {v!r} not in enum")
    if "type" in s and not _is(v, s["type"]):
        out.append(f"{at}: must be {s['type']}")
        return
    if isinstance(v, str) and "pattern" in s and not re.search(s["pattern"], v):
        out.append(f"{at}: does not match {s['pattern']}")
    if _is(v, "number"):
        if "minimum" in s and v < s["minimum"]:
            out.append(f"{at}: below minimum {s['minimum']}")
        if "maximum" in s and v > s["maximum"]:
            out.append(f"{at}: above maximum {s['maximum']}")
    if isinstance(v, dict):
        for k in s.get("required", []):
            if k not in v:
                out.append(f"{at}: missing {k}")
        props = s.get("properties", {})
        if s.get("additionalProperties") is False:
            for k in v:
                if k not in props:
                    out.append(f"{at}: unexpected field {k}")
        for k, sub in props.items():
            if k in v:
                _check(v[k], sub, root, f"{at}.{k}", out)
    if "allOf" in s:
        for sub in s["allOf"]:
            _check(v, sub, root, at, out)
    if "not" in s and not _errs(v, s["not"], root, at):
        out.append(f"{at}: matches a forbidden shape")
    if "if" in s:
        branch = "then" if not _errs(v, s["if"], root, at) else "else"
        if branch in s:
            _check(v, s[branch], root, at, out)
    if "oneOf" in s:
        ok = [i for i, sub in enumerate(s["oneOf"]) if not _errs(v, sub, root, at)]
        if len(ok) != 1:
            out.append(f"{at}: must match exactly one contract, matched {len(ok)}")


def _errs(v, s, root, at):
    out = []
    _check(v, s, root, at, out)
    return out


def errors(message, schema=None):
    schema = schema or load_schema()
    return _errs(message, schema, schema, "$")


def contract_errors(message, contract):
    """Valid AND of the named contract (a message of another contract is an error, not a pass)."""
    if contract not in CONTRACTS:
        return [f"unknown contract {contract!r}"]
    got = message.get("contract") if isinstance(message, dict) else None
    return errors(message) + ([] if got == contract else [f"$: contract is {got!r}, expected {contract}"])
