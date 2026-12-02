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
| P9 | 2 Dec 2026 | First paper: IEEE TBioCAS, regular paper, at most 9 pages including references and biographies; target submission 15 January 2027 | scope fit, no mandatory fee within 9 pages, no travel, single-anonymous review (`docs/VENUES.md`) | author |
| P10 | 2 Dec 2026 | Name: family name Aravapalli, given names Sai Chaithr Choudary (as on the passport); printed as Aravapalli Sai Chaithr Choudary; same split in `CITATION.cff` and in the submission system | one consistent identity across repository, paper and submission | author |
| P11 | 2 Dec 2026 | No co-author line in the public commit; no AI note in the README; Prof. V Rama credited as guide in the README. In the paper the acknowledgments thank Prof. V. Rama and contain one short factual AI disclosure sentence as IEEE policy requires; AI is mentioned nowhere else in the paper | author's choice for the repository; the venue's policy for the paper | author |
| P12 | 2 Dec 2026 | Wording: the v1 two-stage detector is described as "settings chosen on the training folds before the evaluation" in papers, README and documents; "pre-registered" is kept only for v2 | git proves the order for v2 (`ca5ce52` before the access) but not for v1 (`docs/PROTOCOL.md`) | author |
| P13 | 2 Dec 2026 | The author makes `Final_year_proj` private and creates the empty public repository `SeizeLUT`; the snapshot is pushed only after the README rewrite (9 to 15 December); the older `claude/...` and `FPGA` branches are kept for now | the first public view should be complete | author |
| P14 | 2 Dec 2026 | New work: synthesise the 398-LUT classifier and the 255-vector self-test into SKY130 standard cells with an open flow; report cell area, gate count, power, leakage and energy per decision at a clock suited to one decision per second, all labelled as post-synthesis (or post-layout) estimates; and compare with published seizure-detection ASICs and processors, every number cited from the original paper with its DOI | answers the "FPGA only" risk for a circuits journal | author |
| P15 | 2 Dec 2026 | Board energy per decision by the method in `docs/ENERGY_METHOD.md` (repeated on/off comparison; 1, 4 and 16 copies; clock sweep; Vivado only as a labelled cross-check), training-patient data only | the single on/off reading cannot resolve the detector | author |
| P16 | 2 Dec 2026 | Paper framing: lead with dependability and cost (398 LUTs, no multipliers, every decision-relevant single fault caught by a 10.3 us self-test, board and software agreeing on all 3,592 faults, front end in the fabric with 804 LUTs and no DSP, the SKY130 estimate, the board energy); detection accuracy presented openly as a limitation with both per-patient metrics named; v2 left out; related work covers LogicNets, PolyLUT, NeuraLUT, TreeLUT and differentiable weightless networks | the contribution is the dependable, low-cost hardware, not accuracy | author |
| P17 | 2 Dec 2026 | Paper integrity: every number pulled from result files by script; every citation checked against its DOI or official page; the 702 versus 698 seizure count explained in a footnote; every test-patient access listed in the protocol section | rule 6 and 7 of the project brief | author |
| P18 | 2 Dec 2026 | Venue of the first paper reopened: IEEE TVLSI or IEEE TBioCAS (comparison in `docs/VENUES.md`); the LaTeX source stays switchable between the two until the author decides. P9 is on hold | the author leans to TVLSI so that the neonatal EEG paper can go to TBioCAS at the same time | author (pending) |
| P19 | 2 Dec 2026 | First paper: IEEE TVLSI, regular paper (resolves P18; P9 replaced). The author checks the page limit and overlength charge on the journal's Information for Authors page; the plan assumes 9 pages. TBioCAS is kept for the neonatal EEG paper | the contribution (self-test, fault analysis, cost) matches the TVLSI EDICS; accuracy is presented as a limitation | author |
| P20 | 2 Dec 2026 | Place and route of the SKY130 design in the IIC-OSIC-TOOLS container on the author's laptop, before the board energy runs | TVLSI reviewers expect post-layout evidence | author |
| P21 | 2 Dec 2026 | The AI-assistance statement appears only in the paper's acknowledgments, as the venue requires; not in the README or the documents | author's choice | author |
| P22 | 2 Dec 2026 | Evaluate on-chip test-vector generation (LFSR, or a few seeds with reseeding) against the stored 255-vector ROM: coverage of the 2,890 decision-relevant faults, area, leakage, test time; adopt it in the paper only if coverage stays at 100 % with much less area, otherwise report power gating of the ROM between self-tests | the ROM is 62 % of the area and most of the leakage | author |
| P23 | 2 Dec 2026 | Report leakage and energy per decision at body temperature (37 C) and at the slow and fast process corners, not only typical 25 C | a wearable runs at body temperature; corners bound the estimate | author |
