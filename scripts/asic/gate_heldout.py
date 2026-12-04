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


def locate(fault) -> dict:
    """Where a stage-A fault sits and on which inputs it acts (no data: exhaustive over the netlist). Static facts:
    cell type, the input-register bits in its fan-in (feature, bit positions), the LUT-output register bits in its
    fan-out (neurons). Effect: for every value of each fan-in feature and every setting of the neuron's other
    comparator bits (each set by placing its feature at the threshold or one above), the netlist is evaluated with and
    without the fault; listed are the feature values on which a LUT output changes."""
    inst, pin, val = fault
    J = json.loads((GF.WORK / "rom.json").read_text())
    cl = G.Netlist(J, GF.CLS, GF.CLS)
    mod = J["modules"][GF.CLS]
    th = json.loads((REPO / "export/n4_distill_s0/thresholds.json").read_text())
    mp = json.loads((REPO / "export/n4_distill_s0/mapping.json").read_text())
    widths = [int(x["width_bits"]) for x in th["features"]]
    off = np.concatenate([[0], np.cumsum(widths)])
    short = lambda c: c["inst"].split(".")[-1]
    inst2flop = {short(cl.cells[x["cell"]]): x for x in cl.flops}
    rawq = {c["connections"]["Q"][0]: k for k, c in mod["cells"].items() if "Q" in c["connections"]}
    frq = [inst2flop[rawq[b]]["q"] if b in rawq else None for b in mod["netnames"]["f_r"]["bits"]]
    h0d = [inst2flop[rawq[b]]["d"] for b in mod["netnames"]["h0"]["bits"]]
    cell = next(c for c in cl.cells if short(c) == inst)
    gates_of = [g for g in cl.gates if short(cl.cells[g["cell"]]) == inst]
    # fan-in: input-register bits; fan-out: LUT-output register bits
    byout = {g["out"]: g for g in cl.gates}
    qpos = {q: i for i, q in enumerate(frq) if q is not None}
    fin, stack, seen = set(), [cell["pins"][pin]] if pin in cell["pins"] else [], set()
    while stack:
        x = stack.pop()
        if x in seen:
            continue
        seen.add(x)
        if x in qpos:
            fin.add(qpos[x])
        elif x in byout:
            stack.extend(byout[x]["ins"])
    readers = defaultdict(list)
    for g in cl.gates:
        for x in g["ins"]:
            readers[x].append(g["out"])
    dpos = {d: j for j, d in enumerate(h0d)}
    fout, stack, seen = set(), [g["out"] for g in gates_of], set()
    while stack:
        x = stack.pop()
        if x in seen:
            continue
        seen.add(x)
        if x in dpos:
            fout.add(dpos[x])
        stack.extend(readers.get(x, []))
    feats = sorted({int(np.searchsorted(off, b, side="right") - 1) for b in fin})
    assert len(feats) == 1 and len(fout) == 1, (feats, fout)
    fi, nj = feats[0], sorted(fout)[0]
    bits_in = [th["input_bits"][i] for i in mp["layers"][0]["inputs"][nj]]
    others = [b for b in bits_in if b["feature"] != th["features"][fi]["name"]]
    fidx = {x["name"]: i for i, x in enumerate(th["features"])}
    xs = np.arange(-(1 << (widths[fi] - 1)), 1 << (widths[fi] - 1))
    combos = np.array([[(c >> k) & 1 for k in range(len(others))] for c in range(1 << len(others))], np.int64)
    N = len(xs) * len(combos)
    Fx = np.zeros((N, len(widths)), np.int64)
    Fx[:, fi] = np.repeat(xs, len(combos))
    for k, b in enumerate(others):
        Fx[:, fidx[b["feature"]]] = b["threshold"] + np.tile(combos[:, k], len(xs))
    planes = []
    for c, wd in enumerate(widths):
        u = Fx[:, c] & ((1 << wd) - 1)
        planes += [((u >> k) & 1).astype(bool) for k in range(wd)]

    def run(faulty):
        v = {0: np.zeros(N, bool), 1: np.ones(N, bool)}
        for x in cl.flops:
            v[x["q"]] = np.zeros(N, bool)
        for _, bb in cl.ports.values():
            for b in bb:
                v.setdefault(b, np.zeros(N, bool))
        for i, q in enumerate(frq):
            if q is not None:
                v[q] = planes[i]
        for g in cl.gates:
            ins = [v[x] for x in g["ins"]]
            if faulty and short(cl.cells[g["cell"]]) == inst:
                if pin in g["inpins"]:
                    ins[g["inpins"].index(pin)] = np.full(N, bool(val))
            a = np.zeros(N, np.int64)
            for k, x in enumerate(ins):
                a |= x.astype(np.int64) << k
            o = ((g["tt"] >> a) & 1).astype(bool)
            v[g["out"]] = np.full(N, bool(val)) if faulty and short(cl.cells[g["cell"]]) == inst and pin == g["outpin"] else o
        return np.array([v[d] for d in h0d])

    diff = run(False) != run(True)
    assert not diff[[j for j in range(len(h0d)) if j != nj]].any()
    acts = diff[nj].reshape(len(xs), len(combos))
    vals = xs[acts.any(1)]
    comp = [b for b in bits_in if b["feature"] == th["features"][fi]["name"]]
    return {"cell": inst, "cell_type": cell["type"], "pin": pin, "stuck_at": int(val), "stage": "A",
            "input_register_bits": sorted(int(b) for b in fin), "feature": th["features"][fi]["name"],
            "feature_index": fi, "feature_bits": sorted(int(b - off[fi]) for b in fin), "feature_width": widths[fi],
            "lut_neuron": nj, "neuron_comparators_on_this_feature": comp,
            "acts_on_feature_values": vals.tolist(),
            "addresses_of_the_other_comparators_where_it_acts": {int(x): int(acts[i].sum()) for i, x in
                                                                 enumerate(xs) if acts[i].any()},
            "addresses_of_the_other_comparators": len(combos)}


