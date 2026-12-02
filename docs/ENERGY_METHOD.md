# Measuring energy per decision on the KV260: proposed method

Status: proposal, 2 December 2026. Nothing below has been run.

## 1. What the board can and cannot measure (official documents)

- UG1089 (KV260 carrier card, rev 1.4), Power Telemetry: "A power monitor device is available on the SOM power rail
  (VCC_SOM). You can access the total power consumed by the SOM module through the I2C bus." Our board script found it
  as the Linux hwmon device of an INA260 (`hw/kv260/board/run_tests.py`, `find_power_sensor`).
- DS987 (K26 SOM, rev 1.6): the SOM is fed from "a single +5V power rail". Its I2C table lists a "PL power domain
  monitor" (0x68) and a "PS power domain monitor" (0x70); the pages read describe only an on/off control register
  for the PL domain (register 0x08), no current telemetry.
- So the only measurable quantity is the **whole SOM's power** (PS, PL, DDR, regulators together). No document read
  shows a separate PL or VCCINT current measurement.
- INA260 (TI SBOS656C): current LSB 1.25 mA, bus voltage LSB 1.25 mV, power register LSB 10 mW; conversion time
  140 us to 8.244 ms; averaging 1 to 1024 samples. At 5 V one current LSB is about 6 mW.
- Our 9 Nov measurement: idle 3.069 W (standard deviation 0.023 W), classifier and self-test streaming at 100 MHz
  3.074 W, difference about 5 mW, smaller than the spread (`hw/kv260/measured/kv260_board_kit_v6/kv260_results_full.json`,
  step 6). A single on/off comparison therefore cannot resolve the detector.

## 2. Method

**A. Synchronous (lock-in) differential measurement.** Same bitstream throughout. The Arm toggles the detector's
activity through a register in a square wave (for example 10 s on, 10 s off) for one to two hours, while reading the
SOM current and bus voltage continuously with long conversion time and averaging. For each cycle the on-phase mean
minus the off-phase mean is computed (first second after each switch discarded); the result is the mean over cycles
with its standard error. Slow drift (temperature, regulator) cancels because the phases alternate. The Arm runs the
same loop in both phases, so its own activity does not differ between them; CPU frequency scaling is fixed.
Expected resolution if the noise is white: with about 35 readings per half period and a per-cycle spread of a few mW,
360 cycles give a standard error well below 1 mW. This is an expectation to be checked: the first board step
measures the idle noise over time (Allan deviation) and sets the period from it.

**B. Scale the activity above the floor.** A characterisation bitstream with N copies of feature engine plus
classifier (N = 1, 4, 16), each fed from its own block RAM of training-patient samples so that activity is realistic
and synthesis cannot merge the copies (DONT_TOUCH). The slope of measured power against N is the dynamic power of
one copy at the clock frequency; repeating at 25, 50 and 100 MHz checks that it scales with frequency (dynamic) and
separates it from static power. Each copy is 1,202 LUTs and 4.5 block RAM tiles, so 16 copies use about 16 % of the LUTs and 72 of the device's
144 block RAM tiles before the sample memories; the sample memories can use the 64 UltraRAM blocks, which the design
does not use today (`hw/kv260/measured/vivado_2026.1_kit_v6/utilization.rpt`).

**C. From power to energy per decision.** In real-time use the detector makes one decision per second. The feature
engine is busy for a measured number of cycles per second of signal (787,615 for an EEG-only recording on the
board; at most 946,168), the classifier for one cycle per window. Energy per decision = (dynamic power of one busy
copy / f) x busy cycles per decision, for engine and classifier. Static power is reported separately and stated as a
property of the FPGA platform, not of the design.

**D. Cross-check.** Vivado `report_power` with switching activity from a simulation of training windows (SAIF),
labelled as an estimate, compared with B.

## 3. What you would do on the board

1. List the sensor's hwmon attributes (read only): `ls /sys/class/hwmon/hwmon*/` and `cat .../name`.
2. Run the idle noise measurement (script to be written), then method A with the existing kit v6 bitstream.
3. Build and run the N-copy bitstream for method B (I write the RTL wrapper and the Tcl; you run Vivado and the board
   script).

Not planned: writing to the PL power-domain register by hand. If you want the PL's total share (PL on against PL off),
it should be done only with AMD's own `xmutil` power-control function, which DS987 names as the reference.
