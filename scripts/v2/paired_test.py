#!/usr/bin/env python3
"""Per-patient paired comparison of two operating points (training CV): sensitivity (mean over the patient's
recordings with a seizure) and false alarms per hour; paired Wilcoxon over patients.
Usage: python scripts/v2/paired_test.py A_oof A_k A_th A_gap B_oof B_k B_th B_gap"""
import json, sys
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy.stats import wilcoxon
sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import REPO, load_meta, load_oof, kth_of_last, refractory_counts  # noqa: E402

def per_patient(run, k, th, gap, meta):
    se, fa = defaultdict(list), defaultdict(list)
    for m, s in zip(meta, load_oof(run, meta)):
        a = kth_of_last(s, k) >= th
        tp, fp, fn = refractory_counts(m["y"].astype(bool), a, gap)
        fa[m["subject"]].append(fp * 3600 / len(a))
        if tp + fn:
            se[m["subject"]].append(tp / (tp + fn))
    return {p: np.mean(v) for p, v in se.items()}, {p: np.mean(v) for p, v in fa.items()}

a = sys.argv[1:]
meta = load_meta()
sa, fa_a = per_patient(a[0], int(a[1]), float(a[2]), int(a[3]), meta)
sb, fa_b = per_patient(a[4], int(a[5]), float(a[6]), int(a[7]), meta)
ps = sorted(set(sa) & set(sb)); pf = sorted(fa_a)
x, y = np.array([sa[p] for p in ps]), np.array([sb[p] for p in ps])
u, v = np.array([fa_a[p] for p in pf]), np.array([fa_b[p] for p in pf])
res = {"A": a[:4], "B": a[4:], "patients_with_seizures": len(ps),
       "sens_A": float(x.mean()), "sens_B": float(y.mean()), "sens_better_A": int((x > y).sum()),
       "sens_better_B": int((y > x).sum()), "p_sens": float(wilcoxon(x, y).pvalue),
       "fa_A": float(u.mean()), "fa_B": float(v.mean()), "p_fa": float(wilcoxon(u, v).pvalue)}
print(json.dumps(res, indent=1))
out = REPO / "results/v2/paired.json"
allr = json.loads(out.read_text()) if out.exists() else []
allr.append(res); out.write_text(json.dumps(allr, indent=1))
