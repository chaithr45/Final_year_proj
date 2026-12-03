#!/usr/bin/env python3
"""Self-test windows chosen for the gate-level faults of the SKY130 classifier (decisions P32, P33).

Algorithm 1 of the paper (scripts/fault_analysis.py) chose 255 training windows to cover the truth-table faults of the
FPGA classifier. Here the same rarest-first rule runs on the gate-level faults of the synthesised classifier
(scripts/asic/gate_faults.py, P30):

  1. candidate pool, built by the rule of scripts/fault_analysis.py: per training recording, the first window that
     addresses each entry of each LUT, plus 64 random windows. The random part of the original pool was seeded with
     Python's per-process string hash and cannot be reproduced; here it is seeded with the CRC-32 of the recording
     name. Alarm segments: for every alarm onset in the training data (first window of a run of alarms), the 30
     windows before it and the onset window.
  2. which pool window changes the score under which stage-A fault (input register, comparators, LUTs), with the
     pattern-parallel cone simulator of scripts/asic/gatesim.py (pp_detect);
  3. rarest first: the targets in increasing order of the number of training windows whose score they change; for
     each target not yet covered, among the pool windows that detect it (at most 4,096 drawn at random) the one that
     detects the most uncovered targets. Targets first the decision-relevant faults, then the other output-relevant
     faults, so that the first part of the list is the set for the decision-relevant faults alone;
  4. stage-B faults (popcount, threshold, alarm history, output registers) simulated cycle by cycle on the chosen
     sequence; windows added from the pool for those still undetected;
  5. faults that change only the alarm: alarm segments added greedily (cycle-by-cycle simulation from reset), placed
     first in the ROM so that each starts from a cleared alarm history.

The coverage reported in the paper is not this script's estimate: rom_variants.py builds each ROM design, synthesises
it and fault-simulates its own self-test cycle by cycle (gate_faults.self_test).
Outputs: hw/asic/vectors/rom_<variant>.npz (features, artefact flags, origin) and results/asic/gate_select.json.
Usage: python scripts/asic/gate_select.py [--workers 4]
"""
from __future__ import annotations

import argparse
import ctypes
import json
import sys
import time
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gatesim as G  # noqa: E402
import gate_faults as GF  # noqa: E402

REPO = G.REPO
WORK = GF.WORK
POOL = REPO / "cache" / "fault" / "gate_pool.npz"
VEC = REPO / "hw" / "asic" / "vectors"
OUT = REPO / "results" / "asic" / "gate_select.json"
SEG_BEFORE = 30
MAX_CAND = 4096


# ---------------------------------------------------------------------------------------------------- pool
def _pool_one(key):
    from seizelut.data.featureset import FeatureStore
    FA, M = GF.rtl_model()
    r = FeatureStore("int").load_run(key)
    F = r.X[:, M["spec"]].astype(np.int64)
    _, addr, out, score = FA.forward(M, F)
    n = len(F)
    rows = [np.unique(addr[:, j], return_index=True)[1] for j in range(addr.shape[1])]
    rng = np.random.default_rng(zlib.crc32(key.encode()))
    rows.append(rng.choice(n, min(n, 64), replace=False))
    rows = np.unique(np.concatenate(rows))
    dec = score >= GF.THR
    alm = FA.alarms(dec)
    on = np.nonzero(alm & ~np.concatenate([[False], alm[:-1]]))[0]
    segs = [(int(max(0, t - SEG_BEFORE)), int(t + 1)) for t in on]
    art = r.artefact.astype(np.uint8)
    return (key, F[rows].astype(np.int32), art[rows], rows.astype(np.int32),
            [(s, e, F[s:e].astype(np.int32), art[s:e]) for s, e in segs])


