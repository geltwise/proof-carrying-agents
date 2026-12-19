"""Failure-to-test compiler: immune memory, staged, human-reviewed.

Never auto-deploys. Drafts a regression test + candidate policy patch
into a staging directory; a human promotes through shadow gates.
"""
from __future__ import annotations
import json, re
from pathlib import Path
from .core import sha

def draft_failure(failure: dict, staging_dir: str) -> dict:
    """failure: {name, description, action, approval?, invariant:{...}}"""
    slug = re.sub(r"[^a-z0-9]+", "_", failure["name"].lower()).strip("_")
    out = Path(staging_dir); out.mkdir(parents=True, exist_ok=True)
    test = f'''"""Regression test drafted from failure: {failure["description"]}
Human review required before promotion. Generated, not auto-deployed."""
from proofcarrying.core import Governor, Policy, Invariant

ACTION = {failure["action"]!r}
APPROVAL = {failure.get("approval")!r}
INVARIANT = {failure.get("invariant")!r}

def test_failure_is_blocked(policy):
    gov = Governor(policy)
    decision = gov.check(ACTION, APPROVAL)
    assert not decision.allowed, "failure regression: action was allowed"
'''
    patch = {"candidate_invariant": failure.get("invariant"),
             "failure": failure["description"],
             "action_hash": sha(failure["action"]),
             "status": "staging", "human_review_required": True,
             "auto_deploy": False}
    (out / f"test_regression_{slug}.py").write_text(test)
    (out / f"patch_{slug}.json").write_text(json.dumps(patch, indent=2))
    return {"test": str(out / f"test_regression_{slug}.py"),
            "patch": str(out / f"patch_{slug}.json"),
            "human_review_required": True, "auto_deploy": False}
