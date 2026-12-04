#!/usr/bin/env python3
"""On-chip test-vector generation against the stored self-test ROM (decision P22). Training data only.

Question: can a pseudo-random generator on the chip replace the 255-vector ROM (62 % of the SKY130 area) and still
detect all 2,890 decision-relevant single faults of the classifier (frozen threshold 9)?

Fault model and relevance: exactly those of scripts/fault_analysis.py (D41): 3,200 truth-table bit flips, 292
comparator outputs and 100 LUT outputs stuck at 0 or 1; a fault is decision-relevant when it changes at least one
decision on the 96 training patients (cache/fault/fault_counts.npz, `*_dec_9` > 0).

Generators (all bit-exact models of the RTL in src/hw/asic_lfsr.py):
  G1  uniform: a 64-bit Fibonacci LFSR (taps 64, 63, 61, 60) and a phase shifter (each output bit the XOR of 3 LFSR
      state bits, fixed random choice) fill the 387 feature bits; one vector per clock.
  G2  level-uniform: the same LFSR and phase shifter give 3 bits per feature that choose one of the feature's
      threshold intervals (index modulo the number of intervals); the feature takes a fixed value inside that interval
      (the threshold + 1, or the lowest threshold - 1 for the bottom interval), so every comparator pattern is a valid
      thermometer code.
  G2V value-varying (decision P38): G2's LFSR, phase shifter and interval choice, but the value is drawn inside the
      chosen interval: lo + (r & mask) or hi - (r & mask), with r and the side bit wired from LFSR state bits and mask
      the largest 2^j - 1 that fits the interval (vv_table, vv_rbits). Same thermometer codes as G2, varied values.
Response compaction: a 16-bit MISR (x^16 + x^14 + x^13 + x^11 + 1) takes {alarm, decision, score[6]} every vector; one
stored golden signature replaces per-vector expected values. Detection is computed exactly, aliasing included: a fault
is detected when its final signature differs from the golden one.
Top-up (mixed-mode): faults left undetected after N generated vectors are covered greedily with vectors taken from
the 255 coverage-selected training windows, which are then stored in a small ROM.

Usage:  python scripts/asic/bist_generators.py [--nmax 16384]
Output: results/asic/bist_generators.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
EXPORT = REPO / "export/n4_distill_s0"
COUNTS = REPO / "cache/fault/fault_counts.npz"
SELECTED = REPO / "hw/kv260/rtl/seizelut_bist_vectors.npz"

LFSR_BITS = 64
LFSR_TAPS = (64, 63, 61, 60)            # maximal-length Fibonacci taps for 64 bits (AMD/Xilinx XAPP052, Table 3)
MISR_BITS = 16
MISR_TAPS = (16, 14, 13, 11)            # maximal-length taps for 16 bits (same table)
PS_SEED = 2026                          # fixed seed of the phase-shifter tap choice
LFSR_SEED = 0x1                         # nonzero start state


# ---------------------------------------------------------------- the frozen classifier
def load_model():
    th = json.loads((EXPORT / "thresholds.json").read_text())
    mp = json.loads((EXPORT / "mapping.json").read_text())
    lt = json.loads((EXPORT / "luts.json").read_text())
    hd = json.loads((EXPORT / "head.json").read_text())
    feats = th["features"]
    col = {f["name"]: i for i, f in enumerate(feats)}
    bit_col = np.array([col[b["feature"]] for b in th["input_bits"]])
    bit_thr = np.array([b["threshold"] for b in th["input_bits"]], dtype=np.int64)
    maps = np.array(mp["layers"][0]["inputs"], dtype=np.int64)
    tt = np.array([[(int(t, 16) >> a) & 1 for a in range(64)] for t in lt["layers"][0]], dtype=np.int8)
    sign = np.zeros(len(tt), dtype=np.int64)
    sign[slice(*hd["groups"]["seizure"])] = 1
    sign[slice(*hd["groups"]["background"])] = -1
    return {"widths": [int(f["width_bits"]) for f in feats], "thr": [list(map(int, f["thresholds"])) for f in feats],
            "bit_col": bit_col, "bit_thr": bit_thr, "maps": maps, "tt": tt, "sign": sign,
            "dthr": int(hd["decision_threshold"]), "k": int(hd["k"]), "n": int(hd["n"])}


def forward(M, F):
    bits = (F[:, M["bit_col"]] > M["bit_thr"][None, :]).astype(np.int8)
    addr = np.zeros((len(F), M["maps"].shape[0]), dtype=np.int64)
    for lb in range(M["maps"].shape[1]):
        addr |= bits[:, M["maps"][:, lb]].astype(np.int64) << lb
    out = M["tt"][np.arange(M["maps"].shape[0])[None, :], addr]
    score = (out.astype(np.int64) * M["sign"][None, :]).sum(1)
    return bits, addr, out, score


def alarm_of(dec, k, n):
    c = np.concatenate(([0], np.cumsum(dec.astype(np.int64))))
    t = np.arange(1, len(dec) + 1)
    return ((c[t] - c[np.maximum(0, t - n)]) >= k).astype(np.int8)


def response(score, M):
    dec = (score >= M["dthr"]).astype(np.int8)
    alarm = alarm_of(dec, M["k"], M["n"])
    return (score.astype(np.int64) & 0x3F) | (dec.astype(np.int64) << 6) | (alarm.astype(np.int64) << 7)


# ---------------------------------------------------------------- generators
def lfsr_states(n: int) -> np.ndarray:
    """n successive states (uint64) of the Fibonacci LFSR; state bit 0 is the newest bit."""
    s = LFSR_SEED
    out = np.empty(n, dtype=np.uint64)
    mask = (1 << LFSR_BITS) - 1
    for i in range(n):
        out[i] = s
        fb = 0
        for t in LFSR_TAPS:
            fb ^= (s >> (t - 1)) & 1
        s = ((s << 1) | fb) & mask
    return out


def phase_shifter(n_out: int) -> np.ndarray:
    rng = np.random.default_rng(PS_SEED)
    return np.stack([rng.choice(LFSR_BITS, size=3, replace=False) for _ in range(n_out)])   # (n_out, 3)


def ps_outputs(states: np.ndarray, taps: np.ndarray) -> np.ndarray:
    """(n, n_out) bits: output j = XOR of the 3 state bits taps[j]."""
    sb = ((states[:, None] >> np.arange(LFSR_BITS, dtype=np.uint64)[None, :]) & np.uint64(1)).astype(np.int8)
    return sb[:, taps[:, 0]] ^ sb[:, taps[:, 1]] ^ sb[:, taps[:, 2]]


def level_values(M) -> list[list[int]]:
    """Per feature, one value inside each threshold interval: interval 0 = below all thresholds."""
    vals = []
    for thr in M["thr"]:
        t = sorted(thr)
        vals.append([t[0] - 1] + [x + 1 for x in t])
    return vals


def intervals(M) -> list[list[tuple[int, int]]]:
    """Per feature, the threshold intervals as (lowest, highest) value, in the order of G2's index: interval 0 is
    below every threshold, interval k is (t[k-1], t[k]], the last one above every threshold."""
    out = []
    for thr, w in zip(M["thr"], M["widths"]):
        t = sorted(thr)
        out.append(list(zip([-(1 << (w - 1))] + [x + 1 for x in t], t + [(1 << (w - 1)) - 1])))
    return out


def vv_table(M) -> list[tuple[list[tuple[int, int, int]], int]]:
    """Value-varying generator G2V (decision P38): per feature and interval the lowest value lo, the highest value hi
    and the mask 2^floor(log2(hi - lo + 1)) - 1; and the number of random bits the feature needs (the widest mask).
    The value is lo + (r & mask) or hi - (r & mask), so either end of the interval is reached and the two ranges
    together cover all of it."""
    tab = []
    for iv in intervals(M):
        rows = [(lo, hi, (1 << ((hi - lo + 1).bit_length() - 1)) - 1) for lo, hi in iv]
        tab.append((rows, max(m.bit_length() for _, _, m in rows)))
    return tab


VV_STRIDE = 23                          # G2V: feature c reads LFSR state bits 23c, 23c + 1, ... (mod 64)


def vv_rbits(M) -> list[list[int]]:
    """Per feature, the LFSR state bits wired to the value-varying generator: r_0 .. r_(nb-1), then the side bit s
    (s = 1: count down from the top of the interval). Wiring only; no gates (decision P38)."""
    return [[(VV_STRIDE * c + b) % LFSR_BITS for b in range(nb + 1)] for c, (_, nb) in enumerate(vv_table(M))]


def generate(M, kind: str, n: int) -> np.ndarray:
    states = lfsr_states(n)
    if kind == "G2V":
        # G2's LFSR, phase shifter and interval choice; the value drawn inside the chosen interval from LFSR state
        # bits: s ? hi - (r & mask) : lo + (r & mask) (decision P38)
        tab = vv_table(M)
        nf = len(tab)
        idx_bits = ps_outputs(states, phase_shifter(3 * nf))
        sb = ((states[:, None] >> np.arange(LFSR_BITS, dtype=np.uint64)[None, :]) & np.uint64(1)).astype(np.int64)
        F = np.zeros((n, nf), dtype=np.int64)
        for c, ((rows, nb), rb) in enumerate(zip(tab, vv_rbits(M))):
            idx = (idx_bits[:, 3 * c] | (idx_bits[:, 3 * c + 1] << 1) | (idx_bits[:, 3 * c + 2] << 2)).astype(np.int64)
            idx %= len(rows)
            r = np.zeros(n, dtype=np.int64)
            for b in range(nb):
                r |= sb[:, rb[b]] << b
            side = sb[:, rb[nb]]
            lo, hi, mk = (np.array([x[i] for x in rows]) for i in range(3))
            m = r & mk[idx]
            F[:, c] = np.where(side == 1, hi[idx] - m, lo[idx] + m)
        return F
    if kind == "G1":
        nb = sum(M["widths"])
        bits = ps_outputs(states, phase_shifter(nb))
        F = np.zeros((n, len(M["widths"])), dtype=np.int64)
        pos = 0
        for c, w in enumerate(M["widths"]):
            v = np.zeros(n, dtype=np.int64)
            for b in range(w):
                v |= bits[:, pos + b].astype(np.int64) << b
            F[:, c] = np.where(v >= (1 << (w - 1)), v - (1 << w), v)       # two's complement
            pos += w
        return F
    if kind == "G2":
        vals = level_values(M)
        bits = ps_outputs(states, phase_shifter(3 * len(vals)))
        F = np.zeros((n, len(vals)), dtype=np.int64)
        for c, vv in enumerate(vals):
            idx = bits[:, 3 * c] | (bits[:, 3 * c + 1] << 1) | (bits[:, 3 * c + 2] << 2)
            F[:, c] = np.array(vv)[idx.astype(np.int64) % len(vv)]
        return F
    raise ValueError(kind)


# ---------------------------------------------------------------- MISR and exact fault detection
def misr_step(s: np.ndarray) -> np.ndarray:
    """One shift of the 16-bit Fibonacci MISR state (array of ints), input not yet added."""
    fb = np.zeros_like(s)
    for t in MISR_TAPS:
        fb ^= (s >> (t - 1)) & 1
    return ((s << 1) | fb) & ((1 << MISR_BITS) - 1)


def misr_signature(resp: np.ndarray) -> int:
    s = np.zeros(1, dtype=np.int64)
    for r in resp:
        s = misr_step(s) ^ int(r)
    return int(s[0])


def contribution_table(n: int) -> np.ndarray:
    """u[i, b]: effect on the final signature of flipping response bit b of vector i (the MISR is linear)."""
    u = np.zeros((n, 8), dtype=np.int64)
    cur = np.array([1 << b for b in range(8)], dtype=np.int64)
    for i in range(n - 1, -1, -1):
        u[i] = cur
        cur = misr_step(cur)
    return u


def sig_delta(err: np.ndarray, u: np.ndarray) -> int:
    """Signature change for a response-error vector err (n,) of 8-bit values (XOR of the flipped bits' effects)."""
    idx = np.nonzero(err)[0]
    if not len(idx):
        return 0
    m = ((err[idx, None] >> np.arange(8)[None, :]) & 1).astype(bool)
    v = u[idx][m]
    return int(np.bitwise_xor.reduce(v)) if len(v) else 0


def faulty_score(M, fwd, fault, n):
    """Scores of the first n vectors with one fault in the classifier (fwd = forward(M, F)), or None when the fault
    changes no LUT output on these vectors. Faults: ("tt", lut, address) truth-table bit flipped, ("sal", lut, v) LUT
    output stuck at v, ("sab", comparator, v) comparator output stuck at v."""
    bits, addr, out, score = fwd
    kind, a, b = fault
    if kind == "tt":
        hit = np.nonzero(addr[:n, a] == b)[0]
        if not len(hit):
            return None
        sc = score[:n].copy()
        sc[hit] += M["sign"][a] * (1 - 2 * out[hit, a].astype(np.int64))
        return sc
    if kind == "sal":
        hit = np.nonzero(out[:n, a] != b)[0]
        if not len(hit):
            return None
        sc = score[:n].copy()
        sc[hit] += M["sign"][a] * (b - out[hit, a].astype(np.int64))
        return sc
    hit = np.nonzero(bits[:n, a] != b)[0]     # comparator output a stuck at b
    if not len(hit):
        return None
    sc = score[:n].copy()
    for j in np.nonzero((M["maps"] == a).any(1))[0]:
        na = addr[hit, j].copy()
        for lb in np.nonzero(M["maps"][j] == a)[0]:
            na = (na & ~(1 << lb)) | (b << lb)
        sc[hit] += M["sign"][j] * (M["tt"][j, na].astype(np.int64) - out[hit, j].astype(np.int64))
    return sc


def detected_faults(M, F, faults, prefix_lengths) -> dict:
    """For each prefix length n of the vector sequence F: which faults change the MISR signature."""
    fwd = forward(M, F)
    golden = response(fwd[3], M)
    res = {}
    for n in prefix_lengths:
        u = contribution_table(n)
        g = golden[:n]
        det = np.zeros(len(faults), dtype=bool)
        for fi, f in enumerate(faults):
            sc = faulty_score(M, fwd, f, n)
            if sc is not None:
                det[fi] = sig_delta(response(sc, M) ^ g, u) != 0
        res[n] = det
    return res


def detected_faults_direct(M, F, faults) -> np.ndarray:
    """Which faults change at least one response {alarm, decision, score} on F (a test that compares every response
    with a stored expected value, as the ROM design does; no compaction, no aliasing)."""
    fwd = forward(M, F)
    golden = response(fwd[3], M)
    det = np.zeros(len(faults), dtype=bool)
    for fi, f in enumerate(faults):
        sc = faulty_score(M, fwd, f, len(F))
        det[fi] = sc is not None and bool((response(sc, M) != golden).any())
    return det


def fault_list(relevant_only=True):
    """All 3,592 single faults, or (relevant_only) the 2,890 that change a decision on the training patients (needs
    the fault-count cache)."""
    d = np.load(COUNTS) if relevant_only else None
    faults = []
    for j in range(50):
        for a in range(64):
            if not relevant_only or d["tt_dec_9"][j, a] > 0:
                faults.append(("tt", j, a))
    for i in range(146):
        for v in (0, 1):
            if not relevant_only or d["sab_dec_9"][i, v] > 0:
                faults.append(("sab", i, v))
    for j in range(50):
        for v in (0, 1):
            if not relevant_only or d["sal_dec_9"][j, v] > 0:
                faults.append(("sal", j, v))
    return faults


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nmax", type=int, default=16384)
    a = ap.parse_args()
    M = load_model()
    faults = fault_list()
    print(f"decision-relevant faults: {len(faults)}", flush=True)
    lengths = [n for n in (64, 128, 256, 512, 1024, 2048, 4096, 8192, 16384, 32768) if n <= a.nmax]
    res = {"what": "on-chip test-vector generation against the stored ROM; exact fault detection through a 16-bit MISR",
           "faults_decision_relevant": len(faults), "lfsr": {"bits": LFSR_BITS, "taps": LFSR_TAPS, "seed": LFSR_SEED},
           "misr": {"bits": MISR_BITS, "taps": MISR_TAPS}, "phase_shifter_seed": PS_SEED, "generators": {}}
    sel = np.load(SELECTED)
    n_sel = int(sel["n_selected"])
    Fsel = sel["feats"][:n_sel].astype(np.int64)
    for kind in ("G1", "G2"):
        F = generate(M, kind, max(lengths))
        det = detected_faults(M, F, faults, lengths)
        curve = {n: int(d.sum()) for n, d in det.items()}
        best_n = max(lengths)
        missed = [faults[i] for i in np.nonzero(~det[best_n])[0]]
        # top-up (mixed mode): choose training windows that change the score of the faults still undetected, then
        # verify the whole sequence (generated vectors followed by the stored windows) exactly through the MISR
        _, a_sel, o_sel, s_sel = forward(M, Fsel)
        b_sel = (Fsel[:, M["bit_col"]] > M["bit_thr"][None, :]).astype(np.int8)
        topup = {}
        for n in lengths:
            miss = [faults[i] for i in np.nonzero(~det[n])[0]]
            if not miss:
                topup[n] = {"vectors": 0, "covered_exact": int(det[n].sum())}
                continue
            Wdet = np.zeros((n_sel, len(miss)), dtype=bool)
            for fi, (kd, x, y) in enumerate(miss):
                if kd == "tt":
                    Wdet[:, fi] = a_sel[:, x] == y
                elif kd == "sal":
                    Wdet[:, fi] = o_sel[:, x] != y
                else:
                    sc = s_sel.copy()
                    hit = b_sel[:, x] != y
                    for jj in np.nonzero((M["maps"] == x).any(1))[0]:
                        na = a_sel[:, jj].copy()
                        for lb in np.nonzero(M["maps"][jj] == x)[0]:
                            na = (na & ~(1 << lb)) | (y << lb)
                        sc = sc + np.where(hit, M["sign"][jj] * (M["tt"][jj, na].astype(np.int64) - o_sel[:, jj].astype(np.int64)), 0)
                    Wdet[:, fi] = sc != s_sel
            left = np.ones(len(miss), dtype=bool)
            chosen = []
            while left.any():
                gain = (Wdet & left[None, :]).sum(1)
                w = int(gain.argmax())
                if gain[w] == 0:
                    break
                chosen.append(w)
                left &= ~Wdet[w]
            Fall = np.concatenate([F[:n], Fsel[chosen]]) if chosen else F[:n]
            exact = detected_faults(M, Fall, faults, [len(Fall)])[len(Fall)]
            topup[n] = {"vectors": len(chosen), "windows": chosen, "covered_exact": int(exact.sum()),
                        "uncoverable_by_selected": int(left.sum()), "test_vectors_total": len(Fall)}
        res["generators"][kind] = {"curve_detected": curve,
                                   "missed_at_nmax_by_type": {t: sum(1 for f in missed if f[0] == t) for t in ("tt", "sab", "sal")},
                                   "topup": topup}
        print(kind, json.dumps(curve), flush=True)
        print(kind, "top-up", json.dumps({n: (v["vectors"], v["covered_exact"]) for n, v in topup.items()}), flush=True)
    out = REPO / "results/asic/bist_generators.json"
    out.write_text(json.dumps(res, indent=1, default=int))
    return 0


if __name__ == "__main__":
    sys.exit(main())
