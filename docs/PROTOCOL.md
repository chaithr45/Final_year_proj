# Evaluation protocol and pre-registration history

This file states how every result in the repository was obtained, and lists every time a model of this project was
run on the held-out test patients. It is the place to check before believing any number.

## 1. Data and split

- Dataset: SeizeIT2, OpenNeuro ds005873 v1.1.0 (DOI 10.18112/openneuro.ds005873.v1.1.0), licence CC0. 125 patients
  with focal epilepsy, about 11,626 hours: behind-the-ear EEG (2 channels), single-lead ECG and EMG at 256 Hz,
  accelerometer and gyroscope at 25 Hz (`reports/data_audit.md`).
- Official split, never changed: training patients sub-001 to sub-096 (2,072 recordings, 8,714.7 scored hours, 702
  annotated seizures), test patients sub-097 to sub-125 (778 recordings, 181 seizures) (`results/audit/seizures.csv`).
- Scoring merges overlapping annotations: in sub-055 run-01 five overlapping annotations become one event, so the
  training folds score 698 seizure events (`src/data/events.py`, `merge_intervals`).

## 2. How design choices are made

- Every choice (features, model, size, extension, threshold, alarm rule, front-end specification) is made by
  patient-wise 5-fold cross-validation inside the 96 training patients (`configs/folds_inner5.json`). Out-of-fold
  means: no model, threshold or setting ever sees the patient it scores.
- An extension is adopted only if it beats the current design on per-patient event-F1 (paired Wilcoxon, p < 0.05),
  or lowers false alarms significantly without lowering mean event-F1 (rule D37, `results/decisions.md`).
- Metrics: SzCORE event scoring (any overlap, 30 s before and 60 s after tolerance, events closer than 90 s merged,
  mean over patients; `src/eval/szcore.py`), and the dataset paper's metric (any-overlap sensitivity, mean over
  recordings with a seizure; false alarm events per hour, mean over recordings; `src/eval/seizeit2.py`).

## 3. Every access to the test patients

The scripts that read test patients refuse to run without `--final-test` and append to the run's `TEST_ACCESS.log`.
Times are UTC, from those logs.

| Date | What ran on the test patients | Settings fixed beforehand in | Evidence of order | Log |
|---|---|---|---|---|
| 7-8 Nov | Reproduction of the published ChronoNet baseline: the released code chooses its training epoch on these patients; a clean run (last epoch) is the reference | published code | not applicable (baseline) | `results/runs/20261107-125159_chrononet_official_s1/`, `..._chrononet_clean_s1/` |
| 8 Nov 19:40 to 23:45 | v1 final evaluation (M6): 10 model configurations, 5 seeds each, scored once at operating points chosen on the training folds | design freeze D39 (8 Nov 19:40) | TEST_ACCESS timestamps; decision log D39. The freeze and the results were first committed together on 12 Nov, so git does not prove the order | `results/runs/20261108-*_final_s0/TEST_ACCESS.log` |
| 8 Nov 21:36 | Feature vectors of 10 test recordings for hardware bit-exactness (no labels, no metric) | n/a | n/a | `export/n4_distill_s0/TEST_ACCESS.log` |
| 9 Nov 05:18 to 05:51 | Sensitivity against false alarms curves of the frozen final models (description only, no choice) | n/a | n/a | `results/runs/20261108-194022_n4_distill_final_s0/TEST_ACCESS.log` |
| 9 Nov 06:33 | v1 two-stage detector with post-ictal verification (D40), a secondary analysis after M6 | `results/tables/paper_points_prereg.json` | decision log D40 says the file was fixed before the run; git first shows it on 12 Nov together with the result, so git does not prove the order | same log |
| 30 Nov 07:24 | v2 detector (patient-relative features, blend, 300 s refractory period), single evaluation with 5 seeds | `results/v2/prereg.json` | **git proves the order**: pre-registration committed in `ca5ce52` at 07:06:55, access at 07:24:17 | `results/v2/TEST_ACCESS.log`, `results/runs/20261130-072417_v2_blend_final_s0/` |
| none | Mixed-signal study (front-end specification): training patients only | `PREREG.md` | registry empty | `PREREG.md` |

Results of these evaluations: v1 `results/tables/final_test.md`; v2 `results/v2/final_test.json`.

## 4. What the history means for the claims

- The 29 test patients are no longer untouched. v1 was scored on them, then looked at again (curves and the two-stage
  detector), and v2 was designed after the v1 test results were known. No v2 choice used test data, but v2 must be
  reported as a second evaluation on the same patients, not as a first look.
- The cross-validation to test drop is large and must always be shown: v1 two-stage detector 81.9 % at 9.6 false
  alarms per hour (training folds) against 73.3 % at 10.9 (test); v2 86.0 % at 4.05 against 78.8 % at 4.90.
- For the v1 two-stage detector the order of settings and evaluation rests on the decision log, not on a git
  timestamp. Papers, the README and these documents therefore describe it as "settings chosen on the training folds
  before the evaluation" (decision P12); "pre-registered" is used only for v2, where git proves the order.
- No further accuracy result on these 29 patients should be produced. New detection results through hardware or the
  analog chain use training-fold data (Phase 4 plan in `PREREG.md`).

## 5. Rules from 2 December 2026

1. A run that reads test-patient data needs, first, an entry in `PREREG.md` (what is read, exact procedure, outputs),
   committed and pushed, and then written approval from the author. The commit must precede the access in git.
2. Hardware bit-exactness regressions are moved to training-patient recordings, so that continuous integration never
   needs test data. The existing 10-recording vectors stay as the record of the 9 Nov board run. Done on 2 Dec 2026 for
   the tests (training recording `sub-073_run-20` and 3,822 training windows; `LOG.md` L38). The frozen FPGA design's
   self-test memory still holds 769 windows of a held-out recording; it is part of the frozen build and no metric is
   computed from it.
3. Every number in a paper or summary is generated by a script from a committed result file.