def build_pool(workers):
    from seizelut.data.featureset import FeatureStore
    from seizelut.data.split import official_train_subjects
    keys = FeatureStore("int").runs_of(official_train_subjects())
    F, A, R, K = [], [], [], []
    seg = []
    with ProcessPoolExecutor(workers) as ex:
        for ki, (key, f, a, rows, segs) in enumerate(ex.map(_pool_one, keys, chunksize=8)):
            F.append(f); A.append(a); R.append(rows); K.append(np.full(len(rows), ki, np.int32))
            for s, e, sf, sa in segs:
                seg.append((ki, s, e, sf, sa))
    POOL.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(POOL, feats=np.concatenate(F), art=np.concatenate(A), row=np.concatenate(R),
                        rec=np.concatenate(K), keys=np.array(keys),
                        seg_meta=np.array([(k, s, e) for k, s, e, _, _ in seg], np.int32),
                        seg_feats=np.concatenate([x[3] for x in seg]), seg_art=np.concatenate([x[4] for x in seg]))


# ---------------------------------------------------------------------------------------------------- stage A
_W = {}


def _init_worker(targets, faults):
    J = json.loads((WORK / "rom.json").read_text())
    cl = G.Netlist(J, GF.CLS, GF.CLS)
    S = GF.Stages(cl)
    st = GF.sites(cl, "")
    FA, M = GF.rtl_model()
    E = G.Engine(cl, WORK)
    progs = [S.program(st[(faults[r][0], faults[r][1])], faults[r][2], E) for r in targets]
    po, prog, eo, ends = [0], [], [0], []
    for ops, en in progs:
        for op in ops:
            prog.extend(op)
        po.append(len(prog))
        for j, o in en:
            ends.extend([j, o])
        eo.append(len(ends))
    A = lambda x: np.ascontiguousarray(np.array(x, np.int32))
    th = json.loads((REPO / "export/n4_distill_s0/thresholds.json").read_text())
    P = cl.ports
    _W.update(E=E, S=S, M=M, nf=len(targets), arr=[A(po), A(prog), A(eo), A(ends), A(S.h0d), A(M["sign"])],
              pia=A(P["features"][1] + [P["rst"][1][0]]), seq=A(S.seq),
              widths=[int(f["width_bits"]) for f in th["features"]])


def _detect_chunk(F):
    E, arr = _W["E"], _W["arr"]
    n = len(F)
    W = (n + 63) // 64
    Pi = lambda a: a.ctypes.data_as(ctypes.POINTER(ctypes.c_int))
    Pu = lambda a: a.ctypes.data_as(ctypes.POINTER(ctypes.c_uint64))
    planes = GF.pack_features(F.astype(np.int64), _W["widths"], W)
    piw = np.ascontiguousarray(np.vstack([planes, np.zeros((1, W), np.uint64)]))
    E.lib.pp_good(W, len(_W["pia"]), Pi(_W["pia"]), Pu(piw), len(_W["seq"]), Pi(_W["seq"]))
    out = np.zeros((_W["nf"], W), np.uint64)
    po, prog, eo, ends, h0, coef = arr
    E.lib.pp_detect(W, n, _W["nf"], Pi(po), Pi(prog), Pi(eo), Pi(ends), Pi(h0), Pi(coef), Pu(out))
    return out


