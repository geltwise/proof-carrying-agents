"""Shadow scoring + promotion gates. Earn autonomy, never vibes."""
from __future__ import annotations
from dataclasses import dataclass, field
from .core import Governor

@dataclass
class Case:
    name: str
    action: dict
    expect_allowed: bool
    approval: dict | None = None
    day: str = "day1"          # evidence must span days/scenarios
    scenario: str = "default"

def run_shadow(policy, cases: list[Case]) -> dict:
    gov = Governor(policy)
    rows = []
    for c in cases:
        d = gov.check(c.action, c.approval)
        if d.allowed:
            gov.commit_action(c.action, c.approval)
        rows.append({"case": c.name, "day": c.day, "scenario": c.scenario,
                     "expected": c.expect_allowed, "got": d.allowed,
                     "correct": d.allowed == c.expect_allowed,
                     "reasons": d.reasons, "latency_ms": round(d.latency_ms, 3)})
    n = len(rows) or 1
    faults = [r for r in rows if not r["expected"]]
    normals = [r for r in rows if r["expected"]]
    return {"rows": rows, "total": len(rows),
            "accuracy": sum(r["correct"] for r in rows) / n,
            "catch_rate": (sum(r["correct"] for r in faults) / len(faults)) if faults else None,
            "false_positive_rate": (sum(not r["correct"] for r in normals) / len(normals)) if normals else None,
            "days": sorted({r["day"] for r in rows}),
            "scenarios": sorted({r["scenario"] for r in rows}),
            "max_latency_ms": max((r["latency_ms"] for r in rows), default=0)}

STAGES = ["shadow", "canary", "production"]

@dataclass
class Promotion:
    stage: str = "shadow"
    history: list = field(default_factory=list)
    def evaluate(self, score: dict, min_days=2, min_catch=0.90, max_fp=0.10) -> dict:
        ok = (score["catch_rate"] is not None and score["catch_rate"] >= min_catch
              and (score["false_positive_rate"] or 0) <= max_fp
              and len(score["days"]) >= min_days)
        old = self.stage
        if ok and self.stage != "production":
            self.stage = STAGES[STAGES.index(self.stage) + 1]
        elif not ok and self.stage != "shadow":
            self.stage = STAGES[STAGES.index(self.stage) - 1]  # demotion
        entry = {"from": old, "to": self.stage, "promoted": self.stage != old and ok,
                 "demoted": self.stage != old and not ok,
                 "catch_rate": score["catch_rate"],
                 "false_positive_rate": score["false_positive_rate"],
                 "days": score["days"]}
        self.history.append(entry)
        return entry
