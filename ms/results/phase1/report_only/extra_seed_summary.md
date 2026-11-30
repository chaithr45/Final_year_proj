# Extra impairment seeds for the full-data EMG failures (report only, LOG L23)

All 2,072 training recordings; full-data thresholds: F1 drop <= 0.0092, FP/24 h rise <= 0.206, Wilcoxon p >= 0.05. Seed 0 is the confirmation run that set the verdict; the other seeds were run afterwards (`confirm_names_41f87cae.json`). Nothing here changes a verdict, the step-down or the spec.

## emg_white_4uVrms

| Impairment seed | dF1 | dFP/24 h | Wilcoxon p | D-MS10 verdict |
|---|---|---|---|---|
| 0 (verdict run) | -0.0106 | -0.053 | 0.284 | not tolerated (marginal) |
| 1 | -0.0100 | -0.072 | 0.352 | not tolerated (marginal) |
| 2 | -0.0067 | -0.062 | 0.43 | tolerated |
| 3 | -0.0076 | -0.060 | 0.381 | tolerated (marginal) |
| 4 | -0.0166 | -0.045 | 0.0448 | not tolerated |
| mean (sd), 5 seeds | -0.0103 (0.0039) | -0.059 (0.010) | | 2 of 5 tolerated |

Reading (fixed in L23): the seed-0 failure is **robust to the impairment seed**.

## emg_mains50_10uV

| Impairment seed | dF1 | dFP/24 h | Wilcoxon p | D-MS10 verdict |
|---|---|---|---|---|
| 0 (verdict run) | -0.0127 | -0.008 | 0.0818 | not tolerated (marginal) |
| 1 | -0.0109 | -0.022 | 0.151 | not tolerated (marginal) |
| 2 | -0.0137 | -0.010 | 0.112 | not tolerated |
| mean (sd), 3 seeds | -0.0124 (0.0014) | -0.014 (0.008) | | 0 of 3 tolerated |

Reading (fixed in L23): the seed-0 failure is **robust to the impairment seed**.
