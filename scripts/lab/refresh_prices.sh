#!/usr/bin/env bash
# Research Lab nightly price refresh (design v2 P3, 2026-12-04). Runs before scripts/lab/build_store.py in run_daily_calibration.sh:
#   1. scripts/quant/roll_full.py --keep-stitched  full-history causal roll (2010-today), keeps stitched minutes for the value-area build (~45 s, ~2.2 GB peak)
#   2. scripts/quant/panel.py --build              the one multi-market panel (prices / IV / COT) the store reads (~35 s)
#   3. scripts/lab/build_va4h.py                   4-hour value area / POC for NQ + ES via the app's own computeProfile (~30 s, ~1.4 GB peak)
# Each step runs under scripts/msm/guard.sh with a 1500 MB free-memory floor (cv-136) and one at a time. A failed step stops the chain, so the
# store is rebuilt from yesterday's panel rather than from a half-written one. Outcome-blind: prices, volumes and contract names only.
set -u
cd "$(dirname "$0")/../.." || exit 1
PY=scratch/.venv/bin/python
GUARD="scripts/msm/guard.sh 1500"
step() { echo "[lab refresh $(date +%H:%M:%S)] $*"; $GUARD "$@" || { rc=$?; echo "[lab refresh] FAILED ($rc): $*" >&2; exit "$rc"; }; }
step "$PY" -I scripts/quant/roll_full.py --keep-stitched
step "$PY" -I scripts/quant/panel.py --build
step "$PY" scripts/lab/build_va4h.py
echo "[lab refresh $(date +%H:%M:%S)] done"
