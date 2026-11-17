#!/bin/bash
# Nightly archive of Sierra market-depth (.depth) files to Google Drive (user request 2026-11-17: keep the full
# order-book history; the Dec 2024 - Aug 2026 set was lost with no copy).
#   - rclone COPY only (never sync, never deletes on Drive); --immutable: an archived file is never overwritten,
#     so a local file that later shrinks or gets rewritten raises an error instead of replacing the good copy.
#   - --min-age 30m skips the file Sierra is still writing (.depth files are UTC-date files that close 18:59/19:59 ET).
#   - check: every local file present on Drive with the same size (cheap), plus an MD5 check of files from the last 3 days.
# Remote: `gdrive:` set up once by the user with `rclone config` (Claude never handles the credentials).
# Usage: scripts/depth_backup_gdrive.sh [--dry-run]
set -u
RCLONE=${RCLONE:-$HOME/.local/bin/rclone}; REMOTE=${DEPTH_BACKUP_REMOTE:-gdrive:SierraDepthArchive}
LOGDIR=/home/mmoniz/trading-journal/scratch/depth_backup; mkdir -p "$LOGDIR"; LOG="$LOGDIR/$(date +%F).log"
DRY=(); [ "${1:-}" = "--dry-run" ] && DRY=(--dry-run)
exec 9>"$LOGDIR/.lock"; flock -n 9 || { echo "[$(date +%T)] another backup is running" >> "$LOG"; exit 0; }
"$RCLONE" listremotes | grep -qx "${REMOTE%%:*}:" || { echo "[$(date +%T)] FAIL remote ${REMOTE%%:*}: not configured (user runs rclone config)" >> "$LOG"; exit 2; }
fail=0
for pair in "main:/mnt/c/SierraChart/Data/MarketDepthData" "dtc:/mnt/c/SierraChart-DTC/Data/MarketDepthData"; do
  name=${pair%%:*}; src=${pair#*:}; dst="$REMOTE/$name"
  [ -d "$src" ] || { echo "[$(date +%T)] SKIP $name: $src missing" >> "$LOG"; continue; }
  echo "[$(date +%T)] copy $name $src -> $dst" >> "$LOG"
  "$RCLONE" copy "$src" "$dst" --include '*.depth' --min-age 30m --immutable --transfers 2 --checkers 4 \
      --log-file "$LOG" --log-level INFO --stats 10m --stats-one-line "${DRY[@]}"; rc=$?
  echo "[$(date +%T)] copy $name rc=$rc" >> "$LOG"; [ $rc -ne 0 ] && fail=1
  [ ${#DRY[@]} -gt 0 ] && continue
  "$RCLONE" check "$src" "$dst" --include '*.depth' --min-age 30m --one-way --size-only --log-file "$LOG" --log-level NOTICE; rc=$?
  echo "[$(date +%T)] check(size, all) $name rc=$rc" >> "$LOG"; [ $rc -ne 0 ] && fail=1
  "$RCLONE" check "$src" "$dst" --include '*.depth' --min-age 30m --max-age 72h --one-way --log-file "$LOG" --log-level NOTICE; rc=$?
  echo "[$(date +%T)] check(md5, last 72h) $name rc=$rc" >> "$LOG"; [ $rc -ne 0 ] && fail=1
done
echo "[$(date +%T)] DONE fail=$fail" >> "$LOG"; exit $fail
