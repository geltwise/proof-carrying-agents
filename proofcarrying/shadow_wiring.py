"""Real shadow receipts wiring (2026-12-19).

Shadow mode only: the gate is invoked on real workflow evidence and a
receipt is minted, but the wrapped function is a no-op -- nothing is
deployed, published, sent or spent, and no production script is
modified. Evidence fields that are unknown stay absent; the gate's
would-block reasons then show exactly which evidence a real workflow
must supply before it could pass in enforce mode.

Usage:
    proof shadow --evidence evidence.json --db shadow.db
Evidence file: {"checks": [{"gate": "video_publish", "evidence": {...},
"approval": {...} | null}, ...]}
Gates: scanner_deploy, video_publish, shop_publish, shop_spend.
"""
from __future__ import annotations
import json
from pathlib import Path
from .core import Harness
from .ledger import Ledger
from .workflows import scanner_deploy_policy, video_publish_policy, shop_policy

GATES = {
    "scanner_deploy": (scanner_deploy_policy, "deploy", "consequential"),
    "video_publish": (video_publish_policy, "publish_video", "consequential"),
    "shop_publish": (shop_policy, "publish_product", "consequential"),
    "shop_spend": (shop_policy, "spend", "consequential"),
}


class ShadowGate:
    """One ledger, three workflow policies, shadow mode throughout."""

    def __init__(self, db_path: str):
        self.ledger = Ledger(db_path)
        self._harness = {}

    def check(self, gate: str, evidence: dict, approval: dict | None = None) -> dict:
        if gate not in GATES:
            raise ValueError(f"unknown gate {gate!r}; known: {sorted(GATES)}")
        policy_fn, action_name, action_class = GATES[gate]
        if gate not in self._harness:
            self._harness[gate] = Harness(policy_fn(), self.ledger, mode="shadow")
        harness = self._harness[gate]
        action = {"name": action_name, "class": action_class,
                  "params": dict(evidence or {})}
        # No-op: shadow wiring must never perform the real action.
        _result, receipt = harness.execute(
            action, lambda: {"ok": True, "id": "shadow-noop"}, approval)
        return {"gate": gate, "action": action_name,
                "allowed": receipt["allowed"], "status": receipt["status"],
                "reasons": receipt["reasons"], "receipt_id": receipt["id"]}

    def verify(self) -> dict:
        chain = self.ledger.verify_chain()
        replay = all(self.ledger.verify_receipt(r)["verified"]
                     for r in self.ledger.all())
        return {"chain": chain, "all_receipts_replay_verified": replay}


def run_evidence_file(evidence_path: str, db_path: str) -> dict:
    data = json.loads(Path(evidence_path).read_text())
    gate = ShadowGate(db_path)
    results = [gate.check(c["gate"], c.get("evidence", {}), c.get("approval"))
               for c in data.get("checks", [])]
    return {"checks": results, "ledger": gate.verify()}
