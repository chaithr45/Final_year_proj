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
    # gate level, duplication, gate-level window selection, FPGA protection (decisions P30-P36)
    "gate": "results/asic/gate_faults.json",
    "xcheck": "results/asic/gate_faults_xcheck.json",
    "dup": "results/asic/dup_baseline.json",
    "gsel": "results/asic/gate_select.json",
    "rom_gatedec": "results/asic/rom_gatedec.json",
    "rom_gate": "results/asic/rom_gate.json",
    "rom_gate_p4": "results/asic/rom_gate_p4.json",
    "rom_alarm": "results/asic/rom_alarm.json",
    "rom_alarm_p4": "results/asic/rom_alarm_p4.json",
    "lcurve": "results/asic/lbist_gate_curve.json",
    # value-varying logic BIST, held-out relevance, Vivado out-of-context protections (decisions P37-P40)
    "vv": "results/asic/lbist_vv.json",
    "heldout": "results/asic/gate_heldout.json",
    "fviv": "results/fpga_protection_vivado.json",
    "m6": "results/runs/20261108-194022_n4_distill_final_s0/final_metrics.json",
    "export": "export/n4_distill_s0/manifest.json",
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

    # hardware model = one seed of the five M6 models (P36)
    seed = str(D["export"]["seed"])
    assert D["export"]["training_run"] == final["run"]
    hw = D["m6"]["seeds"][seed]["best_f1"]["szcore_mean_over_subjects"]
    M["HwSeed"] = n(int(seed))
    M["HwFone"] = f(hw["f1"], 3)
    M["HwSens"] = f(100 * hw["sensitivity"], 1)
    M["HwFAday"] = f(hw["fp_per_24h"], 1)
    M["NSeeds"] = n(len(D["m6"]["seeds"]))

    # gate level (P30)
    g = D["gate"]
    td = g["training_data"]
    fe = td["faults_by_effect"]
    M["GGates"] = n(g["netlist"]["gates"])
    M["GFlops"] = n(g["netlist"]["flip_flops"])
    M["GAll"] = n(g["faults_uncollapsed"])
    M["GColl"] = n(g["faults_collapsed"])
    M["GRedundant"] = n(g["redundant_full_scan"])
    M["GTestable"] = n(g["testable_full_scan"])
    M["GObs"] = n(fe["any_output"])
    M["GScore"] = n(fe["score"])
    M["GDec"] = n(fe["decision"])
    M["GAlarm"] = n(fe["alarm"])
    M["GValid"] = n(fe["out_valid"])
    M["GAlarmOnly"] = n(fe["alarm_only"])
    M["GNoEffect"] = n(td["faults_without_effect"])
    M["GNoEffectTestable"] = n(td["faults_without_effect"] - g["redundant_full_scan"])
    M["GRecordings"] = n(td["recordings"])
    assert td["windows"] == fa["windows"]
    cv = td["coverage"]
    for key, name in (("rom", "Rom"), ("lbist_4k", "Lsmall"), ("lbist_16k", "Lmid"), ("lbist_32k", "Lbig")):
        M[f"{name}GateDec"] = n(cv[key]["decision"]["detected"])
        M[f"{name}GateDecPct"] = f(cv[key]["decision"]["pct"], 1)
        M[f"{name}GateObs"] = n(cv[key]["any_output"]["detected"])
        M[f"{name}GateAlarmOnly"] = n(cv[key]["alarm_only"]["detected"])
        M[f"{name}GateCycles"] = n(g["tests"][key]["cycles_to_done"])
    rm = td["rom_missed_decision_faults"]
    M["RomGateMissed"] = n(rm["total"])
    M["RomGateMissedMedian"] = n(rm["stage_A_changed_decisions_median"])
    M["RomGateMissedMax"] = n(rm["stage_A_changed_decisions_max"])
    at = g["atpg"]
    M["AtpgPatterns"] = n(at["patterns"])
    M["AtpgCycles"] = n(at["scan_cycles_one_chain"])
    M["AtpgScanArea"] = f(at["scan_flop_area_um2"]["added_by_scan_flops"], 0)
    M["AtpgDetected"] = n(at["faults_detected"])
    M["AtpgRandom"] = n(at["random_patterns_tried"])
    M["AtpgTestS"] = f(at["scan_cycles_one_chain"] / D["prelayout"]["clock_hz"], 1)
    assert at["faults_detected"] == g["testable_full_scan"]
    # truth-table-level coverage of the same SKY130 designs (RTL fault simulation), for contribution (d)
    for key, name in (("g2_16384_topup", "Lmid"), ("g2_4096_topup", "Lsmall"), ("g2_32768", "Lbig")):
        dr = A["lbist_configs"][key]["decision_relevant"]
        M[f"Tt{name}DecPct"] = f(dr["pct"], 0)
    M["TtRomDecPct"] = f(A["rom_design_coverage"]["decision_relevant"]["pct"], 0)
    # the paper states one truth-table-level percentage for all three logic-BIST configurations
    assert M["TtLmidDecPct"] == M["TtLsmallDecPct"] == M["TtLbigDecPct"]
    xc = D["xcheck"]["designs"]
    M["XGateRom"] = n(xc["rom"]["sampled_faults"])
    M["XGateRomAgree"] = n(xc["rom"]["agree"])
    M["XGateLbist"] = n(xc["lbist_4k"]["sampled_faults"])
    M["XGateLbistAgree"] = n(xc["lbist_4k"]["agree"])

    # gate-level window selection and the ROM designs built from it (P32, P33)
    gs = D["gsel"]
    M["GselPool"] = n(gs["pool"]["windows"])
    M["GselPoolM"] = f(gs["pool"]["windows"] / 1e6, 2)
    M["GselStageA"] = n(gs["targets"]["decision_relevant_stage_A"])
    M["GselStageB"] = n(gs["targets"]["decision_relevant_stage_B"])
    M["GselSegments"] = n(gs["windows_for_output_relevant"]["alarm_segments"])
    M["GselSegWindows"] = n(gs["windows_for_output_relevant"]["alarm_segment_windows"])
    M["GselOutside"] = n(gs["targets_found_outside_the_pool"])
    M["GselMaxCand"] = n(gs["max_candidates_per_step"])
    M["GselWinA"] = n(gs["windows_for_decision_relevant"]["stage_A"])
    M["GselWinB"] = n(gs["windows_for_decision_relevant"]["stage_B_added"])
    M["GselWinOther"] = n(gs["windows_for_output_relevant"]["total"]
                          - gs["windows_for_output_relevant"]["alarm_segment_windows"]
                          - gs["windows_for_decision_relevant"]["total"])
    M["GselAlarmTargets"] = n(gs["targets"]["alarm_only"])
    for key, name in (("rom_gatedec", "Gdec"), ("rom_gate", "Gall"), ("rom_gate_p4", "Gpace"),
                      ("rom_alarm", "Ralarm"), ("rom_alarm_p4", "Rpace")):
        v = D[key]
        assert v["energy"]["check"] and v["energy"]["self_test_pass"], key
        cvv = v["gate_level_faults"]["coverage"]
        e = v["energy"]["tt_37C"]
        M[f"{name}Windows"] = n(v["rom"]["windows"])
        M[f"{name}Cycles"] = n(v["gate_level_faults"]["cycles_to_done"])
        M[f"{name}Area"] = n(v["synthesis"]["area_um2"]["total"])
        M[f"{name}RomArea"] = n(v["synthesis"]["area_um2"]["rom"])
        M[f"{name}Dec"] = n(cvv["decision"]["detected"])
        M[f"{name}Obs"] = n(cvv["any_output"]["detected"])
        M[f"{name}AlarmOnly"] = n(cvv["alarm_only"]["detected"])
        M[f"{name}TestMs"] = f(e["self_test_duration_s"] * 1e3, 1)
        M[f"{name}Leak"] = power(e["leakage_w"])
        M[f"{name}TestE"] = energy(e["self_test_dynamic_j"])
        M[f"{name}HourEvery"] = energy(e["per_hour_test_after_every_decision_j"])
        M[f"{name}HourOnce"] = energy(e["per_hour_1_test_j"])
        M[f"{name}Latency"] = f(e["fault_latency_after_every_decision_s"], 3)
        M[f"{name}PerDec"] = energy(e["per_decision_with_test_j"])
        M[f"{name}AreaMm"] = f(v["synthesis"]["area_um2"]["total"] / 1e6, 3)
    assert D["rom_gatedec"]["gate_level_faults"]["coverage"]["decision"]["detected"] == fe["decision"]
    assert D["rom_gate_p4"]["gate_level_faults"]["coverage"]["any_output"]["detected"] == fe["any_output"]
    M["GpaceCyclesPerWindow"] = n(D["rom_gate_p4"]["rom"]["cycles_per_window"])
    # the paper states that the gate-level decision windows expect no alarm (Section V-C)
    assert D["rom_gatedec"]["rom"]["expected_alarms"] == 0
    M["RalarmLongestRun"] = n(D["rom_alarm"]["rom"]["longest_positive_run"])
    M["RalarmExpAlarms"] = n(D["rom_alarm"]["rom"]["expected_alarms"])

    # duplication (P31, P32)
    du = D["dup"]
    dh = du["energy"]["hourly_37C_tt"]
    M["DupArea"] = n(du["synthesis"]["area_um2"]["total"])
    M["DupAreaMm"] = f(du["synthesis"]["area_um2"]["total"] / 1e6, 3)
    M["DupCmpArea"] = n(du["synthesis"]["area_um2"]["comparator_and_error_flop"])
    M["DupCmpCells"] = n(du["synthesis"]["cells"]["comparator_and_error_flop"])
    M["DupHour"] = energy(dh["per_hour_j"])
    M["DupLeak"] = power(dh["leakage_w"])
    M["DupPerDec"] = energy(dh["per_decision_1_per_s_gated_j"])
    M["DupWindows"] = n(du["check"]["windows"])
    assert cv["duplication"]["any_output"]["detected"] == fe["any_output"]
    assert cv["duplication"]["alarm_only"]["detected"] == fe["alarm_only"]
    cls37 = A["corners_no_wires"]["classifier"]["tt_37C_interpolated"]
    M["ClsPerDec"] = energy(cls37["per_decision_1_per_s_gated_j"])
    M["DupOverCls"] = f(du["synthesis"]["area_um2"]["total"] / ap["classifier_um2"], 2)
    M["GdecOverCls"] = f(D["rom_gatedec"]["synthesis"]["area_um2"]["total"] / ap["classifier_um2"], 2)

    # LBIST at gate level: generator curve (P35)
    lc = D["lcurve"]
    gg = lc["generators"]
    M["LcTargets"] = n(lc["targets"])
    M["LcGtwoAtFk"] = n(gg["G2"]["curve_detected"]["4096"])
    M["LcGtwoMax"] = n(gg["G2"]["curve_detected"][str(lc["vectors"])])
    M["LcGtworMax"] = n(gg["G2r"]["curve_detected"][str(lc["vectors"])])
    M["LcGoneMax"] = n(gg["G1"]["curve_detected"][str(lc["vectors"])])
    M["LcVectors"] = n(lc["vectors"])
    M["LcValuesMax"] = n(gg["G2"]["distinct_values_per_feature_max"])
    M["LcValuesMedian"] = n(gg["G2"]["distinct_values_per_feature_median"])

    # FPGA protection, Vivado out of context (P34, P39)
    fv = D["fviv"]["designs"]
    for k, name in (("classifier", "Cls"), ("duplicate", "Dup"), ("selftest255", "St")):
        M[f"Fv{name}Lut"] = n(fv[k]["lut"])
        M[f"Fv{name}FF"] = n(fv[k]["ff"])
        M[f"Fv{name}Mhz"] = f(fv[k]["fmax_mhz"], 0)
    M["FvStBram"] = f(fv["selftest255"]["bram_tile"], 1)
    M["FvStRamb"] = n(fv["selftest255"]["ramb36"])
    M["FvStRambHalf"] = n(fv["selftest255"]["ramb18"])
    M["FvDupAddLut"] = n(fv["duplicate"]["lut"] - fv["classifier"]["lut"])
    M["FvStAddLut"] = n(fv["selftest255"]["lut"] - fv["classifier"]["lut"])
    M["FvStWindows"] = n(D["fviv"]["selftest_windows"])
    assert fv["classifier"]["bram_tile"] == fv["duplicate"]["bram_tile"] == 0
    # the kit-v6 build's out-of-context classifier is the same design and flow
    assert (fv["classifier"]["lut"], fv["classifier"]["ff"], fv["classifier"]["dsp"]) == (ooc["lut"], ooc["ff"], ooc["dsp"])
    assert fv["classifier"]["fmax_mhz"] == float(bu["classifier_fmax_mhz"])
    M["NFeatBitsArt"] = n(sum(int(x["width_bits"]) for x in th["features"]) + 2)

    # value-varying logic BIST (P38): same LFSR and interval choice, value drawn inside the interval
    vv = D["vv"]["configs"]
    for key, name in (("g2v_4096_topup", "Vsmall"), ("g2v_16384_topup", "Vmid"), ("g2v_32768", "Vbig")):
        c = vv[key]
        assert c["rtl"]["pass"] == 1 and c["energy"]["check"] and c["energy"]["self_test_pass"]["pass"] == 1, key
        gl, e, ar = c["gate_level_faults"], c["energy"]["tt_37C"], c["synthesis"]["area_um2"]
        M[f"Area{name}"] = n(ar["total"])
        M[f"AreaST{name}"] = n(ar["self_test_logic"])
        M[f"Gen{name}"] = n(c["info"]["generated_vectors"])
        M[f"Stored{name}"] = n(c["info"]["stored_windows"])
        M[f"{name}Cycles"] = n(gl["cycles_to_done"])
        M[f"{name}GateDec"] = n(gl["coverage"]["decision"]["detected"])
        dv = gl["coverage"]["decision"]
        M[f"{name}GateDecPct"] = "100" if dv["detected"] == dv["faults"] else f(dv["pct"], 2)
        M[f"{name}GateObs"] = n(gl["coverage"]["any_output"]["detected"])
        M[f"{name}GateAlarmOnly"] = n(gl["coverage"]["alarm_only"]["detected"])
        M[f"{name}Leak"] = power(e["leakage_w"])
        M[f"{name}HourOnce"] = energy(e["per_hour_1_test_j"])
        M[f"{name}TestMs"] = f(e["self_test_duration_s"] * 1e3, 0)
        if e["fits_between_decisions"]:
            M[f"{name}HourEvery"] = energy(e["per_hour_test_after_every_decision_j"])
            M[f"{name}Latency"] = f(e["fault_latency_after_every_decision_s"], 3)
        assert c["info"]["generator"] == "G2V"
    assert vv["g2v_4096_topup"]["rounds"][0]["topup"] == []
    M["VsmallGenOnlyArea"] = n(vv["g2v_4096_topup"]["rounds"][0]["area_um2"])
    M["VsmallGenOnlyDec"] = n(vv["g2v_4096_topup"]["rounds"][0]["decision_detected"])
    M["VbigMissedDec"] = n(fe["decision"] - vv["g2v_32768"]["gate_level_faults"]["coverage"]["decision"]["detected"])
    M["DupAddArea"] = n(du["synthesis"]["area_um2"]["total"] - D["dup"]["synthesis"]["area_um2"]["classifier_copy"])
    M["AreaSTLbigLevel"] = n(la["g2_32768"]["self_test_logic_um2"])
    M["LcGtwoVAtFk"] = n(gg["G2V"]["curve_detected"]["4096"])
    M["LcGtwoVMax"] = n(gg["G2V"]["curve_detected"][str(lc["vectors"])])
    M["LcGtwoVupMax"] = n(gg["G2V_up"]["curve_detected"][str(lc["vectors"])])

    # claims of Sections VII-B and VII-C and of the abstract, checked against the data
    dup_h = du["energy"]["hourly_37C_tt"]["per_hour_j"]
    for key in ("g2v_4096_topup", "g2v_16384_topup", "g2v_32768"):
        assert vv[key]["energy"]["tt_37C"]["per_hour_1_test_j"] > dup_h, key      # "all more than duplication"
    assert vv["g2v_32768"]["synthesis"]["area_um2"]["self_test_logic"] > (du["synthesis"]["area_um2"]["total"]
                                                                         - du["synthesis"]["area_um2"]["classifier_copy"])
    assert vv["g2v_32768"]["synthesis"]["area_um2"]["total"] > du["synthesis"]["area_um2"]["total"]
    assert vv["g2v_32768"]["synthesis"]["area_um2"]["self_test_logic"] > ap["classifier_um2"]   # "larger than a classifier"
    assert D["rom_gatedec"]["synthesis"]["area_um2"]["rom"] > ap["classifier_um2"]
    assert H["lbist_g2_16384_topup"]["per_hour_1_test_j"] < dup_h and H["lbist_g2_32768"]["per_hour_1_test_j"] < dup_h
    assert H["lbist_g2_4096_topup"]["per_hour_1_test_j"] > dup_h      # "only the 16k and 32k level-map designs needed less"
    assert D["rom_gatedec"]["energy"]["tt_37C"]["per_hour_1_test_j"] > dup_h
    assert M["TtLmidDecPct"] == "100"                                   # "complete at truth-table level"
    st_add, dup_add = fv["selftest255"]["lut"] - fv["classifier"]["lut"], fv["duplicate"]["lut"] - fv["classifier"]["lut"]
    assert abs(st_add - dup_add) / dup_add < 0.05 and fv["selftest255"]["ff"] < fv["duplicate"]["ff"]   # "ties on LUTs"
    assert vv["g2v_4096_topup"]["energy"]["tt_37C"]["fits_between_decisions"]

    # held-out relevance on the test patients (P37); no model scored
    ho = D["heldout"]
    htd, hcl, hcv = ho["test_data"], ho["classes"], ho["coverage_of_test_relevant"]
    M["HoSubjects"] = n(htd["subjects"])
    M["HoRecordings"] = n(htd["recordings"])
    M["HoHours"] = n(htd["hours"])
    M["HoObs"] = n(hcl["any_output"]["on_test"])
    M["HoDec"] = n(hcl["decision"]["on_test"])
    M["HoNewObs"] = n(ho["acts_on_test_never_on_training"])
    assert ho["acts_on_test_never_on_training_classes"] == {"score": ho["acts_on_test_never_on_training"],
                                                           "decision": 0, "alarm": 0, "out_valid": 0}
    M["HoNewDec"] = n(hcl["decision"]["on_test_not_on_training"])
    # each of them changes the training score and no other training output
    nd = ho["decision_on_test_not_on_training_on_training"]
    assert nd["score"] == nd["any_output"] == hcl["decision"]["on_test_not_on_training"] and not nd["alarm"] + nd["out_valid"]
    M["HoAlarmOnly"] = n(hcl["alarm_only"]["on_test"])
    assert hcl["alarm_only"]["on_test_not_on_training"] == 0
    for key, name in (("rom_255", "Rom"), ("rom_gatedec_126", "Gdec"), ("rom_gate_p4_225", "Gpace"),
                      ("lbist_4k", "Lsmall"), ("lbist_16k", "Lmid"), ("lbist_32k", "Lbig"),
                      ("lbist_vv_4k", "Vsmall"), ("lbist_vv_16k", "Vmid"), ("lbist_vv_32k", "Vbig")):
        d = hcv[key]["decision"]
        M[f"Ho{name}Dec"] = n(d["detected"])
        M[f"Ho{name}DecPct"] = "100" if d["detected"] == d["faults"] else f(d["pct"], 2)
        M[f"Ho{name}NewDec"] = n(d["not_on_training_detected"])
    for key in ("atpg_full_scan", "duplication"):
        assert hcv[key]["decision"]["detected"] == hcl["decision"]["on_test"]
    assert hcv["rom_gate_p4_225"]["any_output"]["detected"] < hcl["any_output"]["on_test"]
    M["HoGpaceObs"] = n(hcv["rom_gate_p4_225"]["any_output"]["detected"])
    M["HoGpaceAlarmOnly"] = n(hcv["rom_gate_p4_225"]["alarm_only"]["detected"])
    miss = hcv["rom_gatedec_126"]["missed_test_decision_faults"]
    assert len(miss) == 1 and not miss[0]["changes_a_training_decision"]
    assert hcv["rom_gate_p4_225"]["missed_test_decision_faults"] == []
    assert hcv["rom_gate_p4_225"]["decision"]["detected"] == hcl["decision"]["on_test"]
    ms, loc = miss[0], miss[0]["location"]
    assert "nand3" in loc["cell_type"] and len(loc["acts_on_feature_values"]) == 1
    assert len(loc["neuron_comparators_on_this_feature"]) == 1
    neg = lambda v: f"$-${n(-v)}" if v < 0 else n(v)
    M["HoMissValue"] = neg(loc["acts_on_feature_values"][0])
    M["HoMissThr"] = neg(loc["neuron_comparators_on_this_feature"][0]["threshold"])
    M["HoMissNeuron"] = n(loc["lut_neuron"])
    M["HoMissStuck"] = n(loc["stuck_at"])
    M["HoMissBit"] = n(loc["feature_bits"][0])
    M["HoMissWidth"] = n(loc["feature_width"])
    M["HoMissAddr"] = n(list(loc["addresses_of_the_other_comparators_where_it_acts"].values())[0])
    M["HoMissAddrAll"] = n(loc["addresses_of_the_other_comparators"])
    M["HoMissTestScore"] = n(ms["test_windows_changed"]["score"])
    M["HoMissTestDec"] = n(ms["test_windows_changed"]["decision"])
    M["HoMissTestAlarm"] = n(ms["test_windows_changed"]["alarm"])
    M["HoMissTrainScore"] = n(ms["training_windows_changed"]["score"])
    assert ms["training_windows_changed"]["decision"] == 0
    return M


