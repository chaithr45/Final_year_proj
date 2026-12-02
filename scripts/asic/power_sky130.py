#!/usr/bin/env python3
"""Power and energy per decision of the SKY130 netlist at several process and temperature corners (decisions P14, P23).
Post-synthesis estimates, not silicon.

Activity comes from gate-level simulation (Icarus Verilog) of the synthesised netlist on training windows; OpenSTA
(`read_vcd`, `report_power`) turns it into internal, switching and leakage power with the liberty file of each
corner. No wire parasitics (not placed and routed), so switching power is underestimated. The same activity files are
used for every corner (the logic does not change; only the cells' energies and leakage do).

Three simulated scenarios with a free-running 32.768 kHz clock (a watch crystal). OpenSTA takes the clock's activity
from the clock definition, so every scenario keeps the clock running and the energies are separated by arithmetic:
  A  active: a new training window every 4 cycles (one decision takes 4 cycles: load, LUT, output, idle);
     dynamic energy per decision = (P_A - P_leak) x 4 / f.
  B  idle: no window, clock running; clock energy per idle cycle = (P_B - P_leak) / f.
  C  self-test: one run of the 255-vector self-test; energy per self-test = P_C x its duration.
Energy at one decision per second: with the clock gated between decisions E_A + P_leak x 1 s; with a free-running
clock E_A + (P_B - P_leak) x (1 s - 4/f) + P_leak x 1 s.

Corners: the synthesis liberty (OpenROAD-flow-scripts tt 25 C 1.80 V) and six liberty files of the open_pdks version
used by the IIC-OSIC-TOOLS container (tt 25 C and 100 C at 1.80 V; ss -40 C and 100 C at 1.60 V; ff -40 C and 100 C
at 1.95 V). No corner is characterised at 37 C; scripts/asic/summarise_asic.py interpolates there.
Needs: iverilog, OpenSTA, the netlist and cell models from scripts/asic/run_sky130.py, the liberty files from
scripts/asic/fetch_sky130.sh.
Usage:  python scripts/asic/power_sky130.py --sta /path/to/sta [--windows 600]
Output: results/asic/power_sky130.json
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKY = REPO / "hw/asic/sky130"
OUT = SKY / "out"
NET = OUT / "seizelut_asic_top.v"
CELLS = OUT / "sky130_cells_sim.v"
F_CLK = 32768.0
T_CLK_NS = 1e9 / F_CLK
LIBS = {
    "tt_025C_1v80_synthesis": SKY / "pdk/sky130_fd_sc_hd__tt_025C_1v80.lib",
    "tt_025C_1v80": SKY / "pdk/corners/sky130_fd_sc_hd__tt_025C_1v80.lib",
    "tt_100C_1v80": SKY / "pdk/corners/sky130_fd_sc_hd__tt_100C_1v80.lib",
    "ss_n40C_1v60": SKY / "pdk/corners/sky130_fd_sc_hd__ss_n40C_1v60.lib",
    "ss_100C_1v60": SKY / "pdk/corners/sky130_fd_sc_hd__ss_100C_1v60.lib",
    "ff_n40C_1v95": SKY / "pdk/corners/sky130_fd_sc_hd__ff_n40C_1v95.lib",
    "ff_100C_1v95": SKY / "pdk/corners/sky130_fd_sc_hd__ff_100C_1v95.lib",
}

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
    "A": r"""
        for (i = 0; i < n; i = i + 1) begin
            valid = 1; feat = vec[i][386:0]; art = vec[i][388:387];
            pulse; valid = 0; pulse; pulse; pulse;
        end
""",
    "B": r"""
        repeat (32768) pulse;
