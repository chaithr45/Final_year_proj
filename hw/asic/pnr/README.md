# Place and route in SKY130 on your laptop (IIC-OSIC-TOOLS)

This kit turns the three SKY130 designs into placed and routed layouts with LibreLane, checks them, and measures them.
It runs inside the IIC-OSIC-TOOLS container, release **2026.11** (LibreLane 3.1.0.dev6, OpenROAD 26Q4, Yosys 0.71,
the sky130A PDK). Decisions P20 and P27 in `docs/DECISIONS.md`: the ROM design and the 16,384-vector logic-BIST design
(then the headline and the second contribution; decisions P36 and P40 have since made duplication the paper's
conclusion) are both laid out, with the classifier alone as reference.

| Design | Top module | What it is |
|---|---|---|
| `classifier` | `lutnet_classifier_plain` | the frozen classifier alone (146 comparators, 50 LUT6 neurons, alarm filter) |
| `rom` | `seizelut_asic_top` | classifier + the 255-vector stored self-test (ROM, controller, comparison) |
| `lbist` | `seizelut_asic_lbist_top` | classifier + logic BIST, configuration `g2_16384_topup`: 16,384 LFSR vectors and 3 stored training windows, 16-bit signature (decision P24; all configurations in `results/asic/lbist_sky130.json`) |

All three use the same floorplan settings (40% core utilisation, 50% placement density, 32.768 kHz clock), so their
areas compare fairly. They are block-level macros: the 387 feature bits are pins, there is no pad ring.

For each design `run_pnr.sh` does:

1. **LibreLane classic flow**: synthesis, floorplan, power grid, placement, clock tree, routing, parasitic extraction,
   static timing at 9 corners, Magic and KLayout DRC, Netgen LVS, antenna check.
2. **`scripts/asic/post_layout.py`**: simulates the final netlist with the PDK's own cell models and checks it bit for
   bit (self-test must pass; 3,822 training windows, every score, decision and alarm equal to the reference), then
   simulates activity at 32.768 kHz and runs OpenSTA with the extracted wire parasitics at six corners
   (tt 25/100 °C 1.80 V, ss −40/100 °C 1.60 V, ff −40/100 °C 1.95 V): leakage, energy per decision, self-test
   energy, minimum clock period.
3. A picture of the layout (`results/asic/pnr/<design>.png`).

Training data only (`hw/asic/vectors/train_windows.npz`, committed). No test patient is touched.

What I checked in the cloud before sending this: the configuration keys against the LibreLane 3.1.0.dev6 source,
Verilator lint of all three designs with LibreLane's own lint options (no errors), and `post_layout.py` end to end on
the pre-layout ROM netlist with the PDK cell models (bit-exact on all 3,822 windows; it reproduces the pre-layout power
numbers). I could not run LibreLane itself here (not enough disk for the container), so the flow has not run yet.

## Steps (Windows laptop with WSL Ubuntu)

Do not run this while the GPU job `big` (or any other heavy job) is running: WSL has 7.4 GB of memory and
LibreLane needs a few GB. Check with `tmux ls` in WSL; start when no job session is listed.

**If you already installed IIC-OSIC-TOOLS for the mixed-signal work** (`ms/setup/IIC_OSIC_TOOLS.md`): Docker Desktop
is already there, so in step 1 only check the WSL integration (items 2 and 3). That guide cloned the repository on
the Windows side (`%USERPROFILE%\eda\designs\Final_year_proj`, branch `FPGA`) and used release 2026.10 with the VNC
desktop. For place and route, use the separate WSL clone of branch `main` in step 2 and release 2026.11 from the WSL
terminal as below: the ASIC files are only on `main`, the configurations were checked against the LibreLane version of
2026.11, and runs on the Windows file system are much slower. Both images can stay installed; if `df -h ~` shows less
than 20 GB free, `docker images` lists them and `docker image rm hpretl/iic-osic-tools:<tag>` removes one you no longer
need.

### 1. Docker (once)

1. Install Docker Desktop for Windows:
   https://desktop.docker.com/win/main/amd64/Docker%20Desktop%20Installer.exe (keep "Use WSL 2" selected).
2. Docker Desktop → Settings → Resources → WSL integration → switch on your Ubuntu distribution → Apply & restart.
3. Close and reopen the WSL terminal, then check (must print "Hello from Docker!"):

```bash
docker run --rm hello-world
```

If it says "permission denied", run `sudo usermod -aG docker $USER`, close all WSL windows, run `wsl --shutdown` in
Windows PowerShell, and open WSL again. Do not run Docker commands with `sudo`.

