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
    out.append(("Seizure detection, 29 held-out patients (5 seeds, scored once)",
                f"event-F1 {m['f1']['mean']:.3f} ± {m['f1']['std']:.3f}; sensitivity {100 * m['sens']['mean']:.1f} %; "
                f"{m['fp']['mean']:.1f} false alarms per 24 h (SzCORE event scoring); "
                f"dataset-paper scoring: sensitivity {100 * m['paper_sens']:.1f} % at {m['paper_fa_h']:.2f} false alarms per hour",
                "measured (software model, bit-exact with the hardware)", link("test", "final_test")))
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
                f"{sel['detects_observable_pct']:.0f} % in simulation; the SKY130 designs store only these",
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

    fs = (load("faultsim") or {}).get("designs", {})
    hr = a.get("hourly_37C_tt", {})

    def coverage(name):
        """Measured coverage (RTL fault simulation) or None; only results whose cross-checks agree are used."""
        r = fs.get(name)
        if not r or not (r["fault_free_run"]["ok"] and r["cross_check_python_model"]["disagree"] == 0
                         and r["cross_check_plain_rtl_iverilog"]["agree"] == r["cross_check_plain_rtl_iverilog"]["faults"]):
            return None
        d, al = r["decision_relevant"], r["all"]
        return f"detects {d['detected']:,} of {d['of']:,} decision-relevant faults and {al['detected']:,} of {al['of']:,} in all,"

    def selftest_row(label, key, cov_key, area_um2, stored_note, cov_note):
        cov = coverage(cov_key)
        h = hr.get(key)
        txt = f"{area_um2:,.0f} µm²{stored_note}; " + (cov + cov_note if cov else "coverage not measured yet")
        if h:
            every = h["per_hour_test_after_every_decision_j"]
            txt += (f"; leakage {eng(h['leakage_w'], 'W')} at 37 °C; one self-test {dur(h['self_test_duration_s'])}, "
                    f"{eng(h['self_test_dynamic_j'], 'J')}; energy per hour at 37 °C with one decision per second: "
                    + (f"{eng(every, 'J')} with a self-test after every decision (worst-case fault latency "
                       f"{h['fault_latency_after_every_decision_s']:.3f} s)" if every is not None else
                       "a self-test after every decision does not fit in the second")
                    + f", {eng(h['per_hour_1_test_j'], 'J')} with one self-test per hour (fault latency up to one hour)")
        out.append((label, txt, "estimated" + ("; coverage from RTL fault simulation, not the board" if cov else ""),
                    link("asic", "summary_sky130") + (", " + link("faultsim", "fault_sim_rtl") if cov else "")))

    s8 = load("board")["steps"]["8_fault_campaign"]
    selftest_row("SKY130, classifier with the 255-window stored self-test (ROM): the headline design", "rom", "rom",
                 ar["rom_design_total_um2"],
                 f" (the stored windows are {100 * ar['rom_vectors_um2'] / ar['rom_design_total_um2']:.0f} %)",
                 f" in RTL fault simulation (the same stored-window self-test, with {s8['bist_vectors']:,} windows, "
                 f"detected {s8['detected_decision_9']['detected']:,} of {s8['detected_decision_9']['faults']:,} on the board)")
    lb = load("lbist")
    if lb:
        for name, r in sorted(lb["configs"].items(), key=lambda kv: -kv[1]["info"]["generated_vectors"]):
            i = r["info"]
            stored = f" + {i['stored_windows']} stored windows" if i["stored_windows"] else ""
            role = ": the second contribution, placed and routed" if f"lbist_{name}" == a.get("headline", {}).get("second") else ""
            selftest_row(f"SKY130, classifier with logic BIST ({i['generated_vectors']:,} LFSR vectors{stored}){role}",
                         f"lbist_{name}", name, r["area"]["total_um2"], "",
                         " in RTL fault simulation (not on the board; faults inside the self-test logic are not simulated)")
    hd, xo = a.get("headline"), a.get("schedule_crossover_s", {})
    if hd and hd["design"] in hr and hd["second"] in hr:
        h, sc = hr[hd["design"]], hr[hd["second"]]
        lbs = sorted(xo, key=lambda k: xo[k]["tt"])
        out.append(("SKY130 self-test schedule (decision P26; 37 °C, typical corner, one decision per second)",
                    f"headline: the ROM design with a self-test after every decision, worst-case fault latency "
                    f"{h['fault_latency_after_every_decision_s']:.3f} s, {eng(h['per_hour_test_after_every_decision_j'], 'J')} "
                    f"per hour. Second: logic BIST `{hd['second'].removeprefix('lbist_')}`, the same decision-relevant "
                    f"coverage with {100 * hd['second_area_saving']:.0f} % less area and "
                    f"{eng(sc['per_hour_1_test_j'], 'J')} per hour with one self-test per hour (ROM design "
                    f"{eng(h['per_hour_1_test_j'], 'J')}; fault latency up to one hour). Logic BIST uses less energy than "
                    "the ROM design when the self-test runs less often than once every "
                    + ", ".join(f"{xo[k]['tt']:.2g} s (`{k.removeprefix('lbist_')}`)" for k in lbs),
                    "estimated", link("asic", "summary_sky130")))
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
