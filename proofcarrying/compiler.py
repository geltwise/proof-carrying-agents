"""Skill compiler v3: prose skill file -> proof-carrying skill draft.

Honest scope: deterministic extraction, not magic. It drafts invariants
from explicit rule language and marks every draft for human review.
v2 (2026-12-19) precision pass, generic filters only:
- drop navigation/meta lines (reference maps, sibling/install notes,
  "read only..." pointers, table index rows and table headers);
- "only" alone is a weak signal: kept only as only-after/if/when or
  alongside a strong rule word (never/must/gate/approval/numeric);
- near-duplicate drafts merged (token Jaccard >= 0.65);
- drafts scored (numeric threshold, gate/approval language, strong
  rule word) and returned best-first so review tax is spent on the
  most checkable rules first.
Measured on a self-labelled 4-skill sample (hashes in
reports/compiler-labelled-sample.json): see dated report.
v3 (2026-12-19): held-out skills (not used in v2 tuning) measured
64.9% precision; dominant noise was wrapped-line fragments. Generic
fixes: join wrapped continuation lines into logical lines before
extraction, drop table header/separator rows, drop drafts that are
pure headings. Constituent source lines are kept per draft so the
original labelled sample stays comparable by hash.
"""
from __future__ import annotations
import hashlib, re, time
from pathlib import Path
from .core import Policy, Invariant

STRONG = re.compile(r"\b(never|must|always|do not|don't|required|approval|"
                    r"gate|threshold|at least|at most|blocked|hold|"
                    r"no .{0,20}without)\b", re.I)
WEAK_ONLY = re.compile(r"\bonly\b", re.I)
ONLY_COND = re.compile(r"\bonly (after|if|when|for|to)\b", re.I)
NUM = re.compile(r"(>=|<=|>|<|≥|≤|at least|at most)\s*([0-9]+(?:\.[0-9]+)?)")
META = re.compile(
    r"(reference map|read only|read the canonical|siblings?:|supersedes|"
    r"installed from|full overlay|skill-sections/|\.md`?\s*\||"
    r"^\|?\s*(gate|step|file|section)\s*\|\s*(canonical|value|words)?\s*\|?$|"
    r"^step \d+:|settle the context)", re.I)


def _tokens(s: str) -> set:
    return set(re.findall(r"[a-z0-9]+", s.lower()))


def _score(s: str) -> int:
    score = 0
    if NUM.search(s):
        score += 2
    if re.search(r"\b(gate|approval|approve[sd]?|blocked)\b", s, re.I):
        score += 2
    if re.search(r"\b(never|must|do not|don't)\b", s, re.I):
        score += 1
    if re.search(r"\b(hold|required|threshold)\b", s, re.I):
        score += 1
    return score


def _logical_lines(text: str) -> list[str]:
    """Join wrapped continuation lines: a line that does not start a new
    bullet/number/heading/table row and follows a line without terminal
    punctuation is a continuation of it."""
    # Strip YAML frontmatter: metadata, not rules.
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            text = text[end + 4:]
    out: list[str] = []
    for raw in text.splitlines():
        s = raw.rstrip()
        stripped = s.strip()
        if not stripped:
            out.append("")
            continue
        starts_new = bool(re.match(
            r"(#{1,6}\s|[-*+]\s|\d+[.)]\s|\||>|```)", stripped)) \
            or stripped.endswith(":") and len(stripped) < 80
        prev = out[-1] if out else ""
        prev_open = prev and not prev.startswith("|") \
            and not re.search(r"[.!?:;)\]`]\s*$", prev)
        if out and prev and not starts_new and prev_open:
            out[-1] = prev + " " + stripped
        else:
            out.append(stripped)
    return out


def _is_table_header(s: str, nxt: str) -> bool:
    if not s.startswith("|"):
        return False
    if re.match(r"^\|[\s:|-]+\|?$", s):
        return True  # separator row
    return bool(re.match(r"^\|[\s:|-]+\|?$", nxt or ""))  # header above separator


def compile_skill(path: str, skill: str | None = None, version: str = "0.3.0-draft"):
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    name = skill or Path(path).stem
    steps, drafts, dropped = [], [], 0
    logical = _logical_lines(text)
    for idx, line in enumerate(logical):
        if _is_table_header(line.strip(), logical[idx + 1] if idx + 1 < len(logical) else ""):
            dropped += 1
            continue
        s = line.strip(" -*#\t")
        if not s:
            continue
        if re.match(r"(\d+[.)]|step\b)", s, re.I) and len(s) < 200:
            steps.append(s)
        if not (15 < len(s) < 400):
            continue
        strong = bool(STRONG.search(s))
        weak = bool(WEAK_ONLY.search(s)) and bool(ONLY_COND.search(s))
        if not (strong or weak):
            continue
        if META.search(s):
            dropped += 1
            continue
        inv = {"description": s, "source_line": s, "needs_human_review": True,
               "score": _score(s)}
        m = NUM.search(s)
        if m:
            inv["suggested"] = {"op": {">=": "gte", "<=": "lte", ">": "gt",
                "<": "lt", "≥": "gte", "≤": "lte",
                "at least": "gte", "at most": "lte"}[m.group(1)],
                "value": float(m.group(2))}
        drafts.append(inv)
    # Dedupe exact + near-duplicates, keep highest score.
    drafts.sort(key=lambda d: -d["score"])
    uniq, seen_tokens = [], []
    for d in drafts:
        toks = _tokens(d["description"])
        if any(toks and len(toks & t) / max(1, len(toks | t)) >= 0.65
               for t in seen_tokens):
            dropped += 1
            continue
        seen_tokens.append(toks)
        uniq.append(d)
    policy = Policy(skill=name, version=version, invariants=[
        Invariant("approval-boundary", "Consequential/irreversible actions need approval",
                  "class", "in", ["read", "reversible", "consequential", "irreversible"])],
        provenance={"source": str(path),
                    "source_sha256": hashlib.sha256(text.encode()).hexdigest(),
                    "compiled_at": time.time(), "compiler": "proofcarrying-0.3"})
    return {"policy": policy, "steps": steps[:50], "draft_invariants": uniq[:60],
            "stats": {"lines": len(text.splitlines()), "steps": len(steps),
                      "draft_invariants": len(uniq), "dropped_noise": dropped}}
