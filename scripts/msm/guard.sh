#!/usr/bin/env bash
# Memory watchdog for heavy msm jobs (2026-11-17, after an 8-worker feature build exhausted WSL's ~7 GB and took the server down).
# Usage: scripts/msm/guard.sh <min_available_MB> <command...>   runs the command in its own process group; kills the whole group if MemAvailable falls below the floor.
floor=$1; shift
setsid "$@" &
pid=$!
while kill -0 $pid 2>/dev/null; do
  avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
  if [ "$avail" -lt "$floor" ]; then echo "GUARD: MemAvailable ${avail} MB < ${floor} MB, killing job group $pid" >&2; kill -TERM -- -$pid; sleep 3; kill -KILL -- -$pid 2>/dev/null; exit 99; fi
  sleep 2
done
wait $pid
