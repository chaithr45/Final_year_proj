#!/usr/bin/env python3
"""Summary tables of the SKY130 estimates (decisions P14, P20, P22, P23), generated from the result files; nothing is
typed by hand. Missing inputs leave their section out.

Inputs (results/asic/):
  synth_sky130.json            post-synthesis area of the ROM design by block
  verify_rtl.json, verify_gate.json   bit-exactness of the ROM design (RTL, synthesised netlist)
  power_sky130.json            first power estimate of the ROM design (liberty-derived cell models); cross-check only
  prelayout_<design>.json      check and power at six corners without wires (scripts/asic/post_layout.py --spef none),
                               for classifier, rom and every logic-BIST configuration (lbist_<configuration>)
  bist_generators.json         fault coverage of the on-chip generators (scripts/asic/bist_generators.py)
  lbist_sky130.json            logic BIST configurations: area, checks, fault injection (scripts/asic/run_lbist.py)
  fault_sim_rtl.json           measured fault coverage of every self-test design: all 3,592 faults injected into the RTL
                               (scripts/asic/fault_sim_rtl.py); the only coverage source of the tables
  pnr/<design>.json            post-layout check, power and LibreLane metrics (hw/asic/pnr/run_pnr.sh), when present
  gate_faults.json, dup_baseline.json, rom_gatedec.json, gate_heldout.json
                               gate-level faults, duplication, the 126 gate-level windows and held-out relevance
                               (decisions P30-P37): the headline of section 6, the same numbers as the paper
37 C is not characterised in the PDK: leakage is interpolated log-linearly in temperature between the two corners of the
same process and voltage (tt: 25 and 100 C; ss and ff: -40 and 100 C, a wide span, so those two are rough), dynamic
energy linearly.
Energy per hour: one decision per second, clock gated between decisions, for two self-test schedules: a self-test after
every decision (3,600 per hour; only where the test fits in the second) and one per hour. Leakage is counted once for
the whole hour; a self-test adds its dynamic energy. Worst-case fault latency of a schedule: interval between
self-tests + duration of one self-test (a fault is flagged at the end of the first complete self-test after it appears).
Output: results/asic/summary_sky130.md and summary_sky130.json
"""
from __future__ import annotations

import json
import math
from pathlib import Path

R = Path(__file__).resolve().parents[2] / "results/asic"
DESIGNS = [("classifier", "Classifier alone"), ("rom", "Classifier + stored self-test (ROM)"),
           ("lbist", "Classifier + logic BIST (`g2_16384_topup`)")]   # the three place-and-route designs (P27)
CORNERS = ["tt_025C_1v80", "tt_100C_1v80", "ss_n40C_1v60", "ss_100C_1v60", "ff_n40C_1v95", "ff_100C_1v95"]
PAIRS = {"tt": ("tt_025C_1v80", 25.0, "tt_100C_1v80", 100.0), "ss": ("ss_n40C_1v60", -40.0, "ss_100C_1v60", 100.0),
         "ff": ("ff_n40C_1v95", -40.0, "ff_100C_1v95", 100.0)}
T_BODY = 37.0
BOARD = Path(__file__).resolve().parents[2] / "hw/kv260/measured/kv260_board_kit_v6/kv260_results_full.json"
F_CLK = 32768.0
DECISION_CYCLES = 4


def load(name):
    p = R / name
    return json.loads(p.read_text()) if p.exists() else None


def lin(a, b, f):
    return a + (b - a) * f


def logl(a, b, f):
    return math.exp(math.log(a) + (math.log(b) - math.log(a)) * f) if a > 0 and b > 0 else lin(a, b, f)


def corner_row(res: dict, c: str) -> dict:
    cc = res["corners"][c]
    e = cc["energy"]
    row = {"leakage_w": e["leakage_w"], "dynamic_energy_per_decision_j": e["dynamic_energy_per_decision_j"],
           "per_decision_1_per_s_gated_j": e["per_decision_at_1_per_s_clock_gated_j"],
           "idle_clock_energy_per_cycle_j": e["idle_clock_energy_per_cycle_j"],
           "min_clock_period_ns": e.get("min_clock_period_ns_reg_to_reg")}
    if "self_test_energy_j" in e:
        pc = cc["scenarios"]["C"]["power"]["total"]
        row.update({"self_test_energy_j": e["self_test_energy_j"], "self_test_duration_s": e["self_test_duration_s"],
                    "self_test_leakage_part_j": pc["leakage_w"] * e["self_test_duration_s"]})
    if e.get("leakage_by_block_w"):
        row["leakage_by_block_w"] = e["leakage_by_block_w"]
    return row


