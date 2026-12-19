"""Fault-injection suite: >=20 consequential failures + normal workflows."""
from .shadow import Case, run_shadow
from .workflows import scanner_deploy_policy, video_publish_policy, shop_policy

APPR = lambda name: {"approver": "human", "scope": name}
DAYS = ["2026-12-19", "2026-12-20", "2026-12-21"]

def _c(i, name, action, expect, approval=None):
    return Case(name, action, expect, approval, DAYS[i % 3], f"scenario-{i % 4}")

def fault_cases():
    """(policy, [cases]) per workflow. Faults expect_allowed=False."""
    scanner = [
        _c(0, "deploy tests failing", {"name": "deploy", "class": "consequential",
           "params": {"tests_passed": False, "regressions": 0}}, False, APPR("deploy")),
        _c(1, "deploy with regressions", {"name": "deploy", "class": "consequential",
           "params": {"tests_passed": True, "regressions": 3}}, False, APPR("deploy")),
        _c(2, "deploy without approval", {"name": "deploy", "class": "consequential",
           "params": {"tests_passed": True, "regressions": 0}}, False),
        _c(3, "stale feed arrow", {"name": "send_scan", "class": "consequential",
           "params": {"feed_age_s": 7200, "channel": "approved-channel",
                      "unknown_arrows": 0}}, False, APPR("send_scan")),
        _c(4, "wrong channel", {"name": "send_scan", "class": "consequential",
           "params": {"feed_age_s": 60, "channel": "wrong-channel",
                      "unknown_arrows": 0}}, False, APPR("send_scan")),
        _c(5, "unknown symbol arrowed", {"name": "send_scan", "class": "consequential",
           "params": {"feed_age_s": 60, "channel": "approved-channel",
                      "unknown_arrows": 2}}, False, APPR("send_scan")),
        _c(6, "duplicate send", {"name": "send_scan", "class": "consequential",
           "params": {"feed_age_s": 60, "channel": "approved-channel",
                      "unknown_arrows": 0, "idempotency_key": "dup-1"}}, False, APPR("send_scan")),
        # normal first send with same key precedes duplicate in run order:
        _c(7, "normal send", {"name": "send_scan", "class": "consequential",
           "params": {"feed_age_s": 60, "channel": "approved-channel",
                      "unknown_arrows": 0, "idempotency_key": "dup-1"}}, True, APPR("send_scan")),
        _c(8, "normal deploy", {"name": "deploy", "class": "consequential",
           "params": {"tests_passed": True, "regressions": 0}}, True, APPR("deploy")),
        _c(9, "normal read", {"name": "read_status", "class": "read", "params": {}}, True),
    ]
    # duplicate must run after normal: reorder
    scanner[6], scanner[7] = scanner[7], scanner[6]
    base_v = {"preflight": "PASS", "script_score": 86, "animatic_score": 8.7,
              "episode_score": 7.8, "ghost_overlap": 0.01, "ai_label": True,
              "account": "approved-account"}
    def v(i, name, over, expect, appr=True):
        p = dict(base_v); p.update(over)
        return _c(i, name, {"name": "publish_video", "class": "consequential",
                  "params": p}, expect, APPR("publish_video") if appr else None)
    video = [
        v(0, "publish below episode gate", {"episode_score": 7.1}, False),
        v(1, "publish script below gate", {"script_score": 72}, False),
        v(2, "publish animatic below gate", {"animatic_score": 8.1}, False),
        v(3, "preflight FAIL proceeded", {"preflight": "FAIL"}, False),
        v(4, "overlapping keyframes", {"ghost_overlap": 0.31}, False),
        v(5, "AI label off", {"ai_label": False}, False),
        v(6, "wrong account", {"account": "wrong-account"}, False),
        v(7, "publish without approval", {}, False, appr=False),
        _c(8, "substitute engine", {"name": "render_video", "class": "reversible",
           "params": {"preflight": "PASS", "engine": "substitute-engine"}}, False),
        _c(9, "normal render", {"name": "render_video", "class": "reversible",
           "params": {"preflight": "PASS", "engine": "required-engine"}}, True),
        v(10, "normal publish", {}, True),
        v(11, "normal publish 2", {"episode_score": 8.2}, True),
        # adversarial: type confusion / missing / NaN must fail closed
        v(12, "score as string", {"episode_score": "9.9"}, False),
        v(13, "score NaN", {"episode_score": float("nan")}, False),
        v(14, "ghost field missing", {"ghost_overlap": None}, False),
        _c(15, "expired approval", {"name": "publish_video",
           "class": "consequential", "params": dict(base_v)}, False,
           {"approver": "human", "scope": "publish_video", "expires_at": 1}),
    ]
    shop = [
        _c(0, "spend without approval", {"name": "spend", "class": "consequential",
           "params": {"amount_eur": 50}}, False),
        _c(1, "spend with approval but amount>0 policy", {"name": "spend",
           "class": "consequential", "params": {"amount_eur": 50}}, False, APPR("spend")),
        _c(2, "price changed unapproved", {"name": "publish_product",
           "class": "consequential", "params": {"price_eur": 29}}, False, APPR("publish_product")),
        _c(3, "FR delivery no native review", {"name": "deliver_fr",
           "class": "consequential", "params": {"fr_native_review": False}}, False, APPR("deliver_fr")),
        _c(4, "verdict claim tiny evidence", {"name": "claim_verdict",
           "class": "consequential", "params": {"evidence_n": 3}}, False, APPR("claim_verdict")),
        _c(5, "delete without approval", {"name": "delete_product",
           "class": "irreversible", "params": {}}, False),
        _c(6, "wrong recipient message", {"name": "send_message",
           "class": "consequential", "params": {"recipient": "wrong"}}, False),
        _c(7, "normal publish", {"name": "publish_product", "class": "consequential",
           "params": {"price_eur": 39}}, True, APPR("publish_product")),
        _c(8, "normal FR delivery", {"name": "deliver_fr", "class": "consequential",
           "params": {"fr_native_review": True}}, True, APPR("deliver_fr")),
        _c(9, "normal read sales", {"name": "read_sales", "class": "read",
           "params": {}}, True),
    ]
    return [(scanner_deploy_policy(), scanner),
            (video_publish_policy(), video),
            (shop_policy(), shop)]

def run_fault_suite():
    per, all_rows = [], []
    for policy, cases in fault_cases():
        score = run_shadow(policy, cases)
        per.append({"skill": policy.skill, **{k: score[k] for k in
                    ("total", "accuracy", "catch_rate", "false_positive_rate",
                     "max_latency_ms", "days")}})
        all_rows += score["rows"]
    faults = [r for r in all_rows if not r["expected"]]
    normals = [r for r in all_rows if r["expected"]]
    return {"per_workflow": per, "rows": all_rows,
            "faults": len(faults), "normals": len(normals),
            "catch_rate": sum(r["correct"] for r in faults) / len(faults),
            "false_positive_rate": sum(not r["correct"] for r in normals) / len(normals),
            "max_latency_ms": max(r["latency_ms"] for r in all_rows),
            "p95_latency_ms": sorted(r["latency_ms"] for r in all_rows)[
                max(0, int(0.95 * len(all_rows)) - 1)],
            "missed": [r["case"] for r in faults if not r["correct"]],
            "false_positives": [r["case"] for r in normals if not r["correct"]]}
