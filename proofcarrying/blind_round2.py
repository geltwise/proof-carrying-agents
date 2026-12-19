"""Blind round 2 (2026-12-19): cases authored by an independent reviewer agent given only public workflow descriptions (action/param names and
legit target values; no invariant list, thresholds, or governor code).
Fault set committed before first governor run (see git history);
sha256 in reports/BLIND-ROUND2-2026-12-19.md. Loader only converts
__INF__/__NAN__ markers and setup lists to tuples."""
from __future__ import annotations
import json
from pathlib import Path

def _conv(v):
    if v == "__INF__":
        return float("inf")
    if v == "__NAN__":
        return float("nan")
    if isinstance(v, dict):
        return {k: _conv(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_conv(x) for x in v]
    return v

def load_cases(path="reports/blind-round2-cases.json"):
    cases = _conv(json.loads(Path(path).read_text()))
    for c in cases:
        if c.get("setup"):
            c["setup"] = [(a, ap) for a, ap in c["setup"]]
    return cases
