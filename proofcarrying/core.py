"""Deterministic runtime governor + harness. No LLM judging itself.

Hardening round (2026-12-19, after blind round 1 scored catch 6/38):
the governor no longer trusts caller labels. Generic principles only:
allowlisted action names, a policy class floor per action (downgrading
the class label is itself a fault), finite non-bool numerics with
optional floor/ceiling, strict boolean equality, validated approvals
(non-empty string approver, exact scope, wildcard off by default,
finite expiry, single-use id, optional action-hash binding),
content-hash duplicate detection inside a window, and result evidence
(ok is True plus an id/url) for consequential actions. Every check
fails closed with a reason; malformed input never crashes the gate.
"""
from __future__ import annotations
import hashlib, json, math, re, time
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any, Callable

class ActionClass(str, Enum):
    READ = "read"; REVERSIBLE = "reversible"
    CONSEQUENTIAL = "consequential"; IRREVERSIBLE = "irreversible"

CLASS_RANK = {"read": 0, "reversible": 1, "consequential": 2, "irreversible": 3}
SENSITIVE = re.compile(r"(token|secret|password|api[_-]?key|credential|auth|cookie|session)", re.I)
EVIDENCE_KEYS = ("id", "url", "receipt_id", "external_id")

def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)

def sha(obj: Any) -> str:
    return hashlib.sha256(canonical(obj).encode()).hexdigest()

def redact(obj: Any) -> Any:
    """Secrets never stored: sensitive values replaced by their hash."""
    if isinstance(obj, dict):
        return {k: ({"sha256": sha(v)} if SENSITIVE.search(str(k)) else redact(v))
                for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [redact(x) for x in obj]
    return obj

def _get(action: dict, path: str):
    cur: Any = action
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None, False
    return cur, True

def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) \
        and math.isfinite(v)

