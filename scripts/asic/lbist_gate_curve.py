#!/usr/bin/env python3
"""Why more LFSR vectors do not raise the gate-level coverage of the logic BIST (decision P35).

The logic-BIST generator G2 (scripts/asic/bist_generators.py) picks, per feature and vector, one of the feature's
threshold intervals and sets the feature to ONE fixed value inside it (just above the lower threshold). At truth-table
level that is enough: the comparators only see which interval a feature is in. At gate level the comparators are
logic on the feature bits, and a stuck-at fault inside a comparator is exposed only by feature values whose bits
sensitise it; with one value per interval, each comparator sees at most as many distinct inputs as the feature has
intervals, however long the LFSR runs.

This script measures it on the gate-level faults of the SKY130 classifier (stage A of scripts/asic/gate_faults.py:
input register, comparators, LUTs; the 6,122 decision-relevant faults that change the score of some training window).
For the first n vectors of three generators it counts the faults whose score some vector changes (pp_detect, no MISR):
  G2   the logic-BIST generator as built (one value per interval);
  G2r  the same LFSR and the same interval choice, but the value drawn uniformly inside the interval (numpy seed 2026),
       i.e. the same thermometer codes with varied low-order bits;
  G1   uniform LFSR bits on the feature inputs (invalid thermometer codes included).
And the hardware value-varying generator and the variants it was chosen from (decision P38), all with G2's LFSR,
phase shifter and interval choice and a mask = the largest 2^j - 1 that fits the interval:
  G2V        as built: s ? hi - (r & mask) : lo + (r & mask), r and the side bit s wired from LFSR state bits;
  G2V_ps     the same with r and s from further phase-shifter outputs (3-input XORs);
  G2V_up     one-sided, lo + (r & mask), wired bits;  G2V_up_ps  one-sided, phase-shifter bits;
  G2V_blk    no adder: the largest aligned block 2^j inside the interval, its low j bits replaced by wired bits.
Output: results/asic/lbist_gate_curve.json
Usage: python scripts/asic/lbist_gate_curve.py [--n 32768] [--workers 4]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate_faults as GF  # noqa: E402
import gate_select as GS  # noqa: E402

REPO = GF.REPO
OUT = REPO / "results" / "asic" / "lbist_gate_curve.json"


def load_bg():
    spec = importlib.util.spec_from_file_location("bist_generators", REPO / "scripts/asic/bist_generators.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def g2_random_in_interval(BG, M, n, seed=2026):
    """G2's interval choice (same LFSR, same phase shifter), value uniform inside the chosen interval."""
    states = BG.lfsr_states(n)
    nf = len(M["thr"])
    bits = BG.ps_outputs(states, BG.phase_shifter(3 * nf))
    rng = np.random.default_rng(seed)
    F = np.zeros((n, nf), dtype=np.int64)
    for c, (thr, w) in enumerate(zip(M["thr"], M["widths"])):
        t = sorted(thr)
        lo_all, hi_all = -(1 << (w - 1)), (1 << (w - 1)) - 1
        lo = np.array([lo_all] + [x + 1 for x in t])          # interval k: (t[k-1], t[k]]
        hi = np.array(t + [hi_all])
        k = (bits[:, 3 * c] | (bits[:, 3 * c + 1] << 1) | (bits[:, 3 * c + 2] << 2)).astype(np.int64) % len(lo)
        F[:, c] = lo[k] + (rng.random(n) * (hi[k] - lo[k] + 1)).astype(np.int64)
    return F


