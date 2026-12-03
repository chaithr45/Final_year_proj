#!/usr/bin/env python3
"""SKY130 ROM designs with other self-test window sets (decisions P32, P33): same controller, same flow.

For each variant in hw/asic/vectors/rom_<variant>.npz (written by scripts/asic/gate_select.py):
  1. golden outputs of the window sequence from reset (RTL model: score, decision, alarm);
  2. RTL hw/asic/rtl_rom/<variant>/ with the generator of the committed ROM design (src/hw/asic.py), so only the
     ROM contents and the address width change;
  3. synthesis with the commands of hw/asic/sky130/synth.ys -> results/asic/rom_<variant>_sky130.v, area by module;
  4. bit-exact check on the 3,822 training windows, self-test pass, power and timing at the six corners without
     wires (scripts/asic/post_layout.py, as for the other designs) -> results/asic/prelayout_rom_<variant>.json;
  5. the design's own self-test fault-simulated cycle by cycle at gate level (scripts/asic/gate_faults.py), with the
     reference classifier netlist, and the coverage of the fault classes found on the training data (P30);
  6. energy at 37 C with the arithmetic of scripts/asic/summarise_asic.py.
Output: results/asic/rom_<variant>.json.
--pace P feeds one window every P clock cycles during the self-test instead of one per cycle (P = 4 is the pace of
field use, one decision per four cycles), so the classifier also spends cycles holding its state between windows, as
it does in the field (decision P32); the variant is then called <variant>_p<P>.
Usage: python scripts/asic/rom_variants.py --pdk-root ... --sta ... [--variants alarm gate] [--pace 4] [--skip-power]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gatesim as G  # noqa: E402
import gate_faults as GF  # noqa: E402

REPO = G.REPO
VEC = REPO / "hw" / "asic" / "vectors"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


PACE_OLD = """                B_FEED: begin
                    bfeed_d <= 1'b1;
                    bfed <= bfed + 1'b1;
                    if (bfed == N - 1) bstate <= B_DRAIN; else baddr <= baddr + 1'b1;
                end"""
PACE_NEW = """                B_FEED: begin
                    bpace <= (bpace == PACE - 1) ? 0 : bpace + 1'b1;
                    if (bpace == 0) begin          // one window every PACE cycles (decision P32)
                        bfeed_d <= 1'b1;
                        bfed <= bfed + 1'b1;
                        if (bfed == N - 1) bstate <= B_DRAIN; else baddr <= baddr + 1'b1;
                    end
                end"""


def pace_top(text: str, pace: int) -> str:
    """The generator's self-test controller with one window every `pace` cycles (src/hw/asic.py is not changed)."""
    reps = [(PACE_OLD, PACE_NEW.replace("PACE", str(pace))),
            ("    reg bfeed_d;", "    reg [2:0] bpace;                 // cycles since the last window fed\n    reg bfeed_d;"),
            ("bstate <= B_IDLE; baddr <= 0; bfed <= 0; bseen <= 0; bfeed_d <= 1'b0;",
             "bstate <= B_IDLE; baddr <= 0; bfed <= 0; bseen <= 0; bfeed_d <= 1'b0; bpace <= 0;"),
            ("B_RST: begin bstate <= B_FEED; baddr <= 0; bfed <= 0; bseen <= 0; end",
             "B_RST: begin bstate <= B_FEED; baddr <= 0; bfed <= 0; bseen <= 0; bpace <= 0; end")]
    assert 1 <= pace <= 8
    for a, b in reps:
        assert text.count(a) == 1, a
        text = text.replace(a, b)
    return text


