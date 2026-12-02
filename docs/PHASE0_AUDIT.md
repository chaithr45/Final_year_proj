# Phase 0 audit: repository state, number check, reproduction, Priority A plan

Written 2 Dec 2026 in the cloud session, from the repository and from runs made today. Nothing here is quoted from
memory. Where a number in the brief disagrees with the repository, the repository value and its file are given.

## 1. Branches (the repository is public on GitHub; default branch `main`)

| Branch | Last commit | What it holds | Verdict |
|---|---|---|---|
| `main` | early Nov | early M4 state (DWN size sweep); no frozen model, no `hw/` | stale; it is what a visitor sees first |
| `claude/optimistic-heisenberg-ph0bvj` | 27 Nov | frozen v1 model, v1 final test, KV260 kits v5 and v6, BIST, fault injection, v1 paper, course reports | the FCCM state |
| `claude/seizelut-v2` | 30 Nov | everything above plus v2 (patient relative features, refractory alarm, pre-registration, single v2 test, paper v2) | current working branch |
| `FPGA` | 17 Nov | first mixed signal branch (`ms/`, `PREREG.md`, `LOG.md`, `LEARN.md`) | superseded by the next row |
| `claude/wonderful-einstein-iogod5` | 30 Nov | the mixed signal work: contains all of `FPGA`; `ms/results/phase1/PHASE1_REPORT.md` | this is what the brief calls `mixed-signal` |

There is no branch named `mixed-signal`, and no FCCM-only branch.

## 2. Check of every number in Section 2 of the brief

