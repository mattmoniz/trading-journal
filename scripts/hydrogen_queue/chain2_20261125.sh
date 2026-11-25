#!/usr/bin/env bash
# Second laundry chain 2026-11-25 (user: "Can gemini handle any of those things"): sequential, branches only, Claude audits Sunday.
cd /home/mmoniz/trading-journal || exit 1
Q=scripts/hydrogen_queue; LOG=scratch/hydrogen_queue_reports/chain2.log
say(){ echo "$(date '+%F %T') $*" | tee -a "$LOG"; }
say "chain2 start"
timeout 9000 "$Q/run_job.sh" "$Q/job_J98_switch_to_S2.md" 145m; say "J98 exit=$?"
timeout 5400 "$Q/run_job.sh" "$Q/job_J99_rebase_J92.md" 85m; say "J99 exit=$?"
timeout 6600 "$Q/run_job.sh" "$Q/job_J100_record_gaps.md" 105m; say "J100 exit=$?"
timeout 4200 "$Q/run_job.sh" "$Q/job_J101_stale_feed_alert.md" 65m; say "J101 exit=$?"
timeout 7800 "$Q/run_job.sh" "$Q/job_J102_stop_tests.md" 125m; say "J102 exit=$?"
say "chain2 done"
