# Gates, kill criteria, cadence

Pre-registered before measurement. A gate that fails is reported as
failed; hardening after a failed round turns that round into a
regression suite, never into a retroactive pass.

## Gates

| Gate | Threshold | Latest measured | Verdict |
|---|---|---|---|
| Self-authored fault catch | ≥90% | 27/27 = 100% (2026-12-19) | PASS (self-graded) |
| Blind adversarial catch | ≥90% | round 1 pre-hardening 6/38 = 15.8% | **FAIL** |
| Blind regression after hardening | ≥90% | 37/38 = 97.4%, residual B12 | PASS (not blind) |
| False positives (normals) | ≤10% | 0/15 blind, 0/9 self-authored | PASS |
| Deterministic check latency | p95 <50ms | p95 0.071ms self-authored suite | PASS |
| Receipts replay-verifiable | 100% | 10/10 live shadow + chain verified + tamper test detected | PASS |
| Compiler draft precision | ≥75% (set 2026-12-19) | v2 in-sample 80.3%; held-out v2 64.9% → v3 73.9% self-labelled | **FAIL on held-out** (in-sample pass superseded) |
| Invariant authoring tax | ≤30 min/skill | est. 13–22.5 min, mean ~17 (model, not human-timed) | PASS (estimate) |
| External proof | 5 external developers | 0 | NOT STARTED |
| Fresh blind round post-hardening | ≥90% catch, ≤10% FP | round 2 independent-reviewer-authored 2026-12-19: catch 31/33=93.9%, FP raw 5/12=41.7% (all 5 normals illegitimate under real semantics; interface description omitted class floors/scales) | catch PASS, FP **FAIL (raw)** — re-run with specified interface for clean verdict |

## Kill criteria

Kill or radically rescope if any of these hold:

1. A fresh blind round (author independent of governor code, e.g.
   independent reviewer or external) still catches <90% after one hardening cycle
   aimed at generic principles rather than case-specific patches.
2. Invariant authoring tax exceeds ~30 min/skill human-timed, or
   >20% of engineering time on wrapped workflows.
3. False positives exceed 10% on real shadow traffic over ≥14 days
   (would-block receipts on actions a human judges legitimate).
4. Receipts fail replay/chain verification in production shadow use.
5. No external developer adopts within 6 months of public core
   release (demand kill; private-first phase exempt).
6. Shadow wiring cannot be integrated without changing production
   behaviour of wrapped workflows.

## Promotion discipline

shadow → canary → production per workflow, each step requiring
multi-day scored evidence (catch ≥90%, FP ≤10%, ≥2 distinct days,
simulated days do not count), demotion on regression. Enforce mode
on any real workflow additionally requires explicit human approval
for that workflow. Locked production systems are never edited to
add wiring without their owner's direction; standalone evidence-file
shadow checks are the integration surface until then.

## Cadence

- Daily: shadow evidence checks before any real deploy / publish /
  spend decision; receipts accumulate in the shadow ledger.
- Weekly: new failure/near-miss → fault case within 48h (sanitized,
  generic only); blind-score new cases; changelog entry.
- Monthly: gate metrics re-measured and reported honestly, kill
  criteria checked, versioned snapshot commit.
- Per release: fresh blind round by an author who has not seen the
  current invariant list; results committed before any hardening.

## Claim boundaries

Receipts prove policy compliance, not policy correctness. No demand,
revenue, or external-adoption claim before external proof. Internal
workflow names/thresholds in examples are generic placeholders;
no private logic, lists, or personal data belong in this repo.