| Brief says | Repository says | Source | Status |
|---|---|---|---|
| SeizeIT2, 125 patients, about 11,626 h | same; training patients 8,714 h, 31.4 M one second windows | `results/audit/`, D41 in `results/decisions.md` | OK |
| bte EEG 2 ch, ECG, EMG at 256 Hz; ACC, GYR at 25 Hz; 96 train, 29 test | same | `src/data/`, `src/data/split.py` | OK |
| 117 integer features, 38 feed the classifier, 146 comparator bits | 38 features, 146 thresholds (top 40 by LightGBM gain, 2 never read by the network) | `export/n4_distill_s0/thresholds.json` | OK. The v1 paper text says "each of the 40 selected features is compared with 8 thresholds", which reads as 320 comparators: wording to fix |
| classifier 398 LUTs, no DSP, no BRAM, 468 MHz out of context | 398 LUTs, 454 FF, 0 DSP, 0 BRAM, 467.7 MHz (Vivado 2026.1, OOC, 2.5 ns constraint) | `hw/kv260/measured/vivado_2026.1_kit_v6/ooc_classifier_*.rpt`, `build_summary.txt` | OK |
| about 1,202 LUTs with the feature engine | 398 + 804 (engine OOC: 804 LUTs, 4.5 BRAM, 0 DSP, 233.9 MHz) | `ooc_fe_engine_utilization.rpt` | OK, but it is a sum of two OOC runs and the engine uses 4.5 BRAM |
| full SoC with AXI about 2,345 LUTs at 100 MHz | **2,345 LUTs is kit v5** (front end on the Arm). **Kit v6** (front end in the fabric): **3,796 LUTs (3.24 %)**, 0 DSP, WNS +3.5 ns at 100 MHz | `vivado_2026.1_kit_v5/utilization.rpt`, `vivado_2026.1_kit_v6/utilization.rpt` | MISMATCH: use 3,796 for the current design |
| bit exact on 431,960 test windows | 431,960 windows of 10 recordings, 0 mismatches (Verilog and board) | `export/n4_distill_s0/verilog_check.json`, `hw/kv260/measured/kv260_board_kit_v6/kv260_results_full.json` | OK. Note: the 10 recordings are test patient recordings (used for bit exactness only, no labels). Only one recording's vectors are committed |
| test: event F1 0.248 ± 0.016 at 0.8 false alarms per day | 0.248 ± 0.016, 0.8 ± 0.4 per 24 h, AUROC 0.883 | `results/tables/final_test.md` | OK |
| 6.7 times fewer LUTs than TreeLUT | 2,677 / 398 = 6.73 (both Vivado OOC) | `ooc_treelut_utilization.rpt` | OK |
| 3,592 faults, 2,890 decision relevant, 50.7 %, 255 vectors catch all, 10.3 µs, board agrees | same; board campaign 87.9 s, 0 hardware/software mismatches; BIST 1,024 vectors in 1,028 cycles at 100 MHz | `results/tables/fault_*.json`, `kv260_results_full.json` | OK |
| v2 "draft paper main_3" | no file `main_3` on any branch; the v2 paper is `paper_v2/main.tex` on `claude/seizelut-v2` | git search of all branches | MISMATCH |
| v2 out of fold: 86.0 % at 4.05 FA/h | 86.02 % at 4.055 FA/h (k 10, threshold 0.0142, refractory 300 s, alarm on 5.5 %) | `results/v2/prereg.json`, `reports/v2/LOG.md` | OK |
| v2 "pre-registered, not yet scored" | **v2 was scored once on 30 Nov**, after your written instruction "Run the single approved final test" (30 Nov message) and after `results/v2/prereg.json` was committed (`ca5ce52`). Result: **78.8 ± 1.0 % at 4.90 FA/h**; event F1 **0.343 ± 0.008** at 0.23 per 24 h; AUROC 0.896; all 22 FBTC seizures detected | `results/v2/final_test.json`, `results/v2/TEST_ACCESS.log`, `results/runs/20261130-072417_v2_blend_final_s0/` | MISMATCH: v2 is no longer unscored; there is no second chance on these patients |
| Phase 1: EEG 1 µV rms and 10 bits, about 16 times the one at a time amplifier current; mains drives EEG | same ("16 times the amplifier current at the same NEF"; 1 µV of 50 Hz passes, 10 µV fails) | `ms/results/phase1/PHASE1_REPORT.md` (branch `claude/wonderful-einstein-iogod5`) | OK |
| NEF 2, 3, 5 assumed, not read from papers | still the model's range; on 30 Nov two published values were read **second hand**: NEF 4.6 (Denison, ISSCC 2007) and 4.1 (Yazicioglu, ISSCC 2008), from Table II of Wu et al., JSSC 2009 | `ms/results/phase1/amplifiers_read.json` | PARTLY: primary papers still to be read |
| digital energy per decision not measured | correct. The board measurement exists but cannot resolve it: idle 3.069 W (sd 0.023 W), running 3.074 W, difference 5 mW, below the sensor's spread. Vivado's vectorless estimate (17 mW dynamic at 400 MHz) is an estimate, not a measurement | `kv260_results_full.json` step 6, `ooc_classifier_power.rpt` | OK |
| in progress: front end into the fabric with Vitis HLS | **no HLS code exists on any branch.** The front end is already in the fabric as a hand written microcoded shift and add engine (N10): 804 LUTs, bit exact in simulation and on the board (9,214 windows of 3 recordings) | `src/hw/fe_engine.py`, `hw/kv260/rtl/`, `kv260_results_full.json` step 9 | MISMATCH: see decision D3 |
| v1 "finds about a quarter of seizures per patient" | per patient (SzCORE, ±30/60 s tolerance): 30.3 %; per recording, any overlap (dataset paper metric): 25.5 % | `results/tables/final_test.md` | say which metric |
| seizure counts | 883 annotated (702 training, 181 test). Scoring uses 698 training seizures: in sub-055 run-01 five overlapping annotations are merged into one event | `results/audit/seizures.csv`, `src/data/events.py` (`merge_intervals`) | explain once in every paper |

## 3. How to reproduce each frozen result (checked 2 Dec where marked)

