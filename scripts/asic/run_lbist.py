#!/usr/bin/env python3
"""Logic BIST against the stored ROM in SKY130 (decision P22): verification, synthesis, leakage and self-test energy.

For each configuration of src/hw/asic_lfsr.py:
  1. RTL simulation: the self-test passes and the signature equals the Python golden signature;
  2. fault injection in the RTL: copies of the classifier with one truth-table bit flipped; the self-test must fail
     for a fault detected by the generated vectors and, in mixed mode, for a fault that only the stored windows catch;
  3. Yosys synthesis with the same flow and do-not-use list as scripts/asic/run_sky130.py;
  4. gate-level simulation of one self-test (passes; activity for power), OpenSTA leakage and self-test energy at the
     synthesis corner (tt, 25 C, 1.80 V), 32.768 kHz clock.
Training data only (the stored windows are coverage-selected training windows).
Usage:  python scripts/asic/run_lbist.py --sta /path/to/sta [--only <configuration> ...] [--out <json>]
Output: results/asic/lbist_sky130.json
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
SKY = REPO / "hw/asic/sky130"
LIB = SKY / "pdk/sky130_fd_sc_hd__tt_025C_1v80.lib"
F_CLK = 32768.0
T_CLK_NS = 1e9 / F_CLK


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


TB = r"""
`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, bist_start = 0;
    wire signed [5:0] score; wire decision, alarm, out_valid, bist_busy, bist_done, bist_pass; wire [15:0] sig;
    seizelut_asic_lbist_top dut (.clk(clk), .rst(rst), .valid_in(1'b0), .features(387'd0), .artefact(2'b00),
        .score(score), .decision(decision), .alarm(alarm), .out_valid(out_valid), .bist_start(bist_start),
        .bist_busy(bist_busy), .bist_done(bist_done), .bist_pass(bist_pass), .bist_signature(sig));
    real H = HALF;
    task pulse; begin #(H) clk = 1; #(H) clk = 0; end endtask
    integer cyc, fo;
    initial begin
        fo = $fopen("out.txt", "w");
        repeat (3) pulse; rst = 0; pulse;
        if (DUMP) begin $dumpfile("act.vcd"); $dumpvars(0, tb.dut); end
        bist_start = 1; pulse; bist_start = 0; cyc = 1;
        while (!bist_done) begin pulse; cyc = cyc + 1; end
        pulse;
        $fwrite(fo, "%0d %h %0d\n", bist_pass, sig, cyc);
        $fclose(fo); $finish;
    end
endmodule
"""

STA = """
read_liberty {lib}
read_verilog {net}
link_design seizelut_asic_lbist_top
create_clock -name clk -period {period} [get_ports clk]
{vcd}
report_power
"""


def simulate(srcs, dump=False):
    """One self-test run. With dump=True the activity file stays in its own temporary directory (no copy: the 32k
    configuration writes about 1 GB); the caller removes that directory."""
    td = Path(tempfile.mkdtemp())
    try:
        (td / "tb.v").write_text(TB.replace("HALF", f"{T_CLK_NS / 2:.3f}").replace("DUMP", "1" if dump else "0"))
        subprocess.run(["iverilog", "-g2012", "-o", str(td / "sim"), str(td / "tb.v")] + [str(s) for s in srcs],
                       check=True, capture_output=True)
        subprocess.run(["vvp", "-n", str(td / "sim")], cwd=td, check=True, capture_output=True)
        p, sig, cyc = (td / "out.txt").read_text().split()
    except BaseException:
        shutil.rmtree(td, ignore_errors=True)
        raise
    if not dump:
        shutil.rmtree(td, ignore_errors=True)
        return int(p), sig, int(cyc), None
    return int(p), sig, int(cyc), td / "act.vcd"


def mutate(src: Path, dst: Path, lut: int, addr: int) -> None:
    s = src.read_text()
    m = re.search(rf"localparam \[63:0\] T0_{lut} = 64'h([0-9a-f]+);", s)
    v = int(m.group(1), 16) ^ (1 << addr)
    dst.write_text(s.replace(m.group(0), f"localparam [63:0] T0_{lut} = 64'h{v:016x};"))


def total_power(txt):
    m = re.search(r"Total\s+([-0-9.eE+]+)\s+([-0-9.eE+]+)\s+([-0-9.eE+]+)\s+([-0-9.eE+]+)", txt)
    return {"internal_w": float(m.group(1)), "switching_w": float(m.group(2)), "leakage_w": float(m.group(3)),
            "total_w": float(m.group(4))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sta", default="sta")
    ap.add_argument("--only", nargs="*", default=None, help="configurations to run (default: all)")
    ap.add_argument("--out", default=None, help="output JSON (default: results/asic/lbist_sky130.json)")
    a = ap.parse_args()
    lf = load("asic_lfsr", REPO / "src/hw/asic_lfsr.py")
    bg = load("bist_generators", REPO / "scripts/asic/bist_generators.py")
    rs = load("run_sky130", REPO / "scripts/asic/run_sky130.py")
    infos = lf.build_all()
    M = bg.load_model()
    faults = bg.fault_list()
    res_path = Path(a.out) if a.out else REPO / "results/asic/lbist_sky130.json"
    out = {"what": "logic BIST (on-chip vectors) against the stored ROM; post-synthesis SKY130 estimates, tt 25 C 1.80 V",
           "configs": {}}
    if res_path.exists():                                   # resume: keep configurations already finished
        out["configs"] = {k: v for k, v in json.loads(res_path.read_text()).get("configs", {}).items()
                          if v.get("info") == infos.get(k)}
    for name, info in infos.items():
        if a.only is not None and name not in a.only:
            continue
        if name in out["configs"]:
            print(name, "done earlier, kept", flush=True)
            continue
        d = REPO / "hw/asic/rtl_lbist" / name
        srcs = [d / "seizelut_asic_lbist_top.v", d / "lutnet_classifier_plain.v"]
        ok, sig, cyc, _ = simulate(srcs)
        r = {"info": info, "rtl": {"pass": ok, "signature": sig, "golden": info["golden_signature"], "cycles": cyc}}
        # fault injection: a fault caught by the generated vectors, and (mixed mode) one only the stored windows catch
        n = info["generated_vectors"]
        Fg = bg.generate(M, "G2", n)
        det_gen = bg.detected_faults(M, Fg, faults, [n])[n]
        cases = []
        tt_idx = [i for i, f in enumerate(faults) if f[0] == "tt"]
        caught = next(i for i in tt_idx if det_gen[i])
        cases.append(("caught_by_generated_vectors", faults[caught]))
        if info["stored_windows"]:
            only_top = next((i for i in tt_idx if not det_gen[i]), None)
            if only_top is not None:
                cases.append(("caught_only_by_stored_windows", faults[only_top]))
        r["fault_injection"] = []
        with tempfile.TemporaryDirectory() as td:
            for label, (_, j, addr) in cases:
                mut = Path(td) / "lutnet_classifier_plain.v"
                mutate(d / "lutnet_classifier_plain.v", mut, j, addr)
                okm, sigm, _, _ = simulate([srcs[0], mut])
                r["fault_injection"].append({"case": label, "lut": j, "address": addr, "bist_pass": okm,
                                             "signature": sigm, "detected": okm == 0})
        # synthesis (same script as the ROM version, other top)
        outd = SKY / "out" / f"lbist_{name}"
        outd.mkdir(parents=True, exist_ok=True)
        du = " ".join(f"-dont_use {c}" for c in rs.DONT_USE)
        rel = lambda p: str(Path(p).relative_to(REPO))          # Yosys (WebAssembly) opens paths relative to cwd only
        ys = (f"read_verilog -sv {rel(srcs[0])} {rel(srcs[1])}\nhierarchy -check -top seizelut_asic_lbist_top\n"
              f"synth -top seizelut_asic_lbist_top\ndfflibmap -liberty {rel(LIB)} {du}\nabc -liberty {rel(LIB)} {du}\n"
              f"opt_clean\nhilomap -hicell sky130_fd_sc_hd__conb_1 HI -locell sky130_fd_sc_hd__conb_1 LO\nsetundef -zero\n"
              f"opt_clean -purge\ntee -q -o {rel(outd)}/stat.json stat -json -liberty {rel(LIB)}\n"
              f"write_verilog -noattr -noexpr -nohex -nodec {rel(outd)}/netlist.v\n")
        (outd / "synth.ys").write_text(ys)
        subprocess.run(["yowasp-yosys", "-q", "-l", rel(outd / "yosys.log"), rel(outd / "synth.ys")], cwd=REPO, check=True)
        st = json.loads((outd / "stat.json").read_text())
        mods = {k.lstrip("\\"): {"cells": int(v["num_cells"]), "area_um2": float(v.get("area", 0.0))}
                for k, v in st["modules"].items()}
        r["area"] = {"total_um2": float(st["design"]["area"]), "cells": int(st["design"]["num_cells"]),
                     "classifier_um2": mods["lutnet_classifier_plain"]["area_um2"],
                     "self_test_logic_um2": float(st["design"]["area"]) - mods["lutnet_classifier_plain"]["area_um2"]}
        # gate-level self-test (must pass) with activity, then power
        okg, sigg, cycg, vcd = simulate([outd / "netlist.v", SKY / "out/sky130_cells_sim.v"], dump=True)
        r["gate"] = {"pass": okg, "signature": sigg, "cycles": cycg}
        for tag, vcdcmd in (("leakage_only", ""), ("self_test", f"read_vcd -scope tb/dut {vcd}")):
            tcl = outd / f"sta_{tag}.tcl"
            tcl.write_text(STA.format(lib=LIB, net=outd / "netlist.v", period=f"{T_CLK_NS:.3f}", vcd=vcdcmd))
            txt = subprocess.run([a.sta, "-no_init", "-no_splash", "-exit", str(tcl)], capture_output=True, text=True).stdout
            r[tag] = total_power(txt)
        span = cycg / F_CLK
        r["self_test_energy_j"] = r["self_test"]["total_w"] * span
        r["self_test_duration_s_at_32768_hz"] = span
        shutil.rmtree(vcd.parent, ignore_errors=True)
        out["configs"][name] = r
        res_path.write_text(json.dumps(out, indent=1))
        print(name, json.dumps({"rtl_pass": ok, "sig_ok": sig == info["golden_signature"],
                                "faults_detected": [c["detected"] for c in r["fault_injection"]],
                                "gate_pass": okg, "area_um2": round(r["area"]["total_um2"]),
                                "self_test_logic_um2": round(r["area"]["self_test_logic_um2"]),
                                "leak_nw": r["leakage_only"]["leakage_w"] * 1e9,
                                "self_test_nj": r["self_test_energy_j"] * 1e9, "cycles": cycg}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
