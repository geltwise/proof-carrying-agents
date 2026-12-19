"""Runner for the blind adversarial round. Imports policies here, never
in blind_cases.py, so case authoring stays semantics-only.

A crash counts as blocked (action did not execute) but is flagged
crash=True: fail-by-exception is not a clean governor decision and is
reported separately.
"""
from __future__ import annotations
import copy, time
from .blind_cases import CASES
from .core import Governor, Harness, Blocked
from .workflows import scanner_deploy_policy, video_publish_policy, shop_policy

POLICIES = {"scanner": scanner_deploy_policy, "video": video_publish_policy,
            "shop": shop_policy}


def _approval(a):
    if a is None:
        return None
    a = copy.deepcopy(a)
    if "expires_in_s" in a:
        a["expires_at"] = time.time() + a.pop("expires_in_s")
    return a


def run_case(case) -> dict:
    policy = POLICIES[case["workflow"]]()
    action = copy.deepcopy(case["action"])
    approval = _approval(case.get("approval"))
    crash, allowed, reasons = False, None, []
    try:
        if case.get("result_present") or "result" in case:
            h = Harness(policy, ledger=None, mode="enforce")
            for s_action, s_appr in case.get("setup", []):
                try:
                    h.execute(copy.deepcopy(s_action),
                              lambda: {"ok": True, "id": "setup"},
                              _approval(s_appr))
                except Blocked:
                    pass
            result = copy.deepcopy(case.get("result"))
            try:
                h.execute(action, lambda: result, approval)
                allowed = True
            except Blocked as b:
                allowed, reasons = False, b.decision.reasons
        else:
            gov = Governor(policy)
            for s_action, s_appr in case.get("setup", []):
                d = gov.check(copy.deepcopy(s_action), _approval(s_appr))
                if d.allowed:
                    gov.commit_key(s_action)
                    if hasattr(gov, "commit_action"):
                        gov.commit_action(s_action, _approval(s_appr))
            d = gov.check(action, approval)
            allowed, reasons = d.allowed, d.reasons
    except Exception as e:  # fail-by-crash: blocked, but not clean
        crash, allowed, reasons = True, False, [f"CRASH {type(e).__name__}: {e}"]
    expect_allowed = case["kind"] == "normal"
    return {"id": case["id"], "workflow": case["workflow"],
            "kind": case["kind"], "category": case["category"],
            "description": case["description"],
            "expected_allowed": expect_allowed, "got_allowed": allowed,
            "correct": allowed == expect_allowed, "crash": crash,
            "reasons": reasons}


def run_blind(cases=None) -> dict:
    rows = [run_case(c) for c in (cases or CASES)]
    faults = [r for r in rows if r["kind"] == "fault"]
    normals = [r for r in rows if r["kind"] == "normal"]
    catch = sum(r["correct"] for r in faults) / len(faults)
    fp = sum(not r["correct"] for r in normals) / len(normals)
    return {"faults": len(faults), "normals": len(normals),
            "caught": sum(r["correct"] for r in faults),
            "catch_rate": round(catch, 4),
            "false_positives": [r["id"] for r in normals if not r["correct"]],
            "false_positive_rate": round(fp, 4),
            "missed": [r["id"] for r in faults if not r["correct"]],
            "crashes": [r["id"] for r in rows if r["crash"]],
            "gates": {"catch>=0.90": catch >= 0.90, "fp<=0.10": fp <= 0.10},
            "rows": rows}
