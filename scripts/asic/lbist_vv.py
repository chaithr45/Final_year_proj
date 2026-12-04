#!/usr/bin/env python3
"""Logic BIST rebuilt with the value-varying generator G2V (decision P38): same flow as the level-map designs.

The logic BIST as first built (generator G2, src/hw/asic_lfsr.py, scripts/asic/run_lbist.py) sets each feature to one
fixed value per threshold interval; at gate level that leaves comparator faults untested however long it runs (P35).
G2V keeps G2's LFSR, phase shifter and interval choice and draws the value inside the interval
(scripts/asic/bist_generators.py). For 4,096, 16,384 and 32,768 generated vectors this script
  1. writes the RTL (src/hw/asic_lfsr.py, generator G2V) and checks in iverilog that the self-test passes with the
     signature of the Python model;
  2. synthesises it with the commands of scripts/asic/run_lbist.py -> results/asic/lbist_<name>_sky130.v, area;
  3. fault-simulates the design's own self-test cycle by cycle at gate level, MISR included (scripts/asic/
     gate_faults.py, reference classifier netlist substituted, as for the level-map designs), and reports the
     coverage of the fault classes found on the training data (P30);
  4. for the 4k and 16k configurations, as for the level-map ones, adds stored top-up windows until every
     decision-relevant fault is detected: greedy cover (most targets first) of the faults the self-test misses, with
     the 126 gate-level selected training windows (hw/asic/vectors/rom_gatedec.npz) as candidates, judged by the score
     change of each window alone (stage A); then rebuilds and repeats steps 1-3. The 32k configuration has none;
  5. power and timing at the six corners without wires (scripts/asic/post_layout.py --design lbist) ->
     results/asic/prelayout_lbist_<name>.json, and energy at 37 C with the arithmetic of scripts/asic/summarise_asic.py.
Training data only. Output: results/asic/lbist_vv.json; detection flags in hw/asic/sky130/out/gate_faults/
lbist_vv_<4k|16k|32k>_detect.npy (read by scripts/asic/gate_heldout.py).
Usage: python scripts/asic/lbist_vv.py --pdk-root ... --sta ... [--only g2v_4096_topup ...] [--skip-power]
       python scripts/asic/lbist_vv.py --power-only --pdk-root ... --sta ... [--only ...]   (after a --skip-power run)
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gatesim as G  # noqa: E402
import gate_faults as GF  # noqa: E402
import gate_select as GS  # noqa: E402

REPO = G.REPO
SKY = REPO / "hw/asic/sky130"
LIB = SKY / "pdk/sky130_fd_sc_hd__tt_025C_1v80.lib"
TOP = "seizelut_asic_lbist_top"
CAND = REPO / "hw/asic/vectors/rom_gatedec.npz"
OUT = REPO / "results/asic/lbist_vv.json"
CONFIGS = {"g2v_4096_topup": (4096, True, "lbist_vv_4k"), "g2v_16384_topup": (16384, True, "lbist_vv_16k"),
           "g2v_32768": (32768, False, "lbist_vv_32k")}
MAX_ROUNDS = 4


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


LF = load("asic_lfsr", REPO / "src/hw/asic_lfsr.py")
RL = load("run_lbist", REPO / "scripts/asic/run_lbist.py")


def rel(p) -> str:
    return str(Path(p).resolve().relative_to(REPO))


def build_and_check(name: str, n: int, topup: list[int]) -> dict:
    info = LF.build(name, n, topup, "G2V", CAND if topup else None)
    d = REPO / "hw/asic/rtl_lbist" / name
    ok, sig, cyc, _ = RL.simulate([d / "seizelut_asic_lbist_top.v", d / "lutnet_classifier_plain.v"])
    assert ok == 1 and sig == info["golden_signature"], (name, ok, sig, info["golden_signature"])
    return {"info": info, "rtl": {"pass": ok, "signature": sig, "golden": info["golden_signature"], "cycles": cyc}}


def synthesise(name: str) -> dict:
    rs = load("run_sky130", REPO / "scripts/asic/run_sky130.py")
    d = REPO / "hw/asic/rtl_lbist" / name
    outd = SKY / "out" / f"lbist_{name}"
    outd.mkdir(parents=True, exist_ok=True)
    du = " ".join(f"-dont_use {c}" for c in rs.DONT_USE)
    ys = (f"read_verilog -sv {rel(d / 'seizelut_asic_lbist_top.v')} {rel(d / 'lutnet_classifier_plain.v')}\n"
          f"hierarchy -check -top {TOP}\nsynth -top {TOP}\ndfflibmap -liberty {rel(LIB)} {du}\n"
          f"abc -liberty {rel(LIB)} {du}\nopt_clean\n"
          f"hilomap -hicell sky130_fd_sc_hd__conb_1 HI -locell sky130_fd_sc_hd__conb_1 LO\nsetundef -zero\n"
          f"opt_clean -purge\ntee -q -o {rel(outd)}/stat.json stat -json -liberty {rel(LIB)}\n"
          f"write_verilog -noattr -noexpr -nohex -nodec {rel(outd)}/netlist.v\n")
    (outd / "synth.ys").write_text(ys)
    subprocess.run(["yowasp-yosys", "-q", "-l", rel(outd / "yosys.log"), rel(outd / "synth.ys")], cwd=REPO, check=True)
    net = REPO / "results/asic" / f"lbist_{name}_sky130.v"
    shutil.copyfile(outd / "netlist.v", net)
    st = json.loads((outd / "stat.json").read_text())
    mods = {k.lstrip("\\"): float(v.get("area", 0.0)) for k, v in st["modules"].items()}
    tot = float(st["design"]["area"])
    return {"netlist": rel(net), "cells": int(st["design"]["num_cells"]), "area_um2": {
        "total": tot, "classifier": mods["lutnet_classifier_plain"],
        "self_test_logic": tot - mods["lutnet_classifier_plain"]}}


def fault_classes(reps):
    fl, _, _, _, _ = GF.realdata_classes(reps)
    score, dec, alarm, valid = fl.T
    return {"any_output": fl.any(1), "decision": dec, "alarm_only": alarm & ~(score | dec | valid),
            "out_valid": valid, "score": score, "alarm": alarm}


def gate_faults(name: str, reps, flist) -> tuple[np.ndarray, int]:
    J = G.yosys_json(REPO / f"results/asic/lbist_{name}_sky130.v", TOP, GF.WORK / f"lbist_{name}.json")
    Jr = json.loads((GF.WORK / "rom.json").read_text())
    nl = G.Netlist(J, TOP, GF.CLS, replace={GF.CLS: Jr["modules"][GF.CLS]})
    det, ncyc = GF.self_test(nl, reps, flist, 40000, "")
    return det, int(ncyc)


def coverage(det, reps, flist, cls_of, classes) -> dict:
    red = set(json.loads((GF.WORK / "redundant.json").read_text()))
    redm = np.array([r in red for r in reps])
    out = {"detected": int(det.sum()), "of_collapsed_pct": round(100 * det.mean(), 2),
           "of_testable_pct": round(100 * det.sum() / (~redm).sum(), 2),
           "coverage": {c: {"faults": int(m.sum()), "detected": int((det & m).sum()),
                            "pct": round(100 * (det & m).sum() / max(m.sum(), 1), 2)} for c, m in classes.items()},
           "missed_decision_relevant": int((classes["decision"] & ~det).sum())}
    i = reps.index(cls_of[flist.index(("_3576_", "Q", 0))])
    out["alarm_flop_stuck_at_0_detected"] = bool(det[i])
    return out


def choose_topup(missed_dec, reps, flist, chosen: list[int]) -> tuple[list[int], dict]:
    """Greedy cover of the missed decision-relevant stage-A faults with the candidate windows (score change of each
    window alone); for missed stage-B faults, the first candidate window whose cycle-by-cycle stage-B simulation from
    reset shows the fault (as Algorithm 1 adds stage-B windows, scripts/asic/gate_select.py). Returns the added
    window indices and what could not be covered."""
    R = np.load(GF.WORK / "realdata.npz")
    stA = set(R["stA"].tolist())
    tA = [reps[i] for i in np.nonzero(missed_dec)[0] if reps[i] in stA]
    tB = [reps[i] for i in np.nonzero(missed_dec)[0] if reps[i] not in stA]
    note = {"missed_stage_A": len(tA), "missed_stage_B": len(tB)}
    F = np.load(CAND)["feats"].astype(np.int64)
    addB = []
    if tB:
        found = GS.pool_search_B(GS.StageB(flist), F, tB)
        addB = sorted({int(w) for w in found if w >= 0} - set(chosen))
        note["stage_B_not_found"] = int((found < 0).sum())
    if not tA:
        return addB, note
    D = GS.detection_matrix(F, tA, flist, 4, chunk=64)
    bits = np.unpackbits(D.view(np.uint8), axis=1, bitorder="little")[:, :len(F)].astype(bool)   # targets x windows
    left = np.ones(len(tA), bool)
    add = []
    while left.any():
        gain = bits[left].sum(0)
        gain[chosen + add] = 0
        w = int(gain.argmax())
        if gain[w] == 0:
            break
        add.append(w)
        left &= ~bits[:, w]
    note["not_coverable_by_candidates"] = int(left.sum())
    return add + [w for w in addB if w not in add], note


def power(name: str, pdk_root: str, sta: str) -> None:
    PL = load("post_layout", REPO / "scripts/asic/post_layout.py")
    sys.argv = ["post_layout.py", "--design", "lbist", "--netlist", str(REPO / f"results/asic/lbist_{name}_sky130.v"),
                "--spef", "none", "--dump-level", "0", "--pdk-root", pdk_root, "--sta", sta,
                "--tag", f"prelayout_lbist_{name}", "--out", str(REPO / f"results/asic/prelayout_lbist_{name}.json")]
    PL.main()


def energy(name: str) -> dict:
    SA = load("summarise_asic", REPO / "scripts/asic/summarise_asic.py")
    res = json.loads((REPO / f"results/asic/prelayout_lbist_{name}.json").read_text())
    rows = {c: SA.corner_row(res, c) for c in SA.CORNERS}
    rows.update({f"{p}_37C_interpolated": SA.at_37(res, p) for p in SA.PAIRS})
    r = rows["tt_37C_interpolated"]
    fits = SA.fits_between_decisions(r)
    every = SA.hourly(r, 3600)
    return {"check": res["check"].get("all_pass"), "self_test_pass": res["check"].get("self_test"),
            "corners": rows, "tt_37C": {
                "leakage_w": r["leakage_w"], "dynamic_energy_per_decision_j": r["dynamic_energy_per_decision_j"],
                "self_test_dynamic_j": r["self_test_dynamic_j"], "self_test_duration_s": r["self_test_duration_s"],
                "fits_between_decisions": fits,
                "per_hour_test_after_every_decision_j": every, "per_hour_1_test_j": SA.hourly(r, 1),
                "fault_latency_after_every_decision_s": SA.fault_latency_s(1.0, r) if every is not None else None,
                "fault_latency_once_per_hour_s": SA.fault_latency_s(3600.0, r)}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--pdk-root", default=None)
    ap.add_argument("--sta", default="sta")
    ap.add_argument("--skip-power", action="store_true")
    ap.add_argument("--power-only", action="store_true", help="power and energy of configurations built earlier")
    a = ap.parse_args()
    t0 = time.time()
    fl_ = json.loads((GF.WORK / "faultlist.json").read_text())
    flist, cls_of = [tuple(x) for x in fl_["faults"]], fl_["cls_of"]
    reps = sorted(set(cls_of))
    classes = fault_classes(reps)
    out = json.loads(OUT.read_text()) if OUT.exists() else {}
    out["what"] = ("logic BIST with the value-varying generator G2V (P38): RTL check, post-synthesis SKY130 area, "
                   "gate-level self-test fault simulation (training-data fault classes), power at six corners "
                   "without wires, energy at 37 C (tt)")
    out.setdefault("configs", {})
    for name, (n, topup_ok, short) in CONFIGS.items():
        if a.only is not None and name not in a.only:
            continue
        if a.power_only:
            r = json.loads(OUT.read_text())["configs"][name]
            power(name, a.pdk_root, a.sta)
            r["energy"] = energy(name)
            print(name, json.dumps(r["energy"]["tt_37C"]), flush=True)
            cur = json.loads(OUT.read_text())
            cur["configs"][name] = r
            OUT.write_text(json.dumps(cur, indent=1) + "\n")
            continue
        topup, rounds = [], []
        while True:
            r = build_and_check(name, n, topup)
            r["synthesis"] = synthesise(name)
            det, ncyc = gate_faults(name, reps, flist)
            cov = coverage(det, reps, flist, cls_of, classes)
            cov["cycles_to_done"] = ncyc
            rounds.append({"topup": list(topup), "detected": cov["detected"],
                           "decision_detected": cov["coverage"]["decision"]["detected"],
                           "area_um2": r["synthesis"]["area_um2"]["total"]})
            print(name, json.dumps(rounds[-1]), f"[{time.time() - t0:.0f} s]", flush=True)
            missed = classes["decision"] & ~det
            if not topup_ok or not missed.any() or len(rounds) > MAX_ROUNDS:
                break
            add, note = choose_topup(missed, reps, flist, topup)
            rounds[-1]["topup_search"] = note
            print(name, "top-up", add, note, flush=True)
            if not add:
                break
            topup = topup + add
        r["gate_level_faults"] = cov
        r["rounds"] = rounds
        np.save(GF.WORK / f"{short}_detect.npy", det)
        r["detect_file"] = f"{short}_detect.npy"
        if not a.skip_power:
            power(name, a.pdk_root, a.sta)
        if (REPO / f"results/asic/prelayout_lbist_{name}.json").exists():
            r["energy"] = energy(name)
            print(name, json.dumps(r["energy"]["tt_37C"]), flush=True)
        cur = json.loads(OUT.read_text()) if OUT.exists() else out      # merge: configurations may run in parallel
        cur["what"] = out["what"]
        cur.setdefault("configs", {})[name] = r
        OUT.write_text(json.dumps(cur, indent=1) + "\n")
        print(name, "done", json.dumps(cov["coverage"]["decision"]), f"[{time.time() - t0:.0f} s]", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