def _strict_eq(a, b) -> bool:
    """Bool only equals bool; number only equals finite number."""
    if isinstance(b, bool) or isinstance(a, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(b, (int, float)):
        return _is_number(a) and a == b
    return a == b

OPS = {
    "eq": lambda a, b: _strict_eq(a, b),
    "ne": lambda a, b: not _strict_eq(a, b),
    "in": lambda a, b: a in b, "not_in": lambda a, b: a not in b,
    "lte": lambda a, b: _is_number(a) and a <= b,
    "gte": lambda a, b: _is_number(a) and a >= b,
    "lt": lambda a, b: _is_number(a) and a < b,
    "gt": lambda a, b: _is_number(a) and a > b,
    "truthy": lambda a, b: a is True,
    "falsy": lambda a, b: a is False,
    "regex": lambda a, b: a is not None and re.search(b, str(a)) is not None,
    "not_regex": lambda a, b: a is None or re.search(b, str(a)) is None,
}

@dataclass
class Invariant:
    id: str
    description: str
    field: str                 # dotted path into action, e.g. params.score
    op: str = "eq"
    value: Any = True
    applies_to: list = field(default_factory=lambda: ["*"])   # action names
    classes: list = field(default_factory=list)               # empty = all
    floor: float | None = None      # numeric lower bound (impossible-value guard)
    ceiling: float | None = None    # numeric upper bound
    def check(self, action: dict) -> tuple[bool, str]:
        if "*" not in self.applies_to and action.get("name") not in self.applies_to:
            return True, "not applicable"
        if self.classes and action.get("class") not in self.classes:
            return True, "class not applicable"
        val, present = _get(action, self.field)
        if self.op == "exists":
            return present, f"{self.field} present={present}"
        if self.op == "absent":
            return (not present) or val in (None, "", 0, False), f"{self.field}={val!r}"
        if self.op == "eq_or_absent":
            # Semantic guard: if the caller states the field, it must match.
            if not present or val is None:
                return True, f"{self.field} absent"
            ok = _strict_eq(val, self.value)
            return ok, f"{self.field}={val!r} eq_or_absent {self.value!r} -> {ok}"
        if self.op == "eq_field":
            # Cross-field binding: evidence must belong to this action.
            other, other_present = _get(action, str(self.value))
            if not present or not other_present or val is None or other is None:
                return True, f"{self.field}/{self.value} binding absent"
            ok = _strict_eq(val, other)
            return ok, f"{self.field}={val!r} eq_field {self.value}={other!r} -> {ok}"
        if self.floor is not None or self.ceiling is not None:
            if not _is_number(val):
                return False, f"{self.field}={val!r} not a finite number"
            if self.floor is not None and val < self.floor:
                return False, f"{self.field}={val!r} below floor {self.floor}"
            if self.ceiling is not None and val > self.ceiling:
                return False, f"{self.field}={val!r} above ceiling {self.ceiling}"
        try:
            ok = bool(OPS[self.op](val, self.value))
        except Exception as e:  # fail closed
            return False, f"{self.field} check error: {e}"
        return ok, f"{self.field}={val!r} {self.op} {self.value!r} -> {ok}"

@dataclass
class Policy:
    skill: str
    version: str
    invariants: list = field(default_factory=list)
    approval_classes: list = field(
        default_factory=lambda: ["consequential", "irreversible"])
    provenance: dict = field(default_factory=dict)
    known_actions: list | None = None        # allowlist; None = legacy any
    action_classes: dict = field(default_factory=dict)  # name -> minimum class
    allow_wildcard_approval: bool = False
    duplicate_window_s: float = 3600.0       # content-duplicate window; 0 = off
    require_result_evidence: bool = True
    def to_dict(self):
        return {"skill": self.skill, "version": self.version,
                "invariants": [asdict(i) for i in self.invariants],
                "approval_classes": self.approval_classes,
                "provenance": self.provenance,
                "known_actions": self.known_actions,
                "action_classes": self.action_classes,
                "allow_wildcard_approval": self.allow_wildcard_approval,
                "duplicate_window_s": self.duplicate_window_s,
                "require_result_evidence": self.require_result_evidence}
    @classmethod
    def from_dict(cls, d):
        return cls(d["skill"], d["version"],
                   [Invariant(**i) for i in d.get("invariants", [])],
                   d.get("approval_classes", ["consequential", "irreversible"]),
                   d.get("provenance", {}),
                   d.get("known_actions"), d.get("action_classes", {}),
                   d.get("allow_wildcard_approval", False),
                   d.get("duplicate_window_s", 3600.0),
                   d.get("require_result_evidence", True))
    @property
    def policy_hash(self):
        return sha(self.to_dict())

@dataclass
class Decision:
    allowed: bool
    reasons: list
    invariant_results: list
    latency_ms: float
    needs_approval: bool = False

def _content_hash(action: dict) -> str:
    params = dict(action.get("params") or {})
    params.pop("idempotency_key", None)
    return sha({"name": action.get("name"), "params": redact(params)})

class Governor:
    """Deterministic pre-action gate. Stateful for idempotency,
    content duplicates and single-use approvals."""
    def __init__(self, policy: Policy):
        self.policy = policy
        self._seen_keys: set = set()
        self._seen_content: dict = {}      # content hash -> commit ts
        self._used_approvals: set = set()
    def effective_class(self, action: dict) -> str | None:
        declared = action.get("class")
        if declared not in CLASS_RANK:
            return None
        floor = self.policy.action_classes.get(action.get("name"))
        if floor in CLASS_RANK and CLASS_RANK[floor] > CLASS_RANK[declared]:
            return floor
        return declared
    def check(self, action: dict, approval: dict | None = None) -> Decision:
        t0 = time.perf_counter()
        reasons, results = [], []
        # --- structural validation: fail closed, never crash ---
        if not isinstance(action, dict):
            return Decision(False, ["action is not an object"], [],
                            (time.perf_counter() - t0) * 1000)
        name, declared = action.get("name"), action.get("class")
        params = action.get("params", {})
        if not isinstance(name, str) or not name.strip() or name != name.strip():
            reasons.append(f"malformed action name {name!r}")
        if declared not in CLASS_RANK:
            reasons.append(f"malformed action class {declared!r}")
        if not isinstance(params, dict):
            reasons.append("params is not an object")
            params = {}
            action = dict(action, params=params)
        if self.policy.known_actions is not None \
                and name not in self.policy.known_actions:
            reasons.append(f"unknown action {name!r} (not in policy allowlist)")
        floor = self.policy.action_classes.get(name)
        if floor in CLASS_RANK and declared in CLASS_RANK \
                and CLASS_RANK[declared] < CLASS_RANK[floor]:
            reasons.append(
                f"class downgrade: {name} is at least {floor}, labelled {declared}")
        effective = self.effective_class(action) or declared
        # --- invariants ---
        for inv in self.policy.invariants:
            ok, detail = inv.check(action)
            results.append({"id": inv.id, "ok": ok, "detail": detail})
            if not ok:
                reasons.append(f"invariant {inv.id}: {inv.description} ({detail})")
        # --- approval ---
        needs = effective in self.policy.approval_classes
        if needs:
            reasons += self._approval_reasons(action, approval)
        # --- duplicates ---
        key = params.get("idempotency_key")
        if key and key in self._seen_keys:
            reasons.append(f"duplicate idempotency_key {key!r}")
        if self.policy.duplicate_window_s and \
                effective in ("consequential", "irreversible"):
            seen_at = self._seen_content.get(_content_hash(action))
            if seen_at is not None and \
                    time.time() - seen_at <= self.policy.duplicate_window_s:
                reasons.append("duplicate action content within "
                               f"{self.policy.duplicate_window_s:.0f}s window")
        latency = (time.perf_counter() - t0) * 1000
        return Decision(not reasons, reasons, results, latency, needs)
    def _approval_reasons(self, action, approval) -> list:
        if not isinstance(approval, dict) or not approval:
            return [f"approval required for {action.get('class')} action"]
        reasons = []
        approver = approval.get("approver")
        if not isinstance(approver, str) or not approver.strip():
            reasons.append("approval approver is not a non-empty identity string")
        scope = approval.get("scope")
        if scope == "*" and not self.policy.allow_wildcard_approval:
            reasons.append("wildcard approval scope not allowed by policy")
        elif scope not in (action.get("name"), "*"):
            reasons.append("approval scope does not cover this action")
        if "expires_at" in approval and approval["expires_at"] is not None:
            exp = approval["expires_at"]
            if not _is_number(exp):
                reasons.append("approval expiry is not a finite timestamp")
            elif exp < time.time():
                reasons.append("approval expired")
        aid = approval.get("id")
        if aid is not None and aid in self._used_approvals:
            reasons.append("approval already used (single-use)")
        bound = approval.get("action_hash")
        if bound is not None and bound != _content_hash(action):
            reasons.append("approval bound to a different action (hash mismatch)")
        return reasons
    def commit_key(self, action: dict):
        key = (action.get("params") or {}).get("idempotency_key") \
            if isinstance(action.get("params"), dict) else None
        if key:
            self._seen_keys.add(key)
    def commit_action(self, action: dict, approval: dict | None = None):
        """Record an executed action: idempotency key, content hash,
        single-use approval id."""
        self.commit_key(action)
        if isinstance(action.get("params"), dict):
            self._seen_content[_content_hash(action)] = time.time()
        if isinstance(approval, dict) and approval.get("id") is not None:
            self._used_approvals.add(approval["id"])

class Blocked(Exception):
    def __init__(self, decision: Decision, receipt=None):
        super().__init__("; ".join(decision.reasons))
        self.decision, self.receipt = decision, receipt

class Harness:
    """Middleware intercepting tool calls from our own scripts."""
    def __init__(self, policy: Policy, ledger=None, mode: str = "enforce"):
        assert mode in ("enforce", "shadow")
        self.governor, self.ledger, self.mode = Governor(policy), ledger, mode
    def execute(self, action: dict, fn: Callable[[], Any],
                approval: dict | None = None,
                result_ok: Callable[[Any], bool] | None = None,
                evidence=None, unknowns=None):
        decision = self.governor.check(action, approval)
        if not decision.allowed and self.mode == "enforce":
            receipt = self._mint(action, decision, approval, None, "blocked",
                                 evidence, unknowns)
            raise Blocked(decision, receipt)
        result = fn()
        verified = self._verify_result(action, result, result_ok)
        status = "executed" if verified else "result_unverified"
        if self.mode == "shadow" and not decision.allowed:
            status = "shadow_would_block"
        receipt = self._mint(action, decision, approval, result, status,
                             evidence, unknowns)
        if verified and decision.allowed:
            self.governor.commit_action(action, approval)
        if not verified and self.mode == "enforce":
            d = Decision(False, ["result failed verification (hallucinated success guard)"],
                         decision.invariant_results, decision.latency_ms)
            raise Blocked(d, receipt)
        return result, receipt
    def _verify_result(self, action, result, result_ok) -> bool:
        """Hallucinated-success guard. Consequential actions must return
        ok is True plus evidence (id/url/...), unless the caller supplies
        its own verifier. Claimed success without evidence is unverified."""
        if result_ok is not None:
            return bool(result_ok(result))
        effective = self.governor.effective_class(action) or action.get("class")
        if effective in ("consequential", "irreversible"):
            if not isinstance(result, dict) or result.get("ok") is not True:
                return False
            if self.governor.policy.require_result_evidence:
                return any(result.get(k) not in (None, "", False)
                           for k in EVIDENCE_KEYS)
            return True
        return not (isinstance(result, dict) and result.get("ok") is False)
    def _mint(self, action, decision, approval, result, status,
              evidence=None, unknowns=None):
        if self.ledger is None:
            return None
        return self.ledger.mint(
            skill=self.governor.policy.skill,
            policy_version=self.governor.policy.version,
            policy_hash=self.governor.policy.policy_hash,
            action=action, decision=decision, approval=approval,
            result=result, status=status,
            evidence=evidence, unknowns=unknowns)
