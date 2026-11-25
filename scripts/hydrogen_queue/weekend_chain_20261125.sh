#!/usr/bin/env bash
# Laundry-list chain while Claude is away (2026-11-25 -> Sun 11-29 14:00 ET review). Sequential, never parallel (Gemini quota).
# Build/review/investigate jobs never merge, deploy or restart; Claude audits everything Sunday.
cd /home/mmoniz/trading-journal || exit 1
R=scratch/hydrogen_queue_reports; Q=scripts/hydrogen_queue; LOG=$R/weekend_chain.log
say(){ echo "$(date '+%F %T') $*" | tee -a "$LOG"; }
say "chain start"
# 1. wait for J89 (already running separately) to write its report, max 4h
for i in $(seq 1 240); do [ -s "$R/J89.md" ] && break; sleep 60; done
sleep 120
say "J89 report present: $( [ -s $R/J89.md ] && echo yes || echo NO)"
timeout 6000 "$Q/run_job.sh" "$Q/job_J90_review_J89_switch.md" 95m; say "J90 exit=$?"
timeout 4200 "$Q/run_job.sh" "$Q/job_J92_models_tab_switch_reasons.md" 65m; say "J92 exit=$?"
timeout 4200 "$Q/run_job.sh" "$Q/job_J93_stale_feed_and_record_gaps.md" 65m; say "J93 exit=$?"
# 2. nightly watch at ~21:45 ET each evening through Sat 11-28
for d in 2026-11-25 2026-11-26 2026-11-27 2026-11-28; do
  target=$(date -d "$d 21:45" +%s); now=$(date +%s)
  [ "$now" -gt $((target + 7200)) ] && { say "watch $d skipped (late)"; continue; }
  [ "$now" -lt "$target" ] && sleep $((target - now))
  timeout 1800 "$Q/run_job.sh" "$Q/job_J91_nightly_watch.md" 25m; say "J91 watch $d exit=$?"
done
say "chain done"
