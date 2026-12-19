# Proof-Carrying Agents

Compiled skill invariants → deterministic pre-action gate → scored
promotion → replayable receipt → failure becomes a permanent test.

An agent cannot act on anything consequential unless it shows the rule
it is obeying, passes the check, and leaves a receipt anyone can replay.
When it fails, the failure is drafted as a regression test + policy patch
in staging for human review — never auto-deployed.

## Honest claim boundaries

- Receipts prove **policy compliance**, not correctness of the policy.
- Logging, schemas and guardrails alone are commodity. The claim rests
  only on the closed loop above.
- Fault numbers are **self-authored / self-labelled** until external
  developers run the harness on their own agents. Blind round 1
  (semantics-authored, 2026-12-19) scored catch 6/38 pre-hardening —
  gate **FAIL**, recorded in `reports/`; post-hardening 37/38 is a
  regression result, not a blind pass. A fresh independent blind
  round is required before any blind-pass claim. No demand or revenue
  claim is made.
- Early-stage research software. Interfaces may change; do not rely on it as your only safety control.
- Gates, kill criteria and cadence: `GATES.md`.

## Quickstart

```bash
python3 -m venv .venv && .venv/bin/pip install pytest pyyaml
.venv/bin/python -m pytest tests -q
.venv/bin/python -m proofcarrying.cli faults   # self-authored fault gates
.venv/bin/python -m proofcarrying.cli blind    # blind round 1 regression
.venv/bin/python -m proofcarrying.cli demo --db receipts.db
.venv/bin/python -m proofcarrying.cli verify <receipt-id> --db receipts.db
.venv/bin/python -m proofcarrying.cli compile path/to/SKILL.md
.venv/bin/python -m proofcarrying.cli shadow \
  --evidence examples/shadow-evidence.example.json --db shadow.db
.venv/bin/python examples/apply_to_ourselves.py
```

## Layers

1. `compiler.py` — prose skill → draft proof-carrying skill (human-reviewed;
   v2 precision pass, drafts scored best-first).
2. `core.py` — deterministic governor + harness middleware; action classes
   read / reversible / consequential / irreversible with a policy class
   floor per action (label downgrade is a fault), allowlisted action
   names, finite-number/strict-bool invariants, validated single-use
   approvals (wildcard off by default), content-duplicate window,
   hallucinated-success guard requiring result evidence (ok + id/url).
3. `shadow.py` — shadow scoring vs ground truth; promotion
   shadow → canary → production, demotion on regression.
   `shadow_wiring.py` — shadow receipts on real workflow evidence via
   an evidence file; wrapped function is a no-op, production behaviour
   never changes.
4. `ledger.py` — SQLite hash-chained receipts; secrets hashed, never stored;
   `verify` replays hash, chain link and invariants.
5. `evidence.py` — content-addressed evidence records (`ev_<sha256>` over
   canonical JSON; import recomputes the id and rejects tampering),
   versioned residual unknowns (`unk_…`, supersedes-linked, never silently
   dropped), and obligation closure: a claim is verified only with a
   unique owner + fixture + passing verifier + cited, tamper-checked
   evidence; blocked/out-of-scope never count. Observation, inference
   (must cite basis `ev_` ids) and unknown are separate record kinds.
   Receipts can carry evidence/unknown records inside the receipt hash;
   replay re-checks their ids. A content address proves a record was not
   altered after minting — not that the observation was true.
6. `failure.py` — failure → regression test + candidate patch in staging.
7. `blind_cases.py` / `blind_runner.py` — adversarial cases authored from
   workflow semantics (imports no policy code) + runner.

Pre-registered gates: catch ≥90%, false positives ≤10%, deterministic
check p95 <50ms, 100% receipts replay-verifiable, compiler precision
≥75%, authoring tax ≤30 min/skill. Full table + kill criteria in
`GATES.md`. Blind round 2 (independent-reviewer-authored cases): catch 93.9%, false positives raw-failed on underspecified normals; compiler held-out precision 73.9%, below the 75% gate. Raw result JSON is in `reports/`.

## Licence

MIT — see `LICENSE`.
