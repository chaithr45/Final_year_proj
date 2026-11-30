#!/usr/bin/env python3
"""Per-patient SzCORE event-F1 of two OOF score sets, each at its own best-F1 threshold (k = 10, training CV);
paired Wilcoxon over patients with seizures. Usage: python scripts/v2/paired_f1.py <oofA> <oofB>"""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import REPO, load_meta, load_oof, szcore  # noqa: E402
from seizelut.eval.stats import paired_wilcoxon        # noqa: E402

def per_subject_f1(best):
    out = {}
    for s, (tp, fp, nref, h) in best["per_subject"].items():
        if nref:
            se = tp / nref; pr = tp / (tp + fp) if tp + fp else 0.0
            out[s] = 2 * se * pr / (se + pr) if se + pr > 0 else 0.0
    return out

meta = load_meta()
A, B = sys.argv[1], sys.argv[2]
fa = per_subject_f1(szcore(load_oof(A, meta), meta)[0]); fb = per_subject_f1(szcore(load_oof(B, meta), meta)[0])
ps = sorted(set(fa) & set(fb))
x, y = np.array([fa[p] for p in ps]), np.array([fb[p] for p in ps])
res = {"A": A, "B": B, "n": len(ps), "f1_A": float(x.mean()), "f1_B": float(y.mean()),
       "better_A": int((x > y).sum()), "better_B": int((y > x).sum()), **paired_wilcoxon(x, y)}
print(json.dumps(res, indent=1))
out = REPO / "results/v2/paired_f1.json"
allr = json.loads(out.read_text()) if out.exists() else []
allr.append(res); out.write_text(json.dumps(allr, indent=1))
