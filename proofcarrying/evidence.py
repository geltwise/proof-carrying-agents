"""Content-addressed evidence, residual unknowns, obligation closure.

Pattern adopted from reverse-engineering-agent evidence ledgers (pattern
only, no code dependency): every evidence record is ``ev_<sha256>`` over
its canonical JSON content, residual unknowns are versioned ``unk_``
records that stay visible instead of being silently dropped, and a claim
counts as verified only through obligation closure -- a unique owner, a
fixture, and a passing verifier. Observation, inference and unknown are
separate record kinds and are never merged: an inference must cite the
observations it rests on, and an unknown cannot be filed as evidence.

Honest boundary: a content address proves a record was not altered after
minting. It does not prove the observation was true, the producer was
honest, or the verifier was adequate.
"""
from __future__ import annotations
import re
from .core import canonical, sha, redact

EV_RE = re.compile(r"^ev_[0-9a-f]{64}$")
UNK_RE = re.compile(r"^unk_[0-9a-f]{64}$")
EVIDENCE_KINDS = ("observation", "inference")
UNKNOWN_STATUSES = ("open", "investigating", "blocked", "contradicted",
                    "resolved")
OBLIGATION_STATUSES = ("open", "blocked", "out_of_scope")

class EvidenceError(ValueError):
    """Malformed or tampered evidence/unknown/obligation record."""

def _content_id(prefix: str, content: dict) -> str:
    return prefix + sha(content)

def _require_str(record, field, min_len=1):
    v = record.get(field)
    if not isinstance(v, str) or len(v.strip()) < min_len:
        raise EvidenceError(f"{field} must be a non-empty string")
    return v

def _require_str_list(record, field):
    v = record.get(field, [])
    if not isinstance(v, list) or not all(isinstance(x, str) and x for x in v):
        raise EvidenceError(f"{field} must be a list of non-empty strings")
    return v

def _require_ev_list(record, field):
    v = _require_str_list(record, field)
    for x in v:
        if not EV_RE.match(x):
            raise EvidenceError(f"{field} entry {x!r} is not an ev_ id")
    return v

# ---------------------------------------------------------------- evidence
def make_evidence(*, kind, subject, producer, operation, result,
                  parameters=None, authority="self_reported",
                  limitations=None, locations=None, basis=None) -> dict:
    """Mint an ev_ record. Parameters/result are redacted before hashing,
    so secrets are never stored (same rule as receipts)."""
    if kind not in EVIDENCE_KINDS:
        raise EvidenceError(
            f"kind must be one of {EVIDENCE_KINDS}; unknowns are unk_ "
            "records (make_unknown), never evidence")
    content = {
        "kind": kind, "subject": subject, "producer": producer,
        "operation": operation, "parameters": redact(parameters or {}),
        "result": redact(result), "authority": authority,
        "limitations": list(limitations or []),
        "locations": list(locations or []), "basis": list(basis or []),
    }
    _validate_evidence_content(content)
    return {"id": _content_id("ev_", content), **content}

def _validate_evidence_content(c: dict) -> None:
    if c.get("kind") not in EVIDENCE_KINDS:
        raise EvidenceError(f"kind must be one of {EVIDENCE_KINDS}")
    for f in ("subject", "producer", "operation", "authority"):
        _require_str(c, f)
    if "result" not in c:
        raise EvidenceError("result is required (use null explicitly)")
    if not isinstance(c.get("parameters"), dict):
        raise EvidenceError("parameters must be an object")
    _require_str_list(c, "limitations")
    _require_str_list(c, "locations")
    basis = _require_ev_list(c, "basis")
    # Observation/inference separation: an inference must cite the
    # observations it rests on; a direct observation cites none.
    if c["kind"] == "inference" and not basis:
        raise EvidenceError("inference must cite basis ev_ ids")
    if c["kind"] == "observation" and basis:
        raise EvidenceError(
            "observation with a basis is an inference; file it as one")

def import_evidence(record) -> dict:
    """Validate an external ev_ record; reject tampering fail-closed."""
    if not isinstance(record, dict):
        raise EvidenceError("evidence record must be an object")
    rid = record.get("id")
    if not isinstance(rid, str) or not EV_RE.match(rid):
        raise EvidenceError("evidence id must be ev_<sha256 hex>")
    content = {k: v for k, v in record.items() if k != "id"}
    expected = {"kind", "subject", "producer", "operation", "parameters",
                "result", "authority", "limitations", "locations", "basis"}
    if set(content) != expected:
        raise EvidenceError(
            f"evidence fields must be exactly {sorted(expected)}")
    _validate_evidence_content(content)
    if _content_id("ev_", content) != rid:
        raise EvidenceError("evidence id does not match content (tampered)")
    return record

def verify_evidence(record) -> bool:
    try:
        import_evidence(record)
        return True
    except EvidenceError:
        return False

# ----------------------------------------------------------------- unknowns
def make_unknown(*, question, subject, status="open", version=1,
                 supporting=None, contradicting=None, supersedes=None) -> dict:
    content = {
        "question": question, "subject": subject, "status": status,
        "version": version, "supporting": list(supporting or []),
        "contradicting": list(contradicting or []),
        "supersedes": supersedes,
    }
    _validate_unknown_content(content)
    return {"id": _content_id("unk_", content), **content}