def build_rtl(variant: str, pace: int = 1) -> dict:
    asic = load("seizelut_asic", REPO / "src/hw/asic.py")
    from seizelut.hw.kv260 import _pack
    FA, M = GF.rtl_model()
    d = np.load(VEC / f"rom_{variant}.npz")
    F, A = d["feats"].astype(np.int64), d["art"].astype(np.uint8)
    _, _, _, score = FA.forward(M, F)
    dec = score >= GF.THR
    alm = FA.alarms(dec)
    w = asic.widths()
    fw = sum(w)
    words = _pack(F, A, score, dec.astype(int), alm.astype(int), w, asic.SW)
    width = fw + 2 + asic.SW + 2
    tag = variant if pace == 1 else f"{variant}_p{pace}"
    out = REPO / "hw" / "asic" / "rtl_rom" / tag
    out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(asic.CLASSIFIER_RTL, out / "lutnet_classifier_plain.v")
    asic.write_rom(words, width, out / "seizelut_asic_bist_rom.v")
    # the generator's header names the committed 255-window set; say what this ROM holds
    rom = (out / "seizelut_asic_bist_rom.v").read_text().replace(
        "255 coverage-selected self-test vectors (training windows),",
        f"{len(words)} self-test windows ({str(d['what'])}; scripts/asic/gate_select.py),")
    (out / "seizelut_asic_bist_rom.v").write_text(rom)
    asic.write_top(len(words), fw, width, out / "seizelut_asic_top.v")
    if pace > 1:
        (out / "seizelut_asic_top.v").write_text(pace_top((out / "seizelut_asic_top.v").read_text(), pace))
    info = {"variant": tag, "windows": len(words), "what": str(d["what"]), "cycles_per_window": pace,
            "positive_decisions": int(dec.sum()), "expected_alarms": int(alm.sum()),
            "longest_positive_run": int(max((len(r) for r in "".join("1" if x else "0" for x in dec).split("0")),
                                            default=0)),
            "rom_word_bits": width, "alarm_segments": json.loads(str(d["alarm_segments"]))}
    (out / "build_info.json").write_text(json.dumps(info, indent=1) + "\n")
    return info


def synthesise(variant: str) -> dict:
    sky = G.SKY
    src = REPO / "hw" / "asic" / "rtl_rom" / variant
    work = sky / "out" / f"rom_{variant}"
    work.mkdir(parents=True, exist_ok=True)
    rel = lambda p: str(Path(p).resolve().relative_to(REPO))
    base = (sky / "out" / "synth_run.ys").read_text()        # synth.ys as substituted by run_sky130.py
    lib = rel(G.LIB)
    s = base.replace("../rtl/", rel(src) + "/").replace("pdk/sky130_fd_sc_hd__tt_025C_1v80.lib", lib)
    s = s.replace("out/stat.txt", rel(work / "stat.txt")).replace("out/stat.json", rel(work / "stat.json"))
    s = s.replace("out/seizelut_asic_top.v", rel(work / "netlist.v"))
    (work / "synth.ys").write_text(s)
    subprocess.run(["yowasp-yosys", "-q", "-l", rel(work / "yosys.log"), rel(work / "synth.ys")], cwd=REPO, check=True)
    net = REPO / "results" / "asic" / f"rom_{variant}_sky130.v"
    shutil.copyfile(work / "netlist.v", net)
    st = json.loads((work / "stat.json").read_text())
    mods = {k.lstrip("\\"): {"cells": int(v["num_cells"]), "area_um2": float(v.get("area", 0.0))}
            for k, v in st["modules"].items()}
    top = st["design"]
    cls = mods["lutnet_classifier_plain"]["area_um2"]
    rom = mods["seizelut_asic_bist_rom"]["area_um2"]
    return {"netlist": rel(net), "cells": int(top["num_cells"]), "area_um2": {
        "total": float(top["area"]), "classifier": cls, "rom": rom, "controller": float(top["area"]) - cls - rom}}


def power(variant: str, pdk_root: str, sta: str) -> None:
    PL = load("post_layout", REPO / "scripts/asic/post_layout.py")
    sys.argv = ["post_layout.py", "--design", "rom", "--netlist", str(REPO / f"results/asic/rom_{variant}_sky130.v"),
                "--spef", "none", "--dump-level", "0", "--pdk-root", pdk_root, "--sta", sta,
                "--tag", f"prelayout_rom_{variant}", "--out", str(REPO / f"results/asic/prelayout_rom_{variant}.json")]
    PL.main()


