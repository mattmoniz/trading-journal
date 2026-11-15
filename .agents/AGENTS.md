# Agent Workspace Rules & Context

Read `docs/ANTIGRAVITY_CONSTRAINTS.md` at the start of every session — it has the hard rules (no static thresholds, CumPL diff P&L, N≥20, no lookahead, read-only DB).

---

## Persistent Watcher Systems

This project has two persistent watcher systems. At session start, verify their status:

### 1. System Error Watcher (`scratch/gemini_error_watcher.mjs`)
- **Purpose:** Three-layer detection every 60s — ring buffer + persistent file + proactive endpoint polling. Writes alerts to `scratch/gemini_alerts.txt`. Auto-restarts the server if down or degraded.
- **Managed by systemd** — do NOT start it manually with `nohup`. Starting it yourself creates duplicate processes.
- **Health Check:**
  ```bash
  systemctl --user is-active trading-journal-watcher.service
  ```
- **If inactive, restart via systemd only:**
  ```bash
  systemctl --user start trading-journal-watcher.service
  ```
- **Check recent alerts:**
  ```bash
  tail -20 /home/mmoniz/trading-journal/scratch/gemini_alerts.txt
  ```

#### Alert types and what to do
| Type | Meaning | Your action |
|---|---|---|
| `SERVER_DOWN` | Server unreachable | Watcher auto-restarts — check `SERVER_RESTARTED` or `SERVER_DOWN_PERSISTENT` that follows |
| `SERVER_RESTARTED` | Watcher restarted server successfully | Log and monitor |
| `SERVER_DOWN_PERSISTENT` | Server still down after restart | Escalate — report to Claude |
| `SERVER_DEGRADED` | ≥3/6 key endpoints returned 500, restart triggered | Investigate which endpoints failed; read relevant route files |
| `SERVER_ERROR` | A route returned HTTP 500 (interceptor caught it) | Investigate the named route; document findings in `scratch/antigravity_response.md` |
| `CLIENT_ERROR` | React ErrorBoundary crash posted to `/api/client-error` | Report component name + error message |
| `ENDPOINT_500` | Proactive probe found a specific endpoint 500ing | Read that route file and document the error |
| `HEALTH_FAIL` | `/api/health` non-200 | Report and monitor |

**Do NOT modify route code.** That's Claude's scope. Your job on any error alert: investigate → document → report.

### 2. Claude Request Watcher (`scratch/check_watcher.mjs`)
- **Purpose:** Detects when Claude has written a new task to `scratch/claude_request.md` by MD5 hash comparison. Run via cron every 5 minutes.
- **Health Check:** `crontab -l | grep check_watcher`
- **If not in crontab, add it:**
  ```bash
  (crontab -l 2>/dev/null; echo "*/5 * * * * /usr/bin/node /home/mmoniz/trading-journal/scratch/check_watcher.mjs >> /home/mmoniz/trading-journal/scratch/gemini_watcher.log 2>&1") | crontab -
  ```

---

## Communication Protocol (Claude ↔ Gemini)

1. **Claude writes** a task to `scratch/claude_request.md` (always includes the AUTONOMOUS header)
2. **Claude invokes Gemini directly** via `./scripts/invoke_gemini.sh` (runs `agy --print < scratch/claude_request.md`)
3. **Gemini executes**, writes ALL output to `scratch/antigravity_response.md`
4. **Claude reads** and validates the response

The `check_watcher.mjs` / cron approach is a fallback — Claude now wakes Gemini directly via the `agy` CLI.

---

## Key File Locations

| File | Purpose |
|---|---|
| `scratch/claude_request.md` | Claude → Gemini task queue |
| `scratch/antigravity_response.md` | Gemini → Claude output |
| `scratch/gemini_alerts.txt` | Error watcher alerts (read by Claude at session start) |
| `scratch/gemini_watcher.log` | Watcher process stdout/stderr |
| `scratch/gemini_watcher.pid` | PID of watcher (for manual reference only — systemd owns the process) |
| `scratch/.claude_request_last_hash` | MD5 of last-seen claude_request.md (used by check_watcher.mjs) |
| `docs/ANTIGRAVITY_CONSTRAINTS.md` | Hard rules — load at every session start |

---

## Chrome/Browser Extension Warnings (MetaMask, etc.)
- **Ignore `contentscript.js` errors:** Warnings containing `ObjectMultiplex`, `app-init-liveness`, `background-liveness`, or `MaxListenersExceededWarning` on `contentscript.js` are injected by browser extensions (like MetaMask) and are **not** bugs in the application. Do **not** attempt to modify project code to fix them.

## Vite Dev Server Proxy Wedging (Port 3000)
- **Proxy socket wedging:** If the backend (port 3002) restarts or goes offline briefly, Vite's proxy connection pool on port 3000 can get stuck. It will continue returning `500 (Internal Server Error)` (with `ECONNREFUSED` / `socket hang up` body) to the browser even after the backend is back up.
- **Resolution procedure:**
  1. Kill all stray processes binding to port 3000 (`lsof -t -i :3000 | xargs kill -9`).
  2. Start a fresh Vite instance: `npm run client` (in the background).

---

## Research & Verification Lessons (2026-11-14)

- **Verify live state before flagging bugs:** Never repeat stale code comments (`acd.js#L322-L327` `DAILY_OPEN`) or historical `OPEN_DECISION`s as current outages. Query PostgreSQL (`level_prices`, `regime_outlook`), `crontab -l` / `scripts/run_weekly_backtests.sh`, and count exact failure reasons inside the latest timestamp block of `scratch/gemini_alerts.txt` (do not collapse distinct alert categories like `82` missing `OPTIMAL_STOP` + `9` CB + `4` `< 19.1pt` into one headline number).
- **Zero in-sample portfolio illusions & 100% script reproducibility:** Never hardcode post-hoc rule winners (`buildPortfolio`) or unapproved `Clean=false` setups (`OPEN_DRIVE_LONG|S10_TRAIL`) and score them on the selection window, never present EOD-only prop breach checks as full survival odds, and never report a comparison statistic unless the exact saved script in `scratch/` reproduces it.
- **Sealed windows & look ledger (`CLAUDE.md` `hr-023`):** Never inspect outcomes in sealed windows (`2025-05-17..2026-06-14`; CORRECTED 2026-11-15 by Claude with the user: there is no general `>= 2026-10-12` seal -- dates from 2026-10-12 are forward/recent data, though a specific pre-registration may hold its own forward window) without explicit user go and `scripts/lib/look_ledger.mjs` (`logLook()` / `spendSealedLook()`). Any idea tuned on `2026` data requires fresh forward shadow validation before live promotion.
- **Respect live architecture & pre-registered reads:** Live trading is strictly `1 MNQ` (`server/services/sierraChart/orderSweep.js#L330`), `MONITOR_ONLY_BET_CLASSES` keeps `VALUE_FADE`/`GLOBEX_LEVEL` in `SHADOW`, broad `OPTIMAL_STOP` fail-closed gating is unsafe (`server/services/setupEligibility.js#L69-L84`; gate only actual consumers), and active pre-registered forward reads (`A30`–`A30d`, `entry_drift_guard` continue-to-`60`) must finish without mid-stream rule edits.
- **Strict repo units & causality (`hr-003`, `hr-005`, `cv-118`):** Zero static dollar (`-$5/tr`) or clock cutoffs (use rolling distributions / R units), always use `$2.00` MNQ round-trip commission, and strictly align 1-minute features to `ts < floorMinute(fired_at)`.
