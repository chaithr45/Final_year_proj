#!/usr/bin/env python3
"""Held-out relevance of the gate-level faults: which faults act on the 29 test patients' recordings (decision P37).

The self-test windows were chosen for the faults that act on the training recordings (P30, P33). This script asks
whether that set generalises: it simulates every collapsed stuck-at fault of the SKY130 classifier on every test
recording, with the simulator, field timing and fault list of the training run (scripts/asic/gate_faults.py: one
decision per four clock cycles, features held, the alarm history cleared at the start of each recording; stage A
pattern-parallel, stage B cycle by cycle), and reports
  * how many faults change an output, a decision, the alarm only, on the test data;
  * how many of those never change that output on the training data;
  * which fraction of them each self-test detects (detection sets of the designs' own gate-level self-test runs,
    which do not depend on the data: rom (255 truth-table windows), rom_gatedec (126), rom_gate_p4 (225, paced),
    the logic-BIST designs, and duplication, which flags any fault in the cycle after it first changes an output).
No model is scored and no accuracy is computed: the test recordings only drive the fault simulation. Test patients
are touched, so the script needs --final-test and appends every access to the TEST_ACCESS.log of the frozen model's
M6 run (as the other post-M6 uses did).
Outputs: hw/asic/sky130/out/gate_faults/heldout.npz (not committed), results/asic/gate_heldout.json.
Usage: python scripts/asic/gate_heldout.py --final-test [--workers 4] [--summary-only]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gatesim as G  # noqa: E402
import gate_faults as GF  # noqa: E402

REPO = G.REPO
CACHE = GF.WORK / "heldout.npz"
OUT = REPO / "results" / "asic" / "gate_heldout.json"
M6_RUN = REPO / "results" / "runs" / "20261108-194022_n4_distill_final_s0"
DESIGNS = {   # name -> detection file in GF.WORK (array aligned with the collapsed faults)
    "rom_255": ("selftest_detect.npz", "rom"),
    "rom_gatedec_126": ("rom_gatedec_detect.npy", None),
    "rom_gate_p4_225": ("rom_gate_p4_detect.npy", None),
    "lbist_4k": ("selftest_detect.npz", "lbist_4k"),
    "lbist_16k": ("selftest_detect.npz", "lbist_16k"),
    "lbist_32k": ("selftest_detect.npz", "lbist_32k"),
}


def simulate(faults, reps, workers):
    from concurrent.futures import ProcessPoolExecutor
    from seizelut.data.featureset import FeatureStore
    from seizelut.data.split import official_test_subjects
    R = np.load(GF.WORK / "realdata.npz")
    stA, stB = R["stA"].tolist(), R["stB"].tolist()           # the training run's stage partition
    keys = FeatureStore("int").runs_of(official_test_subjects())
    parts = [keys[i::workers] for i in range(workers)]
    cntA = np.zeros((len(stA), 3), np.int64)
    flB = np.zeros((len(stB), 4), bool)
    good = defaultdict(int)
    with ProcessPoolExecutor(workers) as ex:
        for cA, fB, g in ex.map(GF._realdata_worker, [(p, faults, stA, stB) for p in parts]):
            cntA += cA
            flB |= fB
            for k, v in g.items():
                good[k] += v
    np.savez(CACHE, stA=np.array(stA), stB=np.array(stB), cntA=cntA, flagsB=flB, good=json.dumps(dict(good)),
             recordings=len(keys), subjects=len({k.split("_")[0] for k in keys}))


def classes(npz, reps):
    """Per collapsed fault: changes score / decision / alarm / out_valid on the recordings of `npz`."""
    pos = {r: i for i, r in enumerate(reps)}
    fl = np.zeros((len(reps), 4), bool)
    for k, r in enumerate(npz["stA"].tolist()):
        fl[pos[r], :3] = npz["cntA"][k] > 0
    for k, r in enumerate(npz["stB"].tolist()):
        fl[pos[r]] = npz["flagsB"][k]
    s, d, a, v = fl.T
    return {"any_output": fl.any(1), "decision": d, "alarm": a, "alarm_only": a & ~(s | d | v), "score": s,
            "out_valid": v}


def detection_sets(reps):
    out = {}
    for name, (f, key) in DESIGNS.items():
        p = GF.WORK / f
        if not p.exists():
            continue
        if key is None:
            out[name] = np.load(p)
        else:
            D = np.load(p)
            assert D["reps"].tolist() == reps
            out[name] = D[key]
    for p in sorted(GF.WORK.glob("lbist_vv_*_detect.npy")):          # value-varying logic BIST (P38), when built
        out[p.stem.removesuffix("_detect")] = np.load(p)
    return out


def summary(reps) -> dict:
    T = np.load(CACHE)
    Tr = np.load(GF.WORK / "realdata.npz")
    test, train = classes(T, reps), classes(Tr, reps)
    red = set(json.loads((GF.WORK / "redundant.json").read_text()))
    redm = np.array([r in red for r in reps])
    assert not (redm & test["any_output"]).any(), "a fault proven redundant changes an output on the test data"
    good = json.loads(str(T["good"]))
    res = {"what": "gate-level stuck-at faults of the SKY130 classifier simulated on the 29 test patients' recordings "
                   "(field timing, simulator and fault list of scripts/asic/gate_faults.py); no model scored, no "
                   "accuracy computed (P37)",
           "test_data": {"subjects": int(T["subjects"]), "recordings": int(T["recordings"]),
                         "windows": good["windows"], "hours": round(good["windows"] / 3600, 1),
                         "decisions_positive": good["decisions"], "alarms": good["alarms"]},
           "faults_collapsed": len(reps), "classes": {}, "coverage_of_test_relevant": {}}
    for c in ("any_output", "decision", "alarm", "alarm_only"):
        res["classes"][c] = {"on_test": int(test[c].sum()), "on_training": int(train[c].sum()),
                             "on_test_not_on_training": int((test[c] & ~train[c]).sum()),
                             "on_training_not_on_test": int((train[c] & ~test[c]).sum())}
    # a fault that acts on the test data in some class but on no output of the training data
    new = test["any_output"] & ~train["any_output"]
    res["acts_on_test_never_on_training"] = int(new.sum())
    res["acts_on_test_never_on_training_classes"] = {c: int((new & test[c]).sum())
                                                     for c in ("score", "decision", "alarm", "out_valid")}
    for name, det in detection_sets(reps).items():
        r = {}
        for c in ("any_output", "decision", "alarm_only"):
            m = test[c]
            new = m & ~train[c]
            r[c] = {"faults": int(m.sum()), "detected": int((det & m).sum()),
                    "pct": round(100 * (det & m).sum() / max(m.sum(), 1), 2),
                    "not_on_training": int(new.sum()), "not_on_training_detected": int((det & new).sum())}
        res["coverage_of_test_relevant"][name] = r
    # full-scan ATPG (scripts/asic/gate_faults.py) detects every testable fault, and no redundant fault acts on the test
    # data (asserted above), so it detects every test-relevant fault
    atpg = json.loads((REPO / "results/asic/gate_faults.json").read_text())["atpg"]
    assert atpg["faults_detected"] == int((~redm).sum()), "ATPG does not detect every testable fault"
    res["coverage_of_test_relevant"]["atpg_full_scan"] = {
        c: {"faults": int(test[c].sum()), "detected": int(test[c].sum()), "pct": 100.0,
            "note": f"detects all {atpg['faults_detected']:,} testable faults; no redundant fault acts on the test data"}
        for c in ("any_output", "decision", "alarm_only")}
    res["coverage_of_test_relevant"]["duplication"] = {
        c: {"faults": int(test[c].sum()), "detected": int(test[c].sum()), "pct": 100.0,
            "note": "by construction: the comparator flags a fault in the cycle after it first changes an output"}
        for c in ("any_output", "decision", "alarm_only")}
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--final-test", action="store_true", help="required: the script reads test patients' data")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--summary-only", action="store_true", help="recompute the summary from the cached simulation")
    a = ap.parse_args()
    from seizelut.data.split import official_test_subjects
    from seizelut.eval.runlog import log_test_access, require_test_access
    require_test_access(official_test_subjects(), a.final_test)
    what = ("summary of the cached held-out simulation" if a.summary_only else
            "gate-level fault simulation on the test recordings")
    log_test_access(M6_RUN, f"held-out relevance of the gate-level faults of the hardware classifier "
                            f"(scripts/asic/gate_heldout.py, {what}; decision P37, author's request of 3 Dec 2026); "
                            "no model scored, no accuracy computed")
    t0 = time.time()
    fl_ = json.loads((GF.WORK / "faultlist.json").read_text())
    faults, cls_of = [tuple(x) for x in fl_["faults"]], fl_["cls_of"]
    reps = sorted(set(cls_of))
    if not a.summary_only:
        simulate(faults, reps, a.workers)
        print(f"simulated [{time.time() - t0:.0f} s]", flush=True)
    res = summary(reps)
    OUT.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: res[k] for k in ("test_data", "classes", "acts_on_test_never_on_training")}, indent=1))
    for name, r in res["coverage_of_test_relevant"].items():
        print(name, {c: (v["detected"], v["faults"], v["pct"], v.get("not_on_training_detected"),
                         v.get("not_on_training")) for c, v in r.items()})
    print(f"wrote {OUT.relative_to(REPO)} [{time.time() - t0:.0f} s]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
