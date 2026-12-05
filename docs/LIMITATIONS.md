# Limitations

What the results do not show, stated plainly. Each item names the file that holds the number.

## Detection

1. **The v1 hardware classifier misses most seizures.** On the 29 test patients it detects 30.3 % of a patient's
   seizures on average (SzCORE, mean over patients) and 25.5 % per recording with the dataset paper's any-overlap
   metric, at 0.8 false alarms per day (`results/tables/final_test.md`). Out of fold, the base network detected
   87.9 % of focal-to-bilateral tonic-clonic seizures but 17.3 % of focal impaired-awareness and 9.5 % of focal
   aware seizures (`results/runs/20261108-082813_dwn_L50_b8_lgbm40_e15bg10_s0/breakdown.md`).
2. **v2 is more accurate but is not hardware.** v2 detects 78.8 +- 1.0 % of seizures at 4.90 false alarm events
   per hour on the test patients, and 34.9 % per patient at its event-F1 point (0.343, 0.23 false alarms per day)
   (`results/v2/final_test.json`). It is two tree ensembles estimated at about 187,000 LUTs, more than the KV260
   device has (117,120); it has not been implemented on the board (`results/v2/final_cost.json`, an estimate).
3. **Cross-validation overestimates.** v1 two-stage detector: 81.9 % at 9.6 false alarms per hour on the training
   folds, 73.3 % at 10.9 on the test patients. v2: 86.0 % at 4.05 against 78.8 % at 4.90.
4. **Short and focal aware seizures remain the main misses.** v2 on the test patients: seizures shorter than 20 s
   50.4 %, focal aware 60.5 % (`results/v2/final_test.json`).
5. **The refractory period changes how false alarms are counted.** v2 numbers with a 300 s refractory period are not
   comparable with published numbers that count every alarm; the same v2 alarms counted without it give 13.6 false
   alarms per hour.
6. **The test patients have been used more than once** (v1, v1 secondary analyses, v2). See `docs/PROTOCOL.md`
   section 4; for v1 the order of freeze and test rests on the decision log and run logs, not on git timestamps.
7. **One dataset, retrospective, in hospital.** All recordings come from SeizeIT2 epilepsy monitoring units. No patient
   wore the hardware; the board replays recorded signals.
8. **ECG matters most.** Without ECG the v1 base network's event-F1 falls from 0.211 to 0.092 (out of fold); training
   with random sensor dropout recovers part of it, to 0.172 (`results/runs/20261108-082813_dwn_L50_b8_lgbm40_e15bg10_s0/breakdown.md`,
   `results/decisions.md` N6).

## Hardware

9. **Energy per decision is not measured.** The board's only power sensor reads the whole SOM supply; the classifier
   running at full rate changed it by about 5 mW, below the sensor's spread (idle standard deviation 23 mW)
   (`hw/kv260/measured/kv260_board_kit_v6/kv260_results_full.json`, step 6). The 17 mW dynamic power of the
   classifier is a Vivado vectorless estimate, not a measurement.
10. **Fault model scope.** Permanent single faults only. On the FPGA, faults in the part the network adds
    (comparator outputs, truth-table bits, LUT outputs): not the adder tree, the AXI logic, the feature engine or the
    comparator constants. In SKY130, single stuck-at faults on every cell pin of the classifier netlist except clocks
    (14,928; 8,427 after collapsing). Transient, delay, bridging and multiple faults are not analysed, nor are faults
    in the front end, in the self-test logic itself (LFSR, phase shifter, MISR, stored windows, controller) or in the
    duplicate's comparator. Decision relevance is measured on training data (`results/tables/fault_*.json`,
    `results/asic/gate_faults.json`) and checked on the 29 held-out patients by fault simulation only, no model
    scored: of the 6,990 gate-level faults that change a test decision, the 126 gate-level windows detect 6,989
    (`results/asic/gate_heldout.json`). Only the FPGA design's stored-window self-test (1,024 windows) was measured on
    the board; every SKY130 coverage number comes from fault simulation (gate level, checked against Icarus Verilog on
    sampled faults; truth-table level by RTL fault simulation, `results/asic/fault_sim_rtl.json`).
11. **Bit-exactness vectors come from test recordings.** The 431,960-window hardware check used 10 test recordings
    (no labels); only one recording's vectors are committed, so the full check cannot be rerun from the repository.
    Continuous integration now checks bit-exactness on training recordings only (`LOG.md` L38).
12. **The analog front end is specified, not built.** Phase 1 derives noise, resolution, filter and mains
    specifications from the detector's tolerance on training patients; each limit is known to about one grid step
    (a factor of about 2). Amplifier power uses an assumed noise efficiency factor range (2, 3, 5); two published
    values (4.6 and 4.1) were read second hand from a survey table. ADC power from figure-of-merit scaling is
    optimistic at 256 Hz (`ms/results/phase1/PHASE1_REPORT.md`).
13. **Analog-domain features would differ from the digital ones.** Any future comparator-based front end changes the
    features, so the tolerance studies are about the comparator stage, not a claim of identical behaviour.
14. **The SKY130 numbers are estimates, not silicon.** Area, leakage and energy come from synthesis, gate-level
    simulation and OpenSTA with the PDK's liberty files; until place and route returns they have no wires or clock
    tree, so dynamic energy is underestimated. No library is characterised at 37 °C: leakage at body temperature is
    interpolated in temperature between two corners (rough for ss and ff, whose corners are at −40 and 100 °C), and the
    PDK's ss 100 °C library reports more leakage than its tt 100 °C library; the data are used as shipped. The stored
    self-test vectors are synthesised as logic, not as a ROM macro (`hw/asic/README.md`).