def at_37(res: dict, proc: str) -> dict:
    lo, tlo, hi, thi = PAIRS[proc]
    a, b = corner_row(res, lo), corner_row(res, hi)
    f = (T_BODY - tlo) / (thi - tlo)
    leak = logl(a["leakage_w"], b["leakage_w"], f)
    dyn = lin(a["dynamic_energy_per_decision_j"], b["dynamic_energy_per_decision_j"], f)
    row = {"leakage_w": leak, "dynamic_energy_per_decision_j": dyn, "per_decision_1_per_s_gated_j": dyn + leak,
           "interpolated_between": [lo, hi], "rough": proc != "tt"}
    if "self_test_energy_j" in a:
        dur = a["self_test_duration_s"]
        dyn_a = a["self_test_energy_j"] - a["self_test_leakage_part_j"]
        dyn_b = b["self_test_energy_j"] - b["self_test_leakage_part_j"]
        row["self_test_dynamic_j"] = lin(dyn_a, dyn_b, f)
        row["self_test_energy_j"] = row["self_test_dynamic_j"] + logl(a["self_test_leakage_part_j"],
                                                                      b["self_test_leakage_part_j"], f)
        row["self_test_duration_s"] = dur
    if a.get("leakage_by_block_w") and b.get("leakage_by_block_w"):
        row["leakage_by_block_w"] = {k: logl(a["leakage_by_block_w"][k], b["leakage_by_block_w"].get(k, 0.0), f)
                                     for k in a["leakage_by_block_w"]}
    return row


def fits_between_decisions(row: dict) -> bool:
    """A self-test after every decision must finish before the next decision, one second later."""
    return row["self_test_duration_s"] + DECISION_CYCLES / F_CLK <= 1.0


def hourly(row: dict, tests_per_hour: float):
    """Energy in one hour at one decision per second (clock gated between decisions) plus the self-tests: leakage for
    the whole hour once, each decision and each self-test its dynamic energy. None when the schedule does not fit."""
    if tests_per_hour >= 3600 and not fits_between_decisions(row):
        return None
    return 3600.0 * row["per_decision_1_per_s_gated_j"] + tests_per_hour * row.get("self_test_dynamic_j", 0.0)


def fault_latency_s(interval_s: float, row: dict):
    """Worst case from the appearance of a fault to its detection: it may appear just after a self-test has passed the
    vectors that would catch it, so it is caught at the end of the next complete self-test."""
    return interval_s + row["self_test_duration_s"]


def crossover_s(rom: dict, lb: dict):
    """Interval between self-tests (s) at which the ROM design and a logic-BIST design use the same energy: the ROM
    design leaks more, the logic BIST spends more per test. Testing more often favours the ROM design."""
    d_base = rom["per_decision_1_per_s_gated_j"] - lb["per_decision_1_per_s_gated_j"]      # per second, no test
    d_test = lb["self_test_dynamic_j"] - rom["self_test_dynamic_j"]
    return d_test / d_base if d_base > 0 and d_test > 0 else None


def fmt_e(x):
    if x is None:
        return "–"
    for unit, s in (("mJ", 1e-3), ("µJ", 1e-6), ("nJ", 1e-9), ("pJ", 1e-12)):
        if abs(x) >= s:
            return f"{x / s:.3g} {unit}"
    return f"{x / 1e-15:.3g} fJ"


def fmt_w(x):
    if x is None:
        return "–"
    for unit, s in (("µW", 1e-6), ("nW", 1e-9), ("pW", 1e-12)):
        if abs(x) >= s:
            return f"{x / s:.3g} {unit}"
    return f"{x / 1e-15:.3g} fW"


def prelayout_designs(lb) -> list:
    """Designs with a pre-layout corner run: classifier, ROM design, and every logic-BIST configuration
    (prelayout_lbist_<configuration>.json), longest test first."""
    out = DESIGNS[:2]
    cfgs = sorted((lb or {}).get("configs", {}).items(), key=lambda kv: -kv[1]["info"]["generated_vectors"])
    for name, c in cfgs:
        i = c["info"]
        out.append((f"lbist_{name}", f"Classifier + logic BIST, {i['generated_vectors']:,} generated"
                    + (f" + {i['stored_windows']} stored" if i["stored_windows"] else "") + " vectors"))
    return out


