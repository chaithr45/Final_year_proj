#!/usr/bin/env python3
"""Report-only extra-seed check of the two full-data EMG failures (LOG L23).

Reads the extra impairment seeds from ms/results/phase1/report_only/confirm_names_<hash>.json (confirm_full.py
--jobs names) and seed 0 from the full-data confirmation file that holds it, then applies the reading fixed in L23
before the run: if the mean dF1 over all seeds (seed 0 included) is within -delta_F1 and the mean dFP/24h within
+delta_FA (full-data deltas, ms/results/phase1/deltas.json), the seed-0 failure is "not robust to the impairment
seed"; otherwise "robust". Report only: nothing here is read by full_spec.py, so no verdict, step-down or spec
changes. Usage: python3 ms/py/extra_seed_summary.py
Writes ms/results/phase1/report_only/extra_seed_summary.json and .md.
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
P1 = REPO / "ms/results/phase1"
OUT = P1 / "report_only"
NAMES = ["emg_white_4uVrms", "emg_mains50_10uV"]
FIELDS = ("seed", "d_f1", "d_fp24", "wilcoxon_p", "tolerated", "marginal", "f1", "fp_per_24h")


def find_names_file(names: list[str]) -> Path:
    hits = [p for p in sorted(OUT.glob("confirm_names_*.json"))
            if set(names) <= {j["name"] for j in json.loads(p.read_text())["jobs"]}]
    if len(hits) != 1:
        raise SystemExit(f"expected one report_only/confirm_names_*.json with {names}, found {hits}")
    return hits[0]


def seed0_jobs(names: list[str]) -> tuple[dict, dict]:
    """Seed-0 job of each name, from the one full-data confirmation file that holds it; also that file's clean job."""
    found, clean = {}, {}
    for p in sorted(P1.glob("confirm_*.json")):
        d = json.loads(p.read_text())
        for j in d["jobs"]:
            if j["name"] in names and j["seed"] == 0:
                if j["name"] in found:
                    raise SystemExit(f"{j['name']} seed 0 is in two files: {found[j['name']][1]} and {p.name}")
                found[j["name"]] = (j, p.name)
                clean[p.name] = d["clean"]
    missing = sorted(set(names) - set(found))
    if missing:
        raise SystemExit(f"no seed-0 full-data result for {missing}")
    return found, clean


def reading(mean_df1: float, mean_dfp: float, df1: float, dfa: float) -> str:
    """LOG L23, fixed before the run."""
    return ("not robust to the impairment seed" if -mean_df1 <= df1 and mean_dfp <= dfa
            else "robust to the impairment seed")


def summarise_level(rows: list[dict], df1: float, dfa: float) -> dict:
    f1s, fps = [r["d_f1"] for r in rows], [r["d_fp24"] for r in rows]
    m1, ma = statistics.fmean(f1s), statistics.fmean(fps)
    return {"seeds": [r["seed"] for r in rows], "per_seed": rows,
            "mean_d_f1": m1, "sd_d_f1": statistics.stdev(f1s), "mean_d_fp24": ma, "sd_d_fp24": statistics.stdev(fps),
            "n_tolerated": sum(r["tolerated"] for r in rows), "reading": reading(m1, ma, df1, dfa)}


def main() -> int:
    deltas = json.loads((P1 / "deltas.json").read_text())["full"]
    df1, dfa = deltas["delta_f1"], deltas["delta_fp24"]
    src = find_names_file(NAMES)
    extra = json.loads(src.read_text())
    s0, s0_clean = seed0_jobs(NAMES)
    # same clean run (same recordings, same fold models): the extra-seed file must reproduce the seed-0 file's clean job
    for fname, c in s0_clean.items():
        for k in ("f1", "fp_per_24h", "sensitivity"):
            if abs(c[k] - extra["clean"][k]) > 1e-12:
                raise SystemExit(f"clean {k} differs: {src.name} {extra['clean'][k]} vs {fname} {c[k]}")
    levels = {}
    for n in NAMES:
        rows = [{k: s0[n][0][k] for k in FIELDS}] + sorted(
            ({k: j[k] for k in FIELDS} for j in extra["jobs"] if j["name"] == n), key=lambda r: r["seed"])
        if [r["seed"] for r in rows].count(0) != 1:
            raise SystemExit(f"{n}: seed 0 must come only from the full-data confirmation file")
        levels[n] = summarise_level(rows, df1, dfa) | {"seed0_from": s0[n][1]}
    out = {"what": "report-only extra-seed check of the full-data EMG failures (LOG L23); full_spec.py does not read "
                   "this file, so no verdict, step-down or spec changes",
           "reading_rule": "mean dF1 over all seeds (seed 0 included) within -delta_F1 and mean dFP/24h within "
                           "+delta_FA -> 'not robust to the impairment seed', otherwise 'robust' (fixed in LOG L23 "
                           "before the run); sd = sample sd over seeds",
           "delta_f1": df1, "delta_fp24": dfa, "extra_seeds_from": src.name,
           "clean": {k: extra["clean"][k] for k in ("f1", "fp_per_24h")}, "levels": levels}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "extra_seed_summary.json").write_text(json.dumps(out, indent=1) + "\n")
    md = ["# Extra impairment seeds for the full-data EMG failures (report only, LOG L23)", "",
          f"All 2,072 training recordings; full-data thresholds: F1 drop <= {df1:.4f}, FP/24 h rise <= {dfa:.3f}, "
          "Wilcoxon p >= 0.05. Seed 0 is the confirmation run that set the verdict; the other seeds were run "
          f"afterwards (`{src.name}`). Nothing here changes a verdict, the step-down or the spec.", ""]
    for n, lv in levels.items():
        md += [f"## {n}", "", "| Impairment seed | dF1 | dFP/24 h | Wilcoxon p | D-MS10 verdict |", "|---|---|---|---|---|"]
        md += [f"| {r['seed']}{' (verdict run)' if r['seed'] == 0 else ''} | {r['d_f1']:+.4f} | {r['d_fp24']:+.3f} | "
               f"{r['wilcoxon_p']:.3g} | {'tolerated' if r['tolerated'] else 'not tolerated'}"
               f"{' (marginal)' if r['marginal'] else ''} |" for r in lv["per_seed"]]
        md += [f"| mean (sd), {len(lv['seeds'])} seeds | {lv['mean_d_f1']:+.4f} ({lv['sd_d_f1']:.4f}) | "
               f"{lv['mean_d_fp24']:+.3f} ({lv['sd_d_fp24']:.3f}) | | {lv['n_tolerated']} of {len(lv['seeds'])} "
               "tolerated |", "", f"Reading (fixed in L23): the seed-0 failure is **{lv['reading']}**.", ""]
    (OUT / "extra_seed_summary.md").write_text("\n".join(md))
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
