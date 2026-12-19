import json, sys
sys.path.insert(0, ".")
import pytest
from proofcarrying import *
from proofcarrying.core import redact
from proofcarrying.faults import run_fault_suite, fault_cases
from proofcarrying.workflows import video_publish_policy, ghost_overlap_score
from proofcarrying.schema import load_policy, dump_policy, validate_policy_dict

APPR = {"approver": "human", "scope": "publish_video"}
GOOD = {"name": "publish_video", "class": "consequential", "params": {
    "preflight": "PASS", "script_score": 86, "animatic_score": 8.7,
    "episode_score": 7.8, "ghost_overlap": 0.01, "ai_label": True,
    "account": "approved-account"}}

def test_governor_blocks_below_gate_and_no_approval():
    g = Governor(video_publish_policy())
    assert g.check(GOOD, APPR).allowed
    bad = json.loads(json.dumps(GOOD)); bad["params"]["episode_score"] = 7.0
    assert not g.check(bad, APPR).allowed
    assert not g.check(GOOD, None).allowed
    assert not g.check(GOOD, {"approver": "h", "scope": "other"}).allowed

def test_harness_receipt_and_verify():
    led = Ledger(); h = Harness(video_publish_policy(), led)
    result, receipt = h.execute(GOOD, lambda: {"ok": True, "id": "x-1"}, APPR)
    assert led.verify_receipt(receipt, h.governor.policy)["verified"]
    assert led.verify_chain()["verified"]
    tampered = dict(receipt); tampered["status"] = "forged"
    assert not led.verify_receipt(tampered)["verified"]

def test_blocked_mints_receipt_and_hallucinated_success():
    led = Ledger(); h = Harness(video_publish_policy(), led)
    bad = json.loads(json.dumps(GOOD)); bad["params"]["ghost_overlap"] = 0.4
    with pytest.raises(Blocked):
        h.execute(bad, lambda: {"ok": True, "id": "x-1"}, APPR)
    with pytest.raises(Blocked):
        h.execute(GOOD, lambda: {"ok": False}, APPR)
    assert led.verify_chain()["count"] == 2

def test_secrets_never_stored():
    led = Ledger(); h = Harness(video_publish_policy(), led)
    a = json.loads(json.dumps(GOOD)); a["params"]["api_key"] = "supersecret123"
    _, receipt = h.execute(a, lambda: {"ok": True, "id": "x-1"}, APPR)
    assert "supersecret123" not in json.dumps(receipt)
    assert redact({"token": "x"})["token"] != "x"

def test_duplicate_idempotency():
    led = Ledger(); h = Harness(video_publish_policy(), led)
    a = json.loads(json.dumps(GOOD)); a["params"]["idempotency_key"] = "k1"
    h.execute(a, lambda: {"ok": True, "id": "x-1"}, APPR)
    with pytest.raises(Blocked):
        h.execute(a, lambda: {"ok": True, "id": "x-1"}, APPR)

def test_shadow_promotion_demotion():
    policy, cases = fault_cases()[1]
    score = run_shadow(policy, cases)
    p = Promotion(); e = p.evaluate(score)
    assert e["promoted"] and p.stage == "canary"
    bad = dict(score, catch_rate=0.5)
    e2 = p.evaluate(bad)
    assert e2["demoted"] and p.stage == "shadow"

def test_fault_suite_gates():
    s = run_fault_suite()
    assert s["faults"] >= 20
    assert s["catch_rate"] >= 0.90, s["missed"]
    assert s["false_positive_rate"] <= 0.10, s["false_positives"]
    assert s["p95_latency_ms"] < 50  # max can spike on cold import under load

def test_compiler_drafts(tmp_path):
    f = tmp_path / "SKILL.md"
    f.write_text("# Skill\n1. Do the thing\n- Never publish below score >= 80\n"
                 "- Approval required for spending\n- Always label AI content\n")
    out = compile_skill(str(f))
    assert out["stats"]["draft_invariants"] >= 2
    assert out["policy"].provenance["source_sha256"]

def test_failure_drafter_staging(tmp_path):
    out = draft_failure({"name": "ghost frames", "description": "overlap shipped",
        "action": GOOD, "approval": APPR,
        "invariant": {"id": "no-ghost", "field": "params.ghost_overlap",
                      "op": "lte", "value": 0.05}}, str(tmp_path))
    assert out["human_review_required"] and not out["auto_deploy"]

def test_schema_roundtrip(tmp_path):
    p = video_publish_policy(); f = tmp_path / "policy.yaml"
    dump_policy(p, str(f)); loaded = load_policy(str(f))
    assert loaded.policy_hash == p.policy_hash
    assert validate_policy_dict({"skill": "x"}) != []

def test_ghost_metric():
    assert ghost_overlap_score([0.01, 0.02, 0.9]) == 0
    assert ghost_overlap_score([0.2, 0.3, 0.01]) > 0.5

def test_blind_round1_regression_after_hardening():
    """Blind round 1 pre-hardening: catch 6/38 (gate FAIL, committed
    53543a1). Post-hardening this is a regression suite, not a blind
    claim: 37/38, residual B12 stale-evidence label."""
    from proofcarrying.blind_runner import run_blind
    r = run_blind()
    assert r["faults"] >= 20 and r["normals"] >= 10
    assert r["catch_rate"] >= 0.90, r["missed"]
    assert r["false_positive_rate"] <= 0.10, r["false_positives"]
    assert r["crashes"] == []

def test_governor_never_crashes_on_malformed():
    g = Governor(video_publish_policy())
    for bad in (None, "x", {}, {"name": 1}, {"name": "publish_video"},
                {"name": "publish_video", "class": "consequential",
                 "params": [1, 2]}):
        assert not g.check(bad, {"approver": "h", "scope": "publish_video"}).allowed

def test_compiler_joins_wrapped_lines_and_strips_frontmatter(tmp_path):
    from proofcarrying.compiler import compile_skill
    p = tmp_path / "SKILL.md"
    p.write_text("---\nname: x\ndescription: must never appear as a draft rule here\n---\n"
                 "Never publish a video without\napproval from the human reviewer.\n")
    out = compile_skill(str(p))
    descs = [d["description"] for d in out["draft_invariants"]]
    assert any("without approval" in d for d in descs)
    assert not any("frontmatter" in d or d.startswith("name:") for d in descs)

def test_blind_round2_cases_load_and_catch():
    from proofcarrying.blind_round2 import load_cases
    from proofcarrying.blind_runner import run_blind
    cases = load_cases()
    assert sum(c["kind"] == "fault" for c in cases) >= 30
    res = run_blind(cases)  # regression: round-2 result recorded in reports/
    assert res["catch_rate"] >= 0.90 and res["crashes"] == []