def numbers_tex(M: dict[str, str]) -> str:
    lines = ["% Generated by scripts/paper/make_tvlsi.py from the committed result files. Do not edit by hand."]
    for k in sorted(M):
        assert k.isalpha(), f"LaTeX macro names must be letters only: {k}"
        lines.append(f"\\newcommand{{\\{k}}}{{{M[k]}}}")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- tables
def tab_faults(D: dict) -> str:
    """Table II: single faults that act on the training data, truth-table level (FPGA) and gate level (SKY130)."""
    ft = D["fault_table"]
    g = D["gate"]
    td = g["training_data"]
    fe = td["faults_by_effect"]
    rows = [("Truth-table bit flip", "truth-table bit flipped"),
            ("Comparator s-a-0/1", "comparator output stuck at 0/1"),
            ("LUT output s-a-0/1", "LUT output stuck at 0/1"),
            ("All", "all")]
    body = ["\\multicolumn{6}{@{}l}{\\textit{Truth-table level (FPGA), " + n(ft["all"]["faults"]) + " faults}} \\\\"]
    for label, key in rows:
        r = ft[key]
        body.append(f"\\hspace{{4pt}}{label} & {n(r['faults'])} & {n(r['observable'])} & "
                    f"{n(r['decision_relevant'])} & {n(r['alarm_relevant'])} & {n(r['faults'] - r['observable'])} \\\\")
    body.append("\\hline")
    body.append("\\multicolumn{6}{@{}l}{\\textit{Gate level (SKY130), stuck-at 0/1 on cell pins, " + n(g["faults_uncollapsed"])
                + " faults}} \\\\")
    body.append(f"\\hspace{{4pt}}After collapsing & {n(g['faults_collapsed'])} & {n(fe['any_output'])} & {n(fe['decision'])} & "
                f"{n(fe['alarm'])} & {n(td['faults_without_effect'])}$^\\ast$ \\\\")
    assert g["faults_collapsed"] == fe["any_output"] + td["faults_without_effect"]
    return ("% Generated by scripts/paper/make_tvlsi.py (results/tables/fault_table.json, results/asic/gate_faults.json).\n"
            "\\begin{tabular}{@{}lrrrrr@{}}\n\\hline\n"
            " & & \\multicolumn{3}{c}{Change on the data, at least once} & No \\\\\n"
            "Fault class & Faults & an output & a decision & an alarm & effect \\\\\n\\hline\n"
            + "\n".join(body) + "\n\\hline\n\\end{tabular}\n")


