# ms1 kit on the KV260: the impairment emulator self-test (SeizeLUT-MS, Phase 1 step 8)

This is a **separate** bitstream from the FCCM kit: the FCCM classifier core, unchanged, plus the impairment
emulator `ms_impair_axi` on the same bus. The self-test sends the golden-model test vectors through the emulator in
the FPGA and checks every output word against the Python model. No wiring and no extra parts: the board as you set
it up for the FCCM kit v6 is all you need. Leave the PMOD connector empty (the bitstream keeps the FCCM core's PMOD
pins, but this test does not use them).

Do the FCCM kit v6 guide (`hw/kv260/START_HERE.md` on the FCCM branch) first, at least Part B (Ubuntu 22.04 and
PYNQ on the board). The FCCM board run also measures the module power (its step 6), which is the digital-energy
number Phase 1 still needs; send its `seizelut_results.zip` as that guide says.

Time: about 45 minutes, most of it the Vivado build.

## Part A. Build on the PC (Vivado 2026.1, about 30-45 minutes)

**A1.** Unzip `SeizeLUT_MS1_kit.zip` to a short path without spaces: **`C:\ms1`** (long paths can break Vivado
on Windows).

**A2.** Start Vivado 2026.1. In the **Tcl Console** at the bottom, type these three lines, one at a time, each
followed by Enter (forward slashes):
```
cd C:/ms1
set argv {-jobs 8}
source ms/fpga/vivado/build_ms1.tcl
```
It prints many lines starting with `MS1:`.

**A3.** It is finished when the console prints **`MS1: done=1`**. Open `C:\ms1\ms\fpga\out\build_summary.txt`.
It must contain:
* `timing_met=1`
* two lines starting with `address`, one for `seizelut_0` and one for `ms_impair_0`
* `ms_impair_sine_rom_bram_cells=` followed by a number **greater than 0** (if it is 0, the sine table was not
  found and the mains cases of the self-test will fail: send me the file)

and the folder `C:\ms1\ms\fpga\out\` must contain `ms1.bit` and `ms1.hwh`.

**A4.** Zip the folder `C:\ms1\ms\fpga\out` (right-click, *Send to*, *Compressed (zipped) folder*) and keep
`out.zip` to send back. Rename it `ms1_out.zip` so it is not confused with the FCCM kit's `out.zip`.

## Part B. Copy to the board (2 minutes)

Board on and reachable as in the FCCM guide (`ssh ubuntu@<board-ip>` works). In **PowerShell on the PC**:
```
ssh ubuntu@<board-ip> mkdir -p ms1
scp -r C:\ms1\ms\fpga\board C:\ms1\ms\fpga\out ubuntu@<board-ip>:~/ms1/
```
On the board this gives `~/ms1/board/` (the driver and the test vectors) and `~/ms1/out/` (the bitstream).

## Part C. Run the self-test on the board (1-2 minutes)

In the **ssh window** (the board):
```
cd ~/ms1/board
bash run_selftest.sh
```
It asks for your password once (the FPGA needs root). Expected:
* one line per test case (11 cases) showing `'mismatches': 0`, `'clipped_board'` equal to `'clipped_model'`,
  and `'drops': 0`;
* the line `'case': 'NEGATIVE_CONTROL_white_seed_bit_flipped'` with **many** mismatches (one seed bit is flipped on
  purpose, which shows the comparison really catches a difference);
* the last line starting with **`ALL BIT-EXACT`**.

If the last line starts with `MISMATCHES`, do not repeat or change anything: send the files below.

## Part D. Send the results back

In **PowerShell on the PC**:
```
scp -r ubuntu@<board-ip>:~/ms1/board/results .
```
Send me the `results` folder (it holds `selftest_pynq_<time>.json` and `console_<time>.txt`) and `ms1_out.zip`
from A4. I compare them with the Python golden model and commit them under `ms/fpga/board/results/`.

## Troubleshooting

| What you see | What to do |
|---|---|
| `IP xilinx.com:ip:... is not in this Vivado installation` | send me the console text; the build uses only standard Zynq UltraScale+ IP |
| `WARNING timing not met` in the summary | send me `C:\ms1\ms\fpga\out\timing_summary.rpt` |
| `PYNQ not found` on the board | PYNQ is not installed yet: FCCM guide step B7 |
| `../out/ms1.bit and ../out/ms1.hwh are missing` | Part B did not copy the `out` folder, or the build did not finish (A3) |
| anything else | send me the console text (the board's copy is in `~/ms1/board/results/console_*.txt`) |