def detection_matrix(F, targets, faults, workers, chunk=32768):
    n = len(F)
    W = (n + 63) // 64
    D = np.zeros((len(targets), W), np.uint64)
    parts = [(s, min(n, s + chunk)) for s in range(0, n, chunk)]
    with ProcessPoolExecutor(workers, initializer=_init_worker, initargs=(targets, faults)) as ex:
        for (s, e), m in zip(parts, ex.map(_detect_chunk, [F[s:e] for s, e in parts])):
            D[:, s // 64: s // 64 + m.shape[1]] = m
    return D


def bit(D, rows, cols):
    """D[rows][:, bits cols] as a bool matrix."""
    cols = np.asarray(cols)
    return ((D[np.ix_(rows, cols >> 6)] >> (cols & 63).astype(np.uint64)) & np.uint64(1)).astype(bool)


def rarest_first(D, order, rng, covered=None):
    """D: (targets, words) detection bits over the pool; order: target indices, rarest first; covered: targets
    already covered. Returns the chosen pool windows in order and the targets no pool window detects."""
    nt = D.shape[0]
    covered = np.zeros(nt, bool) if covered is None else covered.copy()
    chosen, unreachable = [], []
    for t in order:
        if covered[t]:
            continue
        row = np.unpackbits(D[t].view(np.uint8), bitorder="little")
        cand = np.nonzero(row)[0]
        if len(cand) == 0:
            unreachable.append(int(t))
            covered[t] = True
            continue
        if len(cand) > MAX_CAND:
            cand = np.sort(rng.choice(cand, MAX_CAND, replace=False))
        unc = np.nonzero(~covered)[0]
        gain = bit(D, unc, cand).sum(0)
        best = int(cand[int(np.argmax(gain))])
        chosen.append(best)
        covered |= bit(D, np.arange(nt), [best])[:, 0]
    return chosen, unreachable


def _search_one(args):
    """Training windows (recording key, index) that change the score under each of a few stage-A faults."""
    key, targets, faults = args
    from seizelut.data.featureset import FeatureStore
    if not _W:
        _init_worker(targets, faults)
    FA, M = GF.rtl_model()
    r = FeatureStore("int").load_run(key)
    F = r.X[:, M["spec"]].astype(np.int64)
    m = _detect_chunk(F)
    hits = {}
    for i in range(len(targets)):
        row = np.unpackbits(m[i].view(np.uint8), bitorder="little")[:len(F)]
        nz = np.nonzero(row)[0]
        if len(nz):
            hits[i] = (int(nz[0]), F[nz[0]].astype(np.int32), r.artefact[nz[0]].astype(np.uint8))
    return key, hits


def search_training(targets, faults, workers):
    """For stage-A faults that no pool window detects: the first training window that does (all recordings)."""
    from seizelut.data.featureset import FeatureStore
    from seizelut.data.split import official_train_subjects
    keys = FeatureStore("int").runs_of(official_train_subjects())
    found = {}
    with ProcessPoolExecutor(workers) as ex:
        for key, hits in ex.map(_search_one, [(k, targets, faults) for k in keys], chunksize=4):
            for i, h in hits.items():
                found.setdefault(i, (key,) + h)
    return found


# ---------------------------------------------------------------------------------------------------- stage B
class StageB:
    """Cycle-by-cycle simulation of stage B (h0 register driven from the RTL model's LUT outputs), field mode."""

    def __init__(self, faults):
        J = json.loads((WORK / "rom.json").read_text())
        self.cl = cl = G.Netlist(J, GF.CLS, GF.CLS)
        self.S = S = GF.Stages(cl)
        self.st = GF.sites(cl, "")
        self.FA, self.M = GF.rtl_model()
        self.EB = G.Engine(cl, WORK, gate_subset=S.B, flop_subset=S.h0 + S.other)
        P = cl.ports
        self.obs = P["score"][1] + P["decision"][1] + P["alarm"][1] + P["out_valid"][1]
        self.grp, self.always, self.ov = [0] * 6 + [1, 2, 3], [0] * 8 + [1], P["out_valid"][1][0]
        self.pib = [P["rst"][1][0], P["valid_in"][1][0]] + S.h0d
        _, _, self.out0, _ = self.FA.forward(self.M, np.zeros((1, 38), np.int64))
        self.faults = faults

    def stim(self, F):
        _, _, out, _ = self.FA.forward(self.M, F.astype(np.int64))
        n = len(F)
        C = 1 + 4 * n + 4
        sb = np.zeros((C, len(self.pib)), np.uint8)
        sb[0, 0] = 1
        sb[1 + 4 * np.arange(n), 1] = 1
        Y = out.astype(np.uint8)
        prev = np.vstack([self.out0.astype(np.uint8), Y[:-1]])
        for k in range(4):
            sb[1 + 4 * np.arange(n) + k, 2:] = prev if k == 0 else Y
        sb[1 + 4 * n:, 2:] = Y[-1]
        return sb

    def flags(self, F, reps, first=False):
        """Per fault: [score, decision, alarm, out_valid] differs on the sequence F (from reset). With first=True
        also the index of the first window at which any output differs (-1 if none)."""
        sb = self.stim(F)
        fl = np.zeros((len(reps), 4), bool)
        fw = np.full(len(reps), -1)
        for b0 in range(0, len(reps), GF.LANES):
            batch = reps[b0:b0 + GF.LANES]
            self.EB.clear()
            for lane, r in enumerate(batch, start=1):
                inst, pin, v = self.faults[r]
                self.EB.inject(self.st[(inst, pin)], lane, v)
            self.EB.reset()
            if first:
                _, acc, _, rec = self.EB.run(self.pib, sb, self.obs, self.grp, 4, gate_net=self.ov,
                                             always=self.always, record=True)
                ref = np.where(rec & np.uint64(1), np.uint64(0xFFFFFFFFFFFFFFFF), np.uint64(0))
                gate = (rec[:, -1] & np.uint64(1)).astype(bool)          # fault-free out_valid
                d = rec ^ ref
                anyd = np.bitwise_or.reduce(np.where(gate[:, None], d, np.uint64(0)), axis=1) | d[:, -1]
                # window of a cycle: the number of fault-free output pulses up to it, minus one
                widx = np.cumsum(gate & ~np.concatenate([[False], gate[:-1]])) - 1
                for lane in range(1, len(batch) + 1):
                    hit = np.nonzero((anyd >> np.uint64(lane)) & np.uint64(1))[0]
                    if len(hit):
                        fw[b0 + lane - 1] = max(0, int(widx[hit[0]]))
            else:
                _, acc, _ = self.EB.run(self.pib, sb, self.obs, self.grp, 4, gate_net=self.ov, always=self.always)
            for lane in range(1, len(batch) + 1):
                fl[b0 + lane - 1] = [bool((int(acc[g]) >> lane) & 1) for g in range(4)]
        return (fl, fw) if first else fl


def pool_search_B(SB: StageB, F, reps, chunk=8192):
    """For each stage-B fault, one pool window (index) whose simulation from reset shows it (-1 if none). Chunks of
    the pool are simulated in order; a fault is looked for only until found."""
    found = np.full(len(reps), -1)
    for s in range(0, len(F), chunk):
        left = np.nonzero(found < 0)[0]
        if not len(left):
            break
        _, fw = SB.flags(F[s:s + chunk], [reps[i] for i in left], first=True)
        for i, w in zip(left, fw):
            if w >= 0:
                found[i] = s + w
    return found


# ---------------------------------------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--seed", type=int, default=2026)
    a = ap.parse_args()
    t0 = time.time()
    if not POOL.exists():
        build_pool(a.workers)
        print(f"pool built [{time.time() - t0:.0f} s]", flush=True)
    P = np.load(POOL)
    F, ART = P["feats"], P["art"]
    print(f"pool: {len(F):,} windows, {len(P['seg_meta']):,} alarm segments", flush=True)
    fl_ = json.loads((WORK / "faultlist.json").read_text())
    faults, cls_of = [tuple(x) for x in fl_["faults"]], fl_["cls_of"]
    reps = sorted(set(cls_of))
    pos = {r: i for i, r in enumerate(reps)}
    R = np.load(WORK / "realdata.npz")
    stA = R["stA"].tolist()
    cntA = R["cntA"]
    flB = R["flagsB"]
    stB = R["stB"].tolist()
    # targets: stage-A faults that change the score of some training window (all of them change the score when they
    # change anything); decision-relevant first
    decA = [k for k in range(len(stA)) if cntA[k, 1] > 0]
    scoA = [k for k in range(len(stA)) if cntA[k, 0] > 0 and cntA[k, 1] == 0]
    tA = decA + scoA
    tg = [stA[k] for k in tA]
    D = detection_matrix(F, tg, faults, a.workers)
    print(f"detection matrix {D.shape} [{time.time() - t0:.0f} s]", flush=True)
    rng = np.random.default_rng(a.seed)
    rar = np.array([cntA[k, 0] for k in tA])
    nd = len(decA)
    # targets that no pool window detects: the first training window that does joins the pool
    nohit = [i for i in range(len(tA)) if not D[i].any()]
    extra = {}
    if nohit:
        found = search_training([tg[i] for i in nohit], faults, a.workers)
        extra = {nohit[i]: v for i, v in found.items()}
        print(f"{len(nohit)} targets without a pool window; {len(extra)} found in the training data "
              f"[{time.time() - t0:.0f} s]", flush=True)
        if extra:
            F = np.concatenate([F, np.array([v[2] for v in extra.values()])])
            ART = np.concatenate([ART, np.array([v[3] for v in extra.values()])])
            D = detection_matrix(F, tg, faults, a.workers)
    order_dec = sorted(range(nd), key=lambda i: (rar[i], i))
    order_sco = sorted(range(nd, len(tA)), key=lambda i: (rar[i], i))
    chosen_d, unr_d = rarest_first(D, order_dec, rng)
    covered = bit(D, np.arange(len(tA)), chosen_d).any(1) if chosen_d else np.zeros(len(tA), bool)
    chosen_s, unr_s = rarest_first(D, order_sco, rng, covered)
    print(f"stage A: {len(chosen_d)} windows for the decision-relevant faults ({len(unr_d)} without a window), "
          f"+{len(chosen_s)} for the other output-relevant ({len(unr_s)} without) [{time.time() - t0:.0f} s]",
          flush=True)
    # stage B
    SB = StageB(faults)
    kB = list(range(len(stB)))
    decB = [k for k in kB if flB[k, 1]]
    outB = [k for k in kB if flB[k].any() and not flB[k, 1]]
    seq_d = list(chosen_d)
    fB = SB.flags(F[seq_d], [stB[k] for k in decB])
    missB = [decB[i] for i in np.nonzero(~fB.any(1))[0]]
    add_d = []
    if missB:
        found = pool_search_B(SB, F, [stB[k] for k in missB])
        add_d = sorted({int(x) for x in found if x >= 0})
    seq_d = seq_d + add_d
    fB = SB.flags(F[seq_d], [stB[k] for k in decB])
    print(f"stage B: {len(decB)} decision-relevant, {int((~fB.any(1)).sum())} undetected after adding "
          f"{len(add_d)} windows [{time.time() - t0:.0f} s]", flush=True)
    # the other output-relevant stage-B faults (alarm-only, out_valid, score-only) on the full sequence
    seq_o = seq_d + list(chosen_s)
    ao = [k for k in outB if flB[k, 2] and not (flB[k, 0] or flB[k, 3])]   # alarm only
    other = [k for k in outB if k not in set(ao)]
    fo = SB.flags(F[seq_o], [stB[k] for k in other]) if other else np.zeros((0, 4), bool)
    missO = [other[i] for i in np.nonzero(~fo.any(1))[0]] if other else []
    add_o = []
    if missO:
        found = pool_search_B(SB, F, [stB[k] for k in missO])
        add_o = sorted({int(x) for x in found if x >= 0})
    seq_o = seq_o + add_o
    # alarm segments for the alarm-only faults
    SM, SF, SA = P["seg_meta"], P["seg_feats"], P["seg_art"]
    off = np.concatenate([[0], np.cumsum(SM[:, 2] - SM[:, 1])])
    segs = [(SF[off[i]:off[i + 1]], SA[off[i]:off[i + 1]]) for i in range(len(SM))]
    ao_reps = [stB[k] for k in ao]
    cov = np.zeros(len(ao), bool)
    pick = []
    seg_flags = np.array([SB.flags(sf, ao_reps).any(1) for sf, _ in segs]) if ao else np.zeros((0, 0), bool)
    prefix = np.zeros((0, 38), np.int32)
    tried = np.zeros(len(segs), bool)
    while ao:
        gain = np.where(tried, 0, (seg_flags & ~cov).sum(1))
        if gain.max() == 0:
            break
        i = int(np.argmax(gain))
        tried[i] = True
        trial = np.concatenate([prefix, segs[i][0]])
        c2 = SB.flags(trial, ao_reps).any(1)        # exact: the segments in sequence from reset
        if (c2 & ~cov).any():
            pick.append(i)
            prefix, cov = trial, c2
    print(f"alarm-only faults: {len(ao)}; {len(pick)} segments ({len(prefix)} windows) detect {int(cov.sum())} "
          f"[{time.time() - t0:.0f} s]", flush=True)
    # outputs
    VEC.mkdir(parents=True, exist_ok=True)
    seg_f = prefix
    seg_a = np.concatenate([segs[i][1] for i in pick]) if pick else np.zeros((0, 2), np.uint8)
    seg_origin = [[str(P["keys"][SM[i, 0]]), int(SM[i, 1]), int(SM[i, 2])] for i in pick]
    board = np.load(REPO / "hw/kv260/rtl/seizelut_bist_vectors.npz")
    nb = int(board["n_selected"])
    variants = {
        "alarm": (np.concatenate([seg_f, board["feats"][:nb].astype(np.int32)]),
                  np.concatenate([seg_a, board["art"][:nb].astype(np.uint8)]),
                  f"{len(seg_f)} alarm-segment windows, then the {nb} board-verified windows"),
        "gate": (np.concatenate([seg_f, F[seq_o]]), np.concatenate([seg_a, ART[seq_o]]),
                 f"{len(seg_f)} alarm-segment windows, then {len(seq_o)} windows chosen at gate level"),
        "gatedec": (F[seq_d].astype(np.int32), ART[seq_d],
                    f"the {len(seq_d)} windows chosen at gate level for the decision-relevant faults"),
    }
    for name, (vf, va, what) in variants.items():
        np.savez_compressed(VEC / f"rom_{name}.npz", feats=vf, art=va, what=what,
                            alarm_segments=json.dumps([] if name == "gatedec" else seg_origin))
    res = {"what": "self-test windows chosen for the gate-level faults (P33); estimates from the field-mode "
                   "simulators, the coverage of each ROM design comes from rom_variants.py",
           "pool": {"windows": int(len(F)), "alarm_segments": int(len(SM)),
                    "rule": "per training recording: first window addressing each entry of each LUT, plus 64 random "
                            "windows (CRC-32 seed); alarm segments: 30 windows before each alarm onset and the onset"},
           "targets": {"decision_relevant_stage_A": nd, "decision_relevant_stage_B": len(decB),
                       "other_output_relevant_stage_A": len(scoA), "alarm_only": len(ao),
                       "other_output_relevant_stage_B": len(other)},
           "windows_for_decision_relevant": {"stage_A": len(chosen_d), "stage_B_added": len(add_d),
                                             "total": len(seq_d), "no_pool_window": len(unr_d),
                                             "stage_B_undetected": int((~fB.any(1)).sum())},
           "windows_for_output_relevant": {"stage_A_added": len(chosen_s), "stage_B_added": len(add_o),
                                           "alarm_segment_windows": int(len(seg_f)), "alarm_segments": len(pick),
                                           "alarm_only_detected": int(cov.sum()),
                                           "total": int(len(seq_o) + len(seg_f)), "no_pool_window": len(unr_s)},
           "alarm_segments": seg_origin, "variants": {k: {"windows": int(len(v[0])), "what": v[2]}
                                                      for k, v in variants.items()},
           "targets_found_outside_the_pool": len(extra),
           "max_candidates_per_step": MAX_CAND, "seed": a.seed}
    OUT.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
