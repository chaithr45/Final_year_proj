#!/usr/bin/env python3
"""Post-layout checks and power of the SKY130 designs placed and routed by LibreLane (decision P20).

Runs inside the IIC-OSIC-TOOLS container (iverilog, OpenSTA `sta` or `openroad`, numpy, $PDK_ROOT) after
hw/asic/pnr/run_pnr.sh. For one design (classifier, rom or lbist) it reads the final views of the LibreLane run and
  1. checks the final netlist bit for bit: Icarus Verilog with the PDK's own cell models (FUNCTIONAL, UNIT_DELAY=#1)
     runs the self-test (must pass) and then the 3,822 committed training windows
     (hw/asic/vectors/train_windows.npz); every score, decision and alarm must equal the reference;
  2. simulates the same netlist at 32.768 kHz for three activity scenarios (A: a new window every 4 cycles,
     B: idle clock, C: one self-test) and dumps the activity;
  3. runs OpenSTA with the extracted wire parasitics (nominal SPEF) at six liberty corners: leakage, dynamic energy
     per decision, self-test energy, minimum clock period (register to register), and a leakage split by block
     (classifier, self-test, rest) where the instance names allow it;
  4. copies the LibreLane sign-off metrics (area, cells, DRC, LVS, antenna, timing at the flow's 9 corners).
Same arithmetic as scripts/asic/power_sky130.py (pre-layout), now with wires and the clock tree. Estimates, not silicon.

Usage (repository root, inside the container):
    python3 scripts/asic/post_layout.py --design rom
    python3 scripts/asic/post_layout.py --design rom --netlist N.v [--spef F.spef] [--metrics M.json]  (other views)
Output: results/asic/pnr/<design>.json
"""
from __future__ import annotations

import argparse
import gzip
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PNR = REPO / "hw/asic/pnr"
F_CLK = 32768.0
T_CLK_NS = 1e9 / F_CLK
CORNERS = ["tt_025C_1v80", "tt_100C_1v80", "ss_n40C_1v60", "ss_100C_1v60", "ff_n40C_1v95", "ff_100C_1v95"]
RUN_TAG = "seizelut"

DESIGNS = {
    "classifier": {"top": "lutnet_classifier_plain", "bist": None},
    "rom": {"top": "seizelut_asic_top", "bist": "rom"},
    "lbist": {"top": "seizelut_asic_lbist_top", "bist": "lbist"},
}

TB = r"""
`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, valid = 0, bist_start = 0;
    reg [386:0] feat = 0; reg [1:0] art = 0;
    wire signed [5:0] score; wire decision, alarm, out_valid;
    wire bist_busy, bist_done, bist_pass; wire [8:0] bist_errors; wire [7:0] bist_first_err; wire [15:0] bist_signature;
    TOP dut (.clk(clk), .rst(rst), .valid_in(valid), .features(feat), .artefact(art), .score(score),
        .decision(decision), .alarm(alarm), .out_valid(out_valid)PORTS);
    real H = HALF;
    task pulse; begin #(H) clk = 1; #(H) clk = 0; end endtask
    reg [388:0] vec [0:NMAX-1];
    integer n, i, fo, cyc;
    wire busy = BUSY;
    initial begin
        $readmemh("vectors.hex", vec);
        if (!$value$plusargs("N=%d", n)) n = 0;
        fo = $fopen("out.txt", "w");
        repeat (3) pulse; rst = 0; pulse;
BODY
        $fclose(fo); $finish;
    end
    always @(posedge clk) if (MONITOR && out_valid && !busy && !rst) $fwrite(fo, "%0d %0d %0d\n", score, decision, alarm);
endmodule
"""
PORTS = {
    None: "",
    "rom": ", .bist_start(bist_start), .bist_busy(bist_busy), .bist_done(bist_done), .bist_pass(bist_pass),"
           " .bist_errors(bist_errors), .bist_first_err(bist_first_err)",
    "lbist": ", .bist_start(bist_start), .bist_busy(bist_busy), .bist_done(bist_done), .bist_pass(bist_pass),"
             " .bist_signature(bist_signature)",
}
SELF_TEST = r"""
        bist_start = 1; pulse; bist_start = 0; cyc = 1;
        while (!bist_done) begin pulse; cyc = cyc + 1; end
        pulse;
"""
CHECK_BODY = {   # self-test result line, reset, then all windows back to back
    None: "",
    "rom": SELF_TEST + '        $fwrite(fo, "BIST %0d %0d %0d %0d\\n", bist_pass, bist_errors, bist_first_err, cyc);\n'
                       "        rst = 1; pulse; rst = 0; pulse;\n",
    "lbist": SELF_TEST + '        $fwrite(fo, "BIST %0d %h 0 %0d\\n", bist_pass, bist_signature, cyc);\n'
                         "        rst = 1; pulse; rst = 0; pulse;\n",
}
STREAM = r"""
        for (i = 0; i < n; i = i + 1) begin valid = 1; feat = vec[i][386:0]; art = vec[i][388:387]; pulse; end
        valid = 0; repeat (8) pulse;
"""
DUMP = '        $dumpfile("act.vcd"); $dumpvars(LEVEL, tb.dut);\n'
SCENARIO = {
    "A": r"""
        for (i = 0; i < n; i = i + 1) begin
            valid = 1; feat = vec[i][386:0]; art = vec[i][388:387]; pulse; valid = 0; pulse; pulse; pulse;
        end
""",
    "B": "        repeat (32768) pulse;\n",
    "C": SELF_TEST,
}

