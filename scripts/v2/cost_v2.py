#!/usr/bin/env python3
"""v2 WP5: hardware cost estimate of the v2 blend with v1's tree cost model (src/hw/cost.py tree_cost), seed-0 models.
M1 uses v1's per-feature bit widths (as in the v1 tables); the 135 patient-relative features of M2 are differences of
running means and are costed at 14 bits (2 more than the widest v1 feature). Training data only.
Output: results/v2/final_cost.json"""
import json, pickle, sys
from pathlib import Path
import numpy as np
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "v2"))
from train_final import booster_cost, M1_CKPT, OUT      # noqa: E402
from seizelut.models.training import bits_of            # noqa: E402
import lightgbm as lgb

with open(M1_CKPT / "seed_0.pkl", "rb") as fh:
    d = pickle.load(fh)
c1 = d["model"].cost([bits_of(i) for i in d["cols"]])
c2 = booster_cost(lgb.Booster(model_file=str(OUT / "seed_0.txt")), 14)
n_rel, win, bits = 45, 3600, 14
buf = n_rel * win * bits
cost = {"M1_v1_lightgbm": c1, "M2_patient_relative_14bit": c2,
        "blend_trees_total_luts": c1["total_luts"] + c2["total_luts"],
        "xck26_luts": 117120,
        "running_means": {"features": n_rel, "history_s": win, "bits": bits, "buffer_bits": buf,
                          "bram36": int(np.ceil(buf / 36864)), "uram288k": int(np.ceil(buf / 294912)),
                          "logic": "per feature: 3 running sums (30, 300, 3600 s), 3 subtractions, 3 constant scalings"},
        "v1_dwn_always_on_luts": {"classifier": 398, "with_feature_engine": 1202},
        "note": "estimates, not synthesis results; same model as the v1 estimates for LightGBM (~30.6k LUTs)"}
(REPO / "results/v2/final_cost.json").write_text(json.dumps(cost, indent=1))
print(json.dumps(cost, indent=1))
