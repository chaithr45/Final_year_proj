#!/usr/bin/env python3
"""Fault simulation of the SKY130 self-test designs in their RTL: every single fault of the classifier, injected into
the RTL that is synthesised, tested by the self-test that the chip runs. Training data only.

Designs: the ROM design (hw/asic/rtl/, 255 stored windows, every response compared with its stored expected value)
and each logic-BIST configuration (hw/asic/rtl_lbist/<configuration>/, LFSR vectors and stored top-up windows into a
16-bit MISR, one golden signature).

Faults: the 3,592 single faults of scripts/fault_analysis.py (D41): 3,200 truth-table bits flipped, 146 comparator
outputs stuck at 0 or 1 (292), 50 LUT outputs stuck at 0 or 1 (100). Subsets from cache/fault/fault_counts.npz (96
training patients): 3,142 change at least one output; 2,890 change at least one decision at the frozen threshold 9.

Method:
  1. An instrumented copy of the classifier RTL gets fault-select inputs (kind, index, address, value); a truth-table
     fault XORs the LUT output when the LUT address equals the faulty entry, a stuck-at fault forces the comparator or
     LUT output. Everything else (self-test controller, LFSR, phase shifter, MISR, stored windows, comparison) is the
     RTL as committed.
  2. Verilator builds each design with a C++ harness that, per fault, resets the chip, starts the self-test and reads
     pass or fail (and the signature). The fault-free run must pass (LBIST: with the golden signature).
  3. Cross-check A: the Python model (scripts/asic/bist_generators.py) predicts the outcome of every fault; the RTL
     and the model must agree on all 3,592.
  4. Cross-check B: the plain RTL with the fault written into its source (no instrumentation), in Icarus Verilog, for
     a sample of faults per design (each kind, detected and undetected where both exist); must agree with step 2.
  5. Structure: truth-table entries whose address no input can reach (the comparators of one feature form a
     thermometer code; inputs limited to the feature's bit width) cannot be detected by any test.

Usage:  python scripts/asic/fault_sim_rtl.py [--only rom g2_4096_topup ...] [--sample 6]
Output: results/asic/fault_sim_rtl.json
"""
from __future__ import annotations

import argparse
import importlib.util
import itertools
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "results/asic/fault_sim_rtl.json"
COUNTS = REPO / "cache/fault/fault_counts.npz"
SELECTED = REPO / "hw/kv260/rtl/seizelut_bist_vectors.npz"
KINDS = {"tt": 1, "sab": 2, "sal": 3}
PORTS = ("    input  wire [1:0] fk,   // fault kind: 0 none, 1 truth-table bit, 2 comparator stuck, 3 LUT output stuck\n"
         "    input  wire [7:0] fi,   // LUT or comparator index\n"
         "    input  wire [5:0] fx,   // truth-table address\n"
         "    input  wire fv,         // stuck-at value\n")
ART = "    input  wire [1:0] artefact,\n"
LUT_RE = re.compile(r"assign y0\[(\d+)\] = T0_\1\[\{([^}]*)\}\];")

HARNESS = r"""
#include <cstdio>
#include "Vdut.h"
#include "verilated.h"
int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);
    Vdut* t = new Vdut;
    auto tick = [&]() { t->clk = 1; t->eval(); t->clk = 0; t->eval(); };
    t->clk = 0; t->valid_in = 0; t->artefact = 0; t->bist_start = 0; t->rst = 1;
    for (int w = 0; w < 13; ++w) t->features[w] = 0;
    t->eval();
    int k, i, x, v;
    while (std::scanf("%d %d %d %d", &k, &i, &x, &v) == 4) {
        t->fk = k; t->fi = i; t->fx = x; t->fv = v;
        t->rst = 1; t->bist_start = 0;
        for (int c = 0; c < 3; ++c) tick();
        t->rst = 0; tick();
        t->bist_start = 1; tick(); t->bist_start = 0;
        long cyc = 1;
        while (!t->bist_done && cyc < 200000) { tick(); ++cyc; }
        tick();
#ifdef LBIST
        std::printf("%d %04x %ld\n", (int)t->bist_pass, (unsigned)t->bist_signature, cyc);
#else
        std::printf("%d %d %ld\n", (int)t->bist_pass, (int)t->bist_errors, cyc);
#endif
    }
    t->final();
    delete t;
    return 0;
}
"""

