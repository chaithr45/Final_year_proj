# Decision log

Every design choice of the project, with its date and reason. Decisions up to 30 November 2026 live in three
detailed logs, kept unchanged as the historical record; this file indexes them and holds every project-level
decision from 2 December 2026 on (newest last).

## Historical logs

| Part | Log | Entries | Period |
|---|---|---|---|
| v1 detector, hardware, self-test | `results/decisions.md` | D1 to D41 plus dated bullets | 6 Nov to 27 Nov 2026 |
| Mixed-signal Phase 1 (front-end specification) | `MS_SPEC.md` (decisions D-MS1 to D-MS10), problems and fixes in `LOG.md` (L1 to L23) | 10 decisions, 23 log entries | 15 Nov to 30 Nov 2026 |
| v2 detector | `reports/v2/PLAN.md`, `reports/v2/LOG.md`, `results/v2/prereg.json` | work packages WP0 to WP6 | 28 Nov to 30 Nov 2026 |

Some entries in these logs point to files that were kept out of the public repository (course reports, session
hand-off notes and unsubmitted paper drafts); they remain in the private working repository.

## Key decisions at a glance (from the logs above)

| ID | Date | Decision | Reason | Source |
|---|---|---|---|---|
| D16 | M3 (Nov 2026) | Biopotentials enter the front end as int16 at 0.25 uV per LSB | the largest signal in the data is 6,665 uV; 0.1 uV per LSB would saturate int16 | `results/decisions.md` |
| D37 | M5 (Nov 2026) | Adoption rule: an extension must improve per-patient event-F1 (Wilcoxon p < 0.05) or significantly lower false alarms without lowering mean F1 | avoid keeping changes that only fit noise | `results/decisions.md` |
| D38 | M5, before the freeze | Final classifier: DWN of 50 LUT6 distilled from LightGBM (`export/n4_distill_s0`) | the rule of D37, written before the comparison | `results/decisions.md` |
| D39 | 8 Nov 19:40 UTC | Design frozen before any test evaluation | protocol | `results/decisions.md`, `docs/PROTOCOL.md` |
| D40 | 9 Nov | Two-stage detector with post-ictal verification, as a secondary analysis | compare with the dataset paper's SVM at a matched false-alarm rate | `results/decisions.md` |
| D41 | 12 Nov | Exhaustive single-fault analysis and coverage-selected self-test vectors | a medical device must not fail silently | `results/decisions.md` |
| D-MS10 | Phase 1 (Nov 2026) | An impairment is tolerated when it changes the result by less than retraining with another seed does | separates real degradation from training noise | `MS_SPEC.md` |
| v2-WP6 | 30 Nov | v2 frozen and pre-registered (`ca5ce52`), then scored once on the test patients | second evaluation, reported whatever it showed | `results/v2/prereg.json` |

## Project decisions from 2 December 2026

| ID | Date | Decision | Reason | Decided by |
|---|---|---|---|---|
| P1 | 2 Dec 2026 | The working repository becomes private (lab notebook); a new public repository holds a curated snapshot with a fresh history authored by the author, without course reports, with a README note on AI assistance | the public face must show only the author's research, credit people correctly, and be honest about tools; rewriting the old history is avoided | author |
| P2 | 2 Dec 2026 | Branches: `fccm27` (v1 hardware state, frozen), `v2` (v2 detector and its paper draft), `mixed-signal` (analog and converter work), `main` (curated state, mirrored to the public repository). The older `claude/...` and `FPGA` branches stay unchanged as aliases until deleted with the author's agreement | one branch per line of work; `main` was stale | author |
| P3 | 2 Dec 2026 | No HLS port of the front end. The front end already runs in the fabric (microcoded shift-and-add engine, 804 LUTs, bit-exact on the board); the time goes to measuring energy per decision | an HLS port would duplicate a verified block; the energy number is the missing evidence | author |
| P4 | 2 Dec 2026 | Author name on papers and the repository: Aravapalli Sai Chaithr Choudary, sole author. Prof. V Rama, Associate Professor, Department of Electronics and Communication Engineering, NIT Warangal, is credited as guide (README, application summary, acknowledgments) | the work is a solo project carried out under her guidance | author |
| P5 | 2 Dec 2026 | Zenodo DOI only after the venue of the first paper is fixed | a named DOI can conflict with double-anonymous review | author |
| P6 | 2 Dec 2026 | Licences: code Apache 2.0, hardware descriptions CERN-OHL-P v2, documents CC BY 4.0; SeizeIT2 data are CC0, and the few raw excerpts used by the board demo are kept with attribution | standard permissive licences per content type | author |
| P7 | 2 Dec 2026 | The v2 detector is left out of the first paper and becomes its own paper | it is two tree ensembles of about 187,000 LUTs (estimate, `results/v2/final_cost.json`), more than the device has, so it does not support an FPGA hardware paper | author |
| P8 | 2 Dec 2026 | The v2 test result is final and used as is: 78.8 +- 1.0 % of seizures at 4.90 false alarms per hour, event-F1 0.343 +- 0.008 (`results/v2/final_test.json`) | single pre-registered evaluation | author |
