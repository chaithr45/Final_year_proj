#!/usr/bin/env python3
"""v2 WP6, step 2: the single pre-registered evaluation of the v2 detector on the 29 test patients.

Everything (models, blend, alarm rule, operating points) is read from results/v2/prereg.json, committed before this
script first touched a test patient. Needs --final-test; every access is logged in the run's TEST_ACCESS.log and in
results/v2/TEST_ACCESS.log.

Usage: python scripts/v2/final_test.py --final-test
Output: results/runs/<stamp>_v2_blend_final_s0/final_metrics.json, results/v2/final_test.json,
        cache/v2_test/blend_seed<s>.npz (test scores, not committed)
"""
from __future__ import annotations

import argparse
import csv
import json
import pickle
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts" / "v2"))
from base_model import feats                                          # noqa: E402
from harness import refractory_counts                                 # noqa: E402
from seizelut.data.featureset import FeatureStore                     # noqa: E402
from seizelut.data.split import official_test_subjects                # noqa: E402
from seizelut.eval.events import mask_to_events                       # noqa: E402
from seizelut.eval.operating import kth_of_last                       # noqa: E402
from seizelut.eval.runlog import log_test_access, new_run_dir, require_test_access, mark_complete  # noqa: E402
from seizelut.eval.stats import bootstrap_ci                          # noqa: E402
from seizelut.eval.szcore import aggregate, score_recording           # noqa: E402

PREREG = REPO / "results/v2/prereg.json"


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def paper_point(runs, scores, k, th, gap):
    se, fa, on, tot = [], [], 0, 0
    for r, s in zip(runs, scores):
        a = kth_of_last(s.astype(np.float64), k) >= th
        y = r["y"].astype(bool)
        tp, fp, fn = refractory_counts(y, a, gap)
        fa.append(fp * 3600 / len(a)); on += int(a.sum()); tot += len(a)
        if y.any():
            se.append(tp / (tp + fn))
    return {"sens": float(np.mean(se)), "fa_h": float(np.mean(fa)), "on": on / tot, "recordings_with_seizure": len(se)}


def szcore_point(runs, scores, k, th):
    recs = []
    for r, s in zip(runs, scores):
        a = kth_of_last(s.astype(np.float64), k) >= th
        hyp = [(x + 2.0, y + 2.0) for x, y in mask_to_events(a)]
        recs.append(score_recording(r["subject"], r["key"], [tuple(z) for z in r["seizures"]], hyp, r["duration_s"]))
    agg = aggregate(recs)
    per = agg["per_subject"]
    ci = {m: bootstrap_ci([v[m] for v in per.values()]) for m in ("sensitivity", "precision", "f1", "fp_per_24h")}
    return {"mean_over_subjects": agg["mean_over_subjects"], "pooled": agg["pooled"], "bootstrap_ci": ci,
            "per_subject": per}