STA = """
read_liberty {lib}
read_verilog {net}
link_design {top}
create_clock -name clk -period {period} [get_ports clk]
set_input_delay 0 -clock clk [delete_from_list [all_inputs] [get_ports clk]]
set_output_delay 0 -clock clk [all_outputs]
{spef}
read_vcd -scope tb/dut {vcd}
report_activity_annotation
report_power -digits 6
puts "REG2REG"
report_checks -path_delay max -from [all_registers -clock_pins] -to [all_registers -data_pins] -digits 4
puts "PER_INSTANCE"
{instances}
"""


def run(cmd, cwd=None):
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"command failed ({r.returncode}): {' '.join(map(str, cmd))}\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
    return r


def load_vectors():
    spec = importlib.util.spec_from_file_location("verify_asic", REPO / "scripts/asic/verify_asic.py")
    va = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(va)
    if not va.VECTORS_NPZ.exists():
        sys.exit(f"missing {va.VECTORS_NPZ.relative_to(REPO)} (committed training windows)")
    words, ref = va.vectors()
    return words, ref, va


def pdk_paths(pdk_root: Path, pdk: str) -> dict:
    base = pdk_root / pdk / "libs.ref/sky130_fd_sc_hd"
    p = {"primitives": base / "verilog/primitives.v", "cells": base / "verilog/sky130_fd_sc_hd.v", "lib": base / "lib"}
    for k in ("primitives", "cells"):
        if not p[k].exists():
            sys.exit(f"PDK cell model not found: {p[k]} (set PDK_ROOT, e.g. /foss/pdks, and run sak-pdk sky130A)")
    return p


def liberty(libdir: Path, corner: str, tmp: Path) -> Path:
    """The corner's liberty file; IIC-OSIC-TOOLS 2026.11 ships only .lib.gz, so decompress once into tmp."""
    plain = libdir / f"sky130_fd_sc_hd__{corner}.lib"
    if plain.exists():
        return plain
    gz = Path(str(plain) + ".gz")
    if not gz.exists():
        sys.exit(f"liberty file not found: {plain}(.gz)")
    out = tmp / plain.name
    if not out.exists():
        with gzip.open(gz, "rb") as fi, open(out, "wb") as fo:
            shutil.copyfileobj(fi, fo)
    return out


def final_views(design: str) -> dict:
    top = DESIGNS[design]["top"]
    fin = PNR / "designs" / design / "runs" / RUN_TAG / "final"
    v = {"final": fin, "netlist": fin / "nl" / f"{top}.nl.v", "spef": fin / "spef" / "nom" / f"{top}.nom.spef",
         "metrics": fin / "metrics.json", "gds": fin / "gds" / f"{top}.gds"}
    return v


def compile_sim(d: Path, tb: str, netlist: Path, pdk: dict) -> None:
    (d / "tb.v").write_text(tb)
    run(["iverilog", "-g2012", "-DFUNCTIONAL", "-DUNIT_DELAY=#1", "-o", d / "sim", d / "tb.v", netlist,
         pdk["primitives"], pdk["cells"]])


def make_tb(design: str, body: str, n: int, half_ns: float, monitor: bool) -> str:
    bist = DESIGNS[design]["bist"]
    return (TB.replace("TOP", DESIGNS[design]["top"]).replace("PORTS", PORTS[bist]).replace("NMAX", str(max(n, 1)))
            .replace("HALF", f"{half_ns:.3f}").replace("BUSY", "bist_busy" if bist else "1'b0")
            .replace("MONITOR", "1" if monitor else "0").replace("BODY", body))


