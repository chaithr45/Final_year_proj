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
| Seizure detection, 29 held-out patients (5 seeds, scored once) | event-F1 0.248 ± 0.016; sensitivity 30.3 %; 0.8 false alarms per 24 h (SzCORE event scoring); dataset-paper scoring: sensitivity 25.5 % at 0.02 false alarms per hour | measured (software model, bit-exact with the hardware) | [`final_test`](results/tables/final_test.json) |
| Reference without the hardware constraint: LightGBM on the same features | event-F1 0.308 ± 0.013 (paired Wilcoxon over patients against the final model: p = 0.039); an estimated 30,750 LUTs as a tree circuit | measured (software) | [`final_test`](results/tables/final_test.json) |
| FPGA cost (Kria KV260, Vivado 2026.1, placed and routed) | classifier 785 LUTs, 602 flip-flops, 0 DSP, 0 BRAM; whole design with the feature engine in the fabric 3,796 LUTs (3.24 % of the device), 0 DSP | measured (build reports) | [`build_results`](hw/kv260/measured/vivado_2026.1_kit_v6/build_results.json) |
| Classifier latency and speed | 3 clock cycles (30 ns at 100 MHz) on the board; 467.7 MHz maximum clock out of context | measured (board; Vivado timing) | [`kv260_results_full`](hw/kv260/measured/kv260_board_kit_v6/kv260_results_full.json) |
| Board power of the classifier | not resolved: running the classifier and self-test at one window per clock (100 MHz) changed the board supply by 5.1 mW, less than the sensor's spread at idle (standard deviation 23 mW, on-board INA260). Energy per decision: method fixed, board runs pending | measured, below the sensor's resolution | [`kv260_results_full`](hw/kv260/measured/kv260_board_kit_v6/kv260_results_full.json) |
| Bit-exactness on the board | 431,960 windows of 10 recordings, 0 mismatches against the software model | measured (board) | [`kv260_results_full`](hw/kv260/measured/kv260_board_kit_v6/kv260_results_full.json) |
| Self-test fault coverage (single faults: truth-table bits flipped, comparator and LUT outputs stuck) | 3,592 faults injected on the board, one at a time; 2,890 of them can change a decision at the deployed threshold. The board's self-test (1,024 stored windows, 255 of them selected for coverage from training patients) detected 2,890 of the 2,890 (100 %) and all 3,142 faults that change any output; hardware and fault simulation disagreed on 0 faults. The 255 selected windows alone detect 100 % in simulation; the SKY130 designs store only these | measured (board fault-injection campaign); simulated | [`kv260_results_full`](hw/kv260/measured/kv260_board_kit_v6/kv260_results_full.json), [`fault_analysis`](results/tables/fault_analysis.json) |
| SKY130 standard cells, classifier alone (after synthesis, no wires) | 19,910 µm²; leakage 8.07 nW at 25 °C and 20.2 nW at 37 °C (typical corner); energy per decision at one decision per second, clock gated: 20.3 nJ at 37 °C | estimated (synthesis and gate-level simulation) | [`summary_sky130`](results/asic/summary_sky130.json) |
| SKY130, classifier with the 255-window stored self-test (ROM): the headline design | 71,016 µm² (the stored windows are 62 %); detects 2,890 of 2,890 decision-relevant faults and 3,142 of 3,592 in all, in RTL fault simulation (the same stored-window self-test, with 1,024 windows, detected 2,890 of 2,890 on the board); leakage 69.3 nW at 37 °C; one self-test 8.03 ms, 20.6 nJ; energy per hour at 37 °C with one decision per second: 324 µJ with a self-test after every decision (worst-case fault latency 1.008 s), 250 µJ with one self-test per hour (fault latency up to one hour) | estimated; coverage from RTL fault simulation, not the board | [`summary_sky130`](results/asic/summary_sky130.json), [`fault_sim_rtl`](results/asic/fault_sim_rtl.json) |
| SKY130, classifier with logic BIST (32,768 LFSR vectors) | 30,288 µm²; detects 2,890 of 2,890 decision-relevant faults and 3,156 of 3,592 in all, in RTL fault simulation (not on the board; faults inside the self-test logic are not simulated); leakage 32.2 nW at 37 °C; one self-test 1.0002 s, 1.49 µJ; energy per hour at 37 °C with one decision per second: a self-test after every decision does not fit in the second, 118 µJ with one self-test per hour (fault latency up to one hour) | estimated; coverage from RTL fault simulation, not the board | [`summary_sky130`](results/asic/summary_sky130.json), [`fault_sim_rtl`](results/asic/fault_sim_rtl.json) |
| SKY130, classifier with logic BIST (16,384 LFSR vectors + 3 stored windows): the second contribution, placed and routed | 30,930 µm²; detects 2,890 of 2,890 decision-relevant faults and 3,154 of 3,592 in all, in RTL fault simulation (not on the board; faults inside the self-test logic are not simulated); leakage 33.1 nW at 37 °C; one self-test 500 ms, 745 nJ; energy per hour at 37 °C with one decision per second: 2.8 mJ with a self-test after every decision (worst-case fault latency 1.500 s), 120 µJ with one self-test per hour (fault latency up to one hour) | estimated; coverage from RTL fault simulation, not the board | [`summary_sky130`](results/asic/summary_sky130.json), [`fault_sim_rtl`](results/asic/fault_sim_rtl.json) |
| SKY130, classifier with logic BIST (4,096 LFSR vectors + 22 stored windows) | 40,189 µm²; detects 2,890 of 2,890 decision-relevant faults and 3,147 of 3,592 in all, in RTL fault simulation (not on the board; faults inside the self-test logic are not simulated); leakage 41.2 nW at 37 °C; one self-test 126 ms, 230 nJ; energy per hour at 37 °C with one decision per second: 976 µJ with a self-test after every decision (worst-case fault latency 1.126 s), 149 µJ with one self-test per hour (fault latency up to one hour) | estimated; coverage from RTL fault simulation, not the board | [`summary_sky130`](results/asic/summary_sky130.json), [`fault_sim_rtl`](results/asic/fault_sim_rtl.json) |
| SKY130 self-test schedule (decision P26; 37 °C, typical corner, one decision per second) | headline: the ROM design with a self-test after every decision, worst-case fault latency 1.008 s, 324 µJ per hour. Second: logic BIST `g2_16384_topup`, the same decision-relevant coverage with 56 % less area and 120 µJ per hour with one self-test per hour (ROM design 250 µJ; fault latency up to one hour). Logic BIST uses less energy than the ROM design when the self-test runs less often than once every 7.5 s (`g2_4096_topup`), 20 s (`g2_16384_topup`), 40 s (`g2_32768`) | estimated | [`summary_sky130`](results/asic/summary_sky130.json) |

Generated by `python scripts/make_readme.py` from the files in the Source column.

<!-- results:end -->

Detection is the weak part: sensitivity is low, and a gradient-boosted tree model on the same features scores higher
at a much higher LUT cost. The contribution is the hardware: its cost, a self-test that detects every
decision-relevant single fault, and bit-exact behaviour from the software model to the board. Every limitation is
listed in [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md).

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