def missed(T, Tr, reps, det, test, train) -> list:
    """Test-decision-relevant faults a design misses, with their counts on the test and the training data."""
    fl_ = json.loads((GF.WORK / "faultlist.json").read_text())
    faults = [tuple(x) for x in fl_["faults"]]
    out = []
    for i in np.where(test["decision"] & ~det)[0]:
        r = reps[i]
        e = {"fault": list(faults[r]), "changes_a_training_decision": bool(train["decision"][i]),
             "changes_a_training_output": bool(train["any_output"][i])}
        if r in T["stA"].tolist():
            ct = T["cntA"][T["stA"].tolist().index(r)]
            cr = Tr["cntA"][Tr["stA"].tolist().index(r)]
            e["test_windows_changed"] = {"score": int(ct[0]), "decision": int(ct[1]), "alarm": int(ct[2])}
            e["training_windows_changed"] = {"score": int(cr[0]), "decision": int(cr[1]), "alarm": int(cr[2])}
            e["location"] = locate(faults[r])
        else:
            e["stage"] = "B"
        out.append(e)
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
    # faults that change a test decision but no training decision: what they change on the training data
    nd = test["decision"] & ~train["decision"]
    res["decision_on_test_not_on_training_on_training"] = {c: int((nd & train[c]).sum())
                                                           for c in ("score", "alarm", "out_valid", "any_output")}
    for name, det in detection_sets(reps).items():
        r = {}
        for c in ("any_output", "decision", "alarm_only"):
            m = test[c]
            new = m & ~train[c]
            r[c] = {"faults": int(m.sum()), "detected": int((det & m).sum()),
                    "pct": round(100 * (det & m).sum() / max(m.sum(), 1), 2),
                    "not_on_training": int(new.sum()), "not_on_training_detected": int((det & new).sum())}
        res["coverage_of_test_relevant"][name] = r
        if name in ("rom_gatedec_126", "rom_gate_p4_225"):
            r["missed_test_decision_faults"] = missed(T, Tr, reps, det, test, train)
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
    what = ("summary of the cached held-out simulation, with the location and test-data counts of the faults the "
            "self-test windows miss (author's request of 4 Dec 2026)" if a.summary_only else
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
                         v.get("not_on_training")) for c, v in r.items() if isinstance(v, dict)})
    print(f"wrote {OUT.relative_to(REPO)} [{time.time() - t0:.0f} s]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