| Result | Command | Needs | Checked 2 Dec |
|---|---|---|---|
| Unit tests (features, metrics, kit) | `pytest` | `pip install -r requirements-ci.txt && pip install -e . --no-deps`, Icarus | **112 passed** (3 min 35 s) |
| KV260 core through its registers, all 3,592 single faults | `python scripts/verify_kv260_rtl.py --quick` (then `git checkout -- hw/kv260/results/`, the quick run overwrites the full-run file) | Verilator 5 | **ALL PASS: 848 window checks, 3,592 fault cases** |
| Same on 10 recordings (431,960 windows) | `python scripts/verify_kv260_rtl.py` | vectors of 10 recordings from `hw/kv260/tools/make_board_vectors.py --tb` | not run: 9 of 10 vector files are not committed and regenerating them reads test patient recordings |
| Front end engine program vs C front end | `python scripts/verify_fe_engine.py --quick` | raw inputs under `export/n4_distill_s0/vectors/<rec>/inputs/` | not reproducible from git (same reason) |
| v1 inner CV of the frozen recipe | `python scripts/run_inner_cv.py --config configs/m5/n4_distill.yaml` | training feature cache (7 GB, `scripts/extract_features.py`, about 126 GB download) | not rerun; metrics committed in `results/runs/20261108-145504_n4_distill_s0/` |
| v1 final test | `scripts/run_final.py ... --final-test` | test access | never to be rerun |
| v1 tables | `python scripts/make_tables.py`, `python scripts/make_final_table.py` | committed run files | not rerun today |
| Fault coverage tables | `python scripts/fault_analysis.py`, `scripts/make_fault_table.py` | training feature cache | not rerun today |
| v2 out of fold results | `python scripts/v2/harness.py <run>`, `scripts/v2/blend.py`, `scripts/v2/sweep_refractory.py` | training feature cache and OOF scores in `cache/` | rerun 30 Nov |
| v2 single test | `python scripts/v2/final_test.py --final-test` | test access | done 30 Nov, never to be rerun |
| Vivado builds | `hw/kv260/vivado/build_kv260.tcl` | Vivado 2026.1 (your laptop) | your reports are committed |
| Board tests | `hw/kv260/board/run_tests.py` on the KV260 | board | your results are committed (all 9 steps pass, 9 Nov) |
| Phase 1 spec | `ms/py/*` (see `ms/README.md` on the mixed signal branch) | training feature cache | not rerun today |

Gaps for "one command per figure and table": the v1 paper types several numbers by hand; the 10 recording bit
exactness and the engine check depend on test patient recordings that are not committed.

## 4. Things that conflict with the brief's rules

1. **Classmates' names.** They appear in 6 tracked files on the current branch (course reports and slides:
   `reports/ec418/main.tex`, `reports/ec418/slides/build_ec418.js`, `reports/bisp/main.tex`,
   `reports/bisp/summary_onepage.tex`, `reports/comparison/comparison.tex`, `reports/presentation/build.js`) and in
   the git history of two public branches. Also on the cover of the conclave pitch deck (a claude.ai artifact, not
   in the repository).
2. **Repository authorship.** 177 commits are authored "Claude <noreply@anthropic.com>", 2 by you.
3. **Public repository vs FCCM double blind review.** See Section 5.
4. **Bit exactness vectors come from test patient recordings.** This was verification without labels, but new
   regressions should use training patient recordings so that nothing needs test data again.

## 5. FCCM 2027, checked on the official call (https://www.fccm.org/call-for-papers-2027/, read 2 Dec 2026)

- Abstract due **10 January 2027**, full paper **17 January 2027**, both Anywhere on Earth, no extensions.
  Rebuttal 23 to 27 February, notification 14 March, camera ready 4 April, symposium 9 to 12 May 2027, Provo, Utah.
- Long paper at most 8 pages, short at most 4, references excluded. IEEE conference format, US letter, 10 pt.
- Double blind: "Manuscripts must not identify authors or their affiliations." Artifact links must be anonymized
  for review (the call suggests anonymous_github). A preprint on arXiv is "not disqualifying, but it is also not
  encouraged".
