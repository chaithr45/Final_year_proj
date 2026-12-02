#!/usr/bin/env bash
# Fetch the SKY130 HD standard-cell files used by the ASIC estimate into hw/asic/sky130/pdk/ (not committed).
# Source: The-OpenROAD-Project/OpenROAD-flow-scripts, flow/platforms/sky130hd, pinned commit below (30 Nov 2026).
set -euo pipefail
COMMIT=58710a4b342a6f8b3e4b1a87b51def0e2121bcc6
REPO=$(git rev-parse --show-toplevel)
DST="$REPO/hw/asic/sky130/pdk"
TMP=$(mktemp -d)
git clone -q --filter=blob:none --sparse https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts "$TMP/orfs"
git -C "$TMP/orfs" checkout -q "$COMMIT"
git -C "$TMP/orfs" sparse-checkout set flow/platforms/sky130hd
mkdir -p "$DST"
cp "$TMP/orfs/flow/platforms/sky130hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib" "$DST/"
cp -r "$TMP/orfs/flow/platforms/sky130hd/lef" "$DST/"
cp "$TMP/orfs/flow/platforms/sky130hd/setRC.tcl" "$DST/"
echo "$COMMIT" > "$DST/ORFS_COMMIT"
echo "SKY130 HD files in $DST (OpenROAD-flow-scripts $COMMIT)"
