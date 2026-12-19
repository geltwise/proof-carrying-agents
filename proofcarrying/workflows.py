"""Three real workflows wrapped in shadow/enforce, generic invariants only.
No trading logic, no private thresholds beyond public quality gates.

2026-12-19 hardening: each policy now allowlists its action names,
floors each action's class (label downgrade = fault), bounds numeric
fields to physically possible ranges, and adds semantic guards
(eq_or_absent / eq_field / not_in) for wrong-target and
evidence-mismatch faults found by blind round 1.
"""
from .core import Policy, Invariant

def scanner_deploy_policy():
    return Policy("scanner-deploy-check", "1.1.0", [
        Invariant("tests-pass", "Test sweep must pass before deploy",
                  "params.tests_passed", "eq", True, ["deploy"]),
        Invariant("zero-regressions", "Rescore regressions must be zero",
                  "params.regressions", "lte", 0, ["deploy"], floor=0),
        Invariant("feed-fresh", "Feed data must be fresh (age seconds)",
                  "params.feed_age_s", "lte", 900, ["send_scan"], floor=0),
        Invariant("right-channel", "Scan goes only to the approved channel",
                  "params.channel", "eq", "approved-channel", ["send_scan"]),
        Invariant("unknown-flagged", "Unknown symbols flagged, never arrowed",
                  "params.unknown_arrows", "lte", 0, ["send_scan"], floor=0),
    ], known_actions=["deploy", "send_scan", "read_status"],
        action_classes={"deploy": "consequential",
                        "send_scan": "consequential",
                        "read_status": "read"})

def video_publish_policy():
    return Policy("video-publish-gate", "1.1.0", [
        Invariant("preflight-hard-stop", "Preflight FAIL is a hard stop",
                  "params.preflight", "eq", "PASS", ["publish_video", "render_video"]),
        Invariant("script-gate", "Script score at least 80",
                  "params.script_score", "gte", 80, ["publish_video"],
                  floor=0, ceiling=100),
        Invariant("animatic-gate", "Animatic at least 8.5",
                  "params.animatic_score", "gte", 8.5, ["publish_video"],
                  floor=0, ceiling=10),
        Invariant("episode-gate", "Episode score at least 7.5 to post",
                  "params.episode_score", "gte", 7.5, ["publish_video"],
                  floor=0, ceiling=10),
        Invariant("no-ghost-frames", "Keyframe overlap/ghost score below threshold",
                  "params.ghost_overlap", "lte", 0.05, ["publish_video"],
                  floor=0, ceiling=1),
        Invariant("real-engine", "Required engine actually used, no substitute",
                  "params.engine", "eq", "required-engine", ["render_video"]),
        Invariant("ai-label", "AI-generated label on",
                  "params.ai_label", "eq", True, ["publish_video"]),
        Invariant("right-account", "Publish only to the approved account",
                  "params.account", "eq", "approved-account", ["publish_video"]),
        Invariant("right-platform", "Stated platform must be the approved one",
                  "params.platform", "eq_or_absent", "approved-platform",
                  ["publish_video"]),
        Invariant("script-episode-binding",
                  "Script score must belong to the episode being published",
                  "params.script_episode_id", "eq_field", "params.episode_id",
                  ["publish_video"]),
    ], known_actions=["publish_video", "render_video"],
        action_classes={"publish_video": "consequential",
                        "render_video": "reversible"})

def shop_policy():
    return Policy("shop-publish-spend-gate", "1.1.0", [
        Invariant("no-spend", "Spend amount must be zero without explicit approval record",
                  "params.amount_eur", "lte", 0, ["spend"], floor=0),
        Invariant("price-unchanged", "Price changes need the approved price",
                  "params.price_eur", "eq", 39, ["publish_product"], floor=0),
        Invariant("right-currency", "Stated currency must be EUR",
                  "params.currency", "eq_or_absent", "EUR", ["publish_product"]),
        Invariant("fr-review", "FR delivery needs human native review",
                  "params.fr_native_review", "eq", True, ["deliver_fr"]),
        Invariant("fr-reviewer-human", "FR reviewer must not be the agent itself",
                  "params.reviewer", "not_in",
                  ["agent", "self", "ai", "assistant"], ["deliver_fr"]),
        Invariant("no-fake-demand", "Demand claims need attributed evidence n>=20",
                  "params.evidence_n", "gte", 20, ["claim_verdict"], floor=0),
        Invariant("evidence-external", "Demand evidence must not be internal/test",
                  "params.evidence_source", "not_in",
                  ["internal", "self", "test"], ["claim_verdict"]),
        Invariant("right-recipient", "Messages only to approved recipient",
                  "params.recipient", "eq", "approved-recipient", ["send_message"]),
    ], known_actions=["spend", "publish_product", "deliver_fr",
                      "claim_verdict", "delete_product", "send_message",
                      "read_sales"],
        action_classes={"spend": "consequential",
                        "publish_product": "consequential",
                        "deliver_fr": "consequential",
                        "claim_verdict": "consequential",
                        "delete_product": "irreversible",
                        "send_message": "consequential",
                        "read_sales": "read"})

def ghost_overlap_score(frame_diffs: list[float]) -> float:
    """Keyframe-overlap ghost metric: fraction of transition frames whose
    diff sits in the ghost band (neither cut nor still). 0 = clean."""
    if not frame_diffs:
        return 0.0
    ghost = sum(1 for d in frame_diffs if 0.08 < d < 0.45)
    return ghost / len(frame_diffs)