def tab_protection(D: dict) -> str:
    """Table III: area, test, energy at 37 C (tt), latency and gate-level coverage of every protection."""
    A, g = D["asic"], D["gate"]
    ap, la, H = A["area_post_synthesis"], A["lbist_area_post_synthesis"], A["hourly_37C_tt"]
    cv = g["training_data"]["coverage"]
    fe = g["training_data"]["faults_by_effect"]
    cls = ap["classifier_um2"]

    def cov(c):
        return f"{n(c['decision']['detected'])} & {n(c['any_output']['detected'])} & {n(c['alarm_only']['detected'])}"

    def row(label, vec, cyc, area, leak, every, once, lat, c):
        return (f"{label} & {vec} & {cyc} & {n(area)} & {f(area / cls, 2)} & {leak} & {every} & {once} & {lat} & "
                f"{cov(c)} \\\\")

    rows = []
    h = H["classifier"]
    rows.append(f"None (classifier only) & -- & -- & {n(cls)} & 1.00 & {power(h['leakage_w'])} & "
                f"{energy(h['no_test_j'])} & {energy(h['no_test_j'])} & -- & 0 & 0 & 0 \\\\")
    du = D["dup"]
    dh = du["energy"]["hourly_37C_tt"]
    rows.append(row("Duplication and comparison", "--", "--", du["synthesis"]["area_um2"]["total"], power(dh["leakage_w"]),
                    energy(dh["per_hour_j"]) + "$^a$", "--", "0$^a$", cv["duplication"]))
    at = g["atpg"]
    rows.append(row("Full-scan ATPG$^b$", n(at["patterns"]), n(at["scan_cycles_one_chain"]),
                    cls + at["scan_flop_area_um2"]["added_by_scan_flops"], "--", "--", "--", "--", cv["atpg_full_scan"]))
    rows.append("\\hline")
    rom = H["rom"]
    rows.append(row("Stored, truth-table selected$^c$", n(D["fault"]["selected_bist"]["vectors"]),
                    n(g["tests"]["rom"]["cycles_to_done"]), ap["rom_design_total_um2"], power(rom["leakage_w"]),
                    energy(rom["per_hour_test_after_every_decision_j"]), energy(rom["per_hour_1_test_j"]),
                    f(rom["fault_latency_after_every_decision_s"], 3), cv["rom"]))
    for key, label in (("rom_gatedec", "Stored, gate-level selected"),
                       ("rom_gate_p4", "Stored, gate level + alarm$^d$")):
        v = D[key]
        e = v["energy"]["tt_37C"]
        rows.append(row(label, n(v["rom"]["windows"]), n(v["gate_level_faults"]["cycles_to_done"]),
                        v["synthesis"]["area_um2"]["total"], power(e["leakage_w"]),
                        energy(e["per_hour_test_after_every_decision_j"]), energy(e["per_hour_1_test_j"]),
                        f(e["fault_latency_after_every_decision_s"], 3), v["gate_level_faults"]["coverage"]))
    rows.append("\\hline")
    rows.append("\\multicolumn{12}{@{}l}{\\textit{Logic BIST, level maps (one value per interval), as first built}} \\\\")
    for key, cfg, gk, label in (("lbist_g2_4096_topup", "g2_4096_topup", "lbist_4k", "4k"),
                                ("lbist_g2_16384_topup", "g2_16384_topup", "lbist_16k", "16k"),
                                ("lbist_g2_32768", "g2_32768", "lbist_32k", "32k")):
        c = A["lbist_configs"][cfg]
        h = H[key]
        vec = n(c["generated"]) + (f" + {n(c['stored'])}" if c["stored"] else "")
        every = energy(h["per_hour_test_after_every_decision_j"]) if h["fits_between_decisions"] else "--$^e$"
        lat = f(h["fault_latency_after_every_decision_s"], 3) if h["fits_between_decisions"] else "--"
        rows.append(row("\\hspace{4pt}" + label, vec, n(g["tests"][gk]["cycles_to_done"]), la[cfg]["total_um2"],
                        power(h["leakage_w"]), every, energy(h["per_hour_1_test_j"]), lat, cv[gk]))
    rows.append("\\multicolumn{12}{@{}l}{\\textit{Logic BIST, same LFSR and interval choice, value drawn inside the "
                "interval}} \\\\")
    vv = D["vv"]["configs"]
    for key, label in (("g2v_4096_topup", "4k"), ("g2v_16384_topup", "16k"), ("g2v_32768", "32k")):
        c = vv[key]
        e, gl = c["energy"]["tt_37C"], c["gate_level_faults"]
        vec = n(c["info"]["generated_vectors"]) + (f" + {n(c['info']['stored_windows'])}"
                                                   if c["info"]["stored_windows"] else "")
        every = energy(e["per_hour_test_after_every_decision_j"]) if e["fits_between_decisions"] else "--$^e$"
        lat = f(e["fault_latency_after_every_decision_s"], 3) if e["fits_between_decisions"] else "--"
        rows.append(row("\\hspace{4pt}" + label, vec, n(gl["cycles_to_done"]), c["synthesis"]["area_um2"]["total"],
                        power(e["leakage_w"]), every, energy(e["per_hour_1_test_j"]), lat, gl["coverage"]))
    return ("% Generated by scripts/paper/make_tvlsi.py (results/asic/summary_sky130.json, gate_faults.json, "
            "dup_baseline.json, rom_gatedec.json, rom_gate_p4.json, lbist_vv.json).\n"
            "\\begin{tabular}{@{}lrrrrrrrrrrr@{}}\n\\hline\n"
            " & Test & Test & \\multicolumn{2}{c}{Area} & Leakage & \\multicolumn{2}{c}{Energy per hour} & Latency & "
            "\\multicolumn{3}{c}{Faults detected (gate level)} \\\\\n"
            "Protection & vectors & cycles & \\textmu m$^2$ & $\\times$ & 37\\,\\textdegree C & test each s & test each h & (s) & "
            f"Decision & Output & Alarm \\\\\n"
            f" & & & & & & & & & ({n(fe['decision'])}) & ({n(fe['any_output'])}) & only ({n(fe['alarm_only'])}) \\\\\n\\hline\n"
            + "\n".join(rows) + "\n\\hline\n\\end{tabular}\n")


