#!/usr/bin/env python3
"""Numbers, tables and figures of the TVLSI paper, generated from the committed result files (decision P17).

Nothing in paper/tvlsi/generated/ or paper/tvlsi/figures/ is typed by hand: every value comes from a file in results/
or hw/ that a committed script produced. The LaTeX source uses only what the official TVLSI template loads (P28): no
siunitx, booktabs, multirow, xcolor or TikZ; units are written with textcomp (\\textmu, \\textdegree) and thin spaces.

Usage:  python scripts/paper/make_tvlsi.py [--check]
Output: paper/tvlsi/generated/numbers.tex, paper/tvlsi/generated/tab_*.tex, paper/tvlsi/figures/*.pdf
--check: regenerate the .tex files in memory and fail if any committed one differs (figures are not compared).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "paper" / "tvlsi"
GEN = OUT / "generated"
FIG = OUT / "figures"

SRC = {
    "fault": "results/tables/fault_analysis.json",
    "fault_table": "results/tables/fault_table.json",
    "curves": "results/tables/fault_coverage_curves.json",
    "final": "results/tables/final_test.json",
    "board": "hw/kv260/measured/kv260_board_kit_v6/kv260_results_full.json",
    "build": "hw/kv260/measured/vivado_2026.1_kit_v6/build_results.json",
    "asic": "results/asic/summary_sky130.json",
    "faultsim": "results/asic/fault_sim_rtl.json",
    "lbist": "results/asic/lbist_sky130.json",
    "gens": "results/asic/bist_generators.json",
    "synth": "results/asic/synth_sky130.json",
    "head": "export/n4_distill_s0/head.json",
    "thresholds": "export/n4_distill_s0/thresholds.json",
    "mapping": "export/n4_distill_s0/mapping.json",
    "prelayout": "results/asic/prelayout_rom.json",
}
LB = ("lbist_g2_32768", "lbist_g2_16384_topup", "lbist_g2_4096_topup")
CFG = {k: k.replace("lbist_", "") for k in LB}


def load() -> dict:
    return {k: json.loads((REPO / p).read_text()) for k, p in SRC.items()}


# ---------------------------------------------------------------- formatting (plain LaTeX, template packages only)
def n(x: int | float) -> str:
    """Integer with LaTeX thousands separator: 3{,}592."""
    s = f"{int(round(x)):,}"
    return s.replace(",", "{,}")


def f(x: float, d: int) -> str:
    s = f"{x:,.{d}f}"
    return s.replace(",", "{,}")


def sig(x: float, k: int = 3) -> str:
    """k significant digits, no exponent; thousands separator."""
    if x == 0:
        return "0"
    d = max(0, k - 1 - int(math.floor(math.log10(abs(x)))))
    return f(round(x, d), d)


def energy(j: float) -> str:
    """Energy with a prefix chosen so that the mantissa is 1..999 (3 significant digits)."""
    for scale, unit in ((1e-3, "mJ"), (1e-6, "\\textmu J"), (1e-9, "nJ"), (1e-12, "pJ")):
        if abs(j) >= scale:
            return f"{sig(j / scale)}\\,{unit}"
    return f"{sig(j / 1e-15)}\\,fJ"


def power(w: float) -> str:
    for scale, unit in ((1e-3, "mW"), (1e-6, "\\textmu W"), (1e-9, "nW"), (1e-12, "pW")):
        if abs(w) >= scale:
            return f"{sig(w / scale)}\\,{unit}"
    return f"{sig(w / 1e-15)}\\,fW"


def seconds(s: float) -> str:
    if s < 1:
        return f"{sig(s * 1e3)}\\,ms"
    return f"{sig(s, 3) if s < 100 else f(s, 0)}\\,s"


# ---------------------------------------------------------------- numbers
def numbers(D: dict) -> dict[str, str]:
    M = {}
    fa, ft, fin, bd, bu = D["fault"], D["fault_table"], D["final"], D["board"], D["build"]
    A, FS, G = D["asic"], D["faultsim"], D["gens"]
    th, hd, mp = D["thresholds"], D["head"], D["mapping"]

    # classifier
    M["NFeat"] = n(len(th["features"]))
    M["NComp"] = n(len(th["input_bits"]))
    M["NFeatBits"] = n(sum(int(x["width_bits"]) for x in th["features"]))
    M["NLut"] = n(len(mp["layers"][0]["inputs"]))
    M["MaxThr"] = n(max(len(x["thresholds"]) for x in th["features"]))
    M["LutK"] = n(len(mp["layers"][0]["inputs"][0]))
    M["DecThr"] = n(hd["decision_threshold"])
    M["AlarmK"] = n(hd["k"])
    M["AlarmN"] = n(hd["n"])
    M["NLutHalf"] = n(hd["groups"]["seizure"][1] - hd["groups"]["seizure"][0])
    final = next(r for r in fin if r["name"] == "n4_distill")
    M["TestFone"] = f(final["f1"]["mean"], 3)
    M["TestFoneSd"] = f(final["f1"]["std"], 3)
    M["TestSens"] = f(100 * final["sens"]["mean"], 1)
    M["TestFAday"] = f(final["fp"]["mean"], 1)

    # fault analysis on the training patients
    M["TrainWindowsM"] = f(fa["windows"] / 1e6, 1)
    M["TrainHours"] = n(fa["hours"])
    M["FaultsAll"] = n(ft["all"]["faults"])
    M["FaultsTT"] = n(ft["truth-table bit flipped"]["faults"])
    M["FaultsComp"] = n(ft["comparator output stuck at 0/1"]["faults"])
    M["FaultsLut"] = n(ft["LUT output stuck at 0/1"]["faults"])
    M["FaultsObs"] = n(ft["all"]["observable"])
    M["FaultsDec"] = n(ft["all"]["decision_relevant"])
    M["FaultsAlarm"] = n(ft["all"]["alarm_relevant"])
    M["FaultsDecTT"] = n(ft["truth-table bit flipped"]["decision_relevant"])
    M["NeverAddr"] = n(fa["truth_table"]["never_addressed"])
    M["NeverAddrPct"] = f(fa["truth_table"]["never_addressed_pct"], 0)
    M["Unreach"] = n(FS["faults"]["truth_table_entries_unreachable"])
    M["ReachNeverAddr"] = n(fa["truth_table"]["never_addressed"] - FS["faults"]["truth_table_entries_unreachable"])
    M["RareEntries"] = n(fa["truth_table"]["entries_addressed_fewer_than_10_times"])
    op = fa["operating_points"]["9"]
    M["WorstTTPct"] = f(op["worst_truth_table_fault_decision_changes_pct"], 2)
    M["WorstSAPct"] = f(op["worst_stuck_at_fault_decision_changes_pct"], 2)
    M["MedianTTDec"] = n(op["median_relevant_truth_table_fault_decision_changes"])
    M["ConsecPct"] = f(op["rom_bist_detects"]["decision_relevant"], 1)
    M["ConsecAlarmPct"] = f(op["rom_bist_detects"]["alarm_relevant"], 1)
    M["ConsecTTPct"] = f(100 * ft["truth-table bit flipped"]["detected_consecutive"]
                         / ft["truth-table bit flipped"]["decision_relevant"], 1)
    rnd = dict(D["curves"]["curves"]["random training windows"])
    M["RandomPct"] = f(rnd[1024], 1)
    M["SelVectors"] = n(fa["selected_bist"]["vectors"])
    M["SelLowerBound"] = n(fa["selected_bist"]["lower_bound_vectors"])
    M["Candidates"] = n(fa["candidate_vectors"])
    sens = fa["operating_points"]["-7"]
    M["SensThr"] = n(sens["threshold"])
    M["WorstSASensPct"] = f(sens["worst_stuck_at_fault_decision_changes_pct"], 1)

    # KV260
    b2, b8 = bd["steps"]["2_bist"], bd["steps"]["8_fault_campaign"]
    M["FpgaVectors"] = n(b2["vectors"])
    M["FpgaCycles"] = n(b2["cycles"])
    M["FpgaMHz"] = n(b2["clock_mhz"])
    M["FpgaTestUs"] = f(b2["cycles"] / b2["clock_mhz"], 1)
    M["FpgaLatency"] = n(bd["steps"]["3_latency"]["cycles"])
    M["ReplayWindows"] = n(bd["steps"]["4_replay_bit_exact"]["windows"])
    M["ReplayRecordings"] = n(len(bd["steps"]["4_replay_bit_exact"]["recordings"]))
    M["CampaignFaults"] = n(b8["faults_injected"])
    M["CampaignMismatch"] = n(b8["hw_sw_mismatches"])
    M["CampaignSeconds"] = f(b8["seconds"], 0)
    M["CampaignMsPerFault"] = f(b8["ms_per_fault"], 1)
    M["CampaignDec"] = n(b8["detected_decision_9"]["detected"])
    M["CampaignDecTwo"] = n(b8["detected_decision_2"]["detected"])
    M["CampaignDecSens"] = n(b8["detected_decision_-7"]["detected"])
    M["CampaignAlarm"] = n(b8["detected_alarm_9"]["detected"])
    M["CampaignObs"] = n(b8["detected_observable"]["detected"])
    ooc, cid, core, whole = (bu["classifier_out_of_context"], bu["classifier_in_design"],
                             bu["seizelut_core_in_design"], bu["whole_design"])
    M["OocLut"] = n(ooc["lut"])
    M["OocFF"] = n(ooc["ff"])
    M["OocFmax"] = f(float(bu["classifier_fmax_mhz"]), 0)
    M["CidLut"] = n(cid["lut"])
    M["CoreLut"] = n(core["lut"])
    M["CoreBram"] = f(core["bram_tile"], 1)
    M["WholeLut"] = n(whole["lut"])
    M["WholeLutPct"] = f(100 * whole["lut"] / whole["lut_available"], 1)
    M["WholeDsp"] = n(whole["dsp"])
    M["Wns"] = f(bu["timing_design"]["wns_ns"], 1)

    # SKY130
    syn = D["synth"]
    M["YosysVer"] = syn["tool"].split()[1]
    ap = A["area_post_synthesis"]
    M["AreaCls"] = n(ap["classifier_um2"])
    M["AreaRomVec"] = n(ap["rom_vectors_um2"])
    M["AreaRomCtl"] = n(ap["rom_controller_um2"])
    M["AreaRom"] = n(ap["rom_design_total_um2"])
    M["AreaRomVecPct"] = f(100 * ap["rom_vectors_um2"] / ap["rom_design_total_um2"], 0)
    M["NandCls"] = n(syn["modules"]["lutnet_classifier_plain"]["nand2_equivalents"])
    M["CellsCls"] = n(syn["modules"]["lutnet_classifier_plain"]["cells"])
    la = A["lbist_area_post_synthesis"]
    for key, name in (("g2_32768", "Lbig"), ("g2_16384_topup", "Lmid"), ("g2_4096_topup", "Lsmall")):
        c = A["lbist_configs"][key]
        M[f"Area{name}"] = n(la[key]["total_um2"])
        M[f"AreaST{name}"] = n(la[key]["self_test_logic_um2"])
        M[f"Save{name}"] = f(100 * (1 - la[key]["total_um2"] / ap["rom_design_total_um2"]), 0)
        M[f"Gen{name}"] = n(c["generated"])
        M[f"Stored{name}"] = n(c["stored"])
        M[f"Cycles{name}"] = n(c["cycles"])
        M[f"All{name}"] = n(c["all"]["detected"])
        M[f"Obs{name}"] = n(c["change_an_output"]["detected"])
    M["AllRom"] = n(A["rom_design_coverage"]["all"]["detected"])
    M["AreaRomMm"] = f(ap["rom_design_total_um2"] / 1e6, 3)
    M["AreaLmidMm"] = f(la["g2_16384_topup"]["total_um2"] / 1e6, 3)
    M["AreaClsMm"] = f(ap["classifier_um2"] / 1e6, 3)
    M["MissedGOne"] = n(sum(G["generators"]["G1"]["missed_at_nmax_by_type"].values()))
    M["Detectable"] = n(FS["faults"]["all"] - FS["faults"]["truth_table_entries_unreachable"])
    M["RomCycles"] = n(FS["designs"]["rom"]["fault_free_run"]["cycles"])
    M["NotOutputLmid"] = n(FS["designs"]["g2_16384_topup"]["detected_but_never_changing_an_output_on_training_data"])
    M["XcheckSample"] = n(FS["designs"]["rom"]["cross_check_plain_rtl_iverilog"]["faults"])
    M["MisrBits"] = n(G["misr"]["bits"])
    M["LfsrBits"] = n(G["lfsr"]["bits"])
    for kind, name in (("G1", "GOne"), ("G2", "GTwo")):
        cur = G["generators"][kind]["curve_detected"]
        M[f"Cov{name}At"] = n(cur["4096"])
        M[f"Cov{name}Max"] = n(cur["32768"])
        M[f"Cov{name}Small"] = n(cur["64"])
    H = A["hourly_37C_tt"]
    rom = H["rom"]
    M["RomTestMs"] = f(rom["self_test_duration_s"] * 1e3, 1)
    M["RomLatency"] = f(rom["fault_latency_after_every_decision_s"], 3)
    M["RomHourEvery"] = energy(rom["per_hour_test_after_every_decision_j"])
    M["RomHourOnce"] = energy(rom["per_hour_1_test_j"])
    M["RomLeak"] = power(rom["leakage_w"])
    M["RomTestE"] = energy(rom["self_test_dynamic_j"])
    M["ClsHour"] = energy(H["classifier"]["no_test_j"])
    M["ClsLeak"] = power(H["classifier"]["leakage_w"])
    mid = H["lbist_g2_16384_topup"]
    M["LmidHourEvery"] = energy(mid["per_hour_test_after_every_decision_j"])
    M["LmidHourOnce"] = energy(mid["per_hour_1_test_j"])
    M["LmidLatencyEvery"] = f(mid["fault_latency_after_every_decision_s"], 3)
    M["LmidLatencyOnce"] = f(mid["fault_latency_once_per_hour_s"], 1)
    M["LmidTestMs"] = f(mid["self_test_duration_s"] * 1e3, 0)
    M["LmidTestE"] = energy(mid["self_test_dynamic_j"])
    M["LmidLeak"] = power(mid["leakage_w"])
    M["LbigTestS"] = f(H["lbist_g2_32768"]["self_test_duration_s"], 4)
    M["LbigHourOnce"] = energy(H["lbist_g2_32768"]["per_hour_1_test_j"])
    M["LsmallHourEvery"] = energy(H["lbist_g2_4096_topup"]["per_hour_test_after_every_decision_j"])
    X = A["schedule_crossover_s"]
    for key, name in (("lbist_g2_32768", "Lbig"), ("lbist_g2_16384_topup", "Lmid"), ("lbist_g2_4096_topup", "Lsmall")):
        M[f"BreakTT{name}"] = sig(X[key]["tt"], 2)
        M[f"BreakSS{name}"] = sig(X[key]["ss"], 2)
        M[f"BreakFF{name}"] = sig(X[key]["ff"], 2)
    C = A["corners_no_wires"]
    M["RomDynDec"] = energy(C["rom"]["tt_37C_interpolated"]["dynamic_energy_per_decision_j"])
    M["RomPerDec"] = energy(C["rom"]["tt_37C_interpolated"]["per_decision_1_per_s_gated_j"])
    M["ClsDynDec"] = energy(C["classifier"]["tt_37C_interpolated"]["dynamic_energy_per_decision_j"])
    M["RomLeakFF"] = power(C["rom"]["ff_37C_interpolated"]["leakage_w"])
    M["RomLeakSS"] = power(C["rom"]["ss_37C_interpolated"]["leakage_w"])
    M["RomLeakTTtwentyfive"] = power(C["rom"]["tt_025C_1v80"]["leakage_w"])
    M["RomTestCyclesMinPeriod"] = f(C["rom"]["tt_025C_1v80"]["min_clock_period_ns"], 1)
    rom_blocks = C["rom"]["tt_37C_interpolated"]["leakage_by_block_w"]
    M["RomLeakVecPct"] = f(100 * rom_blocks["u_rom"] / sum(rom_blocks.values()), 0)
    M["XcheckLeak"] = f(A["cross_check_cell_models"]["leakage_ratio"], 3)
    M["XcheckDyn"] = f(A["cross_check_cell_models"]["dynamic_ratio"], 3)
    V = A["verification_rom_design"]
    M["GateWindows"] = n(V["gate_windows"])
    pl = D["prelayout"]
    M["WindowsPower"] = n(pl["windows_power"])
    M["ClockKHz"] = f(pl["clock_hz"] / 1e3, 3)
    M["GateRecordings"] = n(len(pl["check"]["segments"]))
    return M


def numbers_tex(M: dict[str, str]) -> str:
    lines = ["% Generated by scripts/paper/make_tvlsi.py from the committed result files. Do not edit by hand."]
    for k in sorted(M):
        assert k.isalpha(), f"LaTeX macro names must be letters only: {k}"
        lines.append(f"\\newcommand{{\\{k}}}{{{M[k]}}}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- tables
def tab_faults(D: dict) -> str:
    ft = D["fault_table"]
    rows = [("Truth-table bit flip", "truth-table bit flipped"),
            ("Comparator s-a-0/1", "comparator output stuck at 0/1"),
            ("LUT output s-a-0/1", "LUT output stuck at 0/1"),
            ("All", "all")]
    body = []
    for label, key in rows:
        r = ft[key]
        line = (f"{label} & {n(r['faults'])} & {n(r['observable'])} & {n(r['decision_relevant'])} & "
                f"{n(r['alarm_relevant'])} & {n(r['detected_consecutive'])} & {n(r['detected_random'])} & "
                f"{n(r['detected_selected'])} \\\\")
        body.append(("\\hline\n" if key == "all" else "") + line)
    sep = "@{\\hspace{3pt}}"
    return ("% Generated by scripts/paper/make_tvlsi.py (results/tables/fault_table.json).\n"
            f"\\begin{{tabular}}{{@{{}}l{sep}r{sep}r{sep}r{sep}r{sep}r{sep}r{sep}r@{{}}}}\n\\hline\n"
            " & & \\multicolumn{3}{c}{Change an} & \\multicolumn{3}{c}{Detected by} \\\\\n"
            "Fault class & Faults & output & decision & alarm & Consec. & Rand. & Sel. \\\\\n"
            " & & & & & 1{,}024 & 1{,}024 & 255 \\\\\n\\hline\n"
            + "\n".join(body) + "\n\\hline\n\\end{tabular}\n")


def tab_designs(D: dict) -> str:
    A, FS = D["asic"], D["faultsim"]
    ap, la, H = A["area_post_synthesis"], A["lbist_area_post_synthesis"], A["hourly_37C_tt"]
    rom_area = ap["rom_design_total_um2"]
    rows = [("ROM", "--", n(D["fault"]["selected_bist"]["vectors"]), "rom", rom_area, FS["designs"]["rom"])]
    for key in LB:
        c = A["lbist_configs"][CFG[key]]
        label = {"lbist_g2_32768": "LBIST 32k", "lbist_g2_16384_topup": "LBIST 16k$^\\ast$",
                 "lbist_g2_4096_topup": "LBIST 4k"}[key]
        rows.append((label, n(c["generated"]), n(c["stored"]), key, la[CFG[key]]["total_um2"], FS["designs"][CFG[key]]))
    body = []
    for label, gen, sto, key, area, d in rows:
        h = H[key]
        save = "--" if key == "rom" else f"$-${f(100 * (1 - area / rom_area), 0)}\\,\\%"
        body.append(f"{label} & {gen} & {sto} & {f(h['self_test_duration_s'] * 1e3, 1)} & {n(area)} & {save} & "
                    f"{power(h['leakage_w'])} & {energy(h['self_test_dynamic_j'])} & "
                    f"{n(d['decision_relevant']['detected'])} & {n(d['change_an_output']['detected'])} & "
                    f"{n(d['all']['detected'])} & {n(d['undetected']['reachable'])} \\\\")
    cls = H["classifier"]
    F = FS["faults"]
    return ("% Generated by scripts/paper/make_tvlsi.py (results/asic/summary_sky130.json, fault_sim_rtl.json).\n"
            "\\begin{tabular}{@{}lrrrrrrrrrrr@{}}\n\\hline\n"
            " & \\multicolumn{2}{c}{Test vectors} & Test & \\multicolumn{2}{c}{Area (\\textmu m$^2$)} & "
            "\\multicolumn{2}{c}{37\\,\\textdegree C, tt} & \\multicolumn{4}{c}{Faults detected (RTL fault simulation)} "
            "\\\\\n"
            "Self-test & Generated & Stored & time & Total & vs.\\ ROM & Leakage & Test energy & Decision & Output & "
            "All & Missed$^\\dagger$ \\\\\n"
            f" & & & (ms) & & & & & ({n(F['change_a_decision_on_training_data'])}) & "
            f"({n(F['change_an_output_on_training_data'])}) & ({n(F['all'])}) & \\\\\n\\hline\n"
            f"None (classifier) & -- & -- & -- & {n(ap['classifier_um2'])} & -- & {power(cls['leakage_w'])} & -- & "
            "-- & -- & -- & -- \\\\\n"
            + "\n".join(body) + "\n\\hline\n\\end{tabular}\n")


def tab_schedules(D: dict) -> str:
    A = D["asic"]
    H, X = A["hourly_37C_tt"], A["schedule_crossover_s"]
    names = {"rom": "ROM", "lbist_g2_32768": "LBIST 32k", "lbist_g2_16384_topup": "LBIST 16k$^\\ast$",
             "lbist_g2_4096_topup": "LBIST 4k"}
    body = [f"No self-test & \\multicolumn{{4}}{{c}}{{{energy(H['classifier']['no_test_j'])} per hour; faults never "
            "detected} & -- \\\\"]
    for key in ("rom",) + LB:
        h = H[key]
        if h["fits_between_decisions"]:
            every = energy(h["per_hour_test_after_every_decision_j"])
            lat = f"{f(h['fault_latency_after_every_decision_s'], 3)}"
        else:
            every, lat = "--$^\\S$", "--"
        brk = "--" if key == "rom" else f"{sig(X[key]['tt'], 2)} / {sig(X[key]['ss'], 2)} / {sig(X[key]['ff'], 2)}"
        body.append(f"{names[key]} & {every} & {lat} & {energy(h['per_hour_1_test_j'])} & "
                    f"{f(h['fault_latency_once_per_hour_s'], 3)} & {brk} \\\\")
    sep = "@{\\hspace{4pt}}"
    return ("% Generated by scripts/paper/make_tvlsi.py (results/asic/summary_sky130.json: hourly_37C_tt, "
            "schedule_crossover_s).\n"
            f"\\begin{{tabular}}{{@{{}}l{sep}r{sep}r{sep}r{sep}r{sep}c@{{}}}}\n\\hline\n"
            " & \\multicolumn{2}{c}{Test every second} & \\multicolumn{2}{c}{Test every hour} & Break-even (s) \\\\\n"
            "Design & Energy/h & Latency (s) & Energy/h & Latency (s) & tt / ss / ff \\\\\n\\hline\n"
            + "\n".join(body) + "\n\\hline\n\\end{tabular}\n")


def tab_fpga(D: dict) -> str:
    bu = D["build"]
    rows = [("Classifier, out of context", bu["classifier_out_of_context"], f(float(bu["classifier_fmax_mhz"]), 0)),
            ("Classifier, fault injection", bu["classifier_in_design"], "--"),
            ("Core$^\\dagger$", bu["seizelut_core_in_design"], "--"),
            ("Whole design", bu["whole_design"], "100$^\\ast$")]
    body = [f"{lab} & {n(r['lut'])} & {n(r['ff'])} & {f(r['bram_tile'], 1) if r['bram_tile'] % 1 else n(r['bram_tile'])}"
            f" & {n(r['dsp'])} & {fm} \\\\" for lab, r, fm in rows]
    return ("% Generated by scripts/paper/make_tvlsi.py (hw/kv260/measured/vivado_2026.1_kit_v6/build_results.json).\n"
            "\\begin{tabular}{@{}lrrrrr@{}}\n\\hline\n"
            "Block & LUT & FF & BRAM & DSP & MHz \\\\\n\\hline\n" + "\n".join(body) + "\n\\hline\n\\end{tabular}\n")


# ---------------------------------------------------------------- figures (matplotlib; palette validated, light surface)
BLUE, ORANGE, AQUA, YELLOW, MAGENTA = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"


def _style(plt):
    plt.rcParams.update({
        "font.family": "serif", "font.serif": ["STIXGeneral", "DejaVu Serif"], "mathtext.fontset": "stix",
        "font.size": 8, "axes.labelsize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7,
        "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
        "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.6,
        "lines.linewidth": 1.4, "lines.markersize": 4, "pdf.fonttype": 42, "savefig.bbox": "tight",
        "savefig.pad_inches": 0.02})


def fig_coverage(D: dict, path: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    _style(plt)
    cur = D["curves"]["curves"]
    G = D["gens"]["generators"]
    total = D["gens"]["faults_decision_relevant"]
    fig, ax = plt.subplots(figsize=(3.45, 2.75))
    series = [
        ("Stored: coverage-selected windows", cur["coverage-selected (ours)"], BLUE, "o", "-"),
        ("Stored: random training windows", cur["random training windows"], ORANGE, "s", "-"),
        ("Stored: consecutive windows", cur["consecutive windows of one recording"], AQUA, "^", "-"),
        ("On chip: LFSR, level maps (G2)", [(int(k), 100 * v / total) for k, v in G["G2"]["curve_detected"].items()],
         MAGENTA, "D", "--"),
        ("On chip: LFSR, uniform bits (G1)", [(int(k), 100 * v / total) for k, v in G["G1"]["curve_detected"].items()],
         YELLOW, "v", "--"),
    ]
    for label, pts, col, mk, ls in series:
        x = [p[0] for p in pts]
        y = [p[1] for p in pts]
        # markers evenly spaced along the curve (display space), so the series differ in grey-scale print too
        ax.plot(x, y, color=col, ls=ls, lw=1.4, label=label, zorder=3, marker=mk, ms=3.4, markevery=0.1,
                markeredgecolor="white", markeredgewidth=0.4)
    ax.set_xscale("log", base=2)
    ax.set_xlim(1, 32768)
    ax.set_ylim(0, 102)
    ax.set_xticks([1, 4, 16, 64, 256, 1024, 4096, 16384])
    ax.set_xticklabels(["1", "4", "16", "64", "256", "1k", "4k", "16k"])
    ax.set_xlabel("Number of self-test vectors")
    ax.set_ylabel(f"Decision-relevant faults\ndetected (\\% of {total:,})".replace("\\%", "%"))
    ax.grid(True, color=GRID, lw=0.5, zorder=0)
    ax.axvline(255, color=INK2, lw=0.6, ls=":", zorder=1)
    ax.text(255 * 1.08, 4, "255", color=INK2, fontsize=6.5)
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.22), ncol=2, frameon=False, handlelength=2.2,
              columnspacing=1.0, fontsize=6.5)
    fig.savefig(path)
    plt.close(fig)


def fig_schedule(D: dict, path: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    _style(plt)
    A = D["asic"]
    H, C = A["hourly_37C_tt"], A["corners_no_wires"]
    fig, ax = plt.subplots(figsize=(3.45, 2.2))
    T = np.unique(np.round(np.logspace(0, math.log10(3600), 200)).astype(int))
    names = {"rom": ("Stored windows (ROM)", BLUE, "-"), "lbist_g2_16384_topup": ("Logic BIST 16k + 3", ORANGE, "--"),
             "lbist_g2_4096_topup": ("Logic BIST 4k + 22", AQUA, "-."),
             "lbist_g2_32768": ("Logic BIST 32k", MAGENTA, ":")}
    for key in ("rom", "lbist_g2_16384_topup", "lbist_g2_4096_topup"):
        h = H[key]
        dyn = C[key]["tt_37C_interpolated"]["dynamic_energy_per_decision_j"]
        # same formula as summarise_asic.hourly(): leakage once over the hour + 3,600 decisions + 3,600/T self-tests
        base = 3600 * h["leakage_w"] + 3600 * dyn
        assert h["fits_between_decisions"]
        t = T
        e = base + (3600 / t) * h["self_test_dynamic_j"]
        lab, col, ls = names[key]
        ax.plot(t, e * 1e6, color=col, ls=ls, lw=1.4, label=lab, zorder=3)
        # check the end points against the summary
        assert abs(e[-1] - h["per_hour_1_test_j"]) / h["per_hour_1_test_j"] < 1e-9
        if h["fits_between_decisions"]:
            assert abs(e[0] - h["per_hour_test_after_every_decision_j"]) / h["per_hour_test_after_every_decision_j"] < 1e-9
    cls = H["classifier"]["no_test_j"] * 1e6
    ax.axhline(cls, color=INK2, lw=0.8, ls=(0, (1, 1)), zorder=2)
    ax.text(1.1, cls * 0.80, "classifier, no self-test", color=INK2, fontsize=6.5, va="top")
    for key in ("lbist_g2_16384_topup",):
        x = A["schedule_crossover_s"][key]["tt"]
        ax.axvline(x, color=INK2, lw=0.6, ls=":", zorder=1)
        ax.text(x * 1.08, 2000, f"{x:.0f} s", color=INK2, fontsize=6.5)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(1, 3600)
    ax.set_ylim(40, 4000)
    ax.set_xticks([1, 10, 60, 600, 3600])
    ax.set_xticklabels(["1 s", "10 s", "1 min", "10 min", "1 h"])
    ax.set_yticks([50, 100, 200, 500, 1000, 2000])
    ax.set_yticklabels(["50", "100", "200", "500", "1000", "2000"])
    ax.set_xlabel("Interval between self-tests")
    ax.set_ylabel("Energy per hour (µJ), 37 °C, tt")
    ax.grid(True, which="major", color=GRID, lw=0.5, zorder=0)
    ax.legend(loc="upper right", frameon=False, handlelength=2.4, borderaxespad=0.2)
    fig.savefig(path)
    plt.close(fig)


def fig_arch(D: dict, path: Path):
    """Block diagram: classifier datapath and the two self-test schemes; every number taken from D."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch
    _style(plt)
    fig, ax = plt.subplots(figsize=(7.1, 1.75))
    ax.set_xlim(0, 100)
    ax.set_ylim(8.5, 30)
    ax.axis("off")

    def box(x, y, w, h, text, fill="#ffffff", edge=INK2, lw=0.8, size=7, weight="normal"):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.25,rounding_size=0.8", fc=fill, ec=edge,
                                    lw=lw, zorder=2))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=size, color=INK, zorder=3,
                weight=weight, linespacing=1.15)

    def arrow(x0, y0, x1, y1, col=INK2):
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0),
                    arrowprops=dict(arrowstyle="-|>", color=col, lw=0.8, shrinkA=0, shrinkB=0,
                                    mutation_scale=7), zorder=1)

    cls_fill = "#e8f1fb"
    th, hd, mp, G = D["thresholds"], D["head"], D["mapping"], D["gens"]
    nf, nc, nl = len(th["features"]), len(th["input_bits"]), len(mp["layers"][0]["inputs"])
    k = len(mp["layers"][0]["inputs"][0])
    nsel = D["fault"]["selected_bist"]["vectors"]
    H = D["asic"]["hourly_37C_tt"]
    rom_ms = H["rom"]["self_test_duration_s"] * 1e3
    mid_s = H["lbist_g2_16384_topup"]["self_test_duration_s"]
    # datapath (top row)
    box(0.5, 20, 11, 7.5, f"Integer\nfront end\n{nf} features/s")
    box(15, 20, 6, 7.5, "MUX")
    box(24.5, 20, 13, 7.5, f"{nc} threshold\ncomparators\n(thermometer)", fill=cls_fill)
    box(40.5, 20, 13, 7.5, f"{nl} LUT{k} neurons\n(learned truth\ntables)", fill=cls_fill)
    box(56.5, 20, 13, 7.5, "Popcount score\nseizure $-$\nbackground", fill=cls_fill)
    box(72.5, 20, 12, 7.5, f"Decision\nscore $\\geq$ {hd['decision_threshold']};\nalarm {hd['k']} of {hd['n']}", fill=cls_fill)
    box(87.5, 20, 12, 7.5, "Response\ncheck", fill="#fdeee8")
    for x0, x1 in ((11.5, 15), (21, 24.5), (37.5, 40.5), (53.5, 56.5), (69.5, 72.5), (84.5, 87.5)):
        arrow(x0, 23.75, x1, 23.75)
    ax.text(47, 28.9, "classifier under test (fault model: truth-table bits, comparator and LUT outputs)",
            ha="center", fontsize=6.5, color=INK2)
    # self-test (a): stored windows
    box(0.5, 9.5, 28, 7.5, f"(a) Stored windows (ROM): {nsel}\ncoverage-selected training windows\n"
        "+ expected score, decision, alarm", fill="#fdeee8", size=6.5)
    # self-test (b): logic BIST
    box(32, 9.5, 36, 7.5, f"(b) Logic BIST: {G['lfsr']['bits']}-bit LFSR $\\rightarrow$ phase shifter $\\rightarrow$\nlevel maps "
        "(3 bits per feature, valid thermometer\ncodes) + a few stored top-up windows", fill="#fdeee8", size=6.6)
    box(71.5, 9.5, 28, 7.5, f"(a) compare every vector, count errors\n(b) {G['misr']['bits']}-bit MISR, one golden signature\n"
        "$\\rightarrow$ pass / fail after each test", fill="#fdeee8", size=6.5)
    arrow(14, 17.0, 16.5, 20)
    arrow(50, 17.0, 20.5, 20)
    arrow(93.5, 20, 88, 17.0)
    fig.savefig(path)
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    D = load()
    files = {
        GEN / "numbers.tex": numbers_tex(numbers(D)),
        GEN / "tab_faults.tex": tab_faults(D),
        GEN / "tab_designs.tex": tab_designs(D),
        GEN / "tab_schedules.tex": tab_schedules(D),
        GEN / "tab_fpga.tex": tab_fpga(D),
    }
    if a.check:
        bad = [p for p, s in files.items() if not p.exists() or p.read_text() != s]
        for p in bad:
            print(f"out of date: {p.relative_to(REPO)}")
        return 1 if bad else 0
    GEN.mkdir(parents=True, exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    for p, s in files.items():
        p.write_text(s)
    fig_coverage(D, FIG / "coverage.pdf")
    fig_schedule(D, FIG / "schedule.pdf")
    fig_arch(D, FIG / "architecture.pdf")
    print("wrote", ", ".join(str(p.relative_to(REPO)) for p in list(files) +
                             [FIG / "coverage.pdf", FIG / "schedule.pdf", FIG / "architecture.pdf"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