def check(design: str, netlist: Path, pdk: dict, work: Path) -> dict:
    words, ref, va = load_vectors()
    n = len(words)
    d = work / "check"
    d.mkdir(parents=True, exist_ok=True)
    (d / "vectors.hex").write_text("\n".join(f"{w:098x}" for w in words) + "\n")
    compile_sim(d, make_tb(design, CHECK_BODY[DESIGNS[design]["bist"]] + STREAM, n, 50.0, True), netlist, pdk)
    run(["vvp", "-n", d / "sim", f"+N={n}"], cwd=d)
    lines = [l for l in (d / "out.txt").read_text().split("\n") if l.strip()]
    res = {"netlist": rel(netlist), "cell_models": "PDK sky130_fd_sc_hd.v + primitives.v, FUNCTIONAL, UNIT_DELAY=#1",
           "windows": n, "segments": [f"{k} onset {o} s" for k, o, _ in va.SEGMENTS]}
    if DESIGNS[design]["bist"]:
        b = lines.pop(0).split()
        res["self_test"] = {"pass": int(b[1]), "cycles": int(b[4])}
        if DESIGNS[design]["bist"] == "rom":
            res["self_test"].update({"errors": int(b[2]), "first_error": int(b[3])})
        else:
            res["self_test"]["signature"] = b[2]
    import numpy as np
    out = np.array([[int(x) for x in l.split()] for l in lines]) if lines else np.zeros((0, 3), int)
    got = len(out)
    res["windows_returned"] = got
    res["mismatches"] = {k: (int((out[:, j] != ref[k][:got]).sum()) if got else None)
                         for j, k in enumerate(("score", "decision", "alarm"))}
    res["decisions_positive"] = int(ref["decision"].sum())
    res["alarms_positive"] = int(ref["alarm"].sum())
    res["all_pass"] = bool(got == n and all(v == 0 for v in res["mismatches"].values())
                           and (not DESIGNS[design]["bist"] or res["self_test"]["pass"] == 1))
    return res


def simulate_activity(design: str, netlist: Path, pdk: dict, work: Path, windows: int, level: int) -> dict:
    words, _, _ = load_vectors()
    words = words[:windows]
    scen = ["A", "B"] + (["C"] if DESIGNS[design]["bist"] else [])
    res = {}
    for sc in scen:
        d = work / "vcd" / sc
        d.mkdir(parents=True, exist_ok=True)
        (d / "vectors.hex").write_text("\n".join(f"{w:098x}" for w in words) + "\n")
        body = DUMP.replace("LEVEL", str(level)) + SCENARIO[sc] + "        $dumpflush;\n"
        compile_sim(d, make_tb(design, body, len(words), T_CLK_NS / 2, False), netlist, pdk)
        run(["vvp", "-n", d / "sim", f"+N={len(words)}"], cwd=d)
        first = last = None
        with open(d / "act.vcd") as f:          # VCD time unit 1 ps (`timescale 1ns/1ps)
            for line in f:
                if line.startswith("#"):
                    t = int(line[1:])
                    first = t if first is None else first
                    last = t
        res[sc] = (d / "act.vcd", (last - first) * 1e-12)
    return res


def parse_power(txt: str) -> dict:
    out = {}
    for line in txt.splitlines():
        m = re.match(r"\s*(Sequential|Combinational|Clock|Macro|Pad|Total)\s+([-0-9.eE+]+)\s+([-0-9.eE+]+)\s+"
                     r"([-0-9.eE+]+)\s+([-0-9.eE+]+)", line)
        if m:
            out[m.group(1).lower()] = {"internal_w": float(m.group(2)), "switching_w": float(m.group(3)),
                                       "leakage_w": float(m.group(4)), "total_w": float(m.group(5))}
    return out


def block_of(name: str) -> str:
    """Block of a flattened instance name: u_cls.* is the classifier, u_rom.* the stored self-test, the rest is the
    top level (self-test controller, input multiplexer, logic BIST, clock tree, buffers added by the flow)."""
    n = name.lstrip("\\")
    for b in ("u_cls", "u_rom"):
        if n == b or n.startswith(b + ".") or n.startswith(b + "/"):    # hierarchical or flattened netlist
            return b
    return "top"


def parse_instances(txt: str) -> dict | None:
    blocks: dict = {}
    for line in txt.splitlines():
        m = re.match(r"\s*([-0-9.eE+]+)\s+([-0-9.eE+]+)\s+([-0-9.eE+]+)\s+([-0-9.eE+]+)\s+(\S+)\s*$", line)
        if not m:
            continue
        b = blocks.setdefault(block_of(m.group(5)), {"cells": 0, "internal_w": 0.0, "switching_w": 0.0,
                                                     "leakage_w": 0.0, "total_w": 0.0})
        b["cells"] += 1
        for i, k in enumerate(("internal_w", "switching_w", "leakage_w", "total_w")):
            b[k] += float(m.group(i + 1))
    return blocks or None


