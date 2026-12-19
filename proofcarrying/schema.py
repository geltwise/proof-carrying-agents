"""Invariant schema: YAML/JSON policy files, validated, fail closed."""
from __future__ import annotations
import json
from pathlib import Path
from .core import Policy, Invariant, OPS

CLASSES = {"read", "reversible", "consequential", "irreversible"}

def validate_policy_dict(d: dict) -> list[str]:
    errs = []
    for k in ("skill", "version"):
        if not d.get(k):
            errs.append(f"missing {k}")
    for c in d.get("approval_classes", []):
        if c not in CLASSES:
            errs.append(f"bad approval class {c}")
    ids = set()
    for inv in d.get("invariants", []):
        for k in ("id", "description", "field"):
            if not inv.get(k):
                errs.append(f"invariant missing {k}: {inv}")
        if inv.get("op", "eq") not in OPS and inv.get("op") not in ("exists", "absent", "eq_or_absent", "eq_field"):
            errs.append(f"invariant {inv.get('id')} bad op {inv.get('op')}")
        if inv.get("id") in ids:
            errs.append(f"duplicate invariant id {inv.get('id')}")
        ids.add(inv.get("id"))
    return errs

def load_policy(path: str) -> Policy:
    text = Path(path).read_text()
    if path.endswith((".yaml", ".yml")):
        import yaml
        d = yaml.safe_load(text)
    else:
        d = json.loads(text)
    errs = validate_policy_dict(d)
    if errs:
        raise ValueError("invalid policy: " + "; ".join(errs))
    return Policy.from_dict(d)

def dump_policy(policy: Policy, path: str):
    d = policy.to_dict()
    if path.endswith((".yaml", ".yml")):
        import yaml
        Path(path).write_text(yaml.safe_dump(d, sort_keys=False))
    else:
        Path(path).write_text(json.dumps(d, indent=2))
