#!/usr/bin/env python3
"""Power and energy per decision of the SKY130 netlist (decision P14): post-synthesis estimates, not silicon.

Activity comes from gate-level simulation (Icarus Verilog) of the synthesised netlist on training windows; OpenSTA
(`read_vcd`, `report_power`) turns it into internal, switching and leakage power with the typical-corner liberty
(tt, 25 C, 1.8 V). No wire parasitics (the design is not placed and routed), so switching power is underestimated.

Three simulated scenarios, all with a free-running 32.768 kHz clock (a watch crystal). OpenSTA takes the clock's
activity from the clock definition, so every scenario keeps the clock running and the energies are separated by
arithmetic, not by stopping the clock in simulation:
  A  active: a new training window every 4 cycles (one decision takes 4 cycles: load, LUT, output, idle);
     dynamic energy per decision = (P_A - P_leak) x 4 / f.
  B  idle: no window, clock running; clock energy per idle cycle = (P_B - P_leak) / f.
  C  self-test: one run of the 255-vector self-test; energy per self-test = P_C x its duration.
Energy at one decision per second: with the clock gated between decisions E_A + P_leak x 1 s; with a free-running
clock E_A + (P_B - P_leak) x (1 s - 4/f) + P_leak x 1 s.
Timing: worst setup slack against a 32.768 kHz clock, and the minimum clock period without wires.
Needs: iverilog, OpenSTA (`sta`), the netlist and cell models from scripts/asic/run_sky130.py.
Usage:  python scripts/asic/power_sky130.py [--sta /path/to/sta] [--windows 600]
Output: results/asic/power_sky130.json
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKY = REPO / "hw/asic/sky130"
LIB = SKY / "pdk/sky130_fd_sc_hd__tt_025C_1v80.lib"
NET = SKY / "out/seizelut_asic_top.v"
CELLS = SKY / "out/sky130_cells_sim.v"
F_CLK = 32768.0
T_CLK_NS = 1e9 / F_CLK

TB_HEAD = r"""
`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, valid = 0, bist_start = 0;
    reg [386:0] feat = 0; reg [1:0] art = 0;
    wire signed [5:0] score; wire decision, alarm, out_valid, bist_busy, bist_done, bist_pass;
    wire [8:0] bist_errors; wire [7:0] bist_first_err;
    seizelut_asic_top dut (.clk(clk), .rst(rst), .valid_in(valid), .features(feat), .artefact(art),
        .score(score), .decision(decision), .alarm(alarm), .out_valid(out_valid), .bist_start(bist_start),
        .bist_busy(bist_busy), .bist_done(bist_done), .bist_pass(bist_pass), .bist_errors(bist_errors),
        .bist_first_err(bist_first_err));
    real H = HALF;
    task pulse; begin #(H) clk = 1; #(H) clk = 0; end endtask
    reg [388:0] vec [0:NMAX-1];
    integer n, i;
    initial begin
        $readmemh("vectors.hex", vec);
        if (!$value$plusargs("N=%d", n)) n = 0;
        repeat (3) pulse; rst = 0; pulse;
        $dumpfile("act.vcd"); $dumpvars(0, tb.dut);
"""
TB_TAIL = r"""
        $dumpflush; $finish;
    end
endmodule
"""
BODY = {
    # A: per decision 4 clock cycles, then the clock is held low for the rest of the second
    "A": r"""
        for (i = 0; i < n; i = i + 1) begin
            valid = 1; feat = vec[i][386:0]; art = vec[i][388:387];
            pulse; valid = 0; pulse; pulse; pulse;
        end
""",
    # B: free-running clock for 1 s, no window
    "B": r"""
        repeat (32768) pulse;
""",
    # C: one self-test run with the clock running, until done
    "C": r"""
        bist_start = 1; pulse; bist_start = 0;
        while (!bist_done) pulse;
        pulse;
""",
}

STA = """
read_liberty {lib}
read_verilog {net}
link_design seizelut_asic_top
create_clock -name clk -period {period} [get_ports clk]
set_input_delay 0 -clock clk [delete_from_list [all_inputs] [get_ports clk]]
set_output_delay 0 -clock clk [all_outputs]
read_vcd -scope tb/dut {vcd}
report_activity_annotation
report_power
puts "PER_INSTANCE"
report_power -instances [get_cells {{u_cls u_rom}}]
report_checks -path_delay max -digits 4
"""


def run(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True)


def parse_power(txt: str) -> dict:
    out = {}
    for line in txt.splitlines():
        m = re.match(r"\s*(Sequential|Combinational|Clock|Macro|Pad|Total)\s+([-0-9.eE+]+)\s+([-0-9.eE+]+)\s+"
                     r"([-0-9.eE+]+)\s+([-0-9.eE+]+)", line)
        if m:
            out[m.group(1).lower()] = {"internal_w": float(m.group(2)), "switching_w": float(m.group(3)),
                                       "leakage_w": float(m.group(4)), "total_w": float(m.group(5))}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sta", default="sta")
    ap.add_argument("--windows", type=int, default=600)
    a = ap.parse_args()
    spec = importlib.util.spec_from_file_location("verify_asic", REPO / "scripts/asic/verify_asic.py")
    va = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(va)
    words, _ = va.vectors()
    words = words[:a.windows]
    res = {"what": "post-synthesis power estimate (OpenSTA, gate-level activity, no wire parasitics), not silicon",
           "corner": "tt, 25 C, 1.80 V", "clock_hz": F_CLK, "windows": len(words),
           "windows_source": "training recordings " + ", ".join(k for k, _, _ in va.SEGMENTS), "scenarios": {}}
    for sc in ("A", "B", "C"):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "vectors.hex").write_text("\n".join(f"{w:098x}" for w in words) + "\n")
            tb = TB_HEAD.replace("NMAX", str(len(words))).replace("HALF", f"{T_CLK_NS / 2:.3f}") + BODY[sc] + TB_TAIL
            (td / "tb.v").write_text(tb)
            run(["iverilog", "-g2012", "-o", str(td / "sim"), str(td / "tb.v"), str(NET), str(CELLS)])
            run(["vvp", "-n", str(td / "sim"), f"+N={len(words)}"], cwd=td)
            (td / "sta.tcl").write_text(STA.format(lib=LIB, net=NET, period=f"{T_CLK_NS:.3f}", vcd=td / "act.vcd"))
            r = subprocess.run([a.sta, "-no_init", "-no_splash", "-exit", str(td / "sta.tcl")],
                               capture_output=True, text=True)
            txt = r.stdout + r.stderr
            # simulated time span (first and last VCD timestamps), in seconds
            ts = [int(x[1:]) for x in re.findall(r"^#\d+", (td / "act.vcd").read_text(), re.M)]
            span_s = (max(ts) - min(ts)) * 1e-12 if ts else 0.0     # VCD timescale 1 ps (from `timescale 1ns/1ps)
            p = parse_power(txt.split("PER_INSTANCE")[0])
            inst = {}
            for line in txt.split("PER_INSTANCE")[-1].splitlines():
                m = re.match(r"\s*([-0-9.eE+]+)\s+([-0-9.eE+]+)\s+([-0-9.eE+]+)\s+([-0-9.eE+]+)\s+(u_\w+)", line)
                if m:
                    inst[m.group(5)] = {"internal_w": float(m.group(1)), "switching_w": float(m.group(2)),
                                        "leakage_w": float(m.group(3)), "total_w": float(m.group(4))}
            slack = re.findall(r"([-0-9.]+)\s+slack \((MET|VIOLATED)\)", txt)
            res["scenarios"][sc] = {"power": p, "per_instance": inst, "per_instance_raw": txt.split("PER_INSTANCE")[-1].strip().splitlines()[:8], "span_s": span_s, "sta_slack_ns": float(slack[0][0]) if slack else None,
                                    "activity_annotation": [l.strip() for l in txt.splitlines()
                                                            if re.search(r"annotat|vcd|default|clock", l, re.I)][:10]}
    A, B, C = (res["scenarios"][k] for k in "ABC")
    leak = A["power"]["total"]["leakage_w"]
    e_dec = (A["power"]["total"]["total_w"] - leak) * 4.0 / F_CLK
    e_idle_cycle = (B["power"]["total"]["total_w"] - B["power"]["total"]["leakage_w"]) / F_CLK
    res["energy"] = {
        "dynamic_energy_per_decision_j": e_dec,
        "leakage_w": leak,
        "idle_clock_energy_per_cycle_j": e_idle_cycle,
        "per_decision_at_1_per_s_clock_gated_j": e_dec + leak * 1.0,
        "per_decision_at_1_per_s_free_running_clock_j": e_dec + e_idle_cycle * (F_CLK - 4.0) + leak * 1.0,
        "self_test_energy_j": C["power"]["total"]["total_w"] * C["span_s"],
        "self_test_duration_s": C["span_s"],
        "critical_path_ns_no_wires": T_CLK_NS - A["sta_slack_ns"] if A["sta_slack_ns"] is not None else None,
    }
    outp = REPO / "results/asic/power_sky130.json"
    outp.write_text(json.dumps(res, indent=1))
    print(json.dumps(res["energy"], indent=1))
    for k, v in res["scenarios"].items():
        print(k, json.dumps(v["power"].get("total")), "span", v["span_s"], "slack", v["sta_slack_ns"])


if __name__ == "__main__":
    main()
