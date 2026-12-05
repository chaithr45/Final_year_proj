# SeizeLUT: a self-testing, multiplier-free seizure detector built from lookup tables

**Author:** Aravapalli Sai Chaithr Choudary (sole author). **Guide:** Prof. V. Rama, Department of Electronics and
Communication Engineering, National Institute of Technology Warangal. B.Tech final-year project.

## Problem

A wearable seizure detector has to run for days from a small battery, and it has to notice when its own hardware is
faulty: a detector that has silently stopped working produces the same output as a seizure-free day. SeizeLUT asks
whether a classifier made only of comparators and lookup tables, with no multipliers, can detect seizures in unseen
patients from the wearable SeizeIT2 recordings (behind-the-ear EEG, ECG, EMG and movement), test itself completely
for a defined fault model, and stay small: under a thousand FPGA lookup tables, and little energy per decision as
standard cells. The classifier is a weightless neural network whose neurons are 6-input lookup tables; it runs on a
Kria KV260 FPGA board and, as an estimate, in the SkyWater SKY130 130 nm process.

## System

![SeizeLUT system from sensors to alarm, with the status of each part](docs/figures/system.svg)

## Results

<!-- results:begin -->

| Quantity | Result | Status | Source |
|---|---|---|---|
| Seizure detection, 29 held-out patients (5 seeds, scored once) | event-F1 0.248 ± 0.016; sensitivity 30.3 %; 0.8 false alarms per 24 h (SzCORE event scoring); dataset-paper scoring: sensitivity 25.5 % at 0.02 false alarms per hour. The hardware implements seed 0: event-F1 0.237, sensitivity 32.8 %, 1.4 false alarms per 24 h | measured (software); the hardware model is the seed-0 export | [`final_test`](results/tables/final_test.json), [`final_metrics (seed 0)`](results/runs/20261108-194022_n4_distill_final_s0/final_metrics.json) |
| Reference without the hardware constraint: LightGBM on the same features | event-F1 0.308 ± 0.013 (paired Wilcoxon over patients against the final model: p = 0.039); an estimated 30,750 LUTs as a tree circuit | measured (software) | [`final_test`](results/tables/final_test.json) |
| FPGA cost (Kria KV260, Vivado 2026.1, placed and routed) | classifier 785 LUTs, 602 flip-flops, 0 DSP, 0 BRAM; whole design with the feature engine in the fabric 3,796 LUTs (3.24 % of the device), 0 DSP | measured (build reports) | [`build_results`](hw/kv260/measured/vivado_2026.1_kit_v6/build_results.json) |
| Classifier latency and speed | 3 clock cycles (30 ns at 100 MHz) on the board; 467.7 MHz maximum clock out of context | measured (board; Vivado timing) | [`kv260_results_full`](hw/kv260/measured/kv260_board_kit_v6/kv260_results_full.json) |
| Board power of the classifier | not resolved: running the classifier and self-test at one window per clock (100 MHz) changed the board supply by 5.1 mW, less than the sensor's spread at idle (standard deviation 23 mW, on-board INA260). Energy per decision: method fixed, board runs pending | measured, below the sensor's resolution | [`kv260_results_full`](hw/kv260/measured/kv260_board_kit_v6/kv260_results_full.json) |
| Bit-exactness on the board | 431,960 windows of 10 recordings, 0 mismatches against the software model | measured (board) | [`kv260_results_full`](hw/kv260/measured/kv260_board_kit_v6/kv260_results_full.json) |
| Self-test fault coverage (single faults: truth-table bits flipped, comparator and LUT outputs stuck) | 3,592 faults injected on the board, one at a time; 2,890 of them can change a decision at the deployed threshold. The board's self-test (1,024 stored windows, 255 of them selected for coverage from training patients) detected 2,890 of the 2,890 (100 %) and all 3,142 faults that change any output; hardware and fault simulation disagreed on 0 faults. The 255 selected windows alone detect 100 % in simulation (truth-table faults; for the gate-level faults of the SKY130 netlist see below) | measured (board fault-injection campaign); simulated | [`kv260_results_full`](hw/kv260/measured/kv260_board_kit_v6/kv260_results_full.json), [`fault_analysis`](results/tables/fault_analysis.json) |
| SKY130 standard cells, classifier alone (after synthesis, no wires) | 19,910 µm²; leakage 8.07 nW at 25 °C and 20.2 nW at 37 °C (typical corner); energy per decision at one decision per second, clock gated: 20.3 nJ at 37 °C | estimated (synthesis and gate-level simulation) | [`summary_sky130`](results/asic/summary_sky130.json) |
| Gate-level faults of the SKY130 classifier (single stuck-at on every cell pin except clocks) | 14,928 faults, 8,427 after collapsing (198 proven redundant). Simulated on all 31,370,985 training windows (2,072 recordings): 7,409 change an output, 7,089 a decision, 112 only the alarm; 1,018 never act on the data | simulated (gate level; checked against Icarus Verilog with the PDK cell models) | [`gate_faults`](results/asic/gate_faults.json) |
| SKY130, duplication and comparison (two classifiers, comparator on output-valid, score, decision, alarm) | 39,952 µm²; detects 7,089 of 7,089 decision-relevant and 7,409 of 7,409 output-relevant faults (112 of 112 alarm-only), concurrently; leakage 40.6 nW at 37 °C; energy per decision at one decision per second, clock gated: 40.8 nJ at 37 °C, 147 µJ per hour (no test) | estimated (post-synthesis, no wires); coverage from gate-level fault simulation | [`dup_baseline`](results/asic/dup_baseline.json), [`gate_faults`](results/asic/gate_faults.json) |
| SKY130, stored self-test, windows selected at gate level (126 windows) | 53,598 µm²; detects 7,089 of 7,089 decision-relevant and 7,244 of 7,409 output-relevant faults (8 of 112 alarm-only); one self-test 137 cycles, 4.09 ms; energy per hour at 37 °C, one decision per second: 227 µJ with a self-test after every decision (worst-case fault latency 1.004 s), 194 µJ with one self-test per hour | estimated (post-synthesis, no wires); coverage from gate-level fault simulation | [`rom_gatedec.json`](results/asic/rom_gatedec.json), [`gate_faults`](results/asic/gate_faults.json) |
| SKY130, stored self-test, gate-level and alarm windows, one window per 4 cycles (225 windows) | 66,526 µm²; detects 7,089 of 7,089 decision-relevant and 7,409 of 7,409 output-relevant faults (112 of 112 alarm-only); one self-test 908 cycles, 27.6 ms; energy per hour at 37 °C, one decision per second: 378 µJ with a self-test after every decision (worst-case fault latency 1.028 s), 233 µJ with one self-test per hour | estimated (post-synthesis, no wires); coverage from gate-level fault simulation | [`rom_gate_p4.json`](results/asic/rom_gate_p4.json), [`gate_faults`](results/asic/gate_faults.json) |
| SKY130, stored self-test with the 255 truth-table windows of the board | 71,016 µm²; detects 6,942 of 7,089 decision-relevant and 7,093 of 7,409 output-relevant faults (4 of 112 alarm-only); energy per hour at 37 °C, one decision per second: 324 µJ with a self-test after every decision (worst-case fault latency 1.008 s), 250 µJ with one self-test per hour | estimated (post-synthesis, no wires); coverage from gate-level fault simulation | [`summary_sky130`](results/asic/summary_sky130.json), [`gate_faults`](results/asic/gate_faults.json) |
| SKY130, logic BIST as first built, level maps (4,096 LFSR vectors + 22 stored windows) | 40,189 µm²; at truth-table level detects 100 % of the decision-relevant faults, at gate level 91.3 %; energy per hour at 37 °C, one decision per second: 976 µJ with a self-test after every decision (worst-case fault latency 1.126 s), 149 µJ with one self-test per hour | estimated (post-synthesis, no wires); coverage from gate-level fault simulation | [`summary_sky130`](results/asic/summary_sky130.json), [`gate_faults`](results/asic/gate_faults.json) |
| SKY130, logic BIST as first built, level maps (16,384 LFSR vectors + 3 stored windows) | 30,930 µm²; at truth-table level detects 100 % of the decision-relevant faults, at gate level 86.2 %; energy per hour at 37 °C, one decision per second: 2.8 mJ with a self-test after every decision (worst-case fault latency 1.500 s), 120 µJ with one self-test per hour | estimated (post-synthesis, no wires); coverage from gate-level fault simulation | [`summary_sky130`](results/asic/summary_sky130.json), [`gate_faults`](results/asic/gate_faults.json) |
| SKY130, logic BIST as first built, level maps (32,768 LFSR vectors) | 30,288 µm²; at truth-table level detects 100 % of the decision-relevant faults, at gate level 83.8 %; energy per hour at 37 °C, one decision per second: a self-test after every decision does not fit in the second, 118 µJ with one self-test per hour | estimated (post-synthesis, no wires); coverage from gate-level fault simulation | [`summary_sky130`](results/asic/summary_sky130.json), [`gate_faults`](results/asic/gate_faults.json) |
| SKY130, logic BIST rebuilt, value drawn inside the threshold interval (4,096 LFSR vectors + 41 stored windows) | 61,230 µm²; detects 7,089 of 7,089 decision-relevant and 7,286 of 7,409 output-relevant faults (4 of 112 alarm-only); energy per hour at 37 °C, one decision per second: 1.37 mJ with a self-test after every decision (worst-case fault latency 1.126 s), 214 µJ with one self-test per hour | estimated (post-synthesis, no wires); coverage from gate-level fault simulation | [`lbist_vv`](results/asic/lbist_vv.json) |
| SKY130, logic BIST rebuilt, value drawn inside the threshold interval (16,384 LFSR vectors + 16 stored windows) | 55,488 µm²; detects 7,089 of 7,089 decision-relevant and 7,297 of 7,409 output-relevant faults (4 of 112 alarm-only); energy per hour at 37 °C, one decision per second: 4.82 mJ with a self-test after every decision (worst-case fault latency 1.501 s), 197 µJ with one self-test per hour | estimated (post-synthesis, no wires); coverage from gate-level fault simulation | [`lbist_vv`](results/asic/lbist_vv.json) |
| SKY130, logic BIST rebuilt, value drawn inside the threshold interval (32,768 LFSR vectors) | 46,373 µm²; detects 7,073 of 7,089 decision-relevant and 7,282 of 7,409 output-relevant faults (4 of 112 alarm-only); energy per hour at 37 °C, one decision per second: a self-test after every decision does not fit in the second, 163 µJ with one self-test per hour | estimated (post-synthesis, no wires); coverage from gate-level fault simulation | [`lbist_vv`](results/asic/lbist_vv.json) |
| Gate-level faults on the 29 held-out patients (fault simulation only; no model scored) | 10,480,661 windows (2,911 h, 778 recordings): 7,387 faults change an output and 6,990 a decision; 2 never act on the training data (score only). Of the 6,990 that change a decision, the 126 gate-level windows detect 6,989, the paced 225 windows 6,990, the rebuilt logic BIST 4k/16k/32k 100.00/100.00/99.77 %, the logic BIST as first built 91.65/86.64/84.12 %; the missed fault changes the score on 108 test windows and 1 decision (no training decision) | simulated (gate level) | [`gate_heldout`](results/asic/gate_heldout.json) |
| SKY130, full-scan ATPG (manufacturing test, for reference) | 387 patterns, 176,927 cycles with one scan chain, scan flip-flops +2,846 µm²; detects all 8,229 testable faults | simulated (own SAT-based ATPG) | [`gate_faults`](results/asic/gate_faults.json) |
| FPGA protections out of context (Vivado 2026.1, XCK26, 2.5 ns clock) | classifier 398 LUTs, 454 flip-flops; duplicate and comparator 804 LUTs, 909 flip-flops, no BRAM; classifier with the 255 stored windows 789 LUTs, 528 flip-flops, 4.5 BRAM tiles; no DSP slices in any of the three | measured (Vivado reports, author's machine) | [`fpga_protection_vivado`](results/fpga_protection_vivado.json) |
| Which protection (decisions P36, P40; 37 °C, typical corner) | standard cells: duplication beats the self-test after every decision on area (39,952 against 53,598 µm²), energy (147 µJ against 227 µJ per hour), latency (no decision reported unflagged) and coverage. FPGA: duplication adds 406 LUTs, the stored self-test 391 LUTs and 4.5 BRAM tiles; duplication has zero fault latency. Stored windows remain useful as a power-on or manufacturing test without a scan chain | estimated (SKY130); measured (Vivado reports) | [`dup_baseline`](results/asic/dup_baseline.json), [`rom_gatedec.json`](results/asic/rom_gatedec.json), [`fpga_protection_vivado`](results/fpga_protection_vivado.json) |

Generated by `python scripts/make_readme.py` from the files in the Source column.

<!-- results:end -->

Detection is the weak part: sensitivity is low, and a gradient-boosted tree model on the same features scores higher
at a much higher LUT cost. The contribution is the fault analysis of the hardware: the effect of every single fault
on every training window, at truth-table level on the FPGA and at gate level in standard cells, the test windows and
the choice of protection it leads to, and bit-exact behaviour from the software model to the board. Every limitation
is listed in [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md).

## Status of each part

| Part | State | Where |
|---|---|---|
| Detector model | frozen on 8 Nov 2026 (decision D39); scored once on the 29 held-out patients | [`export/n4_distill_s0`](export/n4_distill_s0), [`results/tables/final_test.md`](results/tables/final_test.md) |
| FPGA design on the Kria KV260 (kit v6: feature engine and classifier in the fabric) | built and tested on the board on 9 Nov 2026: bit-exactness, latency, power, fault-injection campaign | [`hw/kv260/`](hw/kv260/) |
| Board energy per decision | measurement method fixed; board runs pending | [`docs/ENERGY_METHOD.md`](docs/ENERGY_METHOD.md) |
| SKY130 standard-cell design (stored self-test and logic BIST variants) | synthesised, bit-exact with the PDK cell models, six corners and 37 °C estimated; place and route prepared for the IIC-OSIC-TOOLS container, not run yet | [`hw/asic/`](hw/asic/), [`results/asic/summary_sky130.md`](results/asic/summary_sky130.md) |
| Analog front end | specification derived from the detector on training data (Phase 1); circuits not designed yet (Phases 2 to 4, February to May 2027) | [`MS_SPEC.md`](MS_SPEC.md) |
| Paper | in preparation for IEEE Transactions on VLSI Systems | |

## Reproduce

| What | Command | Needs |
|---|---|---|
| Unit tests; bit-exact simulation of the FPGA and SKY130 designs on training recordings | `pytest` | Python ≥ 3.12 (`requirements-ci.txt`), Icarus Verilog |
| Data download and audit | see [Data](#data) | about 250 GB for the full dataset |
| Final test table | `python scripts/make_final_table.py` | the run folders in `results/runs/` |
| FPGA build and board tests | [`hw/kv260/START_HERE.md`](hw/kv260/START_HERE.md) | Vivado 2026.1, Kria KV260 |
| SKY130 synthesis, verification, fault simulation, corners, logic BIST, place and route | [`hw/asic/README.md`](hw/asic/README.md) | Yosys, Icarus Verilog, Verilator, OpenSTA; IIC-OSIC-TOOLS for place and route |
| Results table above | `python scripts/make_readme.py` | the committed result files |

Continuous integration runs the unit tests and the bit-exact checks on every push
([`.github/workflows/ci.yml`](.github/workflows/ci.yml)). Their inputs are a synthetic dataset and training-patient
recordings; the one exception is the frozen FPGA design's self-test memory, which also holds 769 consecutive windows
of a held-out recording (to exercise the alarm path; no metric is computed from them).

Environment for training (GPU, Linux or WSL2):

```bash
conda env create -f environment.yml
```

CPU only (tests, audit, analysis):

```bash
pip install -r requirements-ci.txt && pip install -e . --no-deps
```

The Python package is in `src/` and is imported as `seizelut`.

## Data

SeizeIT2, OpenNeuro [ds005873](https://openneuro.org/datasets/ds005873) v1.1.0, CC0,
DOI [10.18112/openneuro.ds005873.v1.1.0](https://doi.org/10.18112/openneuro.ds005873.v1.1.0) (Bhagubai et al.,
*Scientific Data*, 2025): 125 patients, 11,009 EDF files, 125.9 GB. Nothing under `data/`, `cache/` or `checkpoints/`
is committed.

```bash
scripts/download_data.sh --metadata
```

```bash
scripts/download_data.sh
```

```bash
python scripts/verify_data.py
```

The first command fetches metadata only (about 200 MB), the second the full dataset, the third checks a local copy
against the committed audit ([`reports/data_audit.md`](reports/data_audit.md)).

## Protocol

Official split: training patients `sub-001` to `sub-096`, held-out patients `sub-097` to `sub-125`. All choices were
made with 5-fold patient-wise cross-validation inside the training patients; each final model was scored once on the
held-out patients. Windows of 2 s with a 1 s hop; SzCORE event scoring is the primary metric. Every access to
held-out data is logged and listed in [`docs/PROTOCOL.md`](docs/PROTOCOL.md) and [`PREREG.md`](PREREG.md).

## Repository map

```
src/          Python package seizelut: data loading, integer features, models, evaluation, hardware export
scripts/      one script per result, table and figure; scripts/asic/ for the SKY130 flow
configs/      dataset, folds and experiment configurations
export/       frozen models: thresholds, LUT truth tables, generated Verilog, test vectors
hw/kv260/     FPGA kit: RTL, testbenches, Vivado scripts, board software, measured reports
hw/asic/      SKY130 designs: RTL, logic BIST, place-and-route kit, training vectors
ms/           mixed-signal work: front-end specification study, FPGA ADC kit, analog setup
results/      result files, tables and figures; results/decisions.md logs every experiment decision
docs/         protocol, decisions, limitations, related work, energy method, venues
reports/      data audit and literature notes
spec/         fixed-point feature specification
tests/        unit tests and the synthetic BIDS fixture
```

Problems met and how they were fixed: [`LOG.md`](LOG.md). Project decisions: [`docs/DECISIONS.md`](docs/DECISIONS.md).

## Licence and citation

Code: Apache 2.0. Hardware descriptions: CERN-OHL-P v2. Documents and figures: CC BY 4.0. Details per folder:
[`LICENSING.md`](LICENSING.md). How to cite: [`CITATION.cff`](CITATION.cff). Please also cite the SeizeIT2 dataset
(DOI above). The original recordings were approved by the UZ Leuven ethics committee (S63631; data sharing S67350).
