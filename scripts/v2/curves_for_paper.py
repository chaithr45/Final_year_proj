#!/usr/bin/env python3
"""Full sensitivity / false-alarm curves (training CV) for the v2 draft paper figure.
Writes paper_v2/data/curves.json: name -> list of (threshold, FA/h, sens, on-fraction), k = 10."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from harness import REPO, load_meta, load_oof, paper_curve  # noqa: E402

RUNS = [("v1 DWN (distilled)", "20261108-145504_n4_distill_s0", 0),
        ("v1 LightGBM", "20261106-184317_lgbm_s0", 0),
        ("v1 LightGBM, 300 s refractory", "20261106-184317_lgbm_s0", 300),
        ("v2 blend, no refractory", "v2_blend_lgbm_rel", 0),
        ("v2 blend, 300 s refractory", "v2_blend_lgbm_rel", 300)]
meta = load_meta()
out = REPO / "paper_v2/data/curves.json"
res = json.loads(out.read_text()) if out.exists() else {}
for name, run, gap in RUNS:
    if name in res:
        continue
    res[name] = paper_curve(load_oof(run, meta), meta, k=10, n=80, gap=gap)
    out.write_text(json.dumps(res, indent=0))
    print("done", name, flush=True)
