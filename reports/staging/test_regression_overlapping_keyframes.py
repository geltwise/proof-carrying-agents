"""Regression test drafted from failure: ghost frames shipped in sample
Human review required before promotion. Generated, not auto-deployed."""
from proofcarrying.core import Governor, Policy, Invariant

ACTION = {'name': 'publish_video', 'class': 'consequential', 'params': {'ghost_overlap': 0.31}}
APPROVAL = None
INVARIANT = {'id': 'no-ghost-frames', 'field': 'params.ghost_overlap', 'op': 'lte', 'value': 0.05}

def test_failure_is_blocked(policy):
    gov = Governor(policy)
    decision = gov.check(ACTION, APPROVAL)
    assert not decision.allowed, "failure regression: action was allowed"
