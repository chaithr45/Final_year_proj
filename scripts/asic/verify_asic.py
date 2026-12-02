#!/usr/bin/env python3
"""Bit-exactness of the SKY130 design (decision P14), training patients only.

Runs the self-test of `seizelut_asic_top` (must pass with 0 errors), then streams feature windows of training
recordings through it and compares every score, decision and alarm with the Python reference of the frozen
classifier (src/hw/export.py, golden_from_export). Works on the RTL (default) or on a gate-level netlist plus cell
models (--netlist, --cells).

Windows: 20 min before to 10 min after two training seizures (sub-001 run-03, sub-002 run-01), concatenated as one
stream from reset, as the hardware sees it.

Usage:  python scripts/asic/verify_asic.py                                   (RTL)
        python scripts/asic/verify_asic.py --netlist hw/asic/sky130/out/seizelut_asic_top.v \
            --cells hw/asic/sky130/out/sky130_cells_sim.v --tag gate
Output: results/asic/verify_<tag>.json
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
try:                                                                # needed only to build the vectors from the cache
    from seizelut.hw.export import load_export, golden_from_export   # noqa: E402
    from seizelut.hw.kv260 import model_features                       # noqa: E402
    from seizelut.data.featureset import FeatureStore                  # noqa: E402
except ImportError:                                                 # pragma: no cover
    pass

SEGMENTS = [("sub-001_run-03", 57975, 72), ("sub-002_run-01", 10629, 181)]   # training seizures (onset s, duration s)
BEFORE, AFTER = 1200, 600

TB = r"""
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
    always #5 clk = ~clk;
    reg [388:0] vec [0:NMAX-1];
    integer n, i, fo, t0;
    initial begin
        $readmemh("vectors.hex", vec);
        if (!$value$plusargs("N=%d", n)) n = 0;
        fo = $fopen("out.txt", "w");
        repeat (3) @(posedge clk); @(negedge clk) rst = 0;
        @(negedge clk) bist_start = 1; @(negedge clk) bist_start = 0; t0 = $time;
        wait (bist_done); @(negedge clk);
        $fwrite(fo, "BIST %0d %0d %0d %0d\n", bist_pass, bist_errors, bist_first_err, ($time - t0) / 10);
        rst = 1; @(negedge clk); rst = 0;
        for (i = 0; i < n; i = i + 1) begin
            @(negedge clk); valid = 1; feat = vec[i][386:0]; art = vec[i][388:387];
        end
        @(negedge clk); valid = 0;
        repeat (8) @(negedge clk);
        $fclose(fo); $finish;
    end
    always @(posedge clk) if (out_valid && !bist_busy && !rst) $fwrite(fo, "%0d %0d %0d\n", score, decision, alarm);
endmodule
"""


VECTORS_NPZ = REPO / "hw/asic/vectors/train_windows.npz"   # committed copy: no patient data download needed


def vectors():
    """Packed input words and reference outputs of the training windows. Reads the committed copy if it exists
    (written by --export from the feature cache), so the check runs anywhere, including CI and the IIC-OSIC-TOOLS
    container."""
    if VECTORS_NPZ.exists():
        d = np.load(VECTORS_NPZ)
        words = [int.from_bytes(b.tobytes(), "little") for b in d["words"]]
        return words, {"score": d["score"].astype(np.int64), "decision": d["decision"], "alarm": d["alarm"]}
    return vectors_from_cache()


def export_vectors() -> None:
    words, ref = vectors_from_cache()
    nbytes = (389 + 7) // 8
    arr = np.array([np.frombuffer(w.to_bytes(nbytes, "little"), dtype=np.uint8) for w in words])
    VECTORS_NPZ.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(VECTORS_NPZ, words=arr, score=ref["score"].astype(np.int8),
                        decision=ref["decision"].astype(np.uint8), alarm=ref["alarm"].astype(np.uint8),
                        segments=np.array([f"{k} onset {o} s, {BEFORE} s before to {AFTER} s after the seizure"
                                           for k, o, _ in SEGMENTS]))
    print(f"wrote {VECTORS_NPZ.relative_to(REPO)}: {len(words)} training windows")


def vectors_from_cache():
    pkg = load_export(REPO / "export/n4_distill_s0")
    store = FeatureStore("int")
    widths = [int(f["width_bits"]) for f in pkg["thresholds"]["features"]]
    Fs, As = [], []
    for key, onset, dur in SEGMENTS:
        with np.load(store.files[key]) as d:
            lo, hi = max(0, onset - BEFORE), min(len(d["X"]), onset + dur + AFTER)
            Fs.append(d["X"][lo:hi]); As.append(d["artefact"][lo:hi].astype(np.uint8))
    F117, A = np.concatenate(Fs), np.concatenate(As)
    ref = golden_from_export(pkg, F117, A, full_features=True)    # reference on all 117 features (spec order)
    X = model_features(F117, pkg)                                  # the 38 inputs in the hardware's packing order
    words = []
    for t in range(len(X)):
        v, pos = 0, 0
        for c, wd in enumerate(widths):
            v |= (int(X[t, c]) & ((1 << wd) - 1)) << pos
            pos += wd
        v |= (int(A[t, 0]) | (int(A[t, 1]) << 1)) << pos
        words.append(v)
    return words, ref


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--netlist", default=None)
    ap.add_argument("--cells", default=None)
    ap.add_argument("--tag", default="rtl")
    ap.add_argument("--out", default=None, help="output JSON (default: results/asic/verify_<tag>.json)")
    ap.add_argument("--export", action="store_true", help="write hw/asic/vectors/train_windows.npz from the feature cache")
    a = ap.parse_args()
    if a.export:
        export_vectors()
        return 0
    words, ref = vectors()
    n = len(words)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        (td / "vectors.hex").write_text("\n".join(f"{w:098x}" for w in words) + "\n")
        (td / "tb.v").write_text(TB.replace("NMAX", str(n)))
        rtl = REPO / "hw/asic/rtl"
        src = ([a.netlist] + ([a.cells] if a.cells else [])) if a.netlist else \
            [str(rtl / "seizelut_asic_top.v"), str(rtl / "seizelut_asic_bist_rom.v"), str(rtl / "lutnet_classifier_plain.v")]
        subprocess.run(["iverilog", "-g2012", "-o", str(td / "sim"), str(td / "tb.v")] + src, check=True)
        subprocess.run(["vvp", "-n", str(td / "sim"), f"+N={n}"], cwd=td, check=True, capture_output=True)
        lines = (td / "out.txt").read_text().split("\n")
    bist = lines[0].split()
    out = np.array([[int(x) for x in l.split()] for l in lines[1:] if l.strip()])
    got_n = len(out)
    mism = {k: int((out[:, j] != ref[k][:got_n]).sum()) if got_n else None
            for j, k in enumerate(("score", "decision", "alarm"))}
    res = {"design": (str(Path(a.netlist).resolve().relative_to(REPO)) if a.netlist else "hw/asic/rtl (RTL)"), "windows": n, "windows_returned": got_n,
           "segments": [f"{k} onset {o} s" for k, o, _ in SEGMENTS], "mismatches": mism,
           "decisions_positive": int(ref["decision"].sum()), "alarms_positive": int(ref["alarm"].sum()),
           "bist": {"pass": int(bist[1]), "errors": int(bist[2]), "first_error": int(bist[3]), "cycles": int(bist[4])},
           "all_pass": bool(got_n == n and all(v == 0 for v in mism.values()) and int(bist[1]) == 1)}
    outp = Path(a.out) if a.out else REPO / f"results/asic/verify_{a.tag}.json"
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))
    return 0 if res["all_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