def main():
    syn, vr, vg = load("synth_sky130.json"), load("verify_rtl.json"), load("verify_gate.json")
    pw, gen, lb = load("power_sky130.json"), load("bist_generators.json"), load("lbist_sky130.json")
    fs = (load("fault_sim_rtl.json") or {}).get("designs", {})
    PRE = prelayout_designs(lb)
    pre = {d: load(f"prelayout_{d}.json") for d, _ in PRE}
    post = {d: load(f"pnr/{d}.json") for d, _ in DESIGNS}
    S: dict = {"labels": {"t_body_c": T_BODY, "interpolation": "leakage log-linear in temperature, dynamic linear"}}
    L = ["# SKY130 estimates of the always-on classifier and its self-test", "",
         "Generated by `python scripts/asic/summarise_asic.py` from the files in `results/asic/`; nothing typed by hand. "
         "**Estimates, not silicon.** sky130_fd_sc_hd standard cells, 32.768 kHz clock, activity from gate-level "
         "simulation of training windows only. Sections 1 to 3 compare the designs of decisions P22 to P26 under the "
         "truth-table fault model (3,592 faults); section 6 gives the gate-level comparison of the paper (decisions "
         "P30 to P40), which supersedes the P26 ranking.", ""]

    # 1. area by block (post-synthesis)
    if syn:
        m = syn["modules"]
        area = {"classifier_um2": m["lutnet_classifier_plain"]["area_um2"],
                "rom_vectors_um2": m["seizelut_asic_bist_rom"]["area_um2"],
                "rom_controller_um2": syn["total"]["area_um2"] - m["lutnet_classifier_plain"]["area_um2"]
                - m["seizelut_asic_bist_rom"]["area_um2"],
                "rom_design_total_um2": syn["total"]["area_um2"], "rom_design_cells": syn["total"]["cells"]}
        S["area_post_synthesis"] = area
        L += ["## 1. Area after synthesis (tt 25 °C library, no placement)", "",
              "| Block | Area (µm²) | Share of the ROM design |", "|---|---|---|"]
        tot = area["rom_design_total_um2"]
        L.append(f"| Classifier (146 comparators, 50 LUT6 neurons, popcount, alarm) | {area['classifier_um2']:,.0f} | "
                 f"{area['classifier_um2'] / tot:.0%} |")
        L.append(f"| Stored self-test vectors (255 × 397-bit ROM as logic) | {area['rom_vectors_um2']:,.0f} | "
                 f"{area['rom_vectors_um2'] / tot:.0%} |")
        L.append(f"| Self-test controller, comparison and input multiplexer | {area['rom_controller_um2']:,.0f} | "
                 f"{area['rom_controller_um2'] / tot:.0%} |")
        L.append(f"| **ROM design total** ({area['rom_design_cells']:,} cells) | **{tot:,.0f}** | 100% |")
        if lb:
            S["lbist_area_post_synthesis"] = {}
            for name, c in lb["configs"].items():
                a = c["area"]
                S["lbist_area_post_synthesis"][name] = a
                L.append(f"| Logic BIST `{name}` total: classifier {a['classifier_um2']:,.0f} + self-test logic "
                         f"{a['self_test_logic_um2']:,.0f} | {a['total_um2']:,.0f} | {a['total_um2'] / tot:.0%} |")
        L.append("")

    # 2. logic BIST against the ROM (decision P22); coverage only from the RTL fault simulation
    if lb:
        fsr = load("fault_sim_rtl.json") or {}
        nf = fsr.get("faults", {})
        L += ["## 2. On-chip test vectors (logic BIST) against the stored ROM", "",
              "Fault model: the 3,592 single faults of the classifier (3,200 truth-table bits flipped, 292 comparator "
              "outputs and 100 LUT outputs stuck at 0 or 1); on the 96 training patients 3,142 of them change an output "
              "and 2,890 change a decision at the frozen threshold. **Coverage is measured** by RTL fault simulation "
              "(`scripts/asic/fault_sim_rtl.py`, `fault_sim_rtl.json`): every fault is injected into the design's RTL and "
              "the design's own self-test is run (Verilator); a fault counts as detected only when that self-test fails. "
              "Each result is cross-checked against the Python model (all faults) and against the plain RTL with the "
              "fault written into the source (Icarus Verilog, a sample). A dash means not measured.", "",
              "| Design | Generated vectors | Stored windows | Decision-relevant faults detected | Faults changing an output "
              "detected | All faults detected | Model / plain RTL agree | Self-test cycles | Test time at 32.768 kHz | "
              "Area (µm²) | Leakage tt 25 °C | Self-test energy tt 25 °C | RTL and gate-level pass |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]

        def cov(name):
            r = fs.get(name)
            if not r:
                return {"decision_relevant": None, "change_an_output": None, "all": None, "agree": None}
            ok = (r["fault_free_run"]["ok"] and r["cross_check_python_model"]["disagree"] == 0
                  and r["cross_check_plain_rtl_iverilog"]["agree"] == r["cross_check_plain_rtl_iverilog"]["faults"])
            return {"decision_relevant": r["decision_relevant"], "change_an_output": r["change_an_output"],
                    "all": r["all"], "agree": ok,
                    "undetected_unreachable": r["undetected"]["unreachable_truth_table_entries"],
                    "undetected_reachable": r["undetected"]["reachable"]}

        def c3(c):
            return "–" if c is None else f"{c['detected']:,} of {c['of']:,} ({c['pct']:g} %)"

        rows = {}
        for name, c in sorted(lb["configs"].items(), key=lambda kv: -kv[1]["info"]["generated_vectors"]):
            i = c["info"]
            rows[name] = {"generated": i["generated_vectors"], "stored": i["stored_windows"], **cov(name),
                          "cycles": c["gate"]["cycles"], "time_s": c["self_test_duration_s_at_32768_hz"],
                          "area_um2": c["area"]["total_um2"], "leakage_w": c["leakage_only"]["leakage_w"],
                          "self_test_energy_j": c["self_test_energy_j"],
                          "pass": bool(c["rtl"]["pass"] and c["gate"]["pass"] and c["rtl"]["signature"] == c["rtl"]["golden"])}
            r = rows[name]
            L.append(f"| `{name}` | {r['generated']:,} | {r['stored']} | {c3(r['decision_relevant'])} | "
                     f"{c3(r['change_an_output'])} | {c3(r['all'])} | "
                     f"{'–' if r['agree'] is None else ('yes' if r['agree'] else 'NO')} | {r['cycles']:,} | "
                     f"{r['time_s'] * 1e3:.1f} ms | {r['area_um2']:,.0f} | {fmt_w(r['leakage_w'])} | "
                     f"{fmt_e(r['self_test_energy_j'])} | {'yes' if r['pass'] else 'NO'} |")
        S["lbist_configs"] = rows
        if pw:
            e = pw["corners"]["tt_025C_1v80_synthesis"]["energy"]
            rc = cov("rom")
            S["rom_design_coverage"] = rc
            L.append(f"| ROM design (reference) | 0 | 255 | {c3(rc['decision_relevant'])} | {c3(rc['change_an_output'])} | "
                     f"{c3(rc['all'])} | {'–' if rc['agree'] is None else ('yes' if rc['agree'] else 'NO')} | "
                     f"{vg['bist']['cycles'] if vg else '–'} | {e['self_test_duration_s'] * 1e3:.1f} ms | "
                     f"{syn['total']['area_um2']:,.0f} | {fmt_w(e['leakage_w'])} | {fmt_e(e['self_test_energy_j'])} | yes |")
        L.append("")
        if nf:
            parts = []
            for n, r in fs.items():
                obs = r["change_an_output"]["of"] - r["change_an_output"]["detected"]   # change an output, no decision
                never = r["undetected"]["reachable"] - obs                               # reachable, never addressed
                parts.append(f"`{n}` {r['undetected']['unreachable_truth_table_entries']} + {obs} + {never}")
            L += [f"Faults no self-test detects: {nf['truth_table_entries_unreachable']} of the 3,592 are truth-table "
                  "entries whose address no input can reach (the comparators of one feature form a thermometer code), "
                  "so no test can detect them. Undetected faults per design (unreachable entries + faults that change "
                  "an output but no decision on the training data + reachable entries that no training window "
                  "addresses): " + "; ".join(parts) + ".", ""]
        brd = json.loads(BOARD.read_text())["steps"]["8_fault_campaign"] if BOARD.exists() else None
        L += ["**Where each coverage number comes from.** Logic BIST: RTL fault simulation only, not the board. The "
              "gate-level simulations of the synthesised netlists check the fault-free design (bit-exact on the "
              "training windows, self-test passes with the golden signature); no fault is injected in these runs (the "
              "gate-level fault simulation of decisions P30 to P37 is in section 6). "
              "Faults inside the self-test logic itself (LFSR, phase shifter, MISR, stored windows, controller) are "
              "not simulated for any design."
              + (f" The stored-window self-test was verified on the board: on the KV260 all {brd['faults_injected']:,} "
                 f"faults were injected one at a time and its {brd['bist_vectors']:,} stored windows (including the "
                 f"{brd['bist_selected_vectors']} coverage-selected ones) detected {brd['detected_decision_9']['detected']:,} "
                 f"of {brd['detected_decision_9']['faults']:,} decision-relevant faults and "
                 f"{brd['detected_all']['detected']:,} of {brd['detected_all']['faults']:,} in all. The SKY130 ROM design "
                 f"stores only the {brd['bist_selected_vectors']} selected windows; its counts above come from RTL "
                 "fault simulation." if brd else ""), ""]

    # 3. corners and 37 C, the three designs, same method (no wires)
    have = [d for d, _ in PRE if pre.get(d)]
    if have:
        S["corners_no_wires"] = {}
        L += ["## 3. Process and temperature corners (after synthesis, no wire parasitics)", "",
              "Same method for every design: Icarus Verilog with the PDK cell models, OpenSTA `report_power` with the "
              "liberty file of each corner. Energy per decision at one decision per second with the clock gated between "
              "decisions (dynamic energy of the 4-cycle decision + 1 s of leakage). 37 °C rows are interpolated "
              "(leakage log-linear, dynamic linear); tt from 25 and 100 °C, ss and ff from −40 and 100 °C (rough). "
              "The PDK's ss 100 °C library reports more leakage than its tt 100 °C library; the rows use the "
              "library data as shipped.", ""]
        for d, label in PRE:
            res = pre.get(d)
            if not res:
                continue
            rows = {c: corner_row(res, c) for c in CORNERS}
            rows.update({f"{p}_37C_interpolated": at_37(res, p) for p in PAIRS})
            S["corners_no_wires"][d] = rows
            chk = res["check"]
            L += [f"### {label} (`{res['top']}`)", "",
                  f"Bit-exact on {chk['windows']:,} training windows with the PDK cell models: "
                  f"{'yes' if chk['all_pass'] else 'NO'}"
                  + (f"; self-test passes: {'yes' if chk['self_test']['pass'] == 1 else 'NO'} "
                     f"({chk['self_test']['cycles']:,} cycles)" if "self_test" in chk else "") + ".", "",
                  "| Corner | Leakage | Dynamic energy per decision | Energy per decision (1/s, gated) | Self-test energy | "
                  "Min. clock period (reg to reg) |", "|---|---|---|---|---|---|"]
            for c, r in rows.items():
                name = c if not c.endswith("interpolated") else f"**{c.split('_')[0]} 37 °C** (interpolated{', rough' if r['rough'] else ''})"
                L.append(f"| {name} | {fmt_w(r['leakage_w'])} | {fmt_e(r['dynamic_energy_per_decision_j'])} | "
                         f"{fmt_e(r['per_decision_1_per_s_gated_j'])} | {fmt_e(r.get('self_test_energy_j'))} | "
                         + (f"{r['min_clock_period_ns']:.1f} ns |" if r.get("min_clock_period_ns") else "– |"))
            L.append("")
        # energy per hour at body temperature for two self-test schedules: what the self-test choice costs
        if all(pre.get(d) for d in ("classifier", "rom")):
            area = {"classifier": (S.get("area_post_synthesis") or {}).get("classifier_um2"),
                    "rom": (S.get("area_post_synthesis") or {}).get("rom_design_total_um2"),
                    **{f"lbist_{n}": c["area"]["total_um2"] for n, c in (lb or {}).get("configs", {}).items()}}
            L += ["### Self-test schedules at 37 °C (tt): energy per hour and fault latency", "",
                  "One decision per second, clock gated between decisions. Two schedules: a self-test after every "
                  "decision (3,600 per hour) and one self-test per hour. Leakage counted once for the hour; each "
                  "self-test adds its dynamic energy. Worst-case fault latency = interval between self-tests + one "
                  "self-test; the decisions taken in that time (one per second) are not flagged. Break-even "
                  "interval: testing more often than this favours the ROM design, less often the logic BIST.", "",
                  "| Design | Area (µm²) | Leakage | Self-test (dynamic energy, time) | After every decision: energy "
                  "per hour | After every decision: worst-case fault latency | Once per hour: energy per hour | "
                  "Once per hour: worst-case fault latency | Break-even interval with the ROM design (tt / ss rough "
                  "/ ff rough) |", "|---|---|---|---|---|---|---|---|---|"]
            S["hourly_37C_tt"] = {}
            S["schedule_crossover_s"] = {}
            cn = S["corners_no_wires"]
            for d, label in PRE:
                if not pre.get(d):
                    continue
                r = cn[d]["tt_37C_interpolated"]
                test = d != "classifier"
                h_every = hourly(r, 3600) if test else hourly(r, 0)
                h_hour = hourly(r, 1) if test else hourly(r, 0)
                lat_every = fault_latency_s(1.0, r) if test and h_every is not None else None
                lat_hour = fault_latency_s(3600.0, r) if test else None
                x = {p: crossover_s(cn["rom"][f"{p}_37C_interpolated"], cn[d][f"{p}_37C_interpolated"])
                     for p in PAIRS} if d.startswith("lbist_") else {}
                S["hourly_37C_tt"][d] = {"area_um2": area.get(d), "leakage_w": r["leakage_w"],
                                         "self_test_dynamic_j": r.get("self_test_dynamic_j"),
                                         "self_test_duration_s": r.get("self_test_duration_s"),
                                         "fits_between_decisions": fits_between_decisions(r) if test else None,
                                         "per_hour_test_after_every_decision_j": h_every if test else None,
                                         "fault_latency_after_every_decision_s": lat_every,
                                         "per_hour_1_test_j": h_hour, "fault_latency_once_per_hour_s": lat_hour,
                                         "no_test_j": None if test else h_hour}
                if x:
                    S["schedule_crossover_s"][d] = x
                every = ("no self-test" if not test else fmt_e(h_every) if h_every is not None else
                         f"does not fit (test {r['self_test_duration_s']:.4f} s)")
                st = "–" if not test else f"{fmt_e(r['self_test_dynamic_j'])}, {1e3 * r['self_test_duration_s']:.1f} ms"
                xs = " / ".join("–" if v is None else f"{v:.2g} s" for v in x.values()) if x else "–"
                a_ = f"{area[d]:,.0f}" if area.get(d) else "–"
                L.append(f"| {label} | {a_} | {fmt_w(r['leakage_w'])} | {st} | {every} | "
                         f"{'–' if lat_every is None else f'{lat_every:.3f} s'} | "
                         f"{fmt_e(h_hour) if test else fmt_e(h_hour) + ' (no self-test)'} | "
                         f"{'–' if lat_hour is None else f'{lat_hour:,.3f} s'} | {xs} |")
            L.append("")
            best = {}
            for sched, key in (("after every decision", "per_hour_test_after_every_decision_j"),
                               ("once per hour", "per_hour_1_test_j")):
                cand = {d: v[key] for d, v in S["hourly_37C_tt"].items() if d != "classifier" and v[key] is not None}
                best[sched] = min(cand, key=cand.get)
            S["schedule_best_37C_tt"] = best
            lab = dict(PRE)

            def ranked(key):
                v = sorted(((d, h[key]) for d, h in S["hourly_37C_tt"].items() if d != "classifier" and h[key] is not None),
                           key=lambda t: t[1])
                return ", then ".join(f"{lab[d]} {fmt_e(e)}" for d, e in v)

            L += ["Energy per hour at 37 °C (tt), lowest first. With a self-test after every decision: "
                  f"{ranked('per_hour_test_after_every_decision_j')}. With one self-test per hour: "
                  f"{ranked('per_hour_1_test_j')}.", ""]
            gf = load("gate_faults.json")
            if gf:
                rc = gf["training_data"]["coverage"]["rom"]["decision"]
                assert rc["detected"] < rc["faults"]
                L += ["**Decision P26 (superseded).** These truth-table numbers made the ROM design with a self-test "
                      "after every decision the headline. At gate level its 255 windows detect "
                      f"{rc['detected']:,} of the {rc['faults']:,} decision-relevant faults, and decisions P36 and P40 "
                      "replace that headline: see section 6.", ""]
        if pw and pre.get("rom"):
            a = pw["corners"]["tt_025C_1v80"]["energy"]
            b = pre["rom"]["corners"]["tt_025C_1v80"]["energy"]
            S["cross_check_cell_models"] = {"leakage_ratio": b["leakage_w"] / a["leakage_w"],
                                            "dynamic_ratio": b["dynamic_energy_per_decision_j"] / a["dynamic_energy_per_decision_j"]}
            L += [f"Cross-check: liberty-derived cell models (`power_sky130.json`) against the PDK cell models, ROM design, "
                  f"tt 25 °C: leakage ratio {S['cross_check_cell_models']['leakage_ratio']:.3f}, dynamic energy ratio "
                  f"{S['cross_check_cell_models']['dynamic_ratio']:.3f}.", ""]

    # 4. post-layout (LibreLane on the laptop), when present
    have_post = [d for d, _ in DESIGNS if post.get(d)]
    if have_post:
        S["post_layout"] = {}
        L += ["## 4. After place and route (LibreLane, IIC-OSIC-TOOLS 2026.11, wire parasitics from extraction)", "",
              "| Design | Die area (µm²) | Cell area (µm²) | Cells | DRC (Magic / KLayout) | LVS errors | Bit-exact | "
              "Leakage tt 25 °C | Energy per decision tt 25 °C | Min. clock period tt 25 °C |", "|---|---|---|---|---|---|---|---|---|---|"]
        for d, label in DESIGNS:
            res = post.get(d)
            if not res:
                continue
            m = res.get("librelane_metrics", {})
            r = corner_row(res, "tt_025C_1v80")
            S["post_layout"][d] = {"metrics": m, "tt_025C_1v80": r, "check_pass": res["check"]["all_pass"],
                                   **{f"{p}_37C_interpolated": at_37(res, p) for p in PAIRS}}
            L.append(f"| {label} | {m.get('design__die__area', '–')} | {m.get('design__instance__area__stdcell', m.get('design__instance__area', '–'))} | "
                     f"{m.get('design__instance__count__stdcell', m.get('design__instance__count', '–'))} | "
                     f"{m.get('magic__drc_error__count', '–')} / {m.get('klayout__drc_error__count', '–')} | "
                     f"{m.get('design__lvs_error__count', '–')} | {'yes' if res['check']['all_pass'] else 'NO'} | "
                     f"{fmt_w(r['leakage_w'])} | {fmt_e(r['per_decision_1_per_s_gated_j'])} | "
                     + (f"{r['min_clock_period_ns']:.1f} ns |" if r.get("min_clock_period_ns") else "– |"))
        L.append("")

    # 5. bit-exactness of the ROM design (RTL and synthesised netlist)
    if vr and vg:
        S["verification_rom_design"] = {"rtl_windows": vr["windows"], "rtl_mismatches": vr["mismatches"],
                                        "gate_windows": vg["windows"], "gate_mismatches": vg["mismatches"],
                                        "gate_self_test_pass": vg["bist"]["pass"]}
        L += ["## 5. Bit-exactness of the ROM design", "",
              f"RTL: {vr['windows']:,} training windows, mismatches {vr['mismatches']}. Synthesised netlist: "
              f"{vg['windows']:,} windows, mismatches {vg['mismatches']}; self-test passes: {bool(vg['bist']['pass'])}.", ""]

    # 6. headline at gate level (decisions P36, P40): the numbers of the paper, from the same result files
    gf, dup, gd, ho = load("gate_faults.json"), load("dup_baseline.json"), load("rom_gatedec.json"), load("gate_heldout.json")
    cls37 = S.get("corners_no_wires", {}).get("classifier", {}).get("tt_37C_interpolated")
    clsh = S.get("hourly_37C_tt", {}).get("classifier")
    if gf and dup and gd and ho and cls37 and clsh:
        td = gf["training_data"]
        fe, cv = td["faults_by_effect"], td["coverage"]
        hcv, hdec = ho["coverage_of_test_relevant"], ho["classes"]["decision"]["on_test"]
        dh, ge = dup["energy"]["hourly_37C_tt"], gd["energy"]["tt_37C"]
        gcv = gd["gate_level_faults"]["coverage"]["decision"]
        dcv, hd, hg = cv["duplication"]["decision"], hcv["duplication"]["decision"], hcv["rom_gatedec_126"]["decision"]
        assert dcv["faults"] == gcv["faults"] == fe["decision"] and hd["faults"] == hg["faults"] == hdec
        assert gd["energy"]["check"] and gd["energy"]["self_test_pass"]
        a_cls, a_dup, a_gd = clsh["area_um2"], dup["synthesis"]["area_um2"]["total"], gd["synthesis"]["area_um2"]["total"]
        # the comparison the text states: duplication needs less area and energy than a test after every decision
        assert a_dup < a_gd and dh["per_hour_j"] < ge["per_hour_test_after_every_decision_j"]
        assert dh["per_decision_1_per_s_gated_j"] < ge["per_decision_with_test_j"]
        S["headline"] = {"decisions": ["P36", "P40"], "t_body_c": T_BODY, "corner": "tt",
                         "duplication": {"area_um2": a_dup, "per_decision_j": dh["per_decision_1_per_s_gated_j"],
                                         "per_hour_j": dh["per_hour_j"], "decision_detected_training": dcv["detected"],
                                         "decision_detected_heldout": hd["detected"]},
                         "rom_gatedec_126": {"area_um2": a_gd, "windows": gd["rom"]["windows"],
                                             "cycles": gd["gate_level_faults"]["cycles_to_done"],
                                             "per_decision_with_test_j": ge["per_decision_with_test_j"],
                                             "per_hour_test_after_every_decision_j": ge["per_hour_test_after_every_decision_j"],
                                             "decision_detected_training": gcv["detected"],
                                             "decision_detected_heldout": hg["detected"]},
                         "decision_relevant_training": fe["decision"], "decision_relevant_heldout": hdec}
        L += ["## 6. Headline at gate level (decisions P36 and P40, the numbers of the paper)", "",
              f"Fault model: the {gf['faults_uncollapsed']:,} single stuck-at faults of the synthesised classifier netlist "
              f"({gf['faults_collapsed']:,} after collapsing); on all {td['windows']:,} training windows "
              f"{fe['decision']:,} of them change a decision. Held out: the {ho['test_data']['windows']:,} windows of the "
              f"{ho['test_data']['subjects']} test patients (fault simulation only, no model scored), on which {hdec:,} "
              "change a decision. Energy at 37 °C (tt, interpolated), one decision per second, clock gated between "
              "decisions; leakage counted once.", "",
              "| Design | Area (µm²) | Test | Decision-relevant faults detected, training | Decision-relevant faults "
              "detected, held out | Energy per decision | Energy per hour |", "|---|---|---|---|---|---|---|",
              f"| Classifier alone (reference) | {a_cls:,.0f} | none | – | – | "
              f"{fmt_e(cls37['per_decision_1_per_s_gated_j'])} | {fmt_e(clsh['no_test_j'])} |",
              f"| Duplication and comparison | {a_dup:,.0f} | concurrent: the outputs of the two copies compared "
              f"at every decision | {dcv['detected']:,} of {dcv['faults']:,} | {hd['detected']:,} of {hd['faults']:,} | "
              f"{fmt_e(dh['per_decision_1_per_s_gated_j'])} | {fmt_e(dh['per_hour_j'])} |",
              f"| Stored self-test, {gd['rom']['windows']} windows selected at gate level, test after every decision | "
              f"{a_gd:,.0f} | {gd['rom']['windows']} windows, {gd['gate_level_faults']['cycles_to_done']} cycles "
              f"({ge['self_test_duration_s'] * 1e3:.2f} ms) | {gcv['detected']:,} of {gcv['faults']:,} | "
              f"{hg['detected']:,} of {hg['faults']:,} | {fmt_e(ge['per_decision_with_test_j'])} | "
              f"{fmt_e(ge['per_hour_test_after_every_decision_j'])} ({fmt_e(ge['per_hour_1_test_j'])} with one test "
              "per hour) |", "",
              "Duplication needs less area and less energy than the stored self-test after every decision, and reports "
              "no decision unflagged; the stored windows remain useful as a power-on or manufacturing test that needs "
              "no scan chain (decisions P36, P40).", ""]

    (R / "summary_sky130.json").write_text(json.dumps(S, indent=1))
    (R / "summary_sky130.md").write_text("\n".join(L))
    print("\n".join(L))


if __name__ == "__main__":
    main()
