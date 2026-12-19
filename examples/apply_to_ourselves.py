"""Wrap three real workflows in shadow mode; mint receipts; score promotion.
No production behaviour change: shadow mode, synthetic-but-realistic actions."""
import json, time, sys
sys.path.insert(0, ".")
from proofcarrying import Harness, Ledger, Promotion, compile_skill, draft_failure
from proofcarrying.faults import fault_cases
from proofcarrying.shadow import run_shadow

led = Ledger("reports/shadow-receipts.db")
out = {}
for policy, cases in fault_cases():
    h = Harness(policy, led, mode="shadow")
    for c in cases:
        try:
            h.execute(c.action, lambda: {"ok": True, "id": "x-1"}, c.approval)
        except Exception:
            pass
    score = run_shadow(policy, cases)
    promo = Promotion()
    out[policy.skill] = {"catch_rate": score["catch_rate"],
        "false_positive_rate": score["false_positive_rate"],
        "promotion": promo.evaluate(score), "stage": promo.stage}
out["ledger"] = led.verify_chain()
out["receipts_replay_verified"] = all(
    led.verify_receipt(r)["verified"] for r in led.all())

t0 = time.time()
comp = compile_skill("../custom-skills/cartoon-3d-short/SKILL.md")
out["compiler_tax"] = {"skill_lines": comp["stats"]["lines"],
    "draft_invariants": comp["stats"]["draft_invariants"],
    "compile_seconds": round(time.time() - t0, 3),
    "note": "drafts need human confirm; tax = confirm/edit drafts, not write from scratch"}
out["failure_draft"] = draft_failure(
    {"name": "overlapping keyframes", "description": "ghost frames shipped in sample",
     "action": {"name": "publish_video", "class": "consequential",
                "params": {"ghost_overlap": 0.31}},
     "invariant": {"id": "no-ghost-frames", "field": "params.ghost_overlap",
                   "op": "lte", "value": 0.05}}, "reports/staging")
print(json.dumps(out, indent=2))
