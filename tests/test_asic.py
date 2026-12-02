"""SKY130 ASIC designs (hw/asic/): RTL checks with Icarus Verilog and Verilator on committed training vectors only.

1. The ROM design (classifier + 255 stored self-test windows) is bit-exact on the 3,822 committed training windows
   and its self-test passes.
2. The logic-BIST design with the shortest test (4,096 generated vectors + 22 stored windows) passes its self-test
   with the signature predicted by the Python model, and fails it when a truth-table bit is flipped (the fault cases
   recorded by scripts/asic/run_lbist.py).
3. RTL fault simulation of the ROM design and of that logic-BIST design: all 3,592 single faults, each injected into
   the RTL and tested by the design's own self-test (Verilator), give the outcome of the Python model, and the
   detected count equals the committed result (results/asic/fault_sim_rtl.json).
"""
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
LBIST_CFG = "g2_4096_topup"
needs_iverilog = pytest.mark.skipif(shutil.which("iverilog") is None, reason="needs Icarus Verilog")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@needs_iverilog
def test_rom_design_bit_exact(tmp_path):
    out = tmp_path / "verify.json"
    r = subprocess.run([sys.executable, str(REPO / "scripts/asic/verify_asic.py"), "--out", str(out)],
                       capture_output=True, text=True)
    res = json.loads(out.read_text())
    assert r.returncode == 0 and res["all_pass"], r.stdout[-2000:] + r.stderr[-2000:]
    assert res["windows_returned"] == res["windows"] == 3822
    assert res["bist"]["pass"] == 1 and res["bist"]["errors"] == 0


@needs_iverilog
def test_lbist_signature_and_fault_injection(tmp_path):
    lb = _load("run_lbist", REPO / "scripts/asic/run_lbist.py")
    d = REPO / "hw/asic/rtl_lbist" / LBIST_CFG
    info = json.loads((d / "build_info.json").read_text())
    top, cls = d / "seizelut_asic_lbist_top.v", d / "lutnet_classifier_plain.v"

    ok, sig, cyc, _ = lb.simulate([top, cls])
    assert ok == 1 and sig == info["golden_signature"]
    assert cyc >= info["test_cycles_min"]

    res = REPO / "results/asic/lbist_sky130.json"
    cfgs = json.loads(res.read_text()).get("configs", {}) if res.exists() else {}
    if LBIST_CFG not in cfgs:
        pytest.skip("no fault cases recorded yet (results/asic/lbist_sky130.json)")
    cases = cfgs[LBIST_CFG]["fault_injection"]
    assert {c["case"] for c in cases} == {"caught_by_generated_vectors", "caught_only_by_stored_windows"}
    for c in cases:
        bad = tmp_path / f"cls_{c['lut']}_{c['address']}.v"
        lb.mutate(cls, bad, c["lut"], c["address"])
        ok_f, sig_f, _, _ = lb.simulate([top, bad])
        assert ok_f == 0 and sig_f != info["golden_signature"], c


needs_verilator = pytest.mark.skipif(shutil.which("verilator") is None, reason="needs Verilator")


@needs_verilator
@pytest.mark.parametrize("design", ["rom", LBIST_CFG])
def test_rtl_fault_simulation_matches_model(tmp_path, design):
    """Every one of the 3,592 single faults, injected into the design's RTL and tested by its own self-test
    (scripts/asic/fault_sim_rtl.py), gives the outcome the Python model predicts; the fault-free run passes."""
    import numpy as np
    fsr = _load("fault_sim_rtl", REPO / "scripts/asic/fault_sim_rtl.py")
    bg = _load("bist_generators", REPO / "scripts/asic/bist_generators.py")
    lf = _load("asic_lfsr", REPO / "src/hw/asic_lfsr.py")
    M = bg.load_model()
    faults = bg.fault_list(relevant_only=False)
    assert len(faults) == 3592
    spec = fsr.designs(lf)[design]
    exe = fsr.build_verilator(spec, tmp_path / "vl")
    out = fsr.run_faults(exe, [(0, 0, 0, 0)] + [fsr.fault_row(f) for f in faults])
    clean, out = out[0], out[1:]
    if spec["lbist"]:
        assert clean[:2] == (1, spec["info"]["golden_signature"])
        F = lf.golden(bg, M, spec["info"]["generated_vectors"], spec["info"]["topup_windows"])[1]
        model = bg.detected_faults(M, F, faults, [len(F)])[len(F)]
    else:
        assert clean[:2] == (1, "0")
        sel = np.load(fsr.SELECTED)
        model = bg.detected_faults_direct(M, sel["feats"][: int(sel["n_selected"])].astype(np.int64), faults)
    det = np.array([p == 0 for p, _, _ in out])
    assert (det == model).all(), [faults[i] for i in np.nonzero(det != model)[0][:10]]
    rec = json.loads((REPO / "results/asic/fault_sim_rtl.json").read_text())["designs"][design]
    assert int(det.sum()) == rec["all"]["detected"]
