"""SQLite receipt ledger, hash-chained. Hashes only for secrets."""
from __future__ import annotations
import json, sqlite3, time, uuid
from .core import canonical, sha, redact

GENESIS = "0" * 64

class Ledger:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("""CREATE TABLE IF NOT EXISTS receipts(
            id TEXT PRIMARY KEY, ts REAL, skill TEXT, policy_version TEXT,
            policy_hash TEXT, status TEXT, body TEXT, prev_hash TEXT,
            receipt_hash TEXT)""")
        self.db.commit()
    def _last_hash(self):
        row = self.db.execute(
            "SELECT receipt_hash FROM receipts ORDER BY ts DESC, rowid DESC LIMIT 1").fetchone()
        return row[0] if row else GENESIS
    def mint(self, *, skill, policy_version, policy_hash, action, decision,
             approval, result, status, evidence=None, unknowns=None):
        # Evidence/unknown records are tamper-checked before minting; a
        # forged ev_/unk_ id aborts the mint instead of entering the chain.
        from .evidence import import_evidence, import_unknown
        evidence = [import_evidence(r) for r in (evidence or [])]
        unknowns = [import_unknown(r) for r in (unknowns or [])]
        body = {
            "id": uuid.uuid4().hex, "ts": time.time(), "skill": skill,
            "policy_version": policy_version, "policy_hash": policy_hash,
            "status": status,
            "action": redact(action),                       # snapshot, redacted
            "input_hash": sha(redact(action)),
            "tool_call_hash": sha({"name": action.get("name"),
                                   "params": redact(action.get("params") or {})}),
            "invariant_results": decision.invariant_results,
            "allowed": decision.allowed, "reasons": decision.reasons,
            "latency_ms": round(decision.latency_ms, 3),
            "approval": ({"approver": approval.get("approver"),
                          "scope": approval.get("scope")} if approval else None),
            "result_hash": sha(redact(result)) if result is not None else None,
            # Content-addressed evidence + residual unknowns ride inside
            # the receipt hash, so replay re-checks them (see verify).
            "evidence": evidence, "unknowns": unknowns,
        }
        prev = self._last_hash()
        body["prev_hash"] = prev
        body["receipt_hash"] = sha({k: v for k, v in body.items()})
        self.db.execute("INSERT INTO receipts VALUES (?,?,?,?,?,?,?,?,?)",
            (body["id"], body["ts"], skill, policy_version, policy_hash, status,
             canonical(body), prev, body["receipt_hash"]))
        self.db.commit()
        return body
    def get(self, receipt_id):
        row = self.db.execute("SELECT body FROM receipts WHERE id=?",
                              (receipt_id,)).fetchone()
        return json.loads(row[0]) if row else None
    def all(self):
        return [json.loads(r[0]) for r in self.db.execute(
            "SELECT body FROM receipts ORDER BY ts, rowid")]
    def verify_receipt(self, receipt: dict, policy=None) -> dict:
        """Replay: recompute hash, check chain link, re-run invariants."""
        checks = {}
        stored = receipt.get("receipt_hash")
        recomputed = sha({k: v for k, v in receipt.items() if k != "receipt_hash"})
        checks["hash_matches"] = stored == recomputed
        checks["input_hash_matches"] = receipt.get("input_hash") == sha(receipt.get("action"))
        if "evidence" in receipt or "unknowns" in receipt:
            from .evidence import verify_evidence, import_unknown, EvidenceError
            checks["evidence_ids_match"] = all(
                verify_evidence(r) for r in receipt.get("evidence") or [])
            def _unk_ok(r):
                try:
                    import_unknown(r); return True
                except EvidenceError:
                    return False
            checks["unknown_ids_match"] = all(
                _unk_ok(r) for r in receipt.get("unknowns") or [])
        # chain: prev must be genesis or an existing receipt hash
        prev = receipt.get("prev_hash")
        if prev == GENESIS:
            checks["chain_link"] = True
        else:
            row = self.db.execute("SELECT 1 FROM receipts WHERE receipt_hash=?",
                                  (prev,)).fetchone()
            checks["chain_link"] = row is not None
        if policy is not None:
            checks["policy_hash_matches"] = receipt.get("policy_hash") == policy.policy_hash
            from .core import Governor
            replay = Governor(policy).check(
                receipt["action"],
                {"approver": "replay", "scope": receipt["action"].get("name")}
                if receipt.get("approval") else None)
            checks["invariant_replay_consistent"] = (
                [r["ok"] for r in replay.invariant_results] ==
                [r["ok"] for r in receipt["invariant_results"]])
        checks["verified"] = all(checks.values())
        return checks
    def verify_chain(self) -> dict:
        receipts, prev, bad = self.all(), GENESIS, []
        for r in receipts:
            if r["prev_hash"] != prev:
                bad.append(r["id"])
            if sha({k: v for k, v in r.items() if k != "receipt_hash"}) != r["receipt_hash"]:
                bad.append(r["id"])
            prev = r["receipt_hash"]
        return {"count": len(receipts), "bad": bad, "verified": not bad}