""",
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


def parse_instances(txt: str) -> dict:
    inst = {}
    for line in txt.splitlines():
        m = re.match(r"\s*([-0-9.eE+]+)\s+([-0-9.eE+]+)\s+([-0-9.eE+]+)\s+([-0-9.eE+]+)\s+(u_\w+)", line)
        if m:
            inst[m.group(5)] = {"internal_w": float(m.group(1)), "switching_w": float(m.group(2)),
                                "leakage_w": float(m.group(3)), "total_w": float(m.group(4))}
    return inst


def simulate(words: list[int]) -> dict:
    """Gate-level simulations of the three scenarios; returns {scenario: (vcd path, simulated span in s)}."""
    vdir = OUT / "vcd"
    vdir.mkdir(parents=True, exist_ok=True)
    (vdir / "vectors.hex").write_text("\n".join(f"{w:098x}" for w in words) + "\n")
    res = {}
    for sc in ("A", "B", "C"):
        d = vdir / sc
        d.mkdir(exist_ok=True)
        (d / "vectors.hex").write_text((vdir / "vectors.hex").read_text())
        tb = TB_HEAD.replace("NMAX", str(len(words))).replace("HALF", f"{T_CLK_NS / 2:.3f}") + BODY[sc] + TB_TAIL
        (d / "tb.v").write_text(tb)
        run(["iverilog", "-g2012", "-o", str(d / "sim"), str(d / "tb.v"), str(NET), str(CELLS)])
        run(["vvp", "-n", str(d / "sim"), f"+N={len(words)}"], cwd=d)
        ts = [int(x[1:]) for x in re.findall(r"^#\d+", (d / "act.vcd").read_text(), re.M)]
        res[sc] = (d / "act.vcd", (max(ts) - min(ts)) * 1e-12)     # `timescale 1ns/1ps: VCD time unit 1 ps
    return res


def analyse(sta: str, lib: Path, vcds: dict) -> dict:
    out = {}
    for sc, (vcd, span) in vcds.items():
        tcl = vcd.parent / f"sta_{lib.stem}.tcl"
        tcl.write_text(STA.format(lib=lib, net=NET, period=f"{T_CLK_NS:.3f}", vcd=vcd))
        r = subprocess.run([sta, "-no_init", "-no_splash", "-exit", str(tcl)], capture_output=True, text=True)
        txt = r.stdout + r.stderr
        head, _, tail = txt.partition("PER_INSTANCE")
        slack = re.findall(r"([-0-9.]+)\s+slack \((MET|VIOLATED)\)", txt)
        ann = re.search(r"vcd\s+(\d+)", head)
        unann = re.search(r"unannotated\s+(\d+)", head)
        out[sc] = {"power": parse_power(head), "per_instance": parse_instances(tail), "span_s": span,
                   "sta_slack_ns": float(slack[0][0]) if slack else None,
                   "pins_annotated": int(ann.group(1)) if ann else None,
                   "pins_unannotated": int(unann.group(1)) if unann else None}
    A, B, C = (out[k] for k in "ABC")
    leak = A["power"]["total"]["leakage_w"]
    e_dec = (A["power"]["total"]["total_w"] - leak) * 4.0 / F_CLK
    e_idle_cycle = (B["power"]["total"]["total_w"] - B["power"]["total"]["leakage_w"]) / F_CLK
    lc = A["per_instance"]["u_cls"]["leakage_w"]
    lr = A["per_instance"]["u_rom"]["leakage_w"]
    e_cls = (A["per_instance"]["u_cls"]["total_w"] - lc) * 4.0 / F_CLK
    return {"scenarios": out, "energy": {
        "dynamic_energy_per_decision_j": e_dec,
        "leakage_w": leak, "leakage_classifier_w": lc, "leakage_self_test_rom_w": lr,
        "leakage_controller_w": leak - lc - lr,
        "idle_clock_energy_per_cycle_j": e_idle_cycle,
        "per_decision_at_1_per_s_clock_gated_j": e_dec + leak,
        "per_decision_at_1_per_s_clock_gated_classifier_only_j": e_cls + lc,
        "per_decision_at_1_per_s_free_running_clock_j": e_dec + e_idle_cycle * (F_CLK - 4.0) + leak,
        "self_test_energy_j": C["power"]["total"]["total_w"] * C["span_s"],
        "self_test_duration_s": C["span_s"],
        "critical_path_ns_no_wires": T_CLK_NS - A["sta_slack_ns"] if A["sta_slack_ns"] is not None else None}}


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
    vcds = simulate(words)
    res = {"what": "post-synthesis power estimate (OpenSTA, gate-level activity, no wire parasitics), not silicon",
           "clock_hz": F_CLK, "windows": len(words),
           "windows_source": "training recordings " + ", ".join(k for k, _, _ in va.SEGMENTS),
           "liberty_sources": {"tt_025C_1v80_synthesis": "OpenROAD-flow-scripts " + (SKY / "pdk/ORFS_COMMIT").read_text().strip(),
                               "others": (SKY / "pdk/corners/SOURCE").read_text().strip()},
           "corners": {}}
    for name, lib in LIBS.items():
        res["corners"][name] = analyse(a.sta, lib, vcds)
        e = res["corners"][name]["energy"]
        print(f"{name:24s} leak {e['leakage_w'] * 1e9:8.3f} nW  dyn/decision {e['dynamic_energy_per_decision_j'] * 1e12:8.2f} pJ"
              f"  per decision (gated) {e['per_decision_at_1_per_s_clock_gated_j'] * 1e9:8.3f} nJ"
              f"  self-test {e['self_test_energy_j'] * 1e9:7.3f} nJ  crit {e['critical_path_ns_no_wires']:.1f} ns", flush=True)
    (REPO / "results/asic/power_sky130.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
