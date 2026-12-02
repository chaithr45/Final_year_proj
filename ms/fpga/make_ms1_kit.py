#!/usr/bin/env python3
"""Pack the ms1 kit for a Windows PC with Vivado: ms/fpga/dist/SeizeLUT_MS1_kit.zip.

The zip keeps the repository-relative paths that ms/fpga/vivado/build_ms1.tcl expects (it finds the FCCM core under
hw/kv260/ and its own files under ms/fpga/), so the guide's Tcl-console build works from the unzipped folder. The FCCM
files are only read. Usage: python3 ms/fpga/make_ms1_kit.py
"""
from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FILES = [
    ("ms/fpga/START_HERE_MS1.md", "START_HERE_MS1.md"),
    ("hw/kv260/rtl/seizelut_axi.v", None),
    ("hw/kv260/rtl/lutnet_classifier.v", None),
    ("hw/kv260/rtl/seizelut_bist_rom.v", None),
    ("hw/kv260/vivado/kv260_pmod.xdc", None),
    ("ms/fpga/rtl/ms_impair.v", None),
    ("ms/fpga/rtl/ms_impair_axi.v", None),
    ("ms/fpga/rtl/sin4096.hex", None),
    ("ms/fpga/vivado/build_ms1.tcl", None),
    ("ms/fpga/board/ms_impair_kv260.py", None),
    ("ms/fpga/board/run_selftest.sh", None),
    ("ms/fpga/board/vectors/impair_cases.npz", None),
]


def main() -> int:
    out = REPO / "ms/fpga/dist/SeizeLUT_MS1_kit.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    missing = [src for src, _ in FILES if not (REPO / src).is_file()]
    if missing:
        raise SystemExit(f"missing: {missing}")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for src, arc in FILES:
            info = zipfile.ZipInfo(arc or src, date_time=(2026, 1, 1, 0, 0, 0))   # fixed time: same bytes every run
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (0o755 if src.endswith((".sh", ".py")) else 0o644) << 16
            z.writestr(info, (REPO / src).read_bytes())
    print(out, out.stat().st_size, "bytes, sha256", hashlib.sha256(out.read_bytes()).hexdigest()[:16])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
