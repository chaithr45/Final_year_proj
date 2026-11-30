#!/usr/bin/env python3
"""v2 WP6, step 1: train the final patient-relative LightGBM (M2) on all 96 training patients, one model per seed.

Same features and settings as the cross-validated M2 (scripts/v2/base_model.py --feat rel: 252 features, background
sampled at 20 x the seizure seconds, 600 trees, 63 leaves, lr 0.05). Training patients only: no test access.
M1 is the frozen v1 LightGBM (checkpoints/20261108-203053_lgbm_final_s0/seed_<s>.pkl), not retrained.

Usage: python scripts/v2/train_final.py --seeds 0 1 2 3 4
Output: checkpoints/v2_final_m2/seed_<s>.txt (LightGBM model), results/v2/final_cost.json (hardware estimate)
"""
from __future__ import annotations

import argparse
import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "v2"))
from base_model import feats                                    # noqa: E402
from seizelut.data.featureset import FeatureStore               # noqa: E402
from seizelut.data.split import official_train_subjects         # noqa: E402
from seizelut.hw import cost as hw                              # noqa: E402

M1_CKPT = REPO / "checkpoints/20261108-203053_lgbm_final_s0"
OUT = REPO / "checkpoints/v2_final_m2"


def booster_cost(booster, feature_bits: int) -> dict:
    df = booster.trees_to_dataframe()
    sp = df[df["split_feature"].notna()]
    distinct = len(set(zip(sp["split_feature"], sp["threshold"])))
    return hw.tree_cost(len(sp), distinct, int(df["split_feature"].isna().sum()), df["tree_index"].nunique(),
                        feature_bits=feature_bits)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2, 3, 4])
    ap.add_argument("--bg-ratio", type=float, default=20)
    a = ap.parse_args()
    import lightgbm as lgb
    t0 = time.time()
    store = FeatureStore("int")
    keys = store.runs_of(official_train_subjects())
    OUT.mkdir(parents=True, exist_ok=True)
    todo = [s for s in a.seeds if not (OUT / f"seed_{s}.txt").exists()]
    if todo:
        ys = []
        for k in keys:
            with np.load(store.files[k]) as d:
                ys.append(d["y"].astype(np.int8))
        n_pos = sum(int(y.sum()) for y in ys); n_neg = sum(len(y) for y in ys) - n_pos
        p_bg = min(1.0, a.bg_ratio * n_pos / n_neg)
        rngs = {s: np.random.default_rng(1000 + s) for s in todo}
        rows = {s: ([], []) for s in todo}
        for i, (k, y) in enumerate(zip(keys, ys)):
            with np.load(store.files[k]) as d:
                F = feats(d["X"], "rel")
            for s in todo:
                sel = (y == 1) | (rngs[s].random(len(y)) < p_bg)
                rows[s][0].append(F[sel]); rows[s][1].append(y[sel])
            if i % 400 == 0:
                print(f"features {i}/{len(keys)} {time.time()-t0:.0f}s", flush=True)
        for s in todo:
            X = np.concatenate(rows[s][0]); y = np.concatenate(rows[s][1]); rows[s] = None
            params = {"objective": "binary", "learning_rate": 0.05, "num_leaves": 63, "min_data_in_leaf": 100,
                      "feature_fraction": 0.7, "bagging_fraction": 0.8, "bagging_freq": 1, "lambda_l2": 1.0,
                      "verbose": -1, "num_threads": 4, "seed": s}
            b = lgb.train(params, lgb.Dataset(X, y), num_boost_round=600)
            b.save_model(str(OUT / f"seed_{s}.txt"))
            print(f"seed {s}: trained on {len(y)} rows ({int(y.sum())} seizure) {time.time()-t0:.0f}s", flush=True)
            del X, y
    # hardware cost estimate (same model as v1's tree estimates, src/hw/cost.py), seed 0
    m2 = lgb.Booster(model_file=str(OUT / "seed_0.txt"))
    with open(M1_CKPT / "seed_0.pkl", "rb") as fh:
        m1 = pickle.load(fh)["model"]
    c1 = m1.cost([16] * 117)
    c2 = booster_cost(m2, 16)
    n_rel = 45
    cost = {"M1_v1_lightgbm": c1, "M2_patient_relative": c2,
            "blend_trees_total_luts": c1["total_luts"] + c2["total_luts"],
            "running_means": {
                "features": n_rel, "longest_window_s": 3600, "sample_bits": 16,
                "buffer_bits": n_rel * 3600 * 16,
                "note": "boxcar means over 30/300/3600 s need a 3600-entry history per feature; "
                        "BRAM36 = 36,864 bits, URAM = 294,912 bits; plus 3 running sums and 3 subtractions per feature"},
            "assumptions": "16-bit feature comparators, 8-bit leaves (src/hw/cost.py tree_cost), seed 0 models"}
    rb = cost["running_means"]["buffer_bits"]
    cost["running_means"]["bram36"] = int(np.ceil(rb / 36864)); cost["running_means"]["uram"] = int(np.ceil(rb / 294912))
    (REPO / "results/v2/final_cost.json").write_text(json.dumps(cost, indent=1))
    print(json.dumps(cost, indent=1))


if __name__ == "__main__":
    main()
