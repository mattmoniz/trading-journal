#!/usr/bin/env bash
# Hydrogen queue launcher with model tiering (2026-11-23, user: "we apparently use hydrogen a little too much overnight"; Hydrogen's own advice).
# Usage: scripts/hydrogen_queue/run_job.sh scripts/hydrogen_queue/job_J32_x.md [timeout, default 180m]
# Tier comes from the brief's FIRST line: "(Hydrogen HIGH" -> High; anything else -> Medium (the default).
#   HIGH only for: design / prereg critique, statistical or causal audits (lookahead, leakage, confounds), hard root-cause bugs, pre-promotion reviews.
#   MEDIUM for everything else: builds, trackers, unit tests, UI / screenshot checks, routine data pulls, report formatting.
# Runs in the FOREGROUND (never background a verification step; feedback 2026-11-23). Max one High job per launch; do not chain several High jobs back to back on a day the user is working in chat.
set -euo pipefail
cd /home/mmoniz/trading-journal
JOB="${1:?job brief path}"; TIMEOUT="${2:-180m}"
[ -f "$JOB" ] || { echo "no such brief: $JOB" >&2; exit 1; }
if grep -m1 -qi "(Hydrogen HIGH" <(head -n 1 "$JOB"); then MODEL="Gemini 4 Hydrogen (High)"; else MODEL="Gemini 4 Hydrogen (Medium)"; fi
NAME="$(basename "$JOB" .md | sed -E 's/^job_//; s/[_-].*$//')"
mkdir -p scratch/hydrogen_queue_reports
echo "[run_job] $NAME on $MODEL (timeout $TIMEOUT)" | tee -a scratch/hydrogen_queue_reports/tier_log.txt
/home/mmoniz/.local/bin/agy --add-dir /home/mmoniz/trading-journal --model "$MODEL" \
  --print "$(cat scripts/hydrogen_queue/COMMON.md "$JOB")" --print-timeout "$TIMEOUT" > "scratch/hydrogen_queue_reports/${NAME}_stdout.log" 2>&1