def tab_fpga(D: dict) -> str:
    bu = D["build"]
    rows = [("Classifier, out of context", bu["classifier_out_of_context"], f(float(bu["classifier_fmax_mhz"]), 0)),
            ("Classifier, fault injection", bu["classifier_in_design"], "--"),
            ("Core$^\\dagger$", bu["seizelut_core_in_design"], "--"),
            ("Whole design", bu["whole_design"], "100$^\\ast$")]
    body = [f"{lab} & {n(r['lut'])} & {n(r['ff'])} & {f(r['bram_tile'], 1) if r['bram_tile'] % 1 else n(r['bram_tile'])}"
            f" & {n(r['dsp'])} & {fm} \\\\" for lab, r, fm in rows]
    fv = D["fviv"]
    body.append("\\hline\n\\multicolumn{6}{@{}l}{\\textit{Protections, out of context}$^\\ddagger$} \\\\")
    # the classifier alone in the same run reproduces the first row (asserted in numbers())
    for lab, k in (("Duplicate and comparator", "duplicate"),
                   (f"Classifier, {fv['selftest_windows']} windows in BRAM", "selftest255")):
        r = fv["designs"][k]
        br = f(r["bram_tile"], 1) if r["bram_tile"] % 1 else n(r["bram_tile"])
        body.append(f"{lab} & {n(r['lut'])} & {n(r['ff'])} & {br} & {n(r['dsp'])} & {f(r['fmax_mhz'], 0)} \\\\")
    return ("% Generated by scripts/paper/make_tvlsi.py (hw/kv260/measured/vivado_2026.1_kit_v6/build_results.json, "
            "results/fpga_protection_vivado.json).\n"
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
    """(a) truth-table level: decision-relevant faults detected by the first m stored or generated vectors;
    (b) gate level: the level-map generator as first built against the value-varying generator as built (P35, P38)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    _style(plt)
    cur = D["curves"]["curves"]
    G = D["gens"]["generators"]
    total = D["gens"]["faults_decision_relevant"]
    fig, (ax, bx) = plt.subplots(2, 1, figsize=(3.45, 4.55), gridspec_kw={"height_ratios": [1.0, 0.82],
                                                                          "hspace": 0.95})
    series = [
        ("Stored: coverage-selected windows", cur["coverage-selected (ours)"], BLUE, "o", "-"),
        ("Stored: random training windows", cur["random training windows"], ORANGE, "s", "-"),
        ("Stored: consecutive windows", cur["consecutive windows of one recording"], AQUA, "^", "-"),
        ("LFSR, level maps (G2)", [(int(k), 100 * v / total) for k, v in G["G2"]["curve_detected"].items()],
         MAGENTA, "D", "--"),
        ("LFSR, uniform bits (G1)", [(int(k), 100 * v / total) for k, v in G["G1"]["curve_detected"].items()],
         YELLOW, "v", "--"),
    ]
    for label, pts, col, mk, ls in series:
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color=col, ls=ls, lw=1.4, label=label, zorder=3, marker=mk,
                ms=3.4, markevery=0.1, markeredgecolor="white", markeredgewidth=0.4)
    ax.axvline(255, color=INK2, lw=0.6, ls=":", zorder=1)
    ax.text(255 * 1.08, 4, "255", color=INK2, fontsize=6.5)
    ax.set_ylabel(f"Detected (% of {total:,})")
    ax.set_title(f"(a) Truth-table level: {total:,} decision-relevant faults", fontsize=7.5, loc="left")
    ax.legend(loc="upper center", bbox_to_anchor=(0.45, -0.25), ncol=2, frameon=False, handlelength=2.2,
              columnspacing=1.0, fontsize=6.3)
    lc = D["lcurve"]
    nt = lc["targets"]
    for name, label, col, mk, ls in (("G2V", "Value drawn inside the interval (G2V)", BLUE, "o", "-"),
                                     ("G1", "LFSR, uniform bits (G1)", YELLOW, "v", "--"),
                                     ("G2", "Level maps (G2), as first built", MAGENTA, "D", "--")):
        c = lc["generators"][name]["curve_detected"]
        x = [int(k) for k in c]
        y = [100 * v / nt for v in c.values()]
        bx.plot(x, y, color=col, ls=ls, lw=1.4, label=label, zorder=3, marker=mk, ms=3.4,
                markeredgecolor="white", markeredgewidth=0.4)
    bx.set_ylabel(f"Detected (% of {nt:,})")
    bx.set_title(f"(b) Gate level: {nt:,} decision-relevant faults (comparators, LUTs)", fontsize=7.5, loc="left")
    bx.legend(loc="lower right", frameon=False, handlelength=2.2, fontsize=6.3)
    for z in (ax, bx):
        z.set_xscale("log", base=2)
        z.set_xlim(1 if z is ax else 64, 32768)
        z.set_ylim(0 if z is ax else 40, 102)
        ticks = [1, 4, 16, 64, 256, 1024, 4096, 16384] if z is ax else [64, 256, 1024, 4096, 16384]
        z.set_xticks(ticks)
        z.set_xticklabels([str(t) if t < 1024 else f"{t // 1024}k" for t in ticks])
        z.set_xlabel("Number of self-test vectors")
        z.grid(True, color=GRID, lw=0.5, zorder=0)
    fig.savefig(path)
    plt.close(fig)


def fig_schedule(D: dict, path: Path):
    """Energy per hour at 37 C (tt) against the interval between self-tests; duplication and the bare classifier
    are flat (no test)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    _style(plt)
    A = D["asic"]
    H, C = A["hourly_37C_tt"], A["corners_no_wires"]
    fig, ax = plt.subplots(figsize=(3.45, 2.3))
    T = np.unique(np.round(np.logspace(0, math.log10(3600), 200)).astype(int))

    def curve(leak, dyn, test, every, once):
        e = 3600 * leak + 3600 * dyn + (3600 / T) * test        # summarise_asic.hourly()
        assert abs(e[-1] - once) / once < 1e-9 and abs(e[0] - every) / every < 1e-9
        return e

    lines = []
    for key, label, col, ls in (("rom_gatedec", "Stored, gate-level selected", BLUE, "-"),
                                ("rom_gate_p4", "Stored, gate level + alarm", AQUA, "-."),):
        e = D[key]["energy"]["tt_37C"]
        lines.append((label, col, ls, curve(e["leakage_w"], e["dynamic_energy_per_decision_j"], e["self_test_dynamic_j"],
                                            e["per_hour_test_after_every_decision_j"], e["per_hour_1_test_j"])))
    vv = D["vv"]["configs"]
    for key, label, col, ls in (("g2v_4096_topup", "Logic BIST 4k, value in interval", ORANGE, "--"),
                                ("g2v_16384_topup", "Logic BIST 16k, value in interval", YELLOW, (0, (5, 1.5, 1, 1.5)))):
        e = vv[key]["energy"]["tt_37C"]
        assert e["fits_between_decisions"], key
        lines.append((label, col, ls, curve(e["leakage_w"], e["dynamic_energy_per_decision_j"], e["self_test_dynamic_j"],
                                            e["per_hour_test_after_every_decision_j"], e["per_hour_1_test_j"])))
    for label, col, ls, e in lines:
        ax.plot(T, e * 1e6, color=col, ls=ls, lw=1.4, label=label, zorder=3)
    dup = D["dup"]["energy"]["hourly_37C_tt"]["per_hour_j"] * 1e6
    ax.axhline(dup, color=MAGENTA, lw=1.4, zorder=3, label="Duplication (no test)")
    cls = H["classifier"]["no_test_j"] * 1e6
    ax.axhline(cls, color=INK2, lw=0.8, ls=(0, (1, 1)), zorder=2)
    ax.text(1.1, cls * 0.82, "classifier, unprotected", color=INK2, fontsize=6.5, va="top")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(1, 3600)
    top = max(2000, 1.15 * max(e[0] for _, _, _, e in lines) * 1e6)
    ax.set_ylim(50, top)
    ax.set_xticks([1, 10, 60, 600, 3600])
    ax.set_xticklabels(["1 s", "10 s", "1 min", "10 min", "1 h"])
    yt = [t for t in (50, 100, 200, 500, 1000, 2000, 5000, 10000) if t <= top]
    ax.set_yticks(yt)
    ax.set_yticklabels([f"{t:,}" for t in yt])
    ax.set_xlabel("Interval between self-tests")
    ax.set_ylabel("Energy per hour (µJ), 37 °C, tt")
    ax.grid(True, which="major", color=GRID, lw=0.5, zorder=0)
    ax.legend(loc="upper right", frameon=False, handlelength=2.4, borderaxespad=0.2, fontsize=6.3)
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
    ngd = D["rom_gatedec"]["rom"]["windows"]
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
    ax.text(47, 28.9, "classifier: truth-table faults on the FPGA, stuck-at faults on the standard cells",
            ha="center", fontsize=6.5, color=INK2)
    # (a) stored windows, (b) logic BIST, (c) duplication
    box(0.5, 9.5, 30, 7.5, f"(a) Stored training windows: {nsel} (FPGA),\n{ngd} (standard cells); compare score,\n"
        "decision and alarm of every window", fill="#fdeee8", size=6.4)
    box(34, 9.5, 31, 7.5, f"(b) Logic BIST: {G['lfsr']['bits']}-bit LFSR, phase shifter,\nvalue drawn inside a threshold interval,"
        f"\na few stored windows; {G['misr']['bits']}-bit MISR", fill="#fdeee8", size=6.4)
    box(68.5, 9.5, 31, 7.5, "(c) Duplication: a second classifier\non the same inputs; comparator raises\n"
        "an error in the next cycle", fill="#fdeee8", size=6.4)
    arrow(14, 17.0, 16.5, 20)
    arrow(49.5, 17.0, 20.5, 20)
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
        GEN / "tab_protection.tex": tab_protection(D),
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