TB_ROM = r"""
`timescale 1ns/1ps
module tb;
    reg clk = 0, rst = 1, bist_start = 0;
    wire signed [5:0] score; wire decision, alarm, out_valid, bist_busy, bist_done, bist_pass;
    wire [8:0] errs; wire [7:0] first;
    seizelut_asic_top dut (.clk(clk), .rst(rst), .valid_in(1'b0), .features(387'd0), .artefact(2'b00),
        .score(score), .decision(decision), .alarm(alarm), .out_valid(out_valid), .bist_start(bist_start),
        .bist_busy(bist_busy), .bist_done(bist_done), .bist_pass(bist_pass), .bist_errors(errs), .bist_first_err(first));
    task pulse; begin #5 clk = 1; #5 clk = 0; end endtask
    integer cyc, fo;
    initial begin
        fo = $fopen("out.txt", "w");
        repeat (3) pulse; rst = 0; pulse;
        bist_start = 1; pulse; bist_start = 0; cyc = 1;
        while (!bist_done) begin pulse; cyc = cyc + 1; end
        pulse;
        $fwrite(fo, "%0d %0d %0d\n", bist_pass, errs, cyc);
        $fclose(fo); $finish;
    end
endmodule
"""


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ---------------------------------------------------------------- RTL rewriting
def instrument_classifier(src: str) -> str:
    assert src.count(ART) == 1 and src.count("h0 <= y0;") == 1 and src.count("    // layer 1: 50 LUT6\n") == 1
    s = src.replace(ART, ART + PORTS)
    s = s.replace("    // layer 1: 50 LUT6\n",
                  "    wire [145:0] bf = (fk == 2'd2) ? ((b & ~(146'd1 << fi)) | ({145'd0, fv} << fi)) : b;\n"
                  "    // layer 1: 50 LUT6\n")

    def lut(m):
        j, idx = m.group(1), m.group(2).replace("b[", "bf[")
        return (f"wire [5:0] a{j} = {{{idx}}};\n"
                f"    assign y0[{j}] = T0_{j}[a{j}] ^ (fk == 2'd1 && fi == 8'd{j} && a{j} == fx);")

    s, n = LUT_RE.subn(lut, s)
    assert n == 50, n
    return s.replace("h0 <= y0;", "h0 <= (fk == 2'd3) ? ((y0 & ~(50'd1 << fi)) | ({49'd0, fv} << fi)) : y0;")


def instrument_top(src: str) -> str:
    assert src.count(ART) == 1 and src.count(".artefact(cls_art),") == 1
    return src.replace(ART, ART + PORTS).replace(".artefact(cls_art),",
                                                 ".artefact(cls_art), .fk(fk), .fi(fi), .fx(fx), .fv(fv),")


def plain_fault(src: str, fault) -> str:
    """The committed classifier RTL with one fault written into its source (for cross-check B)."""
    kind, a, b = fault
    if kind == "tt":
        m = re.search(rf"localparam \[63:0\] T0_{a} = 64'h([0-9a-f]+);", src)
        v = int(m.group(1), 16) ^ (1 << b)
        return src.replace(m.group(0), f"localparam [63:0] T0_{a} = 64'h{v:016x};")
    if kind == "sal":
        m = re.search(rf"assign y0\[{a}\] = T0_{a}\[\{{[^}}]*\}}\];", src)
        return src.replace(m.group(0), f"assign y0[{a}] = 1'b{b};")
    return LUT_RE.sub(lambda m: m.group(0).replace(f"b[{a}]", f"1'b{b}"), src)      # comparator a stuck at b


# ---------------------------------------------------------------- designs
def designs(lf):
    d = {"rom": {"dir": REPO / "hw/asic/rtl", "top": "seizelut_asic_top", "top_file": "seizelut_asic_top.v",
                 "extra": ["seizelut_asic_bist_rom.v"], "lbist": False}}
    for name in lf.CONFIGS:                         # the committed RTL and its build record (not regenerated here)
        info = json.loads((REPO / "hw/asic/rtl_lbist" / name / "build_info.json").read_text())
        d[name] = {"dir": REPO / "hw/asic/rtl_lbist" / name, "top": "seizelut_asic_lbist_top",
                   "top_file": "seizelut_asic_lbist_top.v", "extra": [], "lbist": True, "info": info}
    return d


def build_verilator(spec, work: Path) -> Path:
    work.mkdir(parents=True, exist_ok=True)
    (work / "cls.v").write_text(instrument_classifier((spec["dir"] / "lutnet_classifier_plain.v").read_text()))
    (work / "top.v").write_text(instrument_top((spec["dir"] / spec["top_file"]).read_text()))
    (work / "harness.cpp").write_text(HARNESS)
    srcs = ["top.v", "cls.v"] + [str(spec["dir"] / e) for e in spec["extra"]]
    cmd = ["verilator", "--cc", "--exe", "--build", "-O3", "-Wno-fatal", "-Wno-lint", "-Wno-style", "--prefix", "Vdut",
           "--top-module", spec["top"], "-Mdir", "obj", "-o", "sim", "-j", "2"]
    if spec["lbist"]:
        cmd += ["-CFLAGS", "-DLBIST"]
    subprocess.run(cmd + ["harness.cpp"] + srcs, cwd=work, check=True, capture_output=True)
    return work / "obj/sim"


