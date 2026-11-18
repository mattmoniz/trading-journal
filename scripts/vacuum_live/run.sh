#!/usr/bin/env bash
# Start/stop/status for the LIVE detector of the user's original expansion rule (scripts/vacuum_live/shadow.py). Shadow only: places no orders. Single instance (flock in shadow.py). Usage: run.sh start|stop|status
cd "$(dirname "$0")/../.." || exit 1
LOG=scratch/vacuum_live/shadow.log; mkdir -p scratch/vacuum_live; PAT='^\./venv/bin/python3 -I scripts/vacuum_live/shadow\.py'
# 2026-11-18: managed by the systemd user service vacuum-live.service (Restart=on-failure, enabled at login) after both detectors died silently on
# 2026-11-16 ~23:10 ET; this wrapper now delegates to systemctl so a manual start can never create a second instance.
case "$1" in
  start) systemctl --user start vacuum-live.service && sleep 2 && systemctl --user is-active vacuum-live.service ;;
  stop)  systemctl --user stop vacuum-live.service && echo stopped ;;
  status) systemctl --user is-active vacuum-live.service; curl -s -m 3 localhost:8906/health | head -c 700; echo ;;
  *) echo "usage: $0 start|stop|status"; exit 2 ;;
esac