def faults(variant: str) -> dict:
    """The design's own self-test, faults in its classifier (the reference netlist substituted, as for the logic-BIST
    designs), and the coverage of the fault classes found on the training data."""
    J = G.yosys_json(REPO / f"results/asic/rom_{variant}_sky130.v", "seizelut_asic_top",
                     GF.WORK / f"rom_{variant}.json")
    Jr = json.loads((GF.WORK / "rom.json").read_text())
    nl = G.Netlist(J, "seizelut_asic_top", GF.CLS, replace={GF.CLS: Jr["modules"][GF.CLS]})
    fl_ = json.loads((GF.WORK / "faultlist.json").read_text())
    flist, cls_of = [tuple(x) for x in fl_["faults"]], fl_["cls_of"]
    reps = sorted(set(cls_of))
    det, ncyc = GF.self_test(nl, reps, flist, 40000, "")
    fl, cnt, good, nrec, stA = GF.realdata_classes(reps)
    score, dec, alarm, valid = fl.T
    anyr = fl.any(1)
    classes = {"any_output": anyr, "decision": dec, "alarm_only": alarm & ~(score | dec | valid),
               "out_valid": valid, "score": score, "alarm": alarm}
    red = set(json.loads((GF.WORK / "redundant.json").read_text()))
    redm = np.array([r in red for r in reps])
    out = {"cycles_to_done": int(ncyc), "detected": int(det.sum()), "of_collapsed_pct": round(100 * det.mean(), 2),
           "of_testable_pct": round(100 * det.sum() / (~redm).sum(), 2),
           "coverage": {c: {"faults": int(m.sum()), "detected": int((det & m).sum()),
                            "pct": round(100 * (det & m).sum() / max(m.sum(), 1), 2)} for c, m in classes.items()},
           "missed_decision_relevant": int((dec & ~det).sum())}
    i = reps.index(cls_of[flist.index(("_3576_", "Q", 0))])
    out["alarm_flop_stuck_at_0_detected"] = bool(det[i])
    np.save(GF.WORK / f"rom_{variant}_detect.npy", det)
    return out


def energy(variant: str) -> dict:
    SA = load("summarise_asic", REPO / "scripts/asic/summarise_asic.py")
    res = json.loads((REPO / f"results/asic/prelayout_rom_{variant}.json").read_text())
    rows = {c: SA.corner_row(res, c) for c in SA.CORNERS}
    rows.update({f"{p}_37C_interpolated": SA.at_37(res, p) for p in SA.PAIRS})
    r = rows["tt_37C_interpolated"]
    every = SA.hourly(r, 3600)
    return {"check": res["check"].get("all_pass"), "self_test_pass": res["check"].get("self_test"),
            "corners": rows, "tt_37C": {
                "leakage_w": r["leakage_w"], "dynamic_energy_per_decision_j": r["dynamic_energy_per_decision_j"],
                "self_test_dynamic_j": r["self_test_dynamic_j"], "self_test_duration_s": r["self_test_duration_s"],
                "per_decision_with_test_j": r["per_decision_1_per_s_gated_j"] + r["self_test_dynamic_j"],
                "per_hour_test_after_every_decision_j": every, "per_hour_1_test_j": SA.hourly(r, 1),
                "fault_latency_after_every_decision_s": SA.fault_latency_s(1.0, r) if every is not None else None,
                "fault_latency_once_per_hour_s": SA.fault_latency_s(3600.0, r)}}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", nargs="+", default=["alarm", "gate"])
    ap.add_argument("--pdk-root", default=None)
    ap.add_argument("--sta", default="sta")
    ap.add_argument("--skip-power", action="store_true")
    ap.add_argument("--pace", type=int, default=1, help="clock cycles per self-test window (1: back to back)")
    a = ap.parse_args()
    for w in a.variants:
        v = w if a.pace == 1 else f"{w}_p{a.pace}"
        res = {"what": f"SKY130 ROM design with the self-test windows of hw/asic/vectors/rom_{w}.npz (P32, P33); "
                       "post-synthesis, same flow as the committed ROM design"
                       + ("" if a.pace == 1 else f"; self-test feeds one window every {a.pace} cycles")}
        res["rom"] = build_rtl(w, a.pace)
        print(v, json.dumps({k: x for k, x in res["rom"].items() if k != "alarm_segments"}), flush=True)
        res["synthesis"] = synthesise(v)
        print(v, json.dumps(res["synthesis"]), flush=True)
        res["gate_level_faults"] = faults(v)
        print(v, json.dumps(res["gate_level_faults"]), flush=True)
        if not a.skip_power:
            power(v, a.pdk_root, a.sta)
        if (REPO / f"results/asic/prelayout_rom_{v}.json").exists():
            res["energy"] = energy(v)
            print(v, json.dumps(res["energy"]["tt_37C"]), flush=True)
        (REPO / f"results/asic/rom_{v}.json").write_text(json.dumps(res, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
