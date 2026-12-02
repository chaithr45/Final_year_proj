# Decisions log

Every method, its fold scores, the keep/drop decision and the reason (Section 6.6).
Negative results stay here. Infrastructure decisions are logged too, so every
deviation from the master prompt is traceable.

Format: `D<n> | milestone | decision | why | evidence`.

## M1: repository setup and data audit

| ID | Decision | Why | Evidence |
|---|---|---|---|
| D1 | Work on branch `claude/optimistic-heisenberg-ph0bvj`, not `phase1-software` | The coding session is restricted to that branch; rename or merge it as you prefer | — |
| D2 | Own NumPy EDF/EDF+ reader (`src/data/edf.py`) instead of pyEDFlib/MNE | Keeps the raw int16 samples and the exact gain for the integer pipeline; parses headers from bytes, so all 11,009 headers were audited by range request | Bit-exact against pyEDFlib on real and synthetic files (`tests/test_edf.py`) |
| D3 | Windows defined in seconds and mapped to samples per file | Every biopotential file is 256 Hz, not 250 Hz; motion is 25 Hz | `reports/data_audit.md` §1–2 |
| D4 | Inner folds stratified by seizure-count bin only; seed picked from 500 for even seizure totals (137–143 per fold) | Centre labels are not in the public release | `configs/folds_inner5.json` |
| D5 | `impd` (impedance-check) events treated as background, as in the official code; 10 malformed `impd` events (5 negative, 5 zero duration) logged, not used | Follows the baseline; malformed rows cannot be interpreted | `reports/data_audit.md` §2 |
| D6 | Secondary result on "seizures visible on the wearable" not computable | `channels` and `confidence` columns are n/a for all 883 seizures | `results/audit/seizures.csv` |
| D7 | Python 3.12 for the research environment | `szcore-evaluation`, current NumPy and XGBoost need ≥ 3.12 | `environment.yml` |
| D8 | M2 reproduces the official artefact gate as written (`rmsa = rmsa_f and rmsa_c` gives only the cross channel) | Needed to match the published Table 2; our own models get a design decision in M3 | `reports/data_audit.md` §6 |
| D9 | Cite dataset v1.1.0 (DOI 10.18112/openneuro.ds005873.v1.1.0), not v1.0.0 | v1.1.0 corrected the accelerometer data and is what the bucket serves | `CHANGES` |

## Open questions for the user

* Centre and adult/child labels per patient: ask the dataset authors (blocks stratification by centre, leave-one-centre-out, and Table 5 breakdowns).
* Paper target: EMBC 2027 (full papers reportedly due 24 Jan 2027) vs BioCAS 2027 (call not out). See `reports/literature_check.md`.

## M2: baseline reproduction

| ID | Decision | Why | Evidence |
|---|---|---|---|
| D10 | Two metric families kept apart: SeizeIT2-paper metrics (as published and corrected) and SzCORE | Different tolerances, merging, units (per hour vs per day) and averaging unit (recording vs subject) | `src/eval/seizeit2.py`, `src/eval/szcore.py` |
| D11 | Official metric code ported literally, with switches for two defects (multi-counted any-overlap TPs; RMS gate on channel 2 only) | Needed to reproduce Table 2, and to report corrected numbers next to it | Port identical to the original on 900 random cases |
| D12 | ChronoNet ported to PyTorch (129,122 parameters, as Keras) instead of running the TensorFlow code | One framework for all models; same architecture, init, BN, loss and schedule | `tests/test_baselines.py` |
| D13 | Two ChronoNet protocols: "official" (best epoch by val score on the validation = test patients, as the released code does) and "clean" (last epoch) | The released code selects the epoch on the test patients; we reproduce it but flag it | `configs/baselines/` |
| D14 | Test-set guard: any script touching sub-097..125 needs `--final-test` and logs the access | Honesty rule 10.4 | `src/eval/runlog.py` |
| D15 | SVM baseline pending the 42-feature definition | The dataset paper (now read, `reports/seizeit2_paper_notes.md`) gives the SVM protocol but defers the features to Vandecasteele et al., Epilepsia 2020 (doi 10.1111/epi.16470), which is not reachable from the coding environment; C and kernel scale are not stated | Question for the user: that paper's feature table |

### M2 results (published baseline on the official test patients: reproduction only, every access logged in the run's `TEST_ACCESS.log`)