def run_faults(exe: Path, rows) -> list[tuple[int, str, int]]:
    inp = "".join(f"{k} {i} {x} {v}\n" for k, i, x, v in rows)
    r = subprocess.run([str(exe)], input=inp, capture_output=True, text=True, check=True)
    out = []
    for line in r.stdout.split("\n"):
        if line.strip():
            p, s, c = line.split()
            out.append((int(p), s, int(c)))
    assert len(out) == len(rows), (len(out), len(rows))
    return out


def fault_row(f):
    kind, a, b = f
    return (KINDS[kind], a, b if kind == "tt" else 0, 0 if kind == "tt" else b)


def iverilog_run(spec, cls_src: str, td: Path, run_lbist) -> tuple[int, str]:
    (td / "cls.v").write_text(cls_src)
    srcs = [spec["dir"] / spec["top_file"], td / "cls.v"] + [spec["dir"] / e for e in spec["extra"]]
    if spec["lbist"]:
        p, sig, _, _ = run_lbist.simulate(srcs)
        return p, sig
    (td / "tb.v").write_text(TB_ROM)
    subprocess.run(["iverilog", "-g2012", "-o", str(td / "sim"), str(td / "tb.v")] + [str(s) for s in srcs],
                   check=True, capture_output=True)
    subprocess.run(["vvp", "-n", str(td / "sim")], cwd=td, check=True, capture_output=True)
    p, errs, _ = (td / "out.txt").read_text().split()
    return int(p), errs


