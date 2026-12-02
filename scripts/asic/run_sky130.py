#!/usr/bin/env python3
"""SKY130 HD synthesis of the SeizeLUT classifier with its self-test (decision P14): post-synthesis estimates only.

Steps: (1) generate the RTL (src/hw/asic.py); (2) Yosys synthesis to sky130_fd_sc_hd cells, typical corner
(tt, 25 C, 1.8 V), without the platform's do-not-use cells; (3) cell simulation models generated from the same
liberty file; (4) bit-exact check of the gate-level netlist on training windows (scripts/asic/verify_asic.py).
Needs: yowasp-yosys (pip), iverilog, PDK files from scripts/asic/fetch_sky130.sh.
Usage:  python scripts/asic/run_sky130.py
Output: results/asic/synth_sky130.json, results/asic/seizelut_asic_top_sky130.v (netlist), results/asic/verify_gate.json
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SKY = REPO / "hw/asic/sky130"
LIB = "pdk/sky130_fd_sc_hd__tt_025C_1v80.lib"
# OpenROAD-flow-scripts flow/platforms/sky130hd/config.mk, DONT_USE_CELLS (commit in pdk/ORFS_COMMIT)
DONT_USE = (["sky130_fd_sc_hd__probe_p_8", "sky130_fd_sc_hd__probec_p_8", "sky130_fd_sc_hd__lpflow_bleeder_1"]
            + [f"sky130_fd_sc_hd__lpflow_clkbufkapwr_{d}" for d in (1, 16, 2, 4, 8)]
            + [f"sky130_fd_sc_hd__lpflow_clkinvkapwr_{d}" for d in (1, 16, 2, 4, 8)]
            + [f"sky130_fd_sc_hd__lpflow_decapkapwr_{d}" for d in (12, 3, 4, 6, 8)]
            + [f"sky130_fd_sc_hd__lpflow_inputiso{x}_1" for x in ("0n", "0p", "1n", "1p")]
            + ["sky130_fd_sc_hd__lpflow_inputisolatch_1"]
            + [f"sky130_fd_sc_hd__lpflow_isobufsrc_{d}" for d in (1, 16, 2, 4, 8)]
            + ["sky130_fd_sc_hd__lpflow_isobufsrckapwr_16"]
            + [f"sky130_fd_sc_hd__lpflow_lsbuf_lh_hl_isowell_tap_{d}" for d in (1, 2, 4)]
            + ["sky130_fd_sc_hd__lpflow_lsbuf_lh_isowell_4"]
            + [f"sky130_fd_sc_hd__lpflow_lsbuf_lh_isowell_tap_{d}" for d in (1, 2, 4)])
NAND2_AREA = None   # read from the liberty file


def yosys(script: str, log: str) -> None:
    subprocess.run(["yowasp-yosys", "-q", "-l", log, script], cwd=SKY, check=True)


def main() -> int:
    import importlib.util                           # load this checkout's generator by path
    spec = importlib.util.spec_from_file_location("seizelut_asic", REPO / "src/hw/asic.py")
    asic = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(asic)
    asic.build()
    out = SKY / "out"
    out.mkdir(exist_ok=True)
    du = " ".join(f"-dont_use {c}" for c in DONT_USE)
    s = (SKY / "synth.ys").read_text().replace("DONTUSE", du).replace("LIB", LIB)
    (out / "synth_run.ys").write_text(s)
    yosys("out/synth_run.ys", "out/yosys.log")
    # cell simulation models from the same liberty file (functional, zero delay)
    used = sorted(set(re.findall(r"\b(sky130_fd_sc_hd__\w+)\b", (out / "seizelut_asic_top.v").read_text())))
    (out / "cells.ys").write_text(f"read_liberty -ignore_miss_func {LIB}\nwrite_verilog -noattr out/sky130_cells_sim.v\n")
    yosys("out/cells.ys", "out/cells.log")
    st = json.loads((out / "stat.json").read_text())
    lib = (SKY / LIB).read_text()
    m = re.search(r'cell\s*\(\s*"?sky130_fd_sc_hd__nand2_1"?\s*\)\s*\{.*?area\s*:\s*([0-9.]+)', lib, re.S)
    nand2 = float(m.group(1))
    mods = {}
    for name, d in st["modules"].items():
        name = name.lstrip("\\")
        mods[name] = {"cells": int(d["num_cells"]), "area_um2": float(d.get("area", 0.0)),
                      "nand2_equivalents": round(float(d.get("area", 0.0)) / nand2),
                      "cell_types": {k.lstrip("\\"): int(v) for k, v in d.get("num_cells_by_type", {}).items()}}
    top = st["design"]
    res = {"what": "post-synthesis estimate, SKY130 HD standard cells (not silicon, not placed and routed)",
           "corner": "tt, 25 C, 1.80 V (sky130_fd_sc_hd__tt_025C_1v80.lib)",
           "pdk_source": "OpenROAD-flow-scripts " + (SKY / "pdk/ORFS_COMMIT").read_text().strip(),
           "tool": subprocess.run(["yowasp-yosys", "-V"], capture_output=True, text=True).stdout.strip(),
           "nand2_1_area_um2": nand2,
           "modules": mods,
           "total": {"cells": int(top["num_cells"]), "area_um2": float(top.get("area", 0.0)),
                     "nand2_equivalents": round(float(top.get("area", 0.0)) / nand2)},
           "dont_use_cells_used": sorted(c for c in used if c in DONT_USE)}
    resdir = REPO / "results/asic"
    resdir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(out / "seizelut_asic_top.v", resdir / "seizelut_asic_top_sky130.v")
    (resdir / "synth_sky130.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k != "modules"}, indent=1))
    for k, v in mods.items():
        print(f"{k:28s} cells {v['cells']:6d}  area {v['area_um2']:10.1f} um2  NAND2-eq {v['nand2_equivalents']}")
    r = subprocess.run([sys.executable, str(REPO / "scripts/asic/verify_asic.py"), "--netlist",
                        str(out / "seizelut_asic_top.v"), "--cells", str(out / "sky130_cells_sim.v"), "--tag", "gate"])
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