* **chrononet_official** (run `20261107-125159_chrononet_official_s1`, seed 1, epoch chosen by the val score on blocks
  around the test patients' seizures, as the released code does; 778 recordings, 29 patients). The rule picked
  epoch 8 of 300 (val score 94.9; it is 93-95 over the first 13 epochs and 84-86 from epoch 50 on).

  | | Sens OVLP (%) | FA/h (any-overlap) | AUROC (pooled) | AUPR (pooled) |
  |---|---|---|---|---|
  | published (Table 2) | 84.2 | 100.5 | 0.7921 | 0.1042 |
  | ours, as published | 74.5 | 22.6 | 0.7412 | 0.0044 |
  | ours, corrected | 65.4 | 15.2 | 0.7041 | 0.0043 |

  Epoch-based FA rate 503.4/h (as published); official score -194.7 (as published), -135.9 (corrected). SzCORE at
  threshold 0.5 on the baseline's own post-processing: sens 0.867, precision 0.019, F1 0.032, 154.0 FP/24 h, sample
  F1 0.010. These are test-patient numbers and are not comparable with the inner-CV results log below; our models
  meet this baseline only at M6, on the same 29 patients.

  **Not reproduced.** Sensitivity is 9.7 points lower and AUROC 0.051 lower; AUPR is 24 times lower; the published
  FA/h (100.5) lies between our any-overlap rate (22.6) and our epoch-based rate (503.4), so it matches neither
  definition. Seizure time is 0.123% of all EEG time (M1 audit), so our pooled AUPR is about 3-4 times chance, while
  0.104 would be about 85 times chance; with the FA/h mismatch this points first at metric definitions the paper does
  not state. Next: (1) AUROC/AUPR per recording, then the mean over recordings with a seizure (added to
  `evaluate_predictions.py`; this run is re-scored from its saved predictions, no retraining); (2) the clean run
  (last epoch, no selection on test patients) for the leak-free number; (3) untested candidate causes: one seed
  (the paper's seed count is not stated), the Keras-to-PyTorch port (D12), and the dataset version (OpenNeuro
  ds005873 today vs. the paper's copy; the files hold 883 seizures, 181 in the test split, against the 886 and
  182 the paper reports; this sentence first had the two counts swapped, corrected 8 Nov).
  The baseline is reported as measured, with the published numbers beside it and this gap stated.
* **Per-recording AUROC/AUPR** (the official run re-scored from its saved predictions on 8 Nov, no retraining): mean
  over the 90 test recordings with a seizure, AUROC 0.680 and AUPR 0.109 as published (0.642 and 0.093 corrected).
  The per-recording AUPR is within 0.005 of the published 0.1042, which is consistent with Table 2's AUPR being a
  per-recording mean; AUROC fits neither reading (0.680 per recording, 0.741 pooled, 0.792 published). What remains
  unexplained: sensitivity (74.5 vs 84.2), AUROC, and the FA/h definition.
* **chrononet_clean** (run `20261107-204035_chrononet_clean_s1`, same seed and training data, last of 300 epochs; no
  test-patient information used in training, test access = predictions and scoring only):

  | | Sens OVLP (%) | FA/h (any-overlap) | AUROC (pooled) | AUPR (pooled) |
  |---|---|---|---|---|
  | ours, as published | 67.1 | 11.9 | 0.7455 | 0.0048 |
  | ours, corrected | 62.2 | 8.7 | 0.7051 | 0.0047 |

  Epoch-based FA rate 256.8/h; official score -73.0 (as published), -45.5 (corrected). SzCORE at threshold 0.5: sens
  0.790, precision 0.015, F1 0.027, 106.3 FP/24 h, sample F1 0.016. Per recording (90 recordings with a seizure):
  AUROC 0.682, AUPR 0.111 as published (0.643 and 0.092 corrected), again close to the published AUPR. Against the official run: 7.4 points less sensitivity for about half the false
  alarms (11.9 vs 22.6 per hour any-overlap, 257 vs 503 epoch-based) and slightly higher pooled AUROC and AUPR. The
  official selection score (100 x event sensitivity - 0.4 x false-positive fraction on seizure blocks) rewards
  over-prediction and chose an early epoch. **Decision: chrononet_clean is the ChronoNet row our models are compared
  with at M6** (it used no test information); the official run is reported only as the reproduction of the
  published protocol.

## M3: integer feature pipeline

| ID | Decision | Why | Evidence |
|---|---|---|---|
| D16 | Inputs: int16 at 0.25 uV/LSB (biopotentials), 2^-12 unit/LSB (motion), converted by the replay software | Max |signal| in the data is 6,665 uV; 0.1 uV/LSB would saturate | `spec/fixed_point.md` |
| D17 | 2 s windows = two 1 s block accumulators (512 samples at 256 Hz, means are shifts) | Hardware-friendly, causal | `src/features/golden.py` |
| D18 | Biquads with second-order error feedback | Plain rounding gave an error std of 140 LSB on the 0.5 Hz high-pass (signal std 61); error feedback 0.7 LSB | `tests/test_features.py` |
| D19 | Structure-preserving coefficient quantisation (b = b0 (1, +/-2, 1)) | Independent rounding moved the low-pass zeros off Nyquist (stopband floor -55 dB) | `spec/fixed_point.md` §2 |
| D20 | Artefact flag = MAV of the official 0.5-60 Hz + notch signal against RMS limits x sqrt(2/pi) | No squares or square roots; agrees with the float RMS rule on 99.6 % / 93.5 % of windows (sub-001 run-01) | M3 check |
| D21 | Artefact flags are features, and the post-processing gate (none / both / any) is chosen on the inner folds | The official 13 uV floor flags 69 % of windows on the same-side channel | `src/eval/operating.py` |
| D22 | ECG heart rate as log2(mean RR) from integer R-peak timestamps; no division | Multiplier/divider-free | `src/features/golden.py` |
| D23 | Training-only 0.5 s-hop seizure augmentation deferred | The cache is on a 1 s block grid; augmentation needs a second extraction at 0.5 s blocks; to be ablated in M5 | - |

## M4/M5: model comparison (inner folds only)

| ID | Decision | Why | Evidence |
|---|---|---|---|
| D24 | Own pure-PyTorch DWN instead of torch-dwn | torch-dwn's EFD operator is CUDA-only (no CPU, hard on Windows); ours matches its CUDA kernel exactly | `tests/test_dwn.py` |
| D25 | Feature selection by mutual information inside each fold's training patients | Avoids leaking validation patients into the ranking | `scripts/run_inner_cv.py` |
| D26 | Operating points chosen on pooled out-of-fold predictions of the 96 training patients | Thresholds are fixed before any test-set scoring | `src/eval/operating.py` |
| D27 | Large DWN sweeps (Section 6.1 grid) run on the user's GPU; CPU runs use top-40 features and <= 200 LUTs | 4-core CPU: ~4 min per million windows per epoch at 200 LUTs with learnable mapping | `reports/LAPTOP_RUNBOOK.md` |
| D28 | A run whose ECG lead is present but yields no detected R-peak (sub-089 run-01, 3,250 s) is kept; its ECG features are 0 and flagged `quality_bad` every window | The extractor crashed on an empty beat list; dropping the run would silently remove training data | `src/features/golden.py` |
| D29 | TreeLUT scores are reported in logit units (integer leaf sum / leaf scale + offset; the hardware compares the integer sum with the matching integer threshold); run `20261106-180609_treelut_s0` is marked invalid and re-run as `treelut_w3/4/5` | Each fold's integer sum had its own scale and offset, so pooled out-of-fold AUROC (0.601) and the shared threshold were meaningless. On a 30/10-patient check the 8-bit-leaf integer score matched float XGBoost (AUROC 0.886 vs 0.885); 3-bit leaves lost 0.04-0.09, 4-5 bits recovered it, so `w_tree` is tuned on the inner folds | `src/models/registry.py` |
| D30 | Downloads are checked against Content-Length, extraction refuses EDFs whose size disagrees with the header, and `scripts/verify_feature_cache.py` checks every cached run against the M1 audit durations; the first LGBM, LR and partial XGB runs are marked `_invalid` and re-run | The float-twin comparison exposed sub-020 run-01 with ECG cut at 51,855 of 71,835 s. The verifier then found 9 runs (7 training, 2 test) silently truncated by short S3 reads, two of them in EEG (sub-078 run-30 had 12 of 16,363 windows). All 9 were re-extracted; all 2,850 runs now agree with the audit. 51 runs whose only motion sensor is the head (EEG) module have no motion features by design (chest module only) | `src/data/remote.py`, `scripts/extract_features.py`, `scripts/verify_feature_cache.py` |
| D31 | For stacked (multi-window) inputs, mutual information ranks the base features on the current window and every lag of the top 40 is kept (`features: {mi_top: 40, mi_on: base}`); `n1_stack5` is kept in the log as the failed variant | Ranking the 585 stacked columns directly chose lagged copies of only 11 to 13 distinct features per fold, fewer than the 40 the single-window DWN sees, and `n1_stack5` fell to AUROC 0.750 / F1 0.103 against 0.821 / 0.167. The hardware cost model counts one comparator set per stacked column, an over-estimate when lags share comparators through a delay line | `scripts/run_inner_cv.py`, `configs/m5/n1_stack5_base.yaml`, run `20261107-010416_n1_stack5_s0` |
| D32 | The Section 6.1 sweep is split: the cloud CPU runs the <= 200-LUT grid plus `dwn_L500_b8_learn` and `dwn_L500_b16_learn`; the laptop GPU runs the other 21 configs (>= 500 LUTs), most informative first | On the 4-core cloud a 200-LUT config takes about 2.1 h and time grows roughly linearly with LUTs, so the 23 configs with >= 500 LUTs would need about a week there (D27 already assigns them to the GPU). The whole grid still runs; nothing is pruned | `scripts/laptop/sweep_big.sh` |
| D33 | Base DWN for M5: 50 LUT6 in one layer, 8-bit thermometer, learnable mapping, MI top-40 features (`configs/m4/sweep/dwn_L50_b8_learn.yaml`, about 880 estimated LUTs). Rule: the smallest size whose per-patient event-F1 is not significantly below the best <= 200-LUT config (paired Wilcoxon, p >= 0.05), at the bits and mapping the sweep favours | Among the five best <= 200-LUT configs (pooled F1 0.135-0.167) no pair differs per patient (p 0.15-0.97); 8 bits beat 4 (F1 p = 0.009 at 50 LUTs; FP/24 h lower at 50 and 100 LUTs, p < 1e-10) and 16 bits add false alarms over 8 without F1 gain (p < 1e-4); learnable mapping has fewer false alarms than random in 7 of 8 pairs (p < 0.01). A 50-LUT run takes about 30 min on the 4-core cloud against about 1.6-2 h at 200 LUTs, which makes the 18 Tier-2 variants feasible. If the >= 500-LUT runs (laptop) beat it per patient, the kept methods are re-run at that size | `results/tables/inner_cv.md`, `results/tables/inner_cv_tests.md` |
| D34 | Feature selection for the DWN family: top 40 by the gain importance of a LightGBM trained on each training set's windows (`features: {rank_by: lgbm, top: 40}`), replacing single-feature mutual information. The base DWN for M5 becomes dwn_L50_b8_lgbm40 (or its recipe variant, if that wins) | Same size and encoder: event-F1 0.208 vs 0.148, per-patient mean +0.060 [95 % CI +0.001, +0.119], p = 0.047; FP/24 h 2.3 vs 7.0 (median -0.9, p = 8e-07); AUROC 0.839 vs 0.819, AUPR 0.019 vs 0.009, sens 0.537 vs 0.476 at <= 1 FA/h; 963 vs 883 estimated LUTs. MI picked ~34 EEG features and missed the heart-rate and EMG features (N7). No test patient involved; ranking uses the training fold only | runs `dwn_L50_b8_lgbm40`, `dwn_L50_b8_learn` |
| D35 | The laptop's 21 large-DWN configs on the MI features (D32) are replaced by 9 configs on the D34 features with the base recipe (15 epochs, background ratio 10): 500, 1000 and 2000 LUTs at 8 bits, 1000 LUTs at 16 bits, and the Section 6.1 ablations at 500 LUTs (4- and 5-input LUTs, tau 1 and 10, two layers 500 + 100); laptop job `big`, followed by the raw-EEG CNN and TCN. The cloud drops `dwn_L500_b8_learn` and `dwn_L500_b16_learn` (MI) and runs LGN last | D34 changed the model that goes to M6 (event-F1 0.211 vs 0.148 at the same 50 LUTs), so size and ablation results on the MI features would not transfer to it. The <= 200-LUT MI grid already answers the mapping question (learnable beat random in 7 of the 8 completed size/bit pairs; dwn_L200_b8_rando was interrupted and is re-run after the cloud queue) and 4 bits was the weakest at every size. Roughly a tenth of the GPU time of the old list, so M6 can start about a day earlier. The 21 MI configs stay runnable (`scripts/laptop/start.sh sweep`) if the paper needs the full MI grid | `scripts/laptop/big_lgbm.sh`, `configs/m4/dwn_L*_lgbm40_e15bg10*.yaml` |
| D36 | N6 modality dropout is adopted: the final DWN is trained with ECG, EMG and motion each dropped independently with probability 0.2 per training window (features and present bits set to 0, `configs/m5/n6_dropout.yaml`). N6 is judged on the missing-sensor test it was built for, at each run's own best-F1 operating point, against the base under the same condition | Per-patient event-F1 against the base (96 training patients, out-of-fold): no ECG 0.172 vs 0.092 (mean +0.080, p = 0.005); no motion 0.192 vs 0.136 (+0.056, p = 0.021); EEG only 0.112 vs 0.074 (+0.037, p = 0.067); no EMG 0.190 vs 0.199 (p = 0.88); intact 0.188 vs 0.211 (-0.023, p = 0.23, not significant). Significantly more robust to the two sensors the base depends on, at no significant cost when all sensors are present; 19 fewer estimated LUTs (median) | runs `n6_dropout`, `dwn_L50_b8_lgbm40_e15bg10` (`breakdown.json`, per-patient F1 per condition) |
| D37 | Adoption rule made explicit for the clinical secondary metric: an extension is adopted if it significantly improves per-patient event-F1, or if it significantly lowers false alarms per 24 h while its mean event-F1 difference is not negative and it costs no more estimated LUTs. Stated here, after N1/N3/N5 were judged; it changes none of those decisions (n1_stateful_sel and n5_onset lowered false alarms but also lowered event-F1). Under it **N4 distillation is adopted**; the final DWN candidate is distillation + modality dropout (`configs/m5/n46_distill_dropout.yaml`), checked on the inner folds before the design is frozen | n4_distill against the base: FP/24 h 0.9 vs 2.4 (mean -1.5 [-3.1, -0.6], p = 3e-07); event-F1 0.229 vs 0.211 (+0.018 [-0.031, +0.067], p = 0.26); precision 0.303 vs 0.246, sensitivity 0.267 vs 0.315; AUROC 0.851 vs 0.840; sens at <= 1 FA/h 0.597 vs 0.581; median estimated LUTs -91 | run `n4_distill` |
| D38 | Final DWN: **n4_distill** (distillation, no modality dropout), by the rule stated before the comparison ran: the combination n46_distill_dropout would be chosen only if it were significantly better with sensors missing AND not significantly worse with all sensors present. It is significantly worse intact (event-F1 0.195 vs 0.229, mean -0.034, p = 0.030), so it is not chosen. **n6_dropout is carried into M6 as the missing-sensor-robust variant** and the base DWN as the reference, each reported separately; the primary model is n4_distill | Missing-sensor test (event-F1; each run at its own best-F1 point): intact / no ECG / no EMG / no motion / EEG only: base 0.211 / 0.092 / 0.199 / 0.136 / 0.074; n4_distill 0.229 / 0.055 / 0.189 / 0.150 / 0.082; n6_dropout 0.188 / 0.172 / 0.190 / 0.192 / 0.112; n46 0.195 / 0.124 / 0.168 / 0.181 / 0.131. n46 vs n4_distill: no ECG +0.069 (p = 0.004), EEG only +0.049 (p = 0.026). n4_distill is more fragile than the base without ECG (0.055 vs 0.092, p = 0.031): a limitation to report | `breakdown.json` of runs `n4_distill`, `n46_distill_dropout`, `n6_dropout`, base |
| D39 | **M5 closed and the design frozen (8 Nov, 19:40 UTC)** before any model of ours is scored on a test patient. M6 evaluates, with 5 seeds each: n4_distill (primary LUT-native model), dwn_L50_b8_lgbm40_e15bg10 (base), n6_dropout (missing-sensor-robust variant), LightGBM, TreeLUT w5, INT8 MLP, logistic regression, XGBoost, CatBoost, random forest and the LGN; ChronoNet clean (1 seed, M2) is the published-baseline row. Operating points are the best-F1 points of each model's inner-CV run. LogicNets-style, GRU, the size checks at the D34 base and the large DWNs are references finished after M6 and reported as inner-CV only unless run through M6 separately | Last M5 runs: n2_learned_p1e3 event-F1 0.133 (-0.078, p = 0.001; 759 fewer LUTs) dropped; n4_distill_hardneg (corrected) 0.215 (+0.004, p = 0.70), FP/24 h 2.8 (+0.4, p = 0.47) not adopted. Adopted in M5: D34 feature selection, D36 modality dropout (as a variant), D37 distillation (primary) | `results/tables/m5_ablation.md` |
| D40 | **Secondary analysis after M6 (9 Nov), at the user's request: a detector that detects more seizures than the dataset paper's baselines at slightly fewer false alarms per hour, with post-ictal verification (N8).** Not part of the frozen M6 design; reported separately as a secondary analysis. Stage 1: the frozen n4_distill network at a sensitive threshold (k = 10, th1 = -7); stage 2: a LUT-native DWN verifier (50 LUTs, 24 inputs) on before/during/after windows of each candidate (128/16/64 s, decision delay 96 s). Settings chosen on the training folds only and committed in `results/tables/paper_points_prereg.json` before one test evaluation (`scripts/paper_points_test.py --final-test`), which needs the user's go-ahead. | user request; training-fold evidence below |
| D41 | **N9 self-testing (12 Nov), at the user's request for a further novelty.** Hardware dependability of the deployed classifier, on the 96 training patients only (no test patient read): every single fault of the network part (3,200 truth-table bits, 292 comparator and 100 LUT-output stuck-at faults) applied to all 31.4 M training windows; a BIST vector set is judged by the decision-relevant faults it detects; the vectors are chosen from training windows to cover every observable fault (`scripts/fault_analysis.py`). The BIST ROM of core version 2 opens with them, and fault-injection registers let the board measure the coverage (kit v5). Also reported: the synthesised cost of the D40 verifier, retrained exactly as before the test evaluation. | user request; results below |
| D42 | **N10 front end in the fabric (15-17 Nov), at the user's request ("so the whole detector is multiplier-free hardware").** The 38 features the classifier reads are computed in the FPGA by a microcoded feature engine (`src/hw/fe_engine.py`, `hw/kv260/rtl/fe_engine.v`): one 40-bit adder with two 5-bit shifters, register file and program in block RAM, filter coefficients as at most five signed powers of two, so no multiplier and no DSP. It must equal the C front end (itself bit-exact with `src/features/golden.py`) on every window; no model, threshold or feature changes. The ARM's role shrinks to moving raw samples. | user request; results below |
| D43 | **Kit v6 (17 Nov): the whole detector in the fabric on the board, at the user's request ("do our whole project on board without the buzzer part").** The feature engine (D42) goes into the KV260 core (version 3) next to the classifier: the ARM writes raw samples into the engine's register file (FE window at 0x1000) and starts events; after each window the core copies the 38 features into the classifier's registers and classifies them. Board test step 9 and the demo use this path; the C front end on the ARM stays as the reference every window is compared with. No model, feature, threshold or split change. | user request; results below |

Method results and keep/drop decisions are appended below as runs finish.

## Results log (inner CV on the 96 training patients only; none of our models has been scored on a test patient)

* **M3 int vs float twin** (10 training patients, `results/m3/int_float_gap.md`): median feature correlation 0.9965 (min 0.889,
  extrema-count features), artefact flags agree 99.7 %, LightGBM leave-patients-out AUROC int 0.736 vs float 0.735. Integer
  front end **kept**: no measurable accuracy cost.
* **lgbm** (Tier-1 reference): window AUROC 0.870; best-F1 operating point (no gate, k = 10) event-F1 0.292, sensitivity 0.327,
  precision 0.348, 3.6 FP/24 h; sensitivity 0.594 at <= 1 false alarm per hour.
* **lr**: AUROC 0.806, event-F1 0.105. Linear models are far behind trees on these features.

* **xgb**: AUROC 0.867, event-F1 0.277 (sens 0.286, 3.4 FP/24 h); vs lgbm per-patient F1 p = 0.54, FP/24 h p = 0.0005.
  Est. 47.9k LUTs.
* **TreeLUT leaf width** (D29): w3 AUROC 0.671 / F1 0.135, w4 0.794 / 0.197, w5 0.857 / 0.266 at about 6.4k estimated LUTs
  (1,073 comparators). **Keep w5** as the TreeLUT entry; w3 (the paper's default) is dropped here: 3-bit leaves cannot
  represent this boosting ensemble. w5 vs lgbm: F1 p = 0.38 (n.s.), FP/24 h p = 0.015.
* **catboost**: AUROC 0.863, event-F1 0.286 (sens 0.337, 3.0 FP/24 h, gate both).
* **rf**: AUROC 0.852, event-F1 0.198 (sens 0.216, 0.5 FP/24 h).
* **dwn_l200_b8_mi40** (first LUT-native run, CPU size: 200 LUT6, 8 thresholds, top-40 MI features): AUROC 0.821,
  event-F1 0.167 (sens 0.291, 3.5 FP/24 h, gate both), sens 0.490 at <= 1 FA/h; **1,782 estimated LUTs**
  (200 network + 1,361 encoder + 209 popcount + 12 post-processing), 0 multipliers. Below TreeLUT w5 (F1 0.266 at 6.4k LUTs)
  and lgbm; the size sweep (Section 6.1 grid) decides whether larger DWNs close the gap.
* **mlp_int8** (INT8 quantisation-aware MLP, the multiplier-based reference): AUROC 0.830, event-F1 0.147 (sens 0.225,
  7.8 FP/24 h); 9,600 multiplications per window. The 1.8k-LUT DWN (F1 0.167, 0 multipliers) is at least as good.
* **lgn_mi40** (difflogic-style logic-gate network): the first attempt was lost to a container restart after 3 of 5 folds
  (about 45 min per fold on CPU; no metrics were written, the incomplete directory was deleted). Re-queued after N1;
  A second restart then cut `n1_stack5` at fold 4 of 5. `scripts/run_queue.sh` now skips configs that already have a complete run and continues an unfinished one with `run_inner_cv.py --resume`, which reloads every fold whose out-of-fold scores were fully written (marker `_fold_<k>.json`) instead of retraining it; an interrupted-then-resumed dry run gave metrics identical to an uninterrupted one. Each fold is seeded by `seed + k` and trained only on its own training folds, so a resumed run is the same experiment.
* **n1_stack5** (N1, DWN 200 LUT6 on the last 5 windows, MI top-40 over the 585 stacked columns): AUROC 0.750,
  event-F1 0.103 (sens 0.171, 2.7 FP/24 h, gate any), sens 0.441 at <= 1 FA/h; about 1.6k LUTs. **Drop**: worse than
  the single-window DWN because the selection kept only about 11 distinct features (D31); re-run as `n1_stack5_base`.
* **n1_stateful_s16** (N1 stateful LUT network, 16 state bits): fold 1 was killed by the out-of-memory killer at
  02:47 UTC, most likely because a dry-run test of `n1_stack5_base` was running alongside it on the same 15 GB machine;
  fold 0 (2,873 estimated LUTs, 16 flip-flops) is kept and the run resumes from fold 1. Dry-run tests are no longer run
  next to the queue. A third container restart (about 06:45 UTC) interrupted `lgn_mi40` after fold 1; it resumed from fold 2.
* **lgn_mi40** result (resumed twice, fold- and epoch-level; 4,000 two-input gates, top-40 MI features): AUROC 0.843,
  event-F1 0.171 (sens 0.330, prec 0.197, 4.9 FP/24 h, gate both), sens 0.540 at <= 1 FA/h; vs lgbm per-patient F1
  p = 3e-05, FP/24 h p = 1e-09; vs dwn_l200 per-patient F1 p = 0.92. **7,491 estimated LUTs** (4,000 network as an upper bound of one LUT per gate, 1,479 encoder,
  2,000 popcount, 12 post-processing), 0 multipliers. Slightly above the 1.8k-LUT DWN (AUROC 0.821, F1 0.167) at about four
  times the estimated cost, and below TreeLUT w5 (F1 0.266) at a similar cost. **Keep** as the Tier-1 logic-gate reference
  row; no further LGN tuning is queued. The DWN size sweep decides the LUT-native entry.
* **n1_stack5_base** (N1 re-run with D31: MI ranked on the t-0 block, every lag of the top 40 kept; DWN 200 LUT6 on the
  last 5 windows): AUROC 0.836, event-F1 0.164 (sens 0.460, prec 0.147, 10.8 FP/24 h, gate both), sens 0.583 at <= 1 FA/h;
  about 3.8k estimated LUTs (637 comparators). vs the single-window dwn_l200: per-patient F1 p = 0.70 (no difference),
  FP/24 h at the best-F1 point +2.9 (p = 1e-14), AUROC +0.015 and sens at <= 1 FA/h 0.583 vs 0.490. **Not adopted**: no
  event-F1 gain at about twice the cost. The higher sensitivity at <= 1 FA/h is noted; stacking is revisited on the base
  DWN size that the sweep picks.
* **n1_stateful_s16** fold 2 was killed by the out-of-memory killer at about 14:59 UTC with nothing else running
  (python anon-rss 13.9 GB of the 15 GB machine); folds 0 and 1 are complete (about 2.9k estimated LUTs, 16 flip-flops).
  Cause: the sequence sampler held every training run's full feature matrix in memory (about 24 M windows for 77
  patients). Fixed in 049e3bc (start points drawn from the labels, each needed run read once, uint8 bits, grouped
  validation scoring); a test checks the new sampler gives the same draws, order and values as the old one. Fold 2
  resumed at 16:23 UTC drew the same 19,980 sequences (3,374 with seizure) with a peak of 3.1 GB instead of 13.9 GB.
* **n1_stateful_s16** result (N1 stateful LUT network: 200 vote LUT6 + 16 state bits fed back each second, trained on
  60 s sequences; folds 2-4 after the memory fix): AUROC 0.834, event-F1 0.198 (sens 0.320, prec 0.213, 2.9 FP/24 h,
  no gate), sens 0.593 at <= 1 FA/h; about 2.9k estimated LUTs (450 comparators) + 16 flip-flops, 0 multipliers.
  vs the single-window dwn_l200 (1.8k LUTs): pooled F1 +0.031, FP/24 h -0.6, sens at <= 1 FA/h +0.10, AUROC +0.013, but
  per-patient F1 p = 0.17 and FP/24 h p = 0.26 (not significant). vs lgbm: F1 p = 3e-04. **Kept, provisionally**, as the
  N1 candidate: the best LUT-native model so far on every pooled metric at about 1.2k extra LUTs, but not yet shown
  better per patient. It is re-run on the base DWN size the sweep picks, before N1 is closed; still below TreeLUT w5
  (F1 0.266 at 6.4k LUTs).
* **Correction (8 Nov): n1_stateful_s16 used all 117 features**, not the MI top 40 its config names. The CV runner
  applied the per-fold mutual-information selection only to window models; sequence models received every column
  (the run's `metrics.json` has `n_features` 117, and its log has no "MI top" line). Its comparison with dwn_l200
  (top 40) therefore mixes the state bits with a different feature set, and the "kept provisionally" decision above
  rests on a confounded comparison. Fixed: sequence models (N1, GRU) now get the same per-fold MI selection, drawn
  from the fold's training windows; window models are unchanged (same code, same seeds). N1 is re-run with the fix
  on the base DWN size before it is decided.
* **DWN size sweep, <= 200 LUTs** (16 of the 18 configs of the grid at 50/100/200 LUTs x 4/8/16 bits x learnable/random
  mapping; single seed each). Best pooled event-F1: dwn_l200_b8_mi40 0.167 (1,745 LUTs; the earlier, shorter training),
  dwn_L200_b16_learn 0.163 (2,281), dwn_L50_b8_learn 0.148 (883), dwn_L100_b16_learn 0.140 (1,653), dwn_L50_b16_learn
  0.135 (1,066); these five do not differ per patient (paired Wilcoxon on event-F1, p 0.15-0.97, median difference 0).
  Size alone does not raise F1 between 50 and 200 LUTs on these features. 4-bit encoders are the weakest (F1 0.068-0.093);
  random mapping costs more LUTs (more comparators) and raises false alarms. Decision D33: base = dwn_L50_b8_learn.
  Window AUROC stays at 0.81-0.83 for every config, below the tree models (0.85-0.87).
* **dwn_L200_b8_learn** (the D33 check): AUROC 0.822, event-F1 0.124, 5.3 FP/24 h, sens 0.534 at <= 1 FA/h, 1,652
  estimated LUTs. Against the 50-LUT base: per-patient F1 p = 0.38 (no difference), FP/24 h median -0.2 (p = 0.014).
  D33 stands. Against dwn_l200_b8_mi40 (same size, earlier recipe: 15 epochs, batch 2048, background ratio 10):
  F1 p = 0.047 in favour of the earlier recipe, so the training recipe may matter as much as size; checked at 50 LUTs
  by dwn_L50_b8_e15bg10 before the Tier-2 runs.
* **N7 on the base DWN** (dwn_L50_b8_learn, best-F1 operating point; `n7_interpretability.json` in the run folder,
  `results/figures/n7_feature_usage.png`): 195 true and 2,950 false alarms over the 96 training patients' out-of-fold
  predictions. The first-layer LUTs read almost the same features during true and false alarms (e.g. eeg_ll_max 0.278
  vs 0.278 of its LUTs firing; eeg_beta_mean 0.80 vs 0.72; mov_acc_jerk 1.42 vs 1.26), i.e. the false alarms look like
  seizures to the network. Its true-alarm feature usage correlates moderately with LightGBM's mean |SHAP|
  (Spearman 0.41, p = 0.007, 42 features). **Finding:** the per-fold MI top 40 is about 34 EEG features + the 4
  presence bits and misses what the trees rely on: SHAP #1 ecg_log_rr was selected in 2 of 5 folds, #4 ecg_log_masrd
  and #6 ecg_log_rr_ctx in none, no EMG feature in any fold. Single-feature MI under-rates features that matter in
  combination or relative to a baseline (heart rate). Next: dwn_L50_b8_lgbm40 (top 40 by LightGBM gain on each
  fold's training windows) runs first; if it beats the base per patient, the base changes before the Tier-2 runs.
* **N3 label-free per-patient adaptation** on the base DWN (`n3_adaptation.json` in the dwn_L50_b8_learn run folder;
  thresholds re-fitted on each validation patient's first H hours, network unchanged, every variant scored against
  the unadapted model on exactly the same data after the window, operating point re-chosen for both). H = 1 h: no
  adaptation F1 0.144 / 6.8 FP/24 h; re-fitted quantiles 0.094 / 11.9 (per-patient F1 p = 0.06); per-feature offset
  0.106 / 10.2 (p = 0.30); streaming integer tracker 0.057 / 39.5 (p = 0.003, worse). The same ordering at H = 2 h
  (none 0.150 / 6.2) and H = 4 h (none 0.140 / 6.2). Seizures inside the adaptation window: 6, 20 and 36 of about
  690. **Not adopted**: no variant lowers the false-alarm rate; every one raises it. The network was trained on
  thresholds placed at population quantiles, and moving them per patient changes which bits fire for background as
  much as for seizures. Revisited only if the base's feature set changes (dwn_L50_b8_lgbm40).
* **dwn_L50_b8_lgbm40** (base DWN, features ranked per fold by LightGBM gain): AUROC 0.839, AUPR 0.019, event-F1 0.208
  (sens 0.275, prec 0.284, 2.3 FP/24 h, no gate, k 10), sens 0.537 at <= 1 FA/h, 963 estimated LUTs, 0 multipliers.
  Against the MI base: per-patient F1 +0.060 [+0.001, +0.119], p = 0.047; FP/24 h p = 8e-07. Against LightGBM:
  per-patient F1 p = 0.004 (still below). **Adopted (D34)**: best LUT-native result so far, under 1k estimated LUTs.
  The selected features now include ecg_log_rr, ecg_log_rr_ctx, ecg_log_masrd, EMG and motion features in every fold.
  The M5 configs are regenerated on this base; the recipe check dwn_L50_b8_lgbm40_e15bg10 decides the training recipe.
* **dwn_L50_b8_lgbm40_e15bg10** (the D34 base with the earlier recipe: 15 epochs, batch 2048, background ratio 10):
  AUROC 0.840, AUPR 0.021, event-F1 0.211, 2.4 FP/24 h, sens 0.581 at <= 1 FA/h, 964 estimated LUTs. Against the
  30-epoch / ratio-20 recipe: per-patient F1 +0.003 [-0.037, +0.045], p = 0.88; FP/24 h p = 0.11. Equal results at about
  a quarter of the training time, so **the M5 base is dwn_L50_b8_lgbm40_e15bg10**; the 18 Tier-2 configs are
  regenerated on it and run first on the cloud, followed by LGN, LogicNets-style and GRU on the same features and a
  size check at this base (100 and 200 LUTs).
* **Breakdown of the M5 base** (dwn_L50_b8_lgbm40_e15bg10, `breakdown.md` in its run folder; inner folds, its own best-F1
  operating point). Sensitivity by seizure type (alarm within onset - 30 s .. end + 60 s): FBTC 0.879 (29 of 33),
  FIA 0.173 (50/289), FA 0.095 (26/274), focal with unknown awareness 0.079 (8/101). Missing modalities at test time
  (features and present bits zeroed, operating point unchanged): no ECG F1 0.092 (from 0.211; per-patient p = 2e-05),
  no motion 0.136 (p = 0.004; FP/24 h 5.2 from 2.4), no EMG 0.199 (p = 0.64), EEG only 0.074 (p = 2e-06). The base
  relies on ECG and motion and is not robust to losing either: the baseline N6 (modality dropout, gated and late
  fusion) is measured against. Tonic-clonic seizures are detected; focal seizures on behind-the-ear EEG mostly not.
* **n1_stateful_sel** (N1: 16 state bits fed back each second, on the D34 base and its features): AUROC 0.861, AUPR
  0.028, event-F1 0.192 (sens 0.223, prec 0.239, 1.1 FP/24 h, gate both, k 10), sens 0.594 at <= 1 FA/h; median
  estimated LUTs +8 over the base, plus 16 flip-flops. Against the base: per-patient F1 -0.019 [-0.066, +0.026],
  p = 0.66; FP/24 h -1.3 [-3.0, -0.3], p = 0.013; AUROC +0.021, sens at <= 1 FA/h +0.013. **Not adopted** (event-F1, the
  primary metric, is not better): its best-F1 point trades sensitivity (0.22 vs 0.32) for fewer false alarms. The
  higher AUROC and the significant false-alarm reduction are kept in view for the combination run after M5.
* **n1_stack5_sel** (N1 baseline with stacked windows: the base DWN on the last 5 windows, LightGBM ranking on the
  current window and every lag of the top 40 kept): AUROC 0.855, AUPR 0.029, event-F1 0.217 (sens 0.326, prec 0.256,
  2.1 FP/24 h, no gate, k 10), sens 0.582 at <= 1 FA/h; median estimated LUTs +478 over the base (more comparators).
  Against the base: per-patient F1 +0.006 [-0.041, +0.049], p = 0.25; FP/24 h -0.3 [-1.3, +0.5], p = 0.81. **Not
  adopted** (no significant gain, about 1.5 times the cost). **N1 so far:** neither memory variant raises event-F1 on
  the D34 base; the stateful network lowers false alarms (p = 0.013) at lower sensitivity. The GRU reference
  (`gru_lgbm40`, queued) tells whether any sequence model gains on these features before N1 is closed.
* **N5 on the D34 base** (each against dwn_L50_b8_lgbm40_e15bg10, per-patient event-F1 and FP/24 h, best-F1 points):
  * **n5_mil** (seizure-level multiple-instance loss, weight 0.5): F1 0.212 (+0.000 [-0.038, +0.037], p = 0.91), FP/24 h
    1.9 (-0.6, p = 0.11), AUROC 0.846. **Not adopted** (no difference).
  * **n5_onset** (onset weighting 3.0): F1 0.191 (-0.021 [-0.058, +0.016], p = 0.28), FP/24 h 1.4 (-1.1, p = 0.014),
    sens 0.259. **Not adopted**: fewer false alarms bought with sensitivity, F1 not better.
  * **n5_focal** (focal loss): F1 0.154 (-0.057 [-0.106, -0.012], p = 0.038), FP/24 h 1.6 (p = 0.028), AUROC 0.809.
    **Dropped**: significantly worse event-F1.
  * **n5_gce** (generalised cross-entropy): F1 0.160 (-0.051 [-0.086, -0.019], p = 0.005). **Dropped.**
  * **n5_sce** (symmetric cross-entropy): F1 0.144 (-0.067 [-0.111, -0.027], p = 0.003). **Dropped.**
  * **N5 closed: no loss variant adopted** (MIL neutral; focal, GCE and SCE significantly worse; onset weighting
    trades sensitivity for fewer false alarms).
* **N6 on the D34 base** (missing-sensor tests with `m5_breakdown.py --missing`; event-F1 under each condition, same
  operating point as the intact model):

  | Run | intact | no ECG | no EMG | no motion | EEG only |
  |---|---|---|---|---|---|
  | base | 0.211 | 0.092 | 0.199 | 0.136 | 0.074 |
  | n6_dropout (p 0.2) | 0.188 | 0.172 | 0.190 | 0.192 | 0.112 |
  | n6_gated (dropout + quality/presence bits always in) | 0.201 | 0.125 | 0.198 | 0.196 | 0.129 |
  | n6_late (one DWN per modality, summed) | 0.134 | 0.070 | 0.012 | 0.056 | 0.000 |
  | n6_eeg_only (trained on EEG features only) | 0.166 | - | - | - | 0.166 |

  **n6_dropout adopted (D36).** n6_late is **dropped** (intact F1 -0.077, p = 0.0006, and it collapses when any
  modality is missing: each modality's sub-network was trained to vote only with the others present). n6_gated against the
  base: no motion +0.059 (p = 0.007), EEG only +0.055 (p = 0.003), no ECG +0.033 (p = 0.10), intact p = 0.92; against
  n6_dropout: no condition differs (no ECG -0.047, p = 0.08; EEG only +0.017, p = 0.17). It is not adopted on top of
  dropout: no significant gain over the simpler variant, and dropout is the one that fixes the missing-ECG case. n6_eeg_only (F1 0.166 vs 0.211,
  p = 0.084 intact) is kept as the reference for an EEG-only fallback: on EEG alone it beats both the base (0.074) and
  dropout (0.112).
* **n4_distill** (LightGBM teacher, soft targets alpha 0.5, T 2): AUROC 0.851, event-F1 0.229 (sens 0.267, prec 0.303,
  0.9 FP/24 h), sens 0.597 at <= 1 FA/h. **Adopted (D37)**: false alarms -1.5 per day (p = 3e-07) with no loss of
  event-F1 (+0.018, p = 0.26) and 91 fewer estimated LUTs. Combination with modality dropout (`n46_distill_dropout`)
  running.
* **Bug (8 Nov): n4_distill_hardneg trained without distillation.** In the hard-negative round, `fit_config` rebuilt
  the DWN's fit arguments without the soft targets, so the retrained model (the one kept) saw hard labels only, and
  `n4_distill_hardneg` gave exactly the numbers of `n4_hardneg_teacher` (F1 0.133, AUROC 0.827, 4.1 FP/24 h). Found
  because the two runs were identical. Fixed in `src/models/training.py` (soft targets recomputed on the retraining
  set) with a regression test; the run is marked `_invalid` and re-run. Only configs with both distillation and hard
  negatives were affected.
* **n4_hardneg_teacher** (teacher-guided hard negatives, no distillation): event-F1 0.133 (-0.079 [-0.126, -0.031],
  p = 0.0006), FP/24 h 4.1 (+1.7, p = 0.005). **Dropped.**
* **n46_distill_dropout** (distillation + modality dropout): AUROC 0.854, event-F1 0.195 (-0.016 [-0.055, +0.024],
  p = 0.20), FP/24 h 1.4 (-1.0, p = 0.006), 113 fewer estimated LUTs. Intact event-F1 below n4_distill (0.229); the
  choice between the two for the final model is made on the missing-sensor test (running).
* **N2 encoders:** **n2_uniform** (uniform thresholds) event-F1 0.158 (-0.053, p = 0.038), 461 fewer estimated LUTs:
  **dropped** (significantly worse), though it is the cheapest encoder. **n2_gaussian** event-F1 0.191 (-0.020, p = 0.26),
  FP/24 h -0.3 (p = 0.005), 52 fewer LUTs: **not adopted** under D37 (mean event-F1 difference negative).
  **n2_learned** (learned thresholds, comparator penalty 1e-4): event-F1 0.200 (-0.012 [-0.054, +0.033], p = 0.52),
  FP/24 h 1.0 (-1.4, p = 1e-08), 155 fewer estimated LUTs: **not adopted** under D37 (mean event-F1 difference
  negative), noted as the cheapest encoder without a significant F1 loss. The stronger penalty (1e-3) is running.
* **n2_learned_p1e3** (learned thresholds, comparator penalty 1e-3): event-F1 0.133 (-0.078 [-0.128, -0.029],
  p = 0.001), FP/24 h 7.2 (+4.7, p = 4e-12), 759 fewer estimated LUTs. **Dropped**: the penalty removed too many
  comparators. **N2 closed: no encoder variant adopted.**
* **n4_distill_hardneg** (re-run after the fix): event-F1 0.215 (+0.004 [-0.038, +0.049], p = 0.70), FP/24 h 2.8 (+0.4,
  p = 0.47). **Not adopted**: no gain over the base, and more false alarms than distillation alone. **N4 closed:
  distillation adopted (D37), hard negatives not.**
* **M7 hardware handoff of the final DWN** (`export/n4_distill_s0`, seed 0 of the M6 run): thresholds, input mapping,
  50 LUT6 truth tables and popcount head exported; test vectors for every stage (raw int16 samples, integer features,
  artefact flags, thermometer bits, LUT outputs, score, decisions, alarms) generated from 10 test recordings
  (sub-097..sub-100, 431,960 windows; access logged); the generated reference Verilog (`rtl/lutnet_classifier.v`),
  simulated with Icarus Verilog on every window, matches the software golden model on **all 431,960 windows of all 10
  recordings** (`verilog_check.json`). Bulk vectors are regenerated by `scripts/make_test_vectors.py` (571 MB, not in git).
* **Bug (8 Nov, M6): CatBoost and random forest final runs crashed at model construction.** `set_device` passed the
  `--device cpu` override to every model whose constructor takes `**kwargs`, and the CatBoost and random-forest wrappers
  forward those to libraries that reject `device`. Both crashed while building the model, before any training or any
  test-patient scoring (folders kept as `*_final_s0_invalid`, not in git). Fixed: the override now applies only to the
  PyTorch-trained models (`TORCH_TYPES` in `src/models/training.py`), with a test; both runs repeated.
* **Large DWNs on the D34 features (laptop GPU, D35; after the freeze, so reference only):** dwn_L500_b8_lgbm40_e15bg10
  AUROC 0.832, event-F1 0.192, 1.4 FP/24 h; dwn_L1000_b8_lgbm40_e15bg10 AUROC 0.818, event-F1 0.199, 3.2 FP/24 h;
  dwn_L2000_b8_lgbm40_e15bg10 AUROC 0.813, event-F1 0.202, 1.0 FP/24 h; all at or below the 50-LUT base (0.211, 2.4 FP/24 h). Size beyond 50 LUTs does not help on these features either, which
  supports the D33 choice of the smallest network. Remaining sizes and ablations continue on the laptop.
  More laptop references: dwn_L1000_b16_lgbm40_e15bg10 (16 thresholds) event-F1 0.210, 1.7 FP/24 h (equal to the base);
  dwn_L500_b8_lgbm40_e15bg10_n4 (4-input LUTs) event-F1 0.135, 23.9 FP/24 h (much worse: 6-input LUTs, one per LUT6,
  are the right neuron size).
* **Comparison with the base paper at a matched false-alarm rate** (29 test patients, the paper's metrics from its
  released code; computed after M6, no model changed): final DWN at its <= 1 FA/h operating point (fixed on the
  training folds) 43.2 % any-overlap sensitivity at 1.24 FA/h; clean ChronoNet 34.8 % at 1.26 FA/h and 30.3 % at 0.96
  FA/h at thresholds read from its own test curve (favouring ChronoNet); at the best-F1 point the DWN gives 25.5 % at
  0.02 FA/h against 2.2 % for ChronoNet at 0.02 FA/h. Pooled window AUROC 0.883 (DWN, mean of 5 seeds) vs 0.746
  (ChronoNet clean); published 0.792 (definition not reproduced). Published operating points: SVM 71.1 % / 11.0 FA/h,
  ChronoNet 84.2 % / 100.5 FA/h.

  dwn_L500_b8_lgbm40_e15bg10_n5 (5-input LUTs): AUROC 0.822, event-F1 0.188, 2.6 FP/24 h;
  dwn_L500_b8_lgbm40_e15bg10_t1 (GroupSum tau 1): AUROC 0.812, event-F1 0.214, 2.0 FP/24 h.
  dwn_L500_b8_lgbm40_e15bg10_t10 (tau 10): AUROC 0.849, event-F1 0.237, 1.9 FP/24 h;
  dwn_L500x100_b8_lgbm40_e15bg10 (two layers): AUROC 0.836, event-F1 0.214, 1.0 FP/24 h.
  **Section 6.1 grid closed on the D34 features:** no size, threshold count, LUT fan-in, tau or depth is significantly
  better than the 50-LUT, 8-threshold, 6-input base per patient (closest: tau 10 at 500 LUTs, pooled event-F1 0.237,
  mean per-patient +0.026, p = 0.13; two layers +0.003, p = 0.45; L1000 b16 -0.001, p = 0.93; L2000 -0.009, p = 0.87);
  4-input LUTs are clearly worse. The laptop continues with the
  raw-EEG CNN and TCN references.
* **N8, paper-matched detectors (D40; training folds only, out-of-fold, the paper's metrics).** A vectorised copy of the
  paper's any-overlap scorer (`scripts/paper_point_cv.py`) equals the literal port on 20,000 random masks. The paper counts
  false-alarm events, so an alarm that stays on looks cheap (n4_distill at k = 1, th = -15: "100 % at 43.6 FA/h" with
  the alarm on 81 % of the time); operating points are therefore restricted to <= 5 % time in alarm. n4_distill alone:
  64.1 % at 4.9 FA/h, 74.2 % at 8.5 FA/h (alarm on 2.7 %, median alarm 5 s). LightGBM (reference): 76.1 % at 4.8 FA/h,
  83.9 % at 9.8 FA/h (no time cap applied in that run). On the test curve (already plotted) the same network gives about
  66 % at 8.5 FA/h and 69.7 % at 11 FA/h: the training folds overstate the test by several points.
  Post-ictal cascade (`scripts/verify_cascade.py`, verifier trained out-of-fold on stage-1 candidates, 0.6 % of them
  true): stage 1 at th1 = -7 alone 83.7 % at 13.4 FA/h (alarm on 5.8 %); verified at <= 10 FA/h: LightGBM verifier
  82.4 % at 9.59 (96 s) and 82.8 % at 9.99 (48 s); DWN verifier 81.9 % at 9.62 (96 s) and 81.6 % at 9.68 (48 s); at
  <= 5 FA/h: 75.7 % / 74.6 % (LightGBM) and 72.3 % / 72.7 % (DWN). Against the best stage-1-only point under the same
  budget, the DWN verifier adds 7.7 points at <= 10 FA/h (81.9 vs 74.2 %) and 8.2 points at <= 5 FA/h (72.3 vs 64.1 %).
  The 48 s variant (after-window 16-48 s) is as good as 96 s, so waiting longer for post-ictal signs adds nothing here.
  Chosen by the rule in the settings file (`results/tables/paper_points_prereg.json`): DWN verifier, 96 s.
* **N8 test result (D40; settings chosen on the training folds before the evaluation; note of 2 Dec 2026: the settings file and this result were first committed together on 12 Nov, so git does not prove the order, see decision P12; one evaluation on the 29 test patients with the user's go-ahead, 9 Nov 06:33
  UTC; `results/tables/paper_points_test.md`).** The paper's metrics, mean +- std over 5 seeds:
  cascade at <= 10 FA/h (primary): **73.3 +- 1.4 % at 10.91 +- 0.61 FA/h** (seeds 71.3-75.1 %, all above the published
  SVM's 71.1 %; false alarms 10.3-11.8 per hour, two of five seeds above the SVM's 11.0), time in alarm 3.5 %, decision
  delay 96 s; cascade at <= 5 FA/h: 65.6 +- 1.0 % at 5.43 +- 0.23 FA/h; plain lower threshold (reference, its curve
  was already seen): 66.4 +- 2.0 % at 7.61 +- 0.84 FA/h. Against stage 1 alone read from its own test curve (which
  favours stage 1), verification adds 3.6 points at 10.9 FA/h (73.3 vs 69.7 %) and 6.5 points at 5.4 FA/h (65.6 vs
  59.1 %). Training folds overstated the test by 8.6 points (81.9 -> 73.3 %), as for the plain point (74.2 -> 66.4 %).
  Reading: at the SVM's false-alarm rate (10.9 vs 11.0 per hour) the LUT-native two-stage detector detects 2.2 points
  more seizures than the published SVM, a small margin against a single published number (no interval available);
  it detects 6.2 points more than our clean ChronoNet (67.1 % at 11.9 FA/h) at fewer false alarms, and fewer than the
  published ChronoNet (84.2 %) at a ninth of its false-alarm rate. These are high-false-alarm operating points: SzCORE
  event-F1 0.027 with 129 false alarms per 24 h (the regime of the paper's baselines; clean ChronoNet 0.027, 106 per
  24 h). The low-false-alarm M6 result (event-F1 0.248, 0.8 per 24 h) stays the primary result.
* **Late reference runs (inner CV on the 96 training patients; finished after the D39 freeze, so references only, not
  candidates for the final design; pooled numbers, not tested per patient).** On the D34 features (LightGBM-gain top 40):
  dwn_L100_b8_lgbm40_e15bg10 AUROC 0.836, event-F1 0.233, 2.4 FP/24 h, 1,405 LUTs; dwn_L200_b8_lgbm40_e15bg10 0.832,
  0.207, 4.5 FP/24 h, 1,787 LUTs (the 50-LUT base: 0.840, 0.211, 2.4 FP/24 h, 964 LUTs; the final n4_distill: 0.851,
  0.229, 0.9 FP/24 h, 873 LUTs); GRU (gru_lgbm40) 0.859, 0.204, 1.0 FP/24 h with 6,976 multiplications per window;
  logic-gate network (lgn_lgbm40) 0.851, 0.186, 2.5 FP/24 h, 7,497 LUTs (0.171 on the MI features); LogicNets-style
  sparse quantised MLP (logicnet_lgbm40) 0.799, 0.079, 18.2 FP/24 h, 1,129 LUTs, the weakest LUT model. None beats the
  frozen 873-LUT n4_distill on event-F1 and false alarms together; the GRU, the only recurrent reference, is no better
  while needing about 7,000 multiplications. The last missing cell of the <= 200-LUT grid, dwn_L200_b8_rando (random
  mapping, MI features), gives event-F1 0.125 against 0.124 for the learnable mapping, with more false alarms (8.2 vs
  5.3 FP/24 h) and lower sensitivity at <= 1 FA/h (0.475 vs 0.534): as at the other sizes, random mapping does not help.
* **M7/M8 hardware (10 Nov): KV260 kit and synthesised costs.** `hw/kv260/` holds a complete Kria KV260 build:
  the classifier behind an AXI4-Lite core (feature/commit/result registers, counters, latency counter, a
  programmable operating point next to the frozen one, and a BIST streaming 1,024 golden vectors from block RAM at one
  window per clock), a one-step Vivado script (PS M_AXI_HPM0_LPD at 100 MHz as the official Kria-PYNQ overlay; board
  files optional; out-of-context runs of the three classifiers), a PYNQ test campaign and a guide. Verified here:
  the core through its registers on 431,960 windows at three operating points (Verilator, 0 mismatches; corrupted
  vectors are caught), the build script end to end with stand-ins for Vivado's commands, the board software against a
  register emulator, and the C helper against a fake device. The integer front end was ported to streaming C
  (`hw/kv260/board/frontend/seizelut_fe.c`) and reproduces all 117 features and both artefact flags of all 431,960
  windows exactly; on the board it feeds the fabric classifier from raw samples (step 7). Synthesis (Yosys 0.70,
  `synth_xilinx -family xcup`, same script for all; each classifier from its frozen final model and checked bit-exact
  against it on 9,214 windows): DWN (n4_distill) 405 LUTs, 454 FFs; TreeLUT (w5) 2,721 LUTs, 1,455 FFs; logic-gate
  network 5,758 LUTs, 2,200 FFs; no DSP or block RAM in any. The DWN needs 6.7 times fewer LUTs than TreeLUT and 14.2
  times fewer than the logic-gate network; the analytical estimates (895, 6,330, 7,452) were conservative for all three,
  so the ranking of the cost tables holds. Vivado implementation, timing, power and board measurements are pending
  the user's build (`hw/kv260/README.md`).
* **KV260 live demo, kit v4 (12 Nov), at the user's request.** For showing the detector to the guide: recorded
  segments of four held-out test recordings (`hw/kv260/demo/segments/`, cut from the board kit's existing vectors;
  nothing re-scored or tuned) stream second by second through the integer front end on the ARM and the classifier in
  the fabric, with a browser dashboard on the laptop (`hw/kv260/demo/DEMO.md`). Demo 1 uses the board's own LEDs
  (DS35/DS36, K26 device tree); Demo 2 adds PMOD LEDs, a buzzer and a button driven by the fabric. The core gained
  read-back of the 146 comparator bits and 50 LUT outputs, the PMOD outputs and a debounced button input; the v4 core
  was re-verified on all 431,960 windows at two programmable operating points (863,920 window checks, the debug taps
  included, 0 mismatches). A second-by-second version of the C front end (`seizelut_fe_stream.c`) reproduces all
  431,960 windows of the batch front end and the golden features exactly; its ARM build gives the same output as the
  x86 build under QEMU. Each demo segment starts 10 min before the watched part, and from that cold start its alarm
  timing equals the full-recording result at all three operating points (strict: Patient 1 detected 16 s after onset;
  sensitive: four of four seizures detected, 10-60 s after onset; no alarm in the 6.5-min movement segment).
* **N9 self-testing and kit v5 (12 Nov, D41).** Of the 3,592 single faults, 3,142 change some score on the 8,714 h
  of training data (450 truth-table entries, 14 %, are never addressed), 2,890 change a decision at the frozen
  threshold (3,101 at -7) and 2,063 an alarm; the worst single fault changes 0.12 % (truth-table flip) or 0.69 %
  (stuck-at) of the decisions at the frozen threshold, and up to 16.3 % at threshold -7. A BIST of 1,024 consecutive
  windows of one recording (kit v4) detects 50.7 % of the decision-relevant faults (43.6 % of the truth-table flips;
  stuck-at faults 94.5-100 %); 1,024 random training windows 82.2 %; 255 windows selected rarest-entry-first detect
  all 3,142 observable faults (lower bound 64 vectors: the busiest LUTs use all 64 entries). Core version 2 (fault
  injection, ROM = 255 selected + 769 recorded windows) verified in Verilator: 863,920 window checks bit-exact at two
  operating points, and all 3,592 faults injected through the registers give the BIST error count and first failing
  vector predicted by the software model. The plain classifier stays at 405 LUTs (Yosys); fault injection and debug
  taps add 298 LUTs in test builds. The D40 verifier, retrained on the same 118,975 training candidates (seed 0),
  synthesises to 799 LUTs and 637 FFs (126 comparators on 24-bit window sums; integer and float verifiers agree on
  99.998 % of decisions), so the two-stage detector costs 1,204 LUTs. Board measurement of the campaign is pending
  the user's Vivado build.
* **Vivado 2026.1 build of kit v5 (13 Nov, user's PC).** `hw/kv260/measured/vivado_2026.1_kit_v5/`. Timing met at
  100 MHz (WNS +3.325 ns, WHS +0.025 ns). Out of context, 2.5-ns constraint: DWN 398 LUTs, 454 FFs, 0 DSP/BRAM,
  Fmax 467.7 MHz, 17 mW dynamic (vectorless, 400 MHz); TreeLUT 2,677 LUTs, 1,461 FFs, 293.6 MHz, 88 mW; logic-gate
  network 5,249 LUTs, 2,208 FFs, 154.1 MHz, 523 mW (6.7x and 13.2x the DWN's LUTs; Yosys gave 6.7x and 14.2x). In
  the KV260 design: classifier with fault injection and debug taps 805 LUTs, 602 FFs; whole core 1,908 LUTs, 2,687
  FFs, 9 BRAM tiles (BIST ROM); full design 2,345 LUTs (2.0 %), 3,149 FFs, 0 DSP. The build summary's hierarchical
  classifier count (0) is a lookup miss in the script; the per-cell reports have the numbers.
* **N10 front end in the fabric (15-17 Nov, D42).** Feature engine `hw/kv260/rtl/fe_engine.v` (program generated by
  `src/hw/fe_engine.py`: 2,323 instructions, 930 registers, 40-bit datapath, 3 cycles per instruction). Program check
  (`scripts/verify_fe_engine.py`, instruction-level C simulator): all 431,960 windows of the 10 exported recordings
  equal the C front end on all 38 classifier features; 262,507-315,389 instructions per second of signal (more with
  ECG, EMG and motion present); largest value 1.47e9 (< 2^31), within the 40-bit datapath. RTL check
  (`scripts/verify_fe_rtl.py`, Verilator, sample by sample through the host port): sub-097_run-10 (EEG only, 424
  windows) and sub-100_run-03 (all sensors, 3,854 windows) bit-exact; 787,614 and 946,168 busy cycles per second of
  signal (3 x the instruction count), so 0.95 MHz is real time on every exported recording; the kit clock is 100 MHz.
  Cost (`scripts/synth_fe_engine.py`, Yosys `synth_xilinx -family xcup`): 797 LUTs, 102 FFs, 71 CARRY4, 0 DSP,
  3 RAMB36 + 3 RAMB18; with the DWN (405 LUTs, Yosys) the whole detector is 1,202 LUTs, 556 FFs, 0 DSP and 4.5 BRAM36.
  Not yet in the board build (kit v5 still runs the C front end on the A53); no Vivado run of the engine yet. Paper:
  abstract, contribution (ii), front-end method, hardware section, limitations, conclusion and Table I updated.
* **Kit v6 (17 Nov, D43).** Core version 3 (`src/hw/kv260.py`, `hw/kv260/rtl/seizelut_axi.v`): feature engine
  (`rtl/fe_engine_inline.v`, the D42 engine with its program and initial register file as initial values, which
  Vivado, Yosys, Icarus and Verilator all read), 8-KB AXI window (registers 0x000-0x1FF, engine register file at
  0x1000), FE_CTRL / FE_STATUS / FE_CFG and counters, and a 40-cycle transfer of WIN_VALID, WIN_INDEX and the 38
  features into the classifier with an automatic COMMIT. The end-to-end testbench (`sim/tb_seizelut_fe.v`,
  `scripts/verify_kv260_fe.py`) found one bug before shipping: for one cycle after a SEC program the core reported
  idle before the feature transfer started, so the next writes were dropped; the idle condition now includes that
  cycle. After the fix, sub-097_run-10 (EEG only): all 424 windows' features, score, decision and alarm equal the
  golden vectors, engine 787,614 busy cycles per second (as the engine alone), 7.9 ms of simulated bus time per
  second of signal at 100 MHz, and the engine register file restored through the FE window reproduces the first 28
  windows. sub-100_run-03 (all sensors): all 3,854 windows equal, engine 946,168 busy cycles per second, 9.5 ms of
  bus time per second of signal, restore and replay equal (`hw/kv260/results/fe_core_verification.json`; 4,278
  windows in all). Regression of the classifier path on the v6 core: 863,920 window checks and 3,592 fault cases pass
  (Verilator, `results/simulation_verification.json`). Board software: driver (`fe_reset`, `fe_second`,
  `fe_run_recording`), register emulator of the engine (via the C streaming front end), fast C path `sl_fe_run`
  (checked against the emulator behind a memory window on the 3 raw recordings: all windows equal, event counts
  exact), test step 9, demo with the front end in the fabric (emulated run: 947/947 windows identical); emulated
  campaign steps 1-9 all pass (`results/board_campaign_emulated.json`). Vivado script: engine added, address range
  forced to 8 KB if needed, utilisation of `u_fe` and an out-of-context run of the engine; dry run with stand-ins
  for the Vivado commands completes. Step-by-step guide `hw/kv260/START_HERE.md`. Paper: KV260 paragraph and Fig. 3
  show the engine in the fabric (still 6 pages). Not yet run: Vivado on the v6 core and the board.
* **First board run of kit v6 (19 Nov, user's KV260, Kria-PYNQ; read from the console, results JSON to follow).**
  Quick run first stopped at step 4: the driver wrote soft reset and clear counters in one CTRL write, which the
  core ignores for the counters (fixed in the driver, commit ae9eb02; no rebuild). Full campaign after the fix:
  ALL TESTS PASSED. Step 1 core version 3; step 2 BIST 1024/1024 in 1,028 cycles; step 3 latency 3 cycles;
  step 4 all 431,960 windows of the 10 recordings 0 mismatches against golden, software model and the
  programmable path (C path, 3.22 us per window over AXI); step 5 frozen point 1/19 seizures and 0 false alarms in
  119.99 h, programmable point (threshold 2, k 10) 3/19 and 25 false alarms (as predicted by simulation); step 6
  SOM power 3.069 W idle (std 0.023) and 3.074 W with the classifier and BIST running continuously (difference
  5 mW, within the sensor's noise); step 7 front end in C on the A53, 0 feature and 0 output mismatches on the 3
  raw recordings, 3,390-4,080x real time; step 8 all 3,592 single faults injected, 0 hardware/software mismatches,
  87.9 s; step 9 whole detector in the fabric, 9,214 windows from raw samples, 0 feature and 0 output mismatches,
  engine 787,615 / 787,521 / 946,168 busy cycles per second of signal (simulation: 787,614 and 946,168 for the
  two simulated recordings), 102-124x real time from the A53 over AXI. The board's clock showed 9 Nov (no RTC
  sync without network); file names carry that date.
* **Board and Vivado results of kit v6 filed (19 Nov).** `hw/kv260/measured/kv260_board_kit_v6/` (results JSON of
  the full and quick campaigns, console logs) and `hw/kv260/measured/vivado_2026.1_kit_v6/` (reports,
  `build_results.json`). The JSON confirms the console: the engine's total busy cycles on the board equal the
  simulation's exactly (334,736,283 for sub-097_run-10, 3,647,479,431 for sub-100_run-03). Fault campaign: 3,142 of
  3,592 faults detected (all observable ones), 2,890 of 2,890 decision-relevant at the frozen threshold. Vivado
  2026.1: timing met at 100 MHz (WNS +3.500 ns, WHS +0.017 ns), 8-KB address range assigned; full design 3,796 LUTs
  (3.2 %), 3,428 FFs, 13.5 BRAM tiles, 0 DSP; core 3,356 LUTs, 2,964 FFs; classifier in the design 785 LUTs (with
  fault injection and taps). Feature engine out of context (2.5-ns constraint): 804 LUTs, 101 FFs, 4.5 BRAM tiles,
  0 DSP, Fmax 233.9 MHz, so engine + DWN (398) = 1,202 LUTs, the same total as Yosys (797 + 405). The `u_fe`
  hierarchy of the full design reports 1,341 LUTs (cross-boundary optimisation in the full design; not
  investigated). Vectorless dynamic power at 100 MHz: u_fe 11 mW, u_cls 8 mW (low confidence). Paper: all `[board]`
  marks filled (fault campaign, KV260 paragraph) and the hardware paragraph updated to the v6 design; 6 pages.
* **Demo 2 on the board (19 Nov).** With the kit v6 bitstream, the PMOD red ALARM LED (B1, 220 ohm) and a plain
  buzzer through a BC547 (B2, 1 kohm) work: the pin test lights B1 and sounds B2, and
  `demo2_components.sh --autoplay --speed 4` raises the alarm on the seizure segment with the front end and the
  classifier in the fabric (user's report). A buzzer without its + leg on 3.3 V stays silent (wiring note for the
  guide).
* **Doctor alert through an ESP32 (19 Nov, user request).** On an alarm the board sends five measured details to
  an ESP32 on the breadboard (USB serial; the FPGA's alarm pin B1 to GPIO 27 as a backup), which pushes an iPhone
  notification (ntfy) and serves a live page (`hw/kv260/demo/doctor_alert.py`, `hw/kv260/esp32/`). Details: heart
  rate before/now, movement, EMG and EEG change vs the 60 s ending 30 s before the alarm, and a motor/non-motor
  hint. The detector itself cannot name a seizure type, so only measured signs are reported. Hint check on the
  training patients only (`scripts/alert_signs_analysis.py`, `results/tables/alert_signs.json`; 692 annotated
  seizures, test patients not read): movement ratio (first 30 s vs before) median 4.8 for motor and 1.04 for
  non-motor seizures; heart-rate rise median 17 % vs 8 %; threshold 2.59 chosen on patients 1-48 (motor recall
  0.754, non-motor 0.805) gives 0.482 and 0.789 on patients 49-96 (balanced accuracy 0.636); movement-or-EMG and
  active-fraction rules were no better (0.625, 0.634). The two EEG inputs are one behind-the-ear and one
  cross-head channel chosen per recording, so no left/right claim is made. Tested here: messages through a
  pseudo-terminal on the emulated demo (start, 15-s updates, end after 30 s quiet), sketch syntax with stand-in
  Arduino headers, phone page with Playwright; not yet on the ESP32 itself.
* **Doctor alert: features for acting at once (19 Nov, user request).** Escalation at 2 min and 5 min of alarm
  (5 min = ILAE 2015 time point t1 for convulsive status epilepticus; the text says the seizure began before the
  alarm) and every minute after, only while the alarm is on; danger flags (heart rate > 150 or < 40 bpm, ECG
  unreadable 5 s: check pulse and breathing by hand); alarm clusters (alarms in the last hour); "On my way"
  acknowledgement from the notification (ntfy action) or the page, sent back to the board (dashboard toast);
  reminders every minute until acknowledged; one-tap call; the patient's emergency plan and general seizure first
  aid on the page. Tested here: synthetic 7-min alarm (escalations at 2, 5, 6, 7 min, none after the alarm stops,
  second alarm counted as a cluster), emulated demo with an acknowledgement through a pseudo-terminal, sketch syntax
  with stand-in headers, page rendering. Not yet on the ESP32 hardware.
* **Doctor alert made glanceable (19 Nov, user request: "easy to understand, very little time").** Notification =
  title + one instruction + one status line ("Heart 120 bpm HIGH | Shaking STRONG | Brain HIGH"); page = status and
  timer, one instruction (fixed priority: danger > over 5 min > over 2 min > strong shaking > go now; after the end
  "check breathing, turn on side"), two buttons, four colour tiles; plan, first aid, numbers and events folded.
  The "ECG unreadable" danger flag now needs the patient not to be shaking (in the emulated seizure it fired during
  convulsive movement only). Re-tested on the emulated demo and rendered at iPhone size.
