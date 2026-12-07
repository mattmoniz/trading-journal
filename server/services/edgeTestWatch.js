// Live watch flag (register row 367; docs/TPO_VALUE_EDGE_PREREG_20261207.md section 13). LOG ONLY: there is no order path here, and nothing here or downstream decides anything.
// Each minute of the cash session it runs `scripts/edge_plan/edge_test_watch.py log`, which lists every numbered test of the day's known edges through register row 366's
// own research functions (hr-022), stores them (edge_test_log / edge_test_days, a row frozen at its first insert) and merges the card into public/learning_monitor.json
// (key edgeTests; the monitor summary re-reads that file on every request, so the Models tab needs no new route and no new tunnel path).
// One child at a time; a hung child is killed at timeoutMs; a failure is logged here and shown on the card by the script (state ERROR). Nothing is thrown into the server.
// Switch off: EDGE_TEST_WATCH.enabled = false and a flat restart.
import { execFile } from 'child_process';
import { readFileSync } from 'fs';
import { fileURLToPath } from 'url';
import { etClock } from './openHalfHourOrders.js';

// afterSec: the app's bar feed shows a minute 5 to 10 seconds after it ends (measured 2026-12-07, docs/BREAK_RUN_SIM1_DESIGN_20261205.md section 11).
export const EDGE_TEST_WATCH = { enabled: true, tickMs: 5000, afterSec: 14, startMin: 571, endMin: 962, timeoutMs: 50000, minFreeMb: 1000 };
const REPO = fileURLToPath(new URL('../..', import.meta.url));
const CMD = ['scratch/.venv/bin/python', ['-I', '-W', 'ignore', 'scripts/edge_plan/edge_test_watch.py', 'log']];
const state = { running: false, lastMinute: null, lastOkAt: null, lastError: null, runs: 0, failures: 0, skippedLowMemory: 0 };

/** Pure: start a pass now? Weekdays, inside the cash session (two more minutes for the last bar), once a minute, a few seconds after that minute's bar can be in the feed. */
export function shouldRun({ clock, lastMinute, running, enabled }, cfg = EDGE_TEST_WATCH) {
  if (!enabled || running || clock.dow === 0 || clock.dow === 6) return false;
  const min = Math.floor(clock.sec / 60);
  return min >= cfg.startMin && min <= cfg.endMin && clock.sec % 60 >= cfg.afterSec && `${clock.date} ${min}` !== lastMinute;
}

function freeMb() {
  try { return Math.floor(Number(/MemAvailable:\s+(\d+)/.exec(readFileSync('/proc/meminfo', 'utf8'))[1]) / 1024); } catch { return Infinity; }
}

/** One tick. deps are injectable for scripts/test_edge_test_watch.mjs (exec stubbed, no Python is started there). Returns what it did. */
export function runEdgeTestWatchOnce(deps = {}) {
  const cfg = EDGE_TEST_WATCH, { now = new Date(), exec = execFile, free = freeMb, st = state } = deps, clock = etClock(now);
  if (!shouldRun({ clock, lastMinute: st.lastMinute, running: st.running, enabled: cfg.enabled }, cfg)) return 'SKIP';
  st.lastMinute = `${clock.date} ${Math.floor(clock.sec / 60)}`;
  if (free() < cfg.minFreeMb) { st.skippedLowMemory += 1; console.warn(`[edgeTestWatch] pass skipped: under ${cfg.minFreeMb} MB of memory available`); return 'LOW_MEMORY'; }
  st.running = true; st.runs += 1;
  exec(CMD[0], CMD[1], { cwd: REPO, timeout: cfg.timeoutMs, killSignal: 'SIGKILL', maxBuffer: 1024 * 1024 }, (err, _stdout, stderr) => {
    st.running = false;
    if (err) { st.failures += 1; st.lastError = `${new Date().toISOString()} ${String(stderr || err.message).trim().split('\n').pop().slice(0, 300)}`; console.error('[edgeTestWatch] pass failed:', st.lastError); }
    else st.lastOkAt = new Date().toISOString();
  });
  return 'STARTED';
}

export function getEdgeTestWatchStatus() { return { enabled: EDGE_TEST_WATCH.enabled, ...state }; }

export function startEdgeTestWatch() {
  const t = setInterval(() => { try { runEdgeTestWatchOnce(); } catch (err) { console.error('[edgeTestWatch] tick failed:', err.message); } }, EDGE_TEST_WATCH.tickMs);
  if (t.unref) t.unref();
  console.log(`[edgeTestWatch] started (one pass a minute 09:31-16:02 ET on weekdays; log only, no orders; enabled=${EDGE_TEST_WATCH.enabled})`);
}
