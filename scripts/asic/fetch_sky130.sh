#!/usr/bin/env bash
# Fetch the SKY130 HD standard-cell files used by the ASIC estimate into hw/asic/sky130/pdk/ (not committed).
#  1. Synthesis files: The-OpenROAD-Project/OpenROAD-flow-scripts, flow/platforms/sky130hd, pinned commit (30 Nov 2026):
#     the tt 25 C 1.80 V liberty file, the LEF files and setRC.tcl.
#  2. Corner liberty files (decision P23): the open_pdks build that IIC-OSIC-TOOLS 2026.11 ships, from the ciel
#     release sky130-1689ac3f2dc763876eaf967227c7dfe831b031ae (fossi-foundation/ciel-releases):
#     tt 25/100 C 1.80 V, ss -40/100 C 1.60 V, ff -40/100 C 1.95 V, into pdk/corners/. Needs zstd (about 130 MB download).
# Usage: scripts/asic/fetch_sky130.sh [--no-corners]
set -euo pipefail
COMMIT=58710a4b342a6f8b3e4b1a87b51def0e2121bcc6
CIEL=sky130-1689ac3f2dc763876eaf967227c7dfe831b031ae
CORNERS="tt_025C_1v80 tt_100C_1v80 ss_n40C_1v60 ss_100C_1v60 ff_n40C_1v95 ff_100C_1v95"
REPO=$(git rev-parse --show-toplevel)
DST="$REPO/hw/asic/sky130/pdk"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

git clone -q --filter=blob:none --sparse https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts "$TMP/orfs"
git -C "$TMP/orfs" checkout -q "$COMMIT"
git -C "$TMP/orfs" sparse-checkout set flow/platforms/sky130hd
mkdir -p "$DST"
cp "$TMP/orfs/flow/platforms/sky130hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib" "$DST/"
cp -r "$TMP/orfs/flow/platforms/sky130hd/lef" "$DST/"
cp "$TMP/orfs/flow/platforms/sky130hd/setRC.tcl" "$DST/"
echo "$COMMIT" > "$DST/ORFS_COMMIT"
echo "SKY130 HD synthesis files in $DST (OpenROAD-flow-scripts $COMMIT)"

if [ "${1:-}" = "--no-corners" ]; then exit 0; fi
command -v zstd >/dev/null || { echo "zstd is needed for the corner files (apt-get install zstd)"; exit 1; }
curl -sSfL -o "$TMP/hd.tar.zst" \
    "https://github.com/fossi-foundation/ciel-releases/releases/download/$CIEL/sky130_fd_sc_hd.tar.zst"
members=()
for c in $CORNERS; do members+=("sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__$c.lib"); done
tar --zstd -xf "$TMP/hd.tar.zst" -C "$TMP" "${members[@]}"
mkdir -p "$DST/corners"
for c in $CORNERS; do cp "$TMP/sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__$c.lib" "$DST/corners/"; done
echo "ciel/volare $CIEL (the open_pdks version of IIC-OSIC-TOOLS, Nov 2026)" > "$DST/corners/SOURCE"
echo "SKY130 HD corner liberty files in $DST/corners ($CIEL)"
