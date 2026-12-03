#!/usr/bin/env python3
"""Independent check of scripts/asic/gate_faults.py: inject sampled stuck-at faults by editing the netlist text and run
each design's self-test in Icarus Verilog with the PDK's own cell models (FUNCTIONAL, UNIT_DELAY=#1).

An input-pin fault replaces the pin's connection by a constant; an output-pin fault disconnects the pin and drives its
net with the constant. Only the classifier module is edited. The outcome (self-test passes or not) must equal the
gate-level simulator's for every sampled fault.
Usage: python scripts/asic/gate_faults_xcheck.py --pdk-root <dir with sky130A> [--rom 120] [--lbist4k 24] [--jobs 4]
Output: results/asic/gate_faults_xcheck.json
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
WORK = REPO / "hw/asic/sky130/out/gate_faults"
ROM_NETLIST = REPO / "results/asic/seizelut_asic_top_sky130.v"
LBIST4K = REPO / "hw/asic/sky130/out/lbist_g2_4096_topup/netlist.v"
CLS = "lutnet_classifier_plain"

TB = r"""
`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, valid = 0, bist_start = 0;
    reg [386:0] feat = 0; reg [1:0] art = 0;
    wire signed [5:0] score; wire decision, alarm, out_valid, bist_busy, bist_done, bist_pass;
    TOP dut (.clk(clk), .rst(rst), .valid_in(valid), .features(feat), .artefact(art), .score(score),
        .decision(decision), .alarm(alarm), .out_valid(out_valid), .bist_start(bist_start), .bist_busy(bist_busy),
        .bist_done(bist_done), .bist_pass(bist_pass));
    task pulse; begin #50 clk = 1; #50 clk = 0; end endtask
    integer c;
    initial begin
        repeat (3) pulse; rst = 0; bist_start = 1; pulse; bist_start = 0;
        for (c = 0; c < NCYC; c = c + 1) pulse;
        $display("RESULT done=%b pass=%b", bist_done, bist_pass);
        $finish;
    end
endmodule
"""


def module_span(s: str, name: str):
    m = re.search(r"\nmodule " + name + r"\(.*?\nendmodule\n", s, re.S)
    return m.start(), m.end()


def inject(netlist_text: str, inst: str, pin: str, v: int, out_pin: bool) -> str:
    a, b = module_span(netlist_text, CLS)
    mod = netlist_text[a:b]
    m = re.search(r"\n  (sky130_fd_sc_hd__\w+) " + re.escape(inst) + r" \((.*?)\n  \);", mod, re.S)
    assert m, inst
    body = m.group(2)
    pm = re.search(r"\." + pin + r"\(([^()]*)\)", body)
    assert pm, (inst, pin)
    expr = pm.group(1)
    if out_pin:
        nb = body[:pm.start()] + f".{pin}(fault_dangle)" + body[pm.end():]
        extra = f"\n  wire fault_dangle;\n  assign {expr} = 1'b{v};\n"
    else:
        nb = body[:pm.start()] + f".{pin}(1'b{v})" + body[pm.end():]
        extra = ""
    mod2 = mod[:m.start(2)] + nb + mod[m.end(2):]
    if extra:
        k = mod2.rindex("endmodule")
        mod2 = mod2[:k] + extra + mod2[k:]
    return netlist_text[:a] + mod2 + netlist_text[b:]


def run_one(args):
    text, top, ncyc, models = args
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "n.v").write_text(text)
        (td / "tb.v").write_text(TB.replace("TOP", top).replace("NCYC", str(ncyc)))
        subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-DUNIT_DELAY=#1", "-o", str(td / "sim"),
                        str(td / "tb.v"), str(td / "n.v")] + models, check=True, capture_output=True)
        r = subprocess.run(["vvp", "-n", str(td / "sim")], capture_output=True, text=True, check=True).stdout
        m = re.search(r"RESULT done=(\S) pass=(\S)", r)
        return m.group(1) == "1" and m.group(2) == "1"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdk-root", required=True)
    ap.add_argument("--rom", type=int, default=120)
    ap.add_argument("--lbist4k", type=int, default=24)
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    vdir = Path(a.pdk_root) / "sky130A/libs.ref/sky130_fd_sc_hd/verilog"
    models = [str(vdir / "primitives.v"), str(vdir / "sky130_fd_sc_hd.v")]
    fl = json.loads((WORK / "faultlist.json").read_text())
    faults = [tuple(x) for x in fl["faults"]]
    D = np.load(WORK / "selftest_detect.npz")
    reps = D["reps"].tolist()
    outpins = {"Y", "X", "Q", "HI", "LO", "COUT", "SUM"}
    rng = np.random.default_rng(2026)
    res = {"what": "netlist-text fault injection, Icarus Verilog with the PDK cell models, design's own self-test",
           "designs": {}}
    rom_text = ROM_NETLIST.read_text()
    a0, b0 = module_span(rom_text, CLS)
    ref_mod = rom_text[a0:b0]
    l4 = LBIST4K.read_text()
    a1, b1 = module_span(l4, CLS)
    l4_ref = l4[:a1] + ref_mod + l4[b1:]          # the logic-BIST design with the reference classifier netlist
    for name, text, top, ncyc, k in (("rom", rom_text, "seizelut_asic_top", 300, a.rom),
                                     ("lbist_4k", l4_ref, "seizelut_asic_lbist_top", 4160, a.lbist4k)):
        det = D[name]
        idx_det, idx_und = np.nonzero(det)[0], np.nonzero(~det)[0]
        pick = np.concatenate([rng.choice(idx_det, k // 2, replace=False), rng.choice(idx_und, k - k // 2, replace=False)])
        jobs = [(text, top, ncyc, models)]          # fault-free first
        for i in pick:
            inst, pin, v = faults[reps[i]]
            jobs.append((inject(text, inst, pin, v, pin in outpins), top, ncyc, models))
        with ThreadPoolExecutor(a.jobs) as ex:
            passed = list(ex.map(run_one, jobs))
        assert passed[0], f"{name}: fault-free self-test fails in Icarus"
        icarus_det = [not p for p in passed[1:]]
        sim_det = [bool(det[i]) for i in pick]
        agree = sum(x == y for x, y in zip(icarus_det, sim_det))
        res["designs"][name] = {"sampled_faults": int(len(pick)), "agree": int(agree),
                                "detected_by_icarus": int(sum(icarus_det)), "detected_by_gatesim": int(sum(sim_det)),
                                "disagreements": [faults[reps[i]] for i, x, y in zip(pick, icarus_det, sim_det)
                                                  if x != y]}
        print(name, res["designs"][name])
    (REPO / "results/asic/gate_faults_xcheck.json").write_text(json.dumps(res, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
