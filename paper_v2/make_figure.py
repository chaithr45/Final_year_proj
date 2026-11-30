#!/usr/bin/env python3
"""Fig. sens_fa_cv: out-of-fold best sensitivity within each false-alarm rate (k = 10, alarm on <= 6 % of the time)."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

D = Path(__file__).resolve().parent
cur = json.loads((D / "data/curves.json").read_text())
style = {"v1 DWN (distilled)": ("#9aa0a6", "--"), "v1 LightGBM": ("#5f6368", "--"),
         "v1 LightGBM, 300 s refractory": ("#5f6368", "-"),
         "v2 blend, no refractory": ("#1a73e8", "--"), "v2 blend, 300 s refractory": ("#1a73e8", "-")}
plt.rcParams.update({"font.size": 8, "font.family": "serif"})
fig, ax = plt.subplots(figsize=(3.5, 3.0))
for name, rows in cur.items():
    ok = [(r[1], r[2]) for r in rows if r[3] <= 0.06]
    xs = np.logspace(np.log10(0.08), np.log10(12), 200)
    ys = [max([p[1] for p in ok if p[0] <= x], default=np.nan) for x in xs]  # best sensitivity within x FA/h
    c, ls = style.get(name, ("k", "-"))
    ax.step(xs, [100 * y for y in ys], ls, where="post", color=c, lw=1.4 if ls == "-" else 1.0, label=name)
ax.plot([4.05], [86.0], "*", color="#d93025", ms=9, label="v2 point, training folds", zorder=5)
ax.plot([4.90], [78.8], "D", color="#d93025", ms=6, label="v2 point, 29 test patients", zorder=5)
ax.plot([11.0], [71.1], "o", mfc="none", color="k", ms=5, label="SVM, dataset paper (test)")
ax.axhline(85, color="#d93025", lw=0.6, ls=":")
ax.set_xscale("log"); ax.set_xlim(0.08, 13); ax.set_ylim(10, 95)
ax.set_xlabel("False alarms per hour"); ax.set_ylabel("Seizures detected (%)")
ax.grid(True, which="both", lw=0.3, color="#dadce0")
ax.legend(fontsize=6, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2, frameon=False)
fig.tight_layout()
fig.savefig(D / "figures/sens_fa_cv.pdf"); fig.savefig(D / "figures/sens_fa_cv.png", dpi=200)