def sta_cmd(sta: str) -> list:
    if shutil.which(sta):
        return [sta, "-no_init", "-no_splash", "-exit"]
    if shutil.which("openroad"):
        return ["openroad", "-no_init", "-no_splash", "-exit"]
    sys.exit("neither OpenSTA (sta) nor openroad found")


def analyse(design: str, sta: str, lib: Path, netlist: Path, spef: Path | None, vcds: dict) -> dict:
    top = DESIGNS[design]["top"]
    out = {}
    for sc, (vcd, span) in vcds.items():
        tcl = vcd.parent / f"sta_{lib.stem}.tcl"
        tcl.write_text(STA.format(lib=lib, net=netlist, top=top, period=f"{T_CLK_NS:.3f}", vcd=vcd,
                                  spef=(f"read_spef {spef}\nset_propagated_clock [all_clocks]" if spef else ""),
                                  instances=("report_power -instances [get_cells *] -digits 9" if sc == "A" else "")))
        r = subprocess.run(sta_cmd(sta) + [str(tcl)], capture_output=True, text=True)
        txt = r.stdout + r.stderr
        head, _, rest = txt.partition("REG2REG")
        paths, _, inst = rest.partition("PER_INSTANCE")
        slack = re.findall(r"([-0-9.]+)\s+slack \((MET|VIOLATED)\)", paths)
        ann = re.search(r"vcd\s+(\d+)", head)
        unann = re.search(r"unannotated\s+(\d+)", head)
        out[sc] = {"power": parse_power(head), "span_s": span,
                   "reg_to_reg_slack_ns": float(slack[0][0]) if slack else None,
                   "pins_annotated": int(ann.group(1)) if ann else None,
                   "pins_unannotated": int(unann.group(1)) if unann else None}
        if sc == "A":
            out[sc]["blocks"] = parse_instances(inst)
        if not out[sc]["power"]:
            sys.exit(f"OpenSTA gave no power report for {lib.name}, scenario {sc}:\n{txt[-3000:]}")
    A, B = out["A"], out["B"]
    leak = A["power"]["total"]["leakage_w"]
    e_dec = (A["power"]["total"]["total_w"] - leak) * 4.0 / F_CLK
    e_idle = (B["power"]["total"]["total_w"] - B["power"]["total"]["leakage_w"]) / F_CLK
    e = {"leakage_w": leak, "dynamic_energy_per_decision_j": e_dec, "idle_clock_energy_per_cycle_j": e_idle,
         "clock_tree_power_idle_w": B["power"].get("clock", {}).get("total_w"),
         "per_decision_at_1_per_s_clock_gated_j": e_dec + leak,
         "per_decision_at_1_per_s_free_running_clock_j": e_dec + e_idle * (F_CLK - 4.0) + leak,
         "min_clock_period_ns_reg_to_reg": (T_CLK_NS - A["reg_to_reg_slack_ns"])
         if A["reg_to_reg_slack_ns"] is not None else None}
    if A.get("blocks"):
        e["leakage_by_block_w"] = {k: v["leakage_w"] for k, v in A["blocks"].items()}
        e["cells_by_block"] = {k: v["cells"] for k, v in A["blocks"].items()}
    if "C" in out:
        e["self_test_energy_j"] = out["C"]["power"]["total"]["total_w"] * out["C"]["span_s"]
        e["self_test_duration_s"] = out["C"]["span_s"]
    return {"scenarios": out, "energy": e}


METRIC_KEYS = [   # LibreLane metric names (prefix match); missing ones are left out
    "design__die__area", "design__core__area", "design__instance__area", "design__instance__count",
    "design__instance__utilization", "design__io", "route__wirelength", "route__drc_errors",
    "magic__drc_error__count", "klayout__drc_error__count", "design__lvs_error__count",
    "design__lvs_device_difference__count", "design__lvs_net_difference__count", "antenna__violating__nets",
    "antenna__violating__pins", "timing__setup__ws", "timing__hold__ws", "timing__setup_vio__count",
    "timing__hold_vio__count", "clock__skew", "power__", "design__max_slew_violation__count",
    "design__max_cap_violation__count", "design__max_fanout_violation__count", "design__xor_difference__count",
    "magic__illegal_overlap__count", "design__lint_error__count", "design__inferred_latch__count",
]


