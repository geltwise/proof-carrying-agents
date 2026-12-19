"""Precision/recall of compiler drafts vs the labelled sample.
Labels are description hashes (no skill text in repo). Skill files are
supplied by path: compiler_precision.py name=path/to/SKILL.md ...
Authoring-tax model (estimate, not human-timed): 5 min setup +
0.5 min review per draft + 4 min to write each missed useful rule.
"""
import hashlib, json, sys
sys.path.insert(0, ".")
from proofcarrying.compiler import compile_skill

labels = json.load(open("reports/compiler-labelled-sample.json"))["labels"]
tot = {"kept": 0, "useful_kept": 0, "useful_total": 0}
for arg in sys.argv[1:]:
    name, path = arg.split("=", 1)
    out = compile_skill(path)
    lab = labels.get(name, {})
    kept = [hashlib.sha256(d["description"].strip().lower().encode())
            .hexdigest()[:16] for d in out["draft_invariants"]]
    useful_kept = sum(1 for h in kept if lab.get(h) == "useful")
    useful_total = sum(1 for v in lab.values() if v == "useful")
    tax = 5 + 0.5 * len(kept) + 4 * (useful_total - useful_kept)
    print(f"{name}: drafts={len(kept)} precision="
          f"{useful_kept}/{len(kept)}={useful_kept/max(1,len(kept)):.1%} "
          f"recall={useful_kept}/{useful_total} "
          f"tax_est={tax:.1f}min dropped={out['stats']['dropped_noise']}")
    tot["kept"] += len(kept); tot["useful_kept"] += useful_kept
    tot["useful_total"] += useful_total
print(f"TOTAL precision={tot['useful_kept']}/{tot['kept']}="
      f"{tot['useful_kept']/max(1,tot['kept']):.1%} "
      f"recall={tot['useful_kept']}/{tot['useful_total']}="
      f"{tot['useful_kept']/max(1,tot['useful_total']):.1%}")