def g2v_variant(BG, M, n, two_sided=True, phase_shifter=False, block=False):
    """Analysis variants of the value-varying generator (P38); with two_sided and wired bits it equals G2V."""
    states = BG.lfsr_states(n)
    tab, IV = BG.vv_table(M), BG.intervals(M)
    nf = len(tab)
    nbits = [nb + 1 for _, nb in tab]
    psb = BG.ps_outputs(states, BG.phase_shifter(3 * nf + sum(nbits))).astype(np.int64)
    sb = ((states[:, None] >> np.arange(64, dtype=np.uint64)[None, :]) & np.uint64(1)).astype(np.int64)
    F = np.zeros((n, nf), np.int64)
    pos = 3 * nf
    for c, ((rows, nb), iv) in enumerate(zip(tab, IV)):
        k = (psb[:, 3 * c] | (psb[:, 3 * c + 1] << 1) | (psb[:, 3 * c + 2] << 2)) % len(rows)
        if phase_shifter:
            bits = [psb[:, pos + b] for b in range(nb + 1)]
            pos += nb + 1
        else:
            bits = [sb[:, (BG.VV_STRIDE * c + b) % 64] for b in range(nb + 1)]
        r = np.zeros(n, np.int64)
        for b in range(nb):
            r |= bits[b] << b
        lo, hi, mk = (np.array([x[i] for x in rows]) for i in range(3))
        if block:
            bl = []
            for a, z in iv:                                   # largest aligned block [base, base + 2^j - 1]
                for j in range(12, -1, -1):
                    base = -(-a // (1 << j)) * (1 << j)
                    if base + (1 << j) - 1 <= z:
                        bl.append((base, (1 << j) - 1))
                        break
            base, bm = np.array([x for x, _ in bl]), np.array([x for _, x in bl])
            F[:, c] = base[k] | (r & bm[k])
        elif two_sided:
            F[:, c] = np.where(bits[nb] == 1, hi[k] - (r & mk[k]), lo[k] + (r & mk[k]))
        else:
            F[:, c] = lo[k] + (r & mk[k])
    return F


def first_detect(D, n):
    """Index of the first vector that detects each target (n if none)."""
    out = np.full(D.shape[0], n, np.int64)
    for i in range(D.shape[0]):
        nz = np.nonzero(D[i])[0]
        if len(nz):
            w = int(nz[0])
            x = int(D[i, w])
            out[i] = 64 * w + ((x & -x).bit_length() - 1)
    return out


def distinct_values(F):
    return [int(len(np.unique(F[:, c]))) for c in range(F.shape[1])]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=32768)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    t0 = time.time()
    BG = load_bg()
    M = BG.load_model()
    fl_ = json.loads((GF.WORK / "faultlist.json").read_text())
    faults = [tuple(x) for x in fl_["faults"]]
    R = np.load(GF.WORK / "realdata.npz")
    stA, cntA = R["stA"].tolist(), R["cntA"]
    dec = [stA[k] for k in range(len(stA)) if cntA[k, 1] > 0]       # decision-relevant stage-A faults
    gens = {"G2": BG.generate(M, "G2", a.n), "G2r": g2_random_in_interval(BG, M, a.n), "G1": BG.generate(M, "G1", a.n),
            "G2V": BG.generate(M, "G2V", a.n), "G2V_ps": g2v_variant(BG, M, a.n, phase_shifter=True),
            "G2V_up": g2v_variant(BG, M, a.n, two_sided=False),
            "G2V_up_ps": g2v_variant(BG, M, a.n, two_sided=False, phase_shifter=True),
            "G2V_blk": g2v_variant(BG, M, a.n, block=True)}
    assert np.array_equal(gens["G2V"], g2v_variant(BG, M, a.n)), "the analysis variant differs from the generator"
    # every value of the value-varying generators must lie in the interval G2 chose, i.e. give the same comparator bits
    cmp = lambda F: (F[:, M["bit_col"]] > M["bit_thr"][None, :])
    for k in gens:
        if k.startswith("G2") and k != "G2":
            assert np.array_equal(cmp(gens["G2"]), cmp(gens[k])), f"{k} changes the thermometer codes"
    pts = [2 ** k for k in range(6, int(np.log2(a.n)) + 1)]
    res = {"what": "gate-level decision-relevant stage-A faults of the SKY130 classifier whose score some of the first "
                   "n vectors changes (no MISR); P35, P38", "targets": len(dec), "vectors": a.n, "generators": {}}
    for name, F in gens.items():
        D = GS.detection_matrix(F, dec, faults, a.workers, chunk=2048)
        fd = first_detect(D, a.n)
        res["generators"][name] = {
            "curve_detected": {str(p): int((fd < p).sum()) for p in pts},
            "distinct_values_per_feature_max": max(distinct_values(F)),
            "distinct_values_per_feature_median": float(np.median(distinct_values(F)))}
        print(name, res["generators"][name], f"[{time.time() - t0:.0f} s]", flush=True)
    OUT.write_text(json.dumps(res, indent=1) + "\n")
    print("wrote", OUT.relative_to(REPO))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