4. Free disk space: the image is 4.2 GB to download and needs about 20 GB on disk. Check with `df -h ~`.

### 2. Code and container (once)

In WSL (not in the container). Keep everything inside the WSL file system (not under `/mnt/c`): it is much faster and
keeps the Linux line endings.

```bash
mkdir -p ~/eda/designs
```

```bash
git clone --branch main https://github.com/chaithr45/Final_year_proj.git ~/eda/designs/seizelut
```

```bash
git clone --depth 1 https://github.com/iic-jku/IIC-OSIC-TOOLS.git ~/iic-osic-tools
```

```bash
docker pull hpretl/iic-osic-tools:2026.11
```

The ASIC files reach `main` when the pull request from `claude/optimistic-heisenberg-ph0bvj` is merged. Before that,
clone with `--branch claude/optimistic-heisenberg-ph0bvj` instead of `--branch main`. The clone uses the same GitHub
login as your other clone on the laptop. If you already cloned it earlier, update it instead:
`git -C ~/eda/designs/seizelut pull`.

### 3. Run

Start a shell in the container (`~/eda/designs` appears inside as `/foss/designs`):

```bash
cd ~/iic-osic-tools && DESIGNS=$HOME/eda/designs DOCKER_TAG=2026.11 ./start_shell.sh
```

Inside the container (the prompt changes), check the tools, then run all three designs:

```bash
cd /foss/designs/seizelut && sak-pdk sky130A && librelane --version
```

`librelane --version` should print 3.1.0.dev6.

```bash
hw/asic/pnr/run_pnr.sh
```

To run one design only: `hw/asic/pnr/run_pnr.sh rom` (or `classifier`, `lbist`). Each run starts from scratch and
replaces the previous one. Expect hours, not minutes: the post-layout check simulates 3,822 windows and a full
self-test with the PDK cell models, and in the cloud the same step without wires took one to two hours for the
logic-BIST design alone. LibreLane's own run time on this design size has not been measured here. Progress: in a second WSL window, `tail -f ~/eda/designs/seizelut/hw/asic/pnr/logs/rom.log`.

### 4. What you should see

For each design, LibreLane ends with `Flow complete.` and then `post_layout.py` prints three blocks:

```
[1/3] bit-exact check of hw/asic/pnr/designs/rom/runs/seizelut/final/nl/seizelut_asic_top.nl.v ...
{"all_pass": true, "windows_returned": 3822, "mismatches": {"score": 0, "decision": 0, "alarm": 0}, ...}
[2/3] activity simulation ...
[3/3] OpenSTA power and timing per corner ...
  tt_025C_1v80   leak ... nW  dyn/decision ... pJ  self-test ... nJ  min period ... ns
  (five more corners)
wrote results/asic/pnr/rom.json; check PASSED
```

The script ends with `Finished with status 0`. Status 1 means a flow step or the bit-exact check failed; the log
says which. LibreLane also stops on its own if DRC, LVS or timing checks fail; that is a real result, not something to
work around.

Leave the container with `exit`.

### 5. Send the results

In WSL (not in the container):

```bash
cd ~/eda/designs/seizelut && git switch -c laptop/pnr-results
```

```bash
git add results/asic/pnr && git add -f hw/asic/pnr/logs && git commit -m "Place-and-route results (IIC-OSIC-TOOLS 2026.11)"
```

```bash
git push -u origin laptop/pnr-results
```

I merge them into `main`, regenerate the tables and write them into the decisions log. The layouts themselves
(`hw/asic/pnr/designs/*/runs/`, including the GDS files) stay on the laptop; do not delete them until the paper is
submitted.

### If something fails

Run the same command once more. If it fails again, do not edit the scripts: send the logs as in step 5 (the commit
includes `hw/asic/pnr/logs/`) and tell me which design failed. The full LibreLane run directory is
`hw/asic/pnr/designs/<design>/runs/seizelut/`; its numbered step folders show where it stopped.

## Files

| File | Purpose |
|---|---|
| `designs/<design>/config.yaml` | LibreLane configuration (RTL from `hw/asic/rtl/` and `hw/asic/rtl_lbist/`) |
| `run_pnr.sh` | runs LibreLane, the post-layout check, the picture |
| `render_layout.py` | KLayout batch script for the PNG |
| `../../../scripts/asic/post_layout.py` | bit-exact check and power with parasitics |
| `results/asic/pnr/<design>.json` | check, power per corner, LibreLane metrics |
| `results/asic/pnr/<design>_metrics.json` | all LibreLane metrics of the run |
