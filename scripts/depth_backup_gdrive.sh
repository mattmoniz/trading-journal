#!/bin/bash
# Nightly archive of Sierra market-depth (.depth) files, tick history (.scid) and a weekly DB dump to Google Drive (user request 2026-11-17: keep the full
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
# 2026-11-25 (user: "backup historical data and depth data to google drive"): tick history (.scid) and a weekly database dump.
# .scid files are APPEND-ONLY and the active contract keeps growing, so no --immutable here: a grown file replaces its older copy
# (nothing is lost; rclone copy still never deletes on Drive). --min-age 30m skips the file Sierra is writing right now.
for pair in "main:/mnt/c/SierraChart/Data" "dtc:/mnt/c/SierraChart-DTC/Data"; do
  name=${pair%%:*}; src=${pair#*:}; dst="$REMOTE/ticks_$name"
  [ -d "$src" ] || continue
  "$RCLONE" copy "$src" "$dst" --include '*.scid' --include '*.dly' --max-depth 1 --min-age 30m --transfers 2 --checkers 4 \
      --log-file "$LOG" --log-level INFO --stats 10m --stats-one-line "${DRY[@]}"; rc=$?
  echo "[$(date +%T)] copy ticks $name rc=$rc" >> "$LOG"; [ $rc -ne 0 ] && fail=1
done
# Weekly (Sunday) compressed pg_dump of the trading database (~3.8 GB raw), kept 8 weeks locally; Drive keeps every one.
if [ "$(date +%u)" = "7" ] || [ "${FORCE_DB_DUMP:-}" = "1" ]; then
  set -a; . /home/mmoniz/trading-journal/.env; set +a
  DUMP="$LOGDIR/db/trading_journal_$(date +%F).dump"; mkdir -p "$LOGDIR/db"
  if [ ${#DRY[@]} -eq 0 ]; then
    PGPASSWORD="$DB_PASSWORD" pg_dump -h "${DB_HOST:-localhost}" -U "$DB_USER" -d "$DB_NAME" -Fc -Z 6 -f "$DUMP"; rc=$?
    echo "[$(date +%T)] pg_dump rc=$rc $(du -h "$DUMP" 2>/dev/null | cut -f1)" >> "$LOG"; [ $rc -ne 0 ] && fail=1
    ls -1t "$LOGDIR"/db/*.dump 2>/dev/null | tail -n +9 | xargs -r rm -f
  fi
  "$RCLONE" copy "$LOGDIR/db" "$REMOTE/db" --include '*.dump' --immutable --log-file "$LOG" --log-level INFO "${DRY[@]}"; rc=$?
  echo "[$(date +%T)] copy db rc=$rc" >> "$LOG"; [ $rc -ne 0 ] && fail=1
fi
echo "[$(date +%T)] DONE fail=$fail" >> "$LOG"; exit $fail
