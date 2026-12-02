#!/usr/bin/env bash
# ms1 kit, on the KV260: load ../out/ms1.bit with PYNQ and run the impairment-emulator self-test against the golden
# vectors. Usage (in this folder on the board): bash run_selftest.sh   (asks for the password once: the FPGA needs root)
# Console copy: results/console_<UTC time>.txt; result file: results/selftest_pynq_<UTC time>.json.
set -uo pipefail
if [ "$(id -u)" -ne 0 ]; then exec sudo -E bash "$0" "$@"; fi
cd "$(dirname "$0")"
[ -f /etc/profile.d/pynq_venv.sh ] && source /etc/profile.d/pynq_venv.sh
python3 -c "import pynq" 2>/dev/null || { echo "PYNQ not found: install Kria-PYNQ first (FCCM guide, step B7)"; exit 1; }
[ -f ../out/ms1.bit ] && [ -f ../out/ms1.hwh ] || { echo "../out/ms1.bit and ../out/ms1.hwh are missing (guide part C)"; exit 1; }
mkdir -p results
LOG="results/console_$(date -u +%Y%m%d-%H%M%S).txt"
python3 ms_impair_kv260.py selftest "$@" 2>&1 | tee "$LOG"
rc=${PIPESTATUS[0]}
chown -R "${SUDO_USER:-root}" results 2>/dev/null || true
exit "$rc"