- Artifact evaluation: optional, after acceptance, long papers only.
- AI policy (IEEE): content generated by AI, except editing and grammar, "shall be disclosed in the acknowledgments
  section"; failure may lead to desk rejection.

Consequence: the guide credit and the AI disclosure go into the acknowledgments. In the submitted (anonymous)
version the acknowledgment must not name you or your guide; it can still state the AI disclosure.

## 6. Decisions only you can make (Priority A cannot start without D1 to D4)

- **D1. Public face.** (a) Keep this repository, rewrite `main` as the clean face (history keeps the names and the
  Claude author lines), or (b) recommended: make this repository private as the lab notebook and create a new public
  repository with a curated, fresh history authored by you, with no course reports and an honest statement of AI
  assistance. (b) removes the classmates' names and the author problem without rewriting history.
- **D2. Branches.** Recommended: `fccm27` (from the FCCM state, frozen), `v2` (from `claude/seizelut-v2`),
  `mixed-signal` (from `claude/wonderful-einstein-iogod5`), `main` = curated public state.
- **D3. HLS.** The front end is already in the fabric and verified on the board (microcoded engine). An HLS port
  would be a second implementation of something that exists. Recommended: drop HLS and spend the time on energy
  per decision, which is the real gap in the FCCM evidence.
- **D4. Guide credit.** As instructed today: Prof. V Rama, Associate Professor, Department of Electronics and
  Communication Engineering, NIT Warangal, credited as guide (README, one pager, acknowledgments in the
  camera-ready papers). You remain the only author. Confirm the exact name you want printed as author.
- **D5. Zenodo DOI.** A named, public DOI before 17 January works against double blind review. Recommended: tag and
  mint after submission (18 January), and give FCCM an anonymized link.
- **D6. Licences.** Suggested: code Apache 2.0, hardware (RTL) CERN OHL P v2, documents CC BY 4.0. The SeizeIT2 data
  are not redistributed; only derived results are.
- **D7. v2 in FCCM.** The v2 detector is two tree ensembles (about 187,000 LUTs estimated, more than the device has),
  so it does not strengthen an FPGA paper. Recommended: FCCM = the LUT native, self testing, multiplier free
  classifier with its fabric front end; v2 becomes its own paper later.

## 7. Priority A plan (target 5 January 2027, leaving 5 days before the FCCM abstract)

| Week | Work (me) | Your part |
|---|---|---|
| 2 to 8 Dec | Decisions D1 to D7; branch layout; consolidate `docs/PROTOCOL.md` (freeze dates, v1 test 8 Nov, v2 pre-registration `ca5ce52` and test 30 Nov, every test access log), `docs/DECISIONS.md`, `docs/LOG.md`, `docs/LIMITATIONS.md`; remove course reports from the public face | answer D1 to D7 |
| 9 to 15 Dec | README: problem, system figure (vector, electrode to alarm, each block marked specified, simulated or measured), results table generated by `scripts/make_readme.py` from result files, reproduce section, repository map, status; `CITATION.cff`; licences | review the figure and table |
| 9 to 15 Dec | CI: unit tests, golden model checks, short bit exact RTL regression (Verilator) on every push; regenerate regression vectors from a training patient recording so CI never needs test data | none |
| 16 to 22 Dec | `apply/`: one pager PDF (plain prose, no hyphens, real numbers, "sole author", guide line, hardware and analog link first), 3 CV bullets, 3 minute spoken explanation; screen recording plan (shot list, what to say, which board script to run) | record the 2 minute video |
| 23 Dec to 5 Jan | buffer; fix review comments; start the FCCM draft (outline, figures, comparison table with verified citations) | review |

What I will not do without your written go-ahead: rewrite git history, change a frozen model or the FCCM build, change
paper text, touch test patients, publish a DOI.
