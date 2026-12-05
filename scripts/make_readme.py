#!/usr/bin/env python3
"""Write the results table of README.md from the committed result files (nothing typed by hand).

Replaces the text between <!-- results:begin --> and <!-- results:end --> in README.md.
Usage:  python scripts/make_readme.py           (rewrite README.md)
        python scripts/make_readme.py --check   (exit 1 if README.md is out of date; used by the tests)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
README = REPO / "README.md"
BEGIN, END = "<!-- results:begin -->", "<!-- results:end -->"
SRC = {
    "test": "results/tables/final_test.json",
    "build": "hw/kv260/measured/vivado_2026.1_kit_v6/build_results.json",
    "board": "hw/kv260/measured/kv260_board_kit_v6/kv260_results_full.json",
    "asic": "results/asic/summary_sky130.json",
    "lbist": "results/asic/lbist_sky130.json",
    "gen": "results/asic/bist_generators.json",
    "faults": "results/tables/fault_analysis.json",
    "faultsim": "results/asic/fault_sim_rtl.json",
    "gate": "results/asic/gate_faults.json",
    "dup": "results/asic/dup_baseline.json",
    "rom_gatedec": "results/asic/rom_gatedec.json",
    "rom_gate_p4": "results/asic/rom_gate_p4.json",
    "m6": "results/runs/20261108-194022_n4_distill_final_s0/final_metrics.json",
    "export": "export/n4_distill_s0/manifest.json",
    "vv": "results/asic/lbist_vv.json",
    "heldout": "results/asic/gate_heldout.json",
    "fviv": "results/fpga_protection_vivado.json",
}


def load(key):
    p = REPO / SRC[key]
    return json.loads(p.read_text()) if p.exists() else None


def link(key, text=None):
    return f"[`{text or Path(SRC[key]).name}`]({SRC[key]})"


def eng(x, unit):
    for f, p in ((1e-12, "p"), (1e-9, "n"), (1e-6, "µ"), (1e-3, "m"), (1, "")):
        if abs(x) < f * 1000:
            return f"{x / f:.3g} {p}{unit}"
    return f"{x:.3g} {unit}"


def dur(x):
    """Test time: 5 significant digits from one second up (1.0002 s must not print as 1 s)."""
    return f"{x:.5g} s" if x >= 1 else eng(x, "s")


def rows():
    out = []
    test = {r["name"]: r for r in load("test")}
    m, g = test["n4_distill"], test["lgbm"]
    seed = str(load("export")["seed"])
    hw = load("m6")["seeds"][seed]["best_f1"]["szcore_mean_over_subjects"]
    out.append(("Seizure detection, 29 held-out patients (5 seeds, scored once)",
                f"event-F1 {m['f1']['mean']:.3f} ± {m['f1']['std']:.3f}; sensitivity {100 * m['sens']['mean']:.1f} %; "
                f"{m['fp']['mean']:.1f} false alarms per 24 h (SzCORE event scoring); "
                f"dataset-paper scoring: sensitivity {100 * m['paper_sens']:.1f} % at {m['paper_fa_h']:.2f} false alarms per hour. "
                f"The hardware implements seed {seed}: event-F1 {hw['f1']:.3f}, sensitivity {100 * hw['sensitivity']:.1f} %, "
                f"{hw['fp_per_24h']:.1f} false alarms per 24 h",
                "measured (software); the hardware model is the seed-0 export", link("test", "final_test") + ", "
                + link("m6", "final_metrics (seed 0)")))
    out.append(("Reference without the hardware constraint: LightGBM on the same features",
                f"event-F1 {g['f1']['mean']:.3f} ± {g['f1']['std']:.3f} (paired Wilcoxon over patients against the "
                f"final model: p = {m['vs_lgbm']['p']:.3f}); an estimated {g['luts']:,.0f} LUTs as a tree circuit",
                "measured (software)", link("test", "final_test")))
    b = load("build")
    c, w = b["classifier_in_design"], b["whole_design"]
    out.append(("FPGA cost (Kria KV260, Vivado 2026.1, placed and routed)",
                f"classifier {c['lut']:,} LUTs, {c['ff']:,} flip-flops, {c['dsp']} DSP, {c['bram_tile']:g} BRAM; whole "
                f"design with the feature engine in the fabric {w['lut']:,} LUTs "
                f"({100 * w['lut'] / w['lut_available']:.2f} % of the device), {w['dsp']} DSP",
                "measured (build reports)", link("build", "build_results")))
    s = load("board")["steps"]
    lat, pw, rp, fc = s["3_latency"], s["6_power"], s["4_replay_bit_exact"], s["8_fault_campaign"]
    out.append(("Classifier latency and speed",
                f"{lat['cycles']} clock cycles ({lat['ns_at_100mhz']} ns at 100 MHz) on the board; "
                f"{b['classifier_fmax_mhz']} MHz maximum clock out of context",
                "measured (board; Vivado timing)", link("board", "kv260_results_full")))
    out.append(("Board power of the classifier",
                f"not resolved: running the classifier and self-test at one window per clock (100 MHz) changed the "
                f"board supply by {1e3 * pw['delta_w']:.1f} mW, less than the sensor's spread at idle (standard "
                f"deviation {1e3 * pw['idle_std_w']:.0f} mW, on-board INA260). Energy per decision: method fixed, "
                f"board runs pending",
                "measured, below the sensor's resolution", link("board", "kv260_results_full")))
    out.append(("Bit-exactness on the board",
                f"{rp['windows']:,} windows of {len(rp['recordings'])} recordings, {rp['mismatches_vs_golden']} "
                f"mismatches against the software model",
                "measured (board)", link("board", "kv260_results_full")))
    d9, fa = fc["detected_decision_9"], load("faults")
    sel = fa["selected_bist"]
    out.append(("Self-test fault coverage (single faults: truth-table bits flipped, comparator and LUT outputs stuck)",
                f"{fc['faults_injected']:,} faults injected on the board, one at a time; {d9['faults']:,} of them can "
                f"change a decision at the deployed threshold. The board's self-test ({fc['bist_vectors']:,} stored "
                f"windows, {fc['bist_selected_vectors']} of them selected for coverage from training patients) detected "
                f"{d9['detected']:,} of the {d9['faults']:,} ({d9['detected_pct']:.0f} %) and all "
                f"{fc['detected_observable']['faults']:,} faults that change any output; hardware and fault simulation "
                f"disagreed on {fc['hw_sw_mismatches']} faults. The {sel['vectors']} selected windows alone detect "
                f"{sel['detects_observable_pct']:.0f} % in simulation (truth-table faults; for the gate-level faults of the "
                f"SKY130 netlist see below)",
                "measured (board fault-injection campaign); simulated", link("board", "kv260_results_full") + ", "
                + link("faults", "fault_analysis")))
    a = load("asic")
    ar, cn = a["area_post_synthesis"], a["corners_no_wires"]
    t25, t37 = cn["classifier"]["tt_025C_1v80"], cn["classifier"]["tt_37C_interpolated"]
    out.append(("SKY130 standard cells, classifier alone (after synthesis, no wires)",
                f"{ar['classifier_um2']:,.0f} µm²; leakage {eng(t25['leakage_w'], 'W')} at 25 °C and "
                f"{eng(t37['leakage_w'], 'W')} at 37 °C (typical corner); energy per decision at one decision per "
                f"second, clock gated: {eng(t37['per_decision_1_per_s_gated_j'], 'J')} at 37 °C",
                "estimated (synthesis and gate-level simulation)", link("asic", "summary_sky130")))

    # gate level (decisions P30-P36): every collapsed stuck-at fault on every training window; each protection's
    # coverage measured on its own synthesised design. Post-synthesis estimates, no wires; place and route pending.
    g = load("gate")
    td = g["training_data"]
    fe, cv = td["faults_by_effect"], td["coverage"]
    out.append(("Gate-level faults of the SKY130 classifier (single stuck-at on every cell pin except clocks)",
                f"{g['faults_uncollapsed']:,} faults, {g['faults_collapsed']:,} after collapsing ({g['redundant_full_scan']} "
                f"proven redundant). Simulated on all {td['windows']:,} training windows ({td['recordings']:,} recordings): "
                f"{fe['any_output']:,} change an output, {fe['decision']:,} a decision, {fe['alarm_only']} only the alarm; "
                f"{td['faults_without_effect']:,} never act on the data",
                "simulated (gate level; checked against Icarus Verilog with the PDK cell models)", link("gate", "gate_faults")))
    hr = a["hourly_37C_tt"]

    def cov(c):
        return (f"detects {c['decision']['detected']:,} of {fe['decision']:,} decision-relevant and "
                f"{c['any_output']['detected']:,} of {fe['any_output']:,} output-relevant faults "
                f"({c['alarm_only']['detected']} of {fe['alarm_only']} alarm-only)")

    def energy(every, once, lat):
        return (f"energy per hour at 37 °C, one decision per second: "
                + (f"{eng(every, 'J')} with a self-test after every decision (worst-case fault latency {lat:.3f} s), "
                   if every is not None else "a self-test after every decision does not fit in the second, ")
                + f"{eng(once, 'J')} with one self-test per hour")

    st = "estimated (post-synthesis, no wires); coverage from gate-level fault simulation"
    du = load("dup")
    dh = du["energy"]["hourly_37C_tt"]
    out.append(("SKY130, duplication and comparison (two classifiers, comparator on output-valid, score, decision, alarm)",
                f"{du['synthesis']['area_um2']['total']:,.0f} µm²; {cov(cv['duplication'])}, concurrently; leakage "
                f"{eng(dh['leakage_w'], 'W')} at 37 °C; energy per decision at one decision per second, clock gated: "
                f"{eng(dh['per_decision_1_per_s_gated_j'], 'J')} at 37 °C, {eng(dh['per_hour_j'], 'J')} per hour (no test)",
                st, link("dup", "dup_baseline") + ", " + link("gate", "gate_faults")))
    for key, label in (("rom_gatedec", "stored self-test, windows selected at gate level"),
                       ("rom_gate_p4", "stored self-test, gate-level and alarm windows, one window per 4 cycles")):
        v = load(key)
        e = v["energy"]["tt_37C"]
        out.append((f"SKY130, {label} ({v['rom']['windows']} windows)",
                    f"{v['synthesis']['area_um2']['total']:,.0f} µm²; {cov(v['gate_level_faults']['coverage'])}; "
                    f"one self-test {v['gate_level_faults']['cycles_to_done']} cycles, {dur(e['self_test_duration_s'])}; "
                    + energy(e["per_hour_test_after_every_decision_j"], e["per_hour_1_test_j"],
                             e["fault_latency_after_every_decision_s"]),
                    st, link(key) + ", " + link("gate", "gate_faults")))
    h = hr["rom"]
    out.append(("SKY130, stored self-test with the 255 truth-table windows of the board",
                f"{ar['rom_design_total_um2']:,.0f} µm²; {cov(cv['rom'])}; "
                + energy(h["per_hour_test_after_every_decision_j"], h["per_hour_1_test_j"],
                         h["fault_latency_after_every_decision_s"]),
                st, link("asic", "summary_sky130") + ", " + link("gate", "gate_faults")))
    for cfg, gk in (("g2_4096_topup", "lbist_4k"), ("g2_16384_topup", "lbist_16k"), ("g2_32768", "lbist_32k")):
        c, h = a["lbist_configs"][cfg], hr[f"lbist_{cfg}"]
        stored = f" + {c['stored']} stored windows" if c["stored"] else ""
        every = h["per_hour_test_after_every_decision_j"] if h["fits_between_decisions"] else None
        out.append((f"SKY130, logic BIST as first built, level maps ({c['generated']:,} LFSR vectors{stored})",
                    f"{a['lbist_area_post_synthesis'][cfg]['total_um2']:,.0f} µm²; at truth-table level detects "
                    f"{c['decision_relevant']['pct']:.0f} % of the decision-relevant faults, at gate level "
                    f"{cv[gk]['decision']['pct']:.1f} %; " + energy(every, h["per_hour_1_test_j"],
                                                                     h["fault_latency_after_every_decision_s"]),
                    st, link("asic", "summary_sky130") + ", " + link("gate", "gate_faults")))
    for key, c in sorted(load("vv")["configs"].items(), key=lambda kv: kv[1]["info"]["generated_vectors"]):
        e, gl, inf = c["energy"]["tt_37C"], c["gate_level_faults"], c["info"]
        stored = f" + {inf['stored_windows']} stored windows" if inf["stored_windows"] else ""
        every = e["per_hour_test_after_every_decision_j"] if e["fits_between_decisions"] else None
        out.append((f"SKY130, logic BIST rebuilt, value drawn inside the threshold interval ({inf['generated_vectors']:,} "
                    f"LFSR vectors{stored})",
                    f"{c['synthesis']['area_um2']['total']:,.0f} µm²; {cov(gl['coverage'])}; "
                    + energy(every, e["per_hour_1_test_j"], e["fault_latency_after_every_decision_s"]),
                    st, link("vv", "lbist_vv")))
    ho = load("heldout")
    htd, hcl, hcv = ho["test_data"], ho["classes"], ho["coverage_of_test_relevant"]
    ms = hcv["rom_gatedec_126"]["missed_test_decision_faults"]
    out.append(("Gate-level faults on the 29 held-out patients (fault simulation only; no model scored)",
                f"{htd['windows']:,} windows ({htd['hours']:,.0f} h, {htd['recordings']} recordings): "
                f"{hcl['any_output']['on_test']:,} faults change an output and {hcl['decision']['on_test']:,} a decision; "
                f"{ho['acts_on_test_never_on_training']} never act on the training data (score only). Of the "
                f"{hcl['decision']['on_test']:,} that change a decision, the 126 gate-level windows detect "
                f"{hcv['rom_gatedec_126']['decision']['detected']:,}, the paced 225 windows "
                f"{hcv['rom_gate_p4_225']['decision']['detected']:,}, the rebuilt logic BIST 4k/16k/32k "
                + "/".join(f"{hcv[k]['decision']['pct']:.2f}" for k in ("lbist_vv_4k", "lbist_vv_16k", "lbist_vv_32k"))
                + " %, the logic BIST as first built "
                + "/".join(f"{hcv[k]['decision']['pct']:.2f}" for k in ("lbist_4k", "lbist_16k", "lbist_32k"))
                + f" %; the missed fault changes the score on {ms[0]['test_windows_changed']['score']} test windows and "
                f"{ms[0]['test_windows_changed']['decision']} decision (no training decision)",
                "simulated (gate level)", link("heldout", "gate_heldout")))
    at = g["atpg"]
    out.append(("SKY130, full-scan ATPG (manufacturing test, for reference)",
                f"{at['patterns']} patterns, {at['scan_cycles_one_chain']:,} cycles with one scan chain, scan flip-flops "
                f"+{at['scan_flop_area_um2']['added_by_scan_flops']:,.0f} µm²; detects all {at['faults_detected']:,} "
                f"testable faults",
                "simulated (own SAT-based ATPG)", link("gate", "gate_faults")))
    gd = load("rom_gatedec")
    ge = gd["energy"]["tt_37C"]
    assert dh["per_hour_j"] < ge["per_hour_test_after_every_decision_j"]
    assert du["synthesis"]["area_um2"]["total"] < gd["synthesis"]["area_um2"]["total"]
    fv = load("fviv")["designs"]
    out.append(("FPGA protections out of context (Vivado 2026.1, XCK26, 2.5 ns clock)",
                f"classifier {fv['classifier']['lut']} LUTs, {fv['classifier']['ff']} flip-flops; duplicate and comparator "
                f"{fv['duplicate']['lut']} LUTs, {fv['duplicate']['ff']} flip-flops, no BRAM; classifier with the 255 "
                f"stored windows {fv['selftest255']['lut']} LUTs, {fv['selftest255']['ff']} flip-flops, "
                f"{fv['selftest255']['bram_tile']:g} BRAM tiles; "
                + ("no DSP slices in any of the three" if all(v["dsp"] == 0 for v in fv.values()) else
                   ", ".join(f"{k} {v['dsp']} DSP" for k, v in fv.items())),
                "measured (Vivado reports, author's machine)", link("fviv", "fpga_protection_vivado")))
    out.append(("Which protection (decisions P36, P40; 37 °C, typical corner)",
                f"standard cells: duplication beats the self-test after every decision on area "
                f"({du['synthesis']['area_um2']['total']:,.0f} against {gd['synthesis']['area_um2']['total']:,.0f} µm²), "
                f"energy ({eng(dh['per_hour_j'], 'J')} against {eng(ge['per_hour_test_after_every_decision_j'], 'J')} per "
                f"hour), latency (no decision reported unflagged) and coverage. FPGA: duplication adds "
                f"{fv['duplicate']['lut'] - fv['classifier']['lut']} LUTs, the stored self-test "
                f"{fv['selftest255']['lut'] - fv['classifier']['lut']} LUTs and {fv['selftest255']['bram_tile']:g} BRAM "
                f"tiles; duplication has zero fault latency. Stored windows remain useful as a power-on or manufacturing "
                f"test without a scan chain",
                "estimated (SKY130); measured (Vivado reports)", link("dup", "dup_baseline") + ", " + link("rom_gatedec")
                + ", " + link("fviv", "fpga_protection_vivado")))
    return out


def table():
    lines = [BEGIN, "", "| Quantity | Result | Status | Source |", "|---|---|---|---|"]
    lines += [f"| {q} | {v} | {st} | {src} |" for q, v, st, src in rows()]
    lines += ["", "Generated by `python scripts/make_readme.py` from the files in the Source column.", "", END]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    txt = README.read_text()
    i, j = txt.index(BEGIN), txt.index(END) + len(END)
    new = txt[:i] + table() + txt[j:]
    if a.check:
        if new != txt:
            print("README.md results table is out of date: run python scripts/make_readme.py")
            return 1
        return 0
    README.write_text(new)
    print("README.md results table written")
    return 0


if __name__ == "__main__":
    sys.exit(main())