def by_type(runs, scores, k, th):
    info = {}
    for row in csv.DictReader(open(REPO / "results/audit/seizures.csv")):
        info[(f"{row['subject']}_{row['run']}", round(float(row["onset_s"])))] = row
    g = defaultdict(lambda: [0, 0])
    for r, s in zip(runs, scores):
        if not len(r["seizures"]):
            continue
        a = kth_of_last(s.astype(np.float64), k) >= th
        for on, en in r["seizures"]:
            row = info.get((r["key"], round(on)))
            det = bool(a[int(on):max(int(on) + 1, int(np.ceil(en)))].any())
            d = en - on
            for kk in ("all", "class:" + (row["class"] if row else "unmatched"),
                       "vigilance:" + (row["vigilance"] if row else "n/a"),
                       "duration:" + ("<20s" if d < 20 else "20-60s" if d < 60 else ">=60s")):
                g[kk][0] += 1; g[kk][1] += det
    return {kk: {"n": n, "detected": d, "sens": d / n} for kk, (n, d) in sorted(g.items())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--final-test", action="store_true")
    ap.add_argument("--smoke", action="store_true", help="code check on 2 training patients; writes nothing")
    a = ap.parse_args()
    test = ["sub-001", "sub-002"] if a.smoke else official_test_subjects()
    require_test_access(test, a.final_test)
    import lightgbm as lgb
    from sklearn.metrics import roc_auc_score
    pre = json.loads(PREREG.read_text())
    seeds = pre["models"]["seeds"]
    ops = pre["operating_points"]
    if a.smoke:
        import tempfile
        run = Path(tempfile.mkdtemp())
    else:
        run = new_run_dir("v2_blend_final", {"prereg": str(PREREG.relative_to(REPO))}, seeds[0])
        msg = "v2 WP6 single pre-registered final test of the v2 blend (results/v2/prereg.json)"
        log_test_access(run, msg)
        with open(REPO / "results/v2/TEST_ACCESS.log", "a") as fh:
            fh.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {msg}; run {run.name}\n")
    t0 = time.time()
    m1 = {}
    for s in seeds:
        with open(REPO / f"checkpoints/20261108-203053_lgbm_final_s0/seed_{s}.pkl", "rb") as fh:
            m1[s] = pickle.load(fh)
    m2 = {s: lgb.Booster(model_file=str(REPO / f"checkpoints/v2_final_m2/seed_{s}.txt")) for s in seeds}
    store = FeatureStore("int")
    runs, sc_blend, sc_m1 = [], {s: [] for s in seeds}, {s: [] for s in seeds}
    for i, r in enumerate(store.iter_runs(test)):
        X = r.X
        F = feats(X, "rel")
        for s in seeds:
            p1 = m1[s]["model"].score(X[:, m1[s]["cols"]]).astype(np.float64)
            p2 = m2[s].predict(F, num_threads=4).astype(np.float64)
            sc_blend[s].append((1 / (1 + np.exp(-0.5 * (logit(p1) + logit(p2))))).astype(np.float32))
            sc_m1[s].append(p1.astype(np.float32))
        runs.append({"key": f"{r.subject}_{r.run}", "subject": r.subject, "y": r.y.astype(np.int8),
                     "seizures": np.asarray(r.seizures, float).reshape(-1, 2), "duration_s": float(r.duration_s)})
        r.X = None
        if i % 100 == 0:
            print(f"scored {i} recordings {time.time()-t0:.0f}s", flush=True)
    out_sc = run if a.smoke else REPO / "cache/v2_test"; out_sc.mkdir(parents=True, exist_ok=True)
    for s in seeds:
        np.savez_compressed(out_sc / f"blend_seed{s}.npz", **{r["key"]: x for r, x in zip(runs, sc_blend[s])})
    ally = np.concatenate([r["y"] for r in runs])
    res = {"prereg": pre, "run": run.name, "n_recordings": len(runs), "n_patients": len({r["subject"] for r in runs}),
           "n_seizures": int(sum(len(r["seizures"]) for r in runs)), "seeds": {}}
    for s in seeds:
        o = {"window_auroc": float(roc_auc_score(ally, np.concatenate(sc_blend[s])))}
        for name, op in ops.items():
            if name == "F1_szcore":
                o[name] = szcore_point(runs, sc_blend[s], op["k"], op["threshold"])
            else:
                o[name] = paper_point(runs, sc_blend[s], op["k"], op["threshold"], op["refractory_s"])
        o["P1_szcore"] = szcore_point(runs, sc_blend[s], ops["P1_primary"]["k"], ops["P1_primary"]["threshold"])
        o["by_type_P1"] = by_type(runs, sc_blend[s], ops["P1_primary"]["k"], ops["P1_primary"]["threshold"])
        # post hoc comparator (labelled as such in the paper): v1 LightGBM alone with the same refractory rule at
        # its own training-fold point for <= 5 FA/h with the alarm on <= 6 % (k 10, th 0.032; see reports/v2/LOG.md)
        o["posthoc_M1_alone_R300"] = paper_point(runs, sc_m1[s], 10, 0.032, 300)
        o["posthoc_M1_alone_auroc"] = float(roc_auc_score(ally, np.concatenate(sc_m1[s])))
        res["seeds"][str(s)] = o
        p1 = o["P1_primary"]; f1 = o["F1_szcore"]["mean_over_subjects"]
        print(f"seed {s}: AUROC {o['window_auroc']:.3f} | P1 sens {p1['sens']:.3f} FA/h {p1['fa_h']:.2f} on "
              f"{p1['on']:.3f} | F1 {f1['f1']:.3f} FP/24h {f1['fp_per_24h']:.2f}", flush=True)
        (run / "final_metrics.json").write_text(json.dumps(res, indent=1, default=float))

    def ms(vals):
        return {"mean": float(np.mean(vals)), "std": float(np.std(vals, ddof=1))}
    summ = {"window_auroc": ms([res["seeds"][str(s)]["window_auroc"] for s in seeds]),
            "posthoc_M1_alone_auroc": ms([res["seeds"][str(s)]["posthoc_M1_alone_auroc"] for s in seeds])}
    for name in list(ops) + ["posthoc_M1_alone_R300", "P1_szcore"]:
        if name in ("F1_szcore", "P1_szcore"):
            summ[name] = {m: ms([res["seeds"][str(s)][name]["mean_over_subjects"][m] for s in seeds])
                          for m in ("f1", "sensitivity", "precision", "fp_per_24h")}
        else:
            summ[name] = {m: ms([res["seeds"][str(s)][name][m] for s in seeds]) for m in ("sens", "fa_h", "on")}
    summ["by_type_P1"] = {kk: ms([res["seeds"][str(s)]["by_type_P1"][kk]["sens"] for s in seeds])
                          | {"n": res["seeds"][str(seeds[0])]["by_type_P1"][kk]["n"]}
                          for kk in res["seeds"][str(seeds[0])]["by_type_P1"]}
    res["summary_mean_std_over_seeds"] = summ
    (run / "final_metrics.json").write_text(json.dumps(res, indent=1, default=float))
    slim = {k: v for k, v in res.items() if k != "seeds"}
    slim["per_seed"] = {s: {k: (v if not isinstance(v, dict) or "per_subject" not in v else
                                {kk: vv for kk, vv in v.items() if kk != "per_subject"})
                            for k, v in o.items()} for s, o in res["seeds"].items()}
    if not a.smoke:
        (REPO / "results/v2/final_test.json").write_text(json.dumps(slim, indent=1, default=float))
        mark_complete(run)
    print(json.dumps(summ, indent=1)[:1500], flush=True)
    print(f"done {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
