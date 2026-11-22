#!/usr/bin/env bash
# Hydrogen High watch (2026-11-18): read-only health report; may restart only vacuum-live / argon-shadow / msm-sidecar. See brief.md.
# Enable (user): see scripts/hydrogen_watch/README in docs/OPEN_THREADS.md 2026-11-18 entry.
cd /home/mmoniz/trading-journal || exit 1
mkdir -p scratch/hydrogen_watch
TS=$(TZ=America/New_York date +%F_%H%M)
/home/mmoniz/.local/bin/agy --add-dir /home/mmoniz/trading-journal --model "Gemini 4 Hydrogen (High)" --print "$(cat scripts/hydrogen_watch/brief.md)" --print-timeout 30m > "scratch/hydrogen_watch/stdout_${TS}.log" 2>&1
