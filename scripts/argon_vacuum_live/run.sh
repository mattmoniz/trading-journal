#!/usr/bin/env bash
# Start/stop/status for the Argon live SHADOW detector (docs/ARGON_VACUUM_LIVE_SHADOW_DESIGN_20261108.md). Shadow only: places no orders. Single instance via flock in shadow.py.
# Usage: scripts/argon_vacuum_live/run.sh start|stop|status
cd "$(dirname "$0")/../.." || exit 1
LOG=scratch/argon_vacuum_live/shadow.log; mkdir -p scratch/argon_vacuum_live
# 2026-11-18: managed by the systemd user service argon-shadow.service (Restart=on-failure, enabled at login) after both detectors died silently on
# 2026-11-16 ~23:10 ET; this wrapper now delegates to systemctl so a manual start can never create a second instance.
case "$1" in
  start) systemctl --user start argon-shadow.service && sleep 2 && systemctl --user is-active argon-shadow.service ;;
  stop)  systemctl --user stop argon-shadow.service && echo stopped ;;
  status) systemctl --user is-active argon-shadow.service; curl -s -m 3 localhost:8905/health | head -c 700; echo ;;
  *) echo "usage: $0 start|stop|status"; exit 2 ;;
esac