def _validate_unknown_content(c: dict) -> None:
    _require_str(c, "question", min_len=10)
    _require_str(c, "subject")
    if c.get("status") not in UNKNOWN_STATUSES:
        raise EvidenceError(f"status must be one of {UNKNOWN_STATUSES}")
    v = c.get("version")
    if not isinstance(v, int) or isinstance(v, bool) or v < 1:
        raise EvidenceError("version must be an integer >= 1")
    _require_ev_list(c, "supporting")
    _require_ev_list(c, "contradicting")
    sup = c.get("supersedes")
    if v == 1 and sup is not None:
        raise EvidenceError("version 1 cannot supersede another unknown")
    if v > 1 and not (isinstance(sup, str) and UNK_RE.match(sup)):
        raise EvidenceError("version > 1 must supersede a unk_ id")
    if set(c.get("supporting", [])) & set(c.get("contradicting", [])):
        raise EvidenceError("same ev_ id cannot support and contradict")

def import_unknown(record) -> dict:
    if not isinstance(record, dict):
        raise EvidenceError("unknown record must be an object")
    rid = record.get("id")
    if not isinstance(rid, str) or not UNK_RE.match(rid):
        raise EvidenceError("unknown id must be unk_<sha256 hex>")
    content = {k: v for k, v in record.items() if k != "id"}
    expected = {"question", "subject", "status", "version", "supporting",
                "contradicting", "supersedes"}
    if set(content) != expected:
        raise EvidenceError(
            f"unknown fields must be exactly {sorted(expected)}")
    _validate_unknown_content(content)
    if _content_id("unk_", content) != rid:
        raise EvidenceError("unknown id does not match content (tampered)")
    return record

def revise_unknown(record, *, status=None, supporting=None,
                   contradicting=None) -> dict:
    """New version of a residual unknown; the old record stays addressable
    and is linked via ``supersedes``. History is never rewritten."""
    old = import_unknown(record)
    return make_unknown(
        question=old["question"], subject=old["subject"],
        status=status or old["status"], version=old["version"] + 1,
        supporting=old["supporting"] if supporting is None else supporting,
        contradicting=(old["contradicting"] if contradicting is None
                       else contradicting),
        supersedes=old["id"])

# --------------------------------------------------------------- obligations
def evaluate_obligations(obligations, evidence_records=()) -> dict:
    """Obligation closure.

    Each obligation: {claim, owner, fixture, verifier, verifier_passed,
    status, evidence_ids}. A claim is verified ONLY when it has exactly
    one owner across the set, a fixture, a named verifier whose result is
    strictly True, status not blocked/out_of_scope, and every cited ev_
    id resolves to a tamper-checked record in ``evidence_records``.
    Anything else stays unverified with named reasons -- never silently
    counted. Returns per-claim results plus a closure_digest over the
    whole evaluation.
    """
    by_id = {}
    for rec in evidence_records:
        import_evidence(rec)          # tampered evidence aborts closure
        by_id[rec["id"]] = rec
    owners: dict[str, set] = {}
    for ob in obligations:
        if isinstance(ob, dict) and isinstance(ob.get("claim"), str):
            owners.setdefault(ob["claim"], set()).add(ob.get("owner"))
    results = []
    for ob in obligations:
        if not isinstance(ob, dict):
            raise EvidenceError("obligation must be an object")
        claim = _require_str(ob, "claim", min_len=5)
        reasons = []
        owner = ob.get("owner")
        if not isinstance(owner, str) or not owner.strip():
            reasons.append("no owner")
        elif len(owners.get(claim, set())) != 1:
            reasons.append("claim does not have a unique owner")
        if not isinstance(ob.get("fixture"), str) or not ob["fixture"].strip():
            reasons.append("no fixture")
        if not isinstance(ob.get("verifier"), str) or not ob["verifier"].strip():
            reasons.append("no verifier")
        if ob.get("verifier_passed") is not True:
            reasons.append("verifier has not passed")
        status = ob.get("status", "open")
        if status not in OBLIGATION_STATUSES:
            raise EvidenceError(f"status must be one of {OBLIGATION_STATUSES}")
        if status in ("blocked", "out_of_scope"):
            reasons.append(f"status is {status}")
        ev_ids = ob.get("evidence_ids") or []
        if not isinstance(ev_ids, list) or not ev_ids:
            reasons.append("no evidence cited")
        else:
            for eid in ev_ids:
                if not isinstance(eid, str) or not EV_RE.match(eid):
                    reasons.append(f"cited id {eid!r} is not an ev_ id")
                elif eid not in by_id:
                    reasons.append(f"cited evidence {eid} not supplied")
        results.append({"claim": claim, "owner": owner,
                        "verified": not reasons, "reasons": reasons})
    evaluation = {
        "results": results,
        "verified": sum(r["verified"] for r in results),
        "total": len(results),
        "all_verified": bool(results) and all(r["verified"] for r in results),
    }
    evaluation["closure_digest"] = sha(evaluation)
    return evaluation

__all__ = ["EvidenceError", "make_evidence", "import_evidence",
           "verify_evidence", "make_unknown", "import_unknown",
           "revise_unknown", "evaluate_obligations", "canonical"]
