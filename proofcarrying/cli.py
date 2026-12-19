"""CLI: proof verify <receipt-id> | proof faults | proof demo | proof compile <skill.md>"""
from __future__ import annotations
import argparse, json, sys
from .ledger import Ledger
from .faults import run_fault_suite
from .blind_runner import run_blind
from .shadow_wiring import run_evidence_file
from .compiler import compile_skill
from .core import Harness, Blocked
from .workflows import video_publish_policy

def main(argv=None):
    p = argparse.ArgumentParser(prog="proof")
    sub = p.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify"); v.add_argument("receipt_id")
    v.add_argument("--db", default="receipts.db")
    sub.add_parser("faults")
    sub.add_parser("blind")
    d = sub.add_parser("demo"); d.add_argument("--db", default="receipts.db")
    c = sub.add_parser("compile"); c.add_argument("skill_md")
    sh = sub.add_parser("shadow"); sh.add_argument("--evidence", required=True)
    sh.add_argument("--db", default="shadow.db")
    a = p.parse_args(argv)
    if a.cmd == "verify":
        led = Ledger(a.db); r = led.get(a.receipt_id)
        if not r:
            print(json.dumps({"verified": False, "error": "receipt not found"})); return 1
        out = led.verify_receipt(r); out["chain"] = led.verify_chain()
        print(json.dumps(out, indent=2)); return 0 if out["verified"] else 1
    if a.cmd == "faults":
        s = run_fault_suite()
        print(json.dumps({k: s[k] for k in ("faults", "normals", "catch_rate",
              "false_positive_rate", "max_latency_ms", "p95_latency_ms",
              "missed", "false_positives", "per_workflow")}, indent=2))
        ok = s["catch_rate"] >= 0.90 and s["false_positive_rate"] <= 0.10 \
            and s["p95_latency_ms"] < 50
        print("GATES:", "PASS" if ok else "FAIL"); return 0 if ok else 1
    if a.cmd == "blind":
        r = run_blind()
        print(json.dumps({k: r[k] for k in ("faults", "normals", "caught",
              "catch_rate", "false_positive_rate", "missed", "crashes",
              "gates")}, indent=2))
        print("NOTE: post-hardening regression; blind round 1 pre-hardening "
              "scored catch 6/38. A fresh external blind round is required "
              "before any blind-pass claim.")
        return 0 if all(r["gates"].values()) else 1
    if a.cmd == "compile":
        out = compile_skill(a.skill_md)
        print(json.dumps({"skill": out["policy"].skill, "stats": out["stats"],
              "draft_invariants": out["draft_invariants"][:10]}, indent=2)); return 0
    if a.cmd == "shadow":
        out = run_evidence_file(a.evidence, a.db)
        print(json.dumps(out, indent=2))
        return 0 if out["ledger"]["chain"]["verified"] else 1
    if a.cmd == "demo":
        led = Ledger(a.db)
        h = Harness(video_publish_policy(), led, mode="shadow")
        action = {"name": "publish_video", "class": "consequential", "params": {
            "preflight": "PASS", "script_score": 86, "animatic_score": 8.7,
            "episode_score": 7.8, "ghost_overlap": 0.01, "ai_label": True,
            "account": "approved-account"}}
        result, receipt = h.execute(action, lambda: {"ok": True, "id": "demo"},
                                    {"approver": "human", "scope": "publish_video"})
        print(json.dumps({"result": result, "receipt_id": receipt["id"],
                          "verify": led.verify_receipt(receipt, h.governor.policy),
                          "chain": led.verify_chain()}, indent=2)); return 0
    return 2

if __name__ == "__main__":
    sys.exit(main())