def metrics(path: Path) -> dict:
    if not path.exists():
        return {}
    m = json.loads(path.read_text())
    return {k: v for k, v in sorted(m.items()) if any(k.startswith(p) for p in METRIC_KEYS)}


def rel(p: Path) -> str:
    try:
        return str(Path(p).resolve().relative_to(REPO))
    except ValueError:
        return str(p)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--design", required=True, choices=sorted(DESIGNS))
    ap.add_argument("--netlist", default=None, help="default: the LibreLane run's final/nl/<top>.nl.v")
    ap.add_argument("--spef", default=None, help="default: final/spef/nom/<top>.nom.spef; 'none' for no wires")
    ap.add_argument("--metrics", default=None)
    ap.add_argument("--pdk-root", default=os.environ.get("PDK_ROOT", "/foss/pdks"))
    ap.add_argument("--pdk", default=os.environ.get("PDK", "sky130A"))
    ap.add_argument("--sta", default="sta")
    ap.add_argument("--windows", type=int, default=600, help="windows in power scenario A")
    ap.add_argument("--dump-level", type=int, default=1, help="1 for a flat netlist (LibreLane output)")
    ap.add_argument("--tag", default=None, help="output name (default: the design)")
    ap.add_argument("--out", default=None, help="output JSON (default: results/asic/pnr/<tag>.json)")
    a = ap.parse_args()

    v = final_views(a.design)
    netlist = Path(a.netlist) if a.netlist else v["netlist"]
    spef = None if a.spef == "none" else (Path(a.spef) if a.spef else v["spef"])
    if not netlist.exists():
        sys.exit(f"netlist not found: {netlist} (run hw/asic/pnr/run_pnr.sh {a.design} first)")
    if spef is not None and not spef.exists():
        sys.exit(f"SPEF not found: {spef}")
    pdk = pdk_paths(Path(a.pdk_root), a.pdk)
    work = PNR / "work" / (a.tag or a.design)
    if work.exists():
        shutil.rmtree(work)
    (work / "lib").mkdir(parents=True)

    res = {"what": ("post-layout check and power estimate (LibreLane final views, OpenSTA with extracted wire "
                    "parasitics, gate-level activity), not silicon") if spef else
                   ("check and power estimate of a netlist without wire parasitics (OpenSTA, gate-level activity, PDK "
                    "cell models), not silicon"),
           "design": a.design, "top": DESIGNS[a.design]["top"], "netlist": rel(netlist),
           "spef": rel(spef) if spef else None, "pdk": f"{a.pdk_root}/{a.pdk}", "clock_hz": F_CLK}
    print(f"[1/3] bit-exact check of {rel(netlist)} on the training windows ...", flush=True)
    res["check"] = check(a.design, netlist, pdk, work)
    print(json.dumps({k: res["check"][k] for k in ("all_pass", "windows_returned", "mismatches")}
                     | ({"self_test": res["check"]["self_test"]} if "self_test" in res["check"] else {})), flush=True)
    print("[2/3] activity simulation (A: decisions, B: idle clock, C: self-test) ...", flush=True)
    vcds = simulate_activity(a.design, netlist, pdk, work, a.windows, a.dump_level)
    res["windows_power"] = a.windows
    res["corners"] = {}
    print("[3/3] OpenSTA power and timing per corner ...", flush=True)
    for c in CORNERS:
        lib = liberty(pdk["lib"], c, work / "lib")
        res["corners"][c] = analyse(a.design, a.sta, lib, netlist, spef, vcds)
        e = res["corners"][c]["energy"]
        print(f"  {c:14s} leak {e['leakage_w'] * 1e9:10.3f} nW  dyn/decision {e['dynamic_energy_per_decision_j'] * 1e12:8.2f} pJ"
              + (f"  self-test {e['self_test_energy_j'] * 1e9:9.3f} nJ" if "self_test_energy_j" in e else "")
              + (f"  min period {e['min_clock_period_ns_reg_to_reg']:.1f} ns" if e["min_clock_period_ns_reg_to_reg"] else ""),
              flush=True)
    res["librelane_metrics"] = metrics(Path(a.metrics) if a.metrics else v["metrics"])
    outp = Path(a.out) if a.out else REPO / "results/asic/pnr" / f"{a.tag or a.design}.json"
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(json.dumps(res, indent=1, default=str))
    print(f"wrote {rel(outp)}; check {'PASSED' if res['check']['all_pass'] else 'FAILED'}")
    shutil.rmtree(work / "vcd", ignore_errors=True)        # activity files are large; the JSON keeps the results
    return 0 if res["check"]["all_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
