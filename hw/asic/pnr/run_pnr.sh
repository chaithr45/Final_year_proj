#!/usr/bin/env bash
# Place and route the SKY130 designs with LibreLane inside IIC-OSIC-TOOLS 2026.11, then check and measure the layout.
# Steps per design: LibreLane classic flow (synthesis, floorplan, placement, clock tree, routing, parasitics, STA at
# 9 corners, Magic and KLayout DRC, Netgen LVS, antenna), scripts/asic/post_layout.py (bit-exact check of the final
# netlist, power at 6 corners with wire parasitics), a PNG of the layout, and a copy of the run summary.
#
# Usage, inside the container, from the repository root:
#   hw/asic/pnr/run_pnr.sh                  all three designs (classifier, rom, lbist)
#   hw/asic/pnr/run_pnr.sh rom              one design
# Log: hw/asic/pnr/logs/<design>.log   Results: results/asic/pnr/
set -uo pipefail
cd "$(dirname "$0")/../../.." || exit 2                  # repository root
export PDK_ROOT="${PDK_ROOT:-/foss/pdks}"
export PDK=sky130A
export STD_CELL_LIBRARY=sky130_fd_sc_hd
TAG=seizelut                                            # must match RUN_TAG in scripts/asic/post_layout.py

if [ $# -eq 0 ] || [ "$1" = all ]; then designs=(classifier rom lbist); else designs=("$@"); fi
if command -v librelane >/dev/null 2>&1; then LL=(librelane); else LL=(python3 -m librelane); fi
mkdir -p hw/asic/pnr/logs results/asic/pnr

status=0
for d in "${designs[@]}"; do
    cfg="hw/asic/pnr/designs/$d/config.yaml"
    [ -f "$cfg" ] || { echo "no such design: $d ($cfg)"; status=2; continue; }
    log="hw/asic/pnr/logs/$d.log"
    echo "=== $d: LibreLane ($(date)) ===" | tee "$log"
    "${LL[@]}" --manual-pdk --pdk-root "$PDK_ROOT" --pdk "$PDK" --scl "$STD_CELL_LIBRARY" \
        --run-tag "$TAG" --overwrite "$cfg" 2>&1 | tee -a "$log"
    if [ "${PIPESTATUS[0]}" -ne 0 ]; then
        echo "=== $d: LibreLane FAILED, see $log ===" | tee -a "$log"; status=1; continue
    fi
    run="hw/asic/pnr/designs/$d/runs/$TAG"
    top=$(sed -n 's/^DESIGN_NAME: *//p' "$cfg")
    cp "$run/final/metrics.json" "results/asic/pnr/${d}_metrics.json"
    if command -v sak-run-summary.py >/dev/null 2>&1; then
        sak-run-summary.py --json "$run" > "results/asic/pnr/${d}_run_summary.json" 2>> "$log" || true
    fi
    echo "=== $d: post-layout check and power ($(date)) ===" | tee -a "$log"
    python3 scripts/asic/post_layout.py --design "$d" 2>&1 | tee -a "$log"
    [ "${PIPESTATUS[0]}" -eq 0 ] || status=1
    if command -v klayout >/dev/null 2>&1 && [ -f "$run/final/gds/$top.gds" ]; then   # picture only; never fatal
        klayout -b -r hw/asic/pnr/render_layout.py -rd gds="$run/final/gds/$top.gds" \
            -rd png="results/asic/pnr/$d.png" -rd lyp="$PDK_ROOT/$PDK/libs.tech/klayout/tech/$PDK.lyp" \
            >> "$log" 2>&1 || echo "(layout picture skipped, see $log)"
    fi
    echo "=== $d: done ($(date)) ===" | tee -a "$log"
done
echo "Finished with status $status. Results in results/asic/pnr/, logs in hw/asic/pnr/logs/."
exit $status