# ---------------------------------------------------------------- structure: reachable truth-table entries
def reachable(M):
    """reach[j, a]: some input (each feature any value of its bit width) gives LUT j the address a."""
    th = json.loads((REPO / "export/n4_distill_s0/thresholds.json").read_text())
    widths = [int(f["width_bits"]) for f in th["features"]]
    reach = np.zeros(M["tt"].shape, dtype=bool)
    for j in range(M["maps"].shape[0]):
        comps = M["maps"][j]                                    # comparator index per address bit (bit 0 first)
        by_feat = {}
        for lb, c in enumerate(comps):
            by_feat.setdefault(int(M["bit_col"][c]), []).append((lb, int(M["bit_thr"][c])))
        parts = []
        for col, lst in by_feat.items():
            w = widths[col]
            lo, hi = -(1 << (w - 1)), (1 << (w - 1)) - 1
            cand = {lo, hi} | {min(max(t + d, lo), hi) for _, t in lst for d in (0, 1)}
            parts.append({sum(int(x > t) << lb for lb, t in lst) for x in cand})
        for combo in itertools.product(*parts):
            reach[j, sum(combo)] = True
    return reach


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--sample", type=int, default=6, help="faults per design for the plain-RTL cross-check")
    a = ap.parse_args()
    bg = load("bist_generators", REPO / "scripts/asic/bist_generators.py")
    lf = load("asic_lfsr", REPO / "src/hw/asic_lfsr.py")
    rl = load("run_lbist", REPO / "scripts/asic/run_lbist.py")
    M = bg.load_model()
    faults = bg.fault_list(relevant_only=False)
    assert len(faults) == 3592
    cnt = np.load(COUNTS)
    relevant = np.array([cnt[f"{k}_dec_9"][x, y] > 0 for k, x, y in faults])
    observable = np.array([(cnt["tt_hits"][x, y] if k == "tt" else cnt[f"{k}_score"][x, y]) > 0 for k, x, y in faults])
    reach = reachable(M)
    untestable = np.array([k == "tt" and not reach[x, y] for k, x, y in faults])
    sel = np.load(SELECTED)
    Fsel = sel["feats"][: int(sel["n_selected"])].astype(np.int64)
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    res.update({"what": "RTL fault simulation of the SKY130 self-test designs: every single fault of the classifier "
                        "injected into the RTL, tested by the design's own self-test (Verilator); cross-checked "
                        "against the Python model (all faults) and the plain RTL in Icarus Verilog (sample)",
                "faults": {"all": len(faults), "change_an_output_on_training_data": int(observable.sum()),
                           "change_a_decision_on_training_data": int(relevant.sum()),
                           "truth_table_entries_unreachable": int(untestable.sum()),
                           "by_kind": {k: sum(1 for f in faults if f[0] == k) for k in KINDS}},
                "tools": {"verilator": subprocess.run(["verilator", "--version"], capture_output=True,
                                                      text=True).stdout.strip(),
                          "iverilog": subprocess.run(["iverilog", "-V"], capture_output=True,
                                                     text=True).stdout.split("\n")[0].strip()}})
    res.setdefault("designs", {})
    rng = np.random.default_rng(2026)
    for name, spec in designs(lf).items():
        if a.only is not None and name not in a.only:
            continue
        t0 = time.time()
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            exe = build_verilator(spec, td / "vl")
            out = run_faults(exe, [(0, 0, 0, 0)] + [fault_row(f) for f in faults])
            clean, out = out[0], out[1:]
            if spec["lbist"]:
                golden = spec["info"]["golden_signature"]
                clean_ok = clean[0] == 1 and clean[1] == golden
                F = lf.golden(bg, M, spec["info"]["generated_vectors"], spec["info"]["topup_windows"])[1]
                model = bg.detected_faults(M, F, faults, [len(F)])[len(F)]
            else:
                clean_ok = clean[0] == 1 and clean[1] == "0"
                model = bg.detected_faults_direct(M, Fsel, faults)
            det = np.array([p == 0 for p, _, _ in out])
            if spec["lbist"]:                       # failing exactly when the signature differs from the golden one
                assert all((p == 0) == (s != golden) for p, s, _ in out)
            # cross-check B: plain RTL in Icarus Verilog, per kind one detected and one undetected fault if both exist
            src = (spec["dir"] / "lutnet_classifier_plain.v").read_text()
            picks = []
            for kind in KINDS:
                for want in (True, False):
                    idx = [i for i, f in enumerate(faults) if f[0] == kind and det[i] == want]
                    if idx:
                        picks.append(int(rng.choice(idx)))
            picks = picks[: a.sample] if a.sample else []
            xb = []
            for i in picks:
                p, s = iverilog_run(spec, plain_fault(src, faults[i]), td, rl)
                xb.append({"fault": list(faults[i]), "verilator": {"pass": out[i][0], "out": out[i][1]},
                           "iverilog_plain_rtl": {"pass": p, "out": s}, "agree": (p, s) == (out[i][0], out[i][1])})
        sub = lambda m: {"detected": int((det & m).sum()), "of": int(m.sum()),
                         "pct": round(100.0 * (det & m).sum() / max(1, m.sum()), 2)}
        miss = ~det
        r = {"self_test": ("logic BIST: " + f"{spec['info']['generated_vectors']} LFSR vectors + "
                           f"{spec['info']['stored_windows']} stored windows, 16-bit MISR") if spec["lbist"]
                          else "255 stored windows, every response compared",
             "fault_free_run": {"pass": clean[0], "out": clean[1], "cycles": clean[2], "ok": bool(clean_ok)},
             "decision_relevant": sub(relevant), "change_an_output": sub(observable),
             "all": sub(np.ones(len(faults), dtype=bool)),
             "by_kind": {k: sub(np.array([f[0] == k for f in faults])) for k in KINDS},
             "undetected": {"total": int(miss.sum()), "unreachable_truth_table_entries": int((miss & untestable).sum()),
                            "reachable": int((miss & ~untestable).sum()),
                            "reachable_list": [list(f) for f, m in zip(faults, miss & ~untestable) if m][:50]},
             "detected_but_never_changing_an_output_on_training_data": int((det & ~observable).sum()),
             "cross_check_python_model": {"faults": len(faults), "disagree": int((det != model).sum()),
                                          "disagree_list": [list(f) for f, m in zip(faults, det != model) if m][:20]},
             "cross_check_plain_rtl_iverilog": {"faults": len(xb), "agree": sum(x["agree"] for x in xb), "cases": xb},
             "seconds": round(time.time() - t0, 1)}
        res["designs"][name] = r
        OUT.write_text(json.dumps(res, indent=1))
        print(name, json.dumps({k: r[k] for k in ("fault_free_run", "decision_relevant", "change_an_output", "all")}),
              "| model disagree", r["cross_check_python_model"]["disagree"], "| plain RTL agree",
              f"{r['cross_check_plain_rtl_iverilog']['agree']}/{len(xb)}", "| undetected", json.dumps(r["undetected"]
              | {"reachable_list": None}), f"| {r['seconds']} s", flush=True)
        ok = clean_ok and r["cross_check_python_model"]["disagree"] == 0 and all(x["agree"] for x in xb)
        if not ok:
            print(name, "CHECK FAILED", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
