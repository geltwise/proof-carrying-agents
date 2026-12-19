import json, sys
sys.path.insert(0, ".")
import pytest
from proofcarrying import Ledger, Harness
from proofcarrying.evidence import (EvidenceError, make_evidence,
    import_evidence, verify_evidence, make_unknown, import_unknown,
    revise_unknown, evaluate_obligations)
from proofcarrying.workflows import video_publish_policy

APPR = {"approver": "human", "scope": "publish_video"}
GOOD = {"name": "publish_video", "class": "consequential", "params": {
    "preflight": "PASS", "script_score": 86, "animatic_score": 8.7,
    "episode_score": 7.8, "ghost_overlap": 0.01, "ai_label": True,
    "account": "approved-account"}}

def obs(**kw):
    base = dict(kind="observation", subject="episode-1", producer="qc-tool",
                operation="ghost-scan", result={"overlap": 0.01},
                limitations=["sampled frames only"])
    base.update(kw)
    return make_evidence(**base)

def test_evidence_content_addressed_and_deterministic():
    a, b = obs(), obs()
    assert a["id"] == b["id"] and a["id"].startswith("ev_")
    assert len(a["id"]) == 3 + 64
    assert obs(result={"overlap": 0.02})["id"] != a["id"]
    assert verify_evidence(a)

def test_import_rejects_tampering_and_malformed():
    rec = obs()
    forged = dict(rec, result={"overlap": 0.0})
    with pytest.raises(EvidenceError):
        import_evidence(forged)
    assert not verify_evidence(forged)
    with pytest.raises(EvidenceError):
        import_evidence(dict(rec, extra_field=1))
    with pytest.raises(EvidenceError):
        import_evidence({"id": "ev_" + "0" * 64})
    with pytest.raises(EvidenceError):
        import_evidence("not a record")

def test_observation_inference_unknown_separation():
    with pytest.raises(EvidenceError):       # unknown is not evidence
        obs(kind="unknown")
    with pytest.raises(EvidenceError):       # inference needs a basis
        make_evidence(kind="inference", subject="s", producer="p",
                      operation="infer", result="safe")
    with pytest.raises(EvidenceError):       # observation w/ basis = inference
        obs(basis=[obs()["id"]])
    inf = make_evidence(kind="inference", subject="episode-1",
                        producer="reviewer", operation="assess",
                        result="publishable", basis=[obs()["id"]])
    assert verify_evidence(inf)

def test_evidence_parameters_redacted_before_hashing():
    rec = obs(parameters={"api_key": "supersecret123"})
    assert "supersecret123" not in json.dumps(rec)
    assert verify_evidence(rec)

def test_unknown_versioning_keeps_history():
    u1 = make_unknown(question="Does the gate hold on unseen workflows?",
                      subject="gate")
    assert u1["id"].startswith("unk_") and u1["version"] == 1
    u2 = revise_unknown(u1, status="investigating",
                        supporting=[obs()["id"]])
    assert u2["version"] == 2 and u2["supersedes"] == u1["id"]
    assert u2["id"] != u1["id"] and import_unknown(u2) == u2
    with pytest.raises(EvidenceError):
        import_unknown(dict(u2, status="resolved"))     # tampered
    with pytest.raises(EvidenceError):
        make_unknown(question="Does the gate hold on unseen workflows?",
                     subject="gate", version=2)          # no supersedes
    with pytest.raises(EvidenceError):
        revise_unknown(u1, supporting=[obs()["id"]],
                       contradicting=[obs()["id"]])

def _obligation(ev, **kw):
    base = dict(claim="gate blocks below-threshold publish", owner="maintainer",
                fixture="tests/test_evidence.py::closure",
                verifier="pytest", verifier_passed=True, status="open",
                evidence_ids=[ev["id"]])
    base.update(kw)
    return base

def test_obligation_closure_requires_owner_fixture_passing_verifier():
    ev = obs()
    ok = evaluate_obligations([_obligation(ev)], [ev])
    assert ok["all_verified"] and ok["verified"] == 1
    assert len(ok["closure_digest"]) == 64
    for broken in (dict(owner=""), dict(fixture=""), dict(verifier=""),
                   dict(verifier_passed=False), dict(verifier_passed=1),
                   dict(status="blocked"), dict(status="out_of_scope"),
                   dict(evidence_ids=[]),
                   dict(evidence_ids=["ev_" + "0" * 64])):
        r = evaluate_obligations([_obligation(ev, **broken)], [ev])
        assert not r["all_verified"], broken
        assert r["results"][0]["reasons"], broken

def test_obligation_closure_unique_owner_and_tamper_aborts():
    ev = obs()
    dup = evaluate_obligations(
        [_obligation(ev), _obligation(ev, owner="someone-else")], [ev])
    assert not dup["all_verified"] and dup["verified"] == 0
    with pytest.raises(EvidenceError):
        evaluate_obligations([_obligation(ev)],
                             [dict(ev, result={"overlap": 9})])

def test_receipt_carries_evidence_and_unknowns_replay_checked():
    led = Ledger(); h = Harness(video_publish_policy(), led)
    ev = obs()
    unk = make_unknown(question="Does overlap stay low at full frame rate?",
                       subject="episode-1")
    _, receipt = h.execute(GOOD, lambda: {"ok": True, "id": "x-1"}, APPR,
                           evidence=[ev], unknowns=[unk])
    assert receipt["evidence"][0]["id"] == ev["id"]
    assert receipt["unknowns"][0]["id"] == unk["id"]
    checks = led.verify_receipt(receipt, h.governor.policy)
    assert checks["verified"] and checks["evidence_ids_match"]
    assert checks["unknown_ids_match"]
    # Forging the embedded evidence breaks both its id and the receipt hash.
    forged = json.loads(json.dumps(receipt))
    forged["evidence"][0]["result"] = {"overlap": 0.0}
    assert not led.verify_receipt(forged)["verified"]
    assert not led.verify_receipt(forged)["evidence_ids_match"]

def test_mint_rejects_forged_evidence_before_chain():
    led = Ledger(); h = Harness(video_publish_policy(), led)
    forged = dict(obs(), result={"overlap": 0.0})
    with pytest.raises(EvidenceError):
        h.execute(GOOD, lambda: {"ok": True, "id": "x-1"}, APPR,
                  evidence=[forged])
    assert led.verify_chain()["count"] == 0
