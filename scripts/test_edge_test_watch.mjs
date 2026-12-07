#!/usr/bin/env node
// Checks for server/services/edgeTestWatch.js (register row 367): the pure 'start a pass now?' rule and one tick with the child stubbed (no Python is started, nothing is written).
import assert from 'assert';
import { EDGE_TEST_WATCH, shouldRun, runEdgeTestWatchOnce } from '../server/services/edgeTestWatch.js';
let n = 0; const ok = (c, m) => { assert.ok(c, m); n += 1; };
const clock = (dow, h, m, s) => ({ date: '2026-12-07', dow, sec: h * 3600 + m * 60 + s });
const base = { lastMinute: null, running: false, enabled: true };
ok(shouldRun({ ...base, clock: clock(1, 9, 31, 20) }), 'Monday 09:31:20 runs');
ok(!shouldRun({ ...base, clock: clock(1, 9, 30, 40) }), '09:30 is before the first complete cash bar');
ok(!shouldRun({ ...base, clock: clock(1, 9, 31, 5) }), 'too early in the minute: the bar may not be in the feed yet');
ok(shouldRun({ ...base, clock: clock(1, 16, 2, 30) }) && !shouldRun({ ...base, clock: clock(1, 16, 3, 30) }), 'the last pass is 16:02');
ok(!shouldRun({ ...base, clock: clock(6, 11, 0, 30) }) && !shouldRun({ ...base, clock: clock(0, 11, 0, 30) }), 'no weekend pass');
ok(!shouldRun({ ...base, clock: clock(1, 11, 0, 30), lastMinute: `2026-12-07 ${11 * 60}` }), 'once a minute');
ok(!shouldRun({ ...base, clock: clock(1, 11, 0, 30), running: true }), 'never two children at once');
ok(!shouldRun({ ...base, clock: clock(1, 11, 0, 30), enabled: false }), 'the switch turns it off');
// one tick, the child stubbed: a pass starts once in a minute, a failure is recorded and frees the lock, low memory skips the pass
const at = (h, m, s) => new Date(`2026-12-07T${String(h + 5).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}Z`);   // December: New York = UTC-5
const st = { running: false, lastMinute: null, lastOkAt: null, lastError: null, runs: 0, failures: 0, skippedLowMemory: 0 }; const calls = [];
const exec = (cmd, args, opts, cb) => { calls.push({ cmd, args, opts, cb }); };
ok(runEdgeTestWatchOnce({ now: at(11, 0, 20), exec, free: () => 5000, st }) === 'STARTED' && st.running && calls.length === 1, 'a pass starts');
ok(calls[0].args.includes('log') && calls[0].args.includes('scripts/edge_plan/edge_test_watch.py') && calls[0].opts.timeout === EDGE_TEST_WATCH.timeoutMs && calls[0].opts.killSignal === 'SIGKILL', 'the log stage, with a hard timeout');
ok(runEdgeTestWatchOnce({ now: at(11, 0, 40), exec, free: () => 5000, st }) === 'SKIP' && calls.length === 1, 'not twice in the same minute');
ok(runEdgeTestWatchOnce({ now: at(11, 1, 20), exec, free: () => 5000, st }) === 'SKIP', 'not while the child is still running');
calls[0].cb(new Error('boom'), '', 'Traceback\nAssertionError: x'); ok(!st.running && st.failures === 1 && /AssertionError: x/.test(st.lastError), 'a failure is recorded and frees the lock');
ok(runEdgeTestWatchOnce({ now: at(11, 1, 30), exec, free: () => 5000, st }) === 'STARTED' && calls.length === 2, 'the next minute runs again');
calls[1].cb(null, 'pass', ''); ok(!st.running && st.lastOkAt, 'a clean pass is recorded');
ok(runEdgeTestWatchOnce({ now: at(11, 2, 30), exec, free: () => 200, st }) === 'LOW_MEMORY' && calls.length === 2 && st.skippedLowMemory === 1, 'low memory skips the pass');
console.log(`${n} edge-test-watch checks pass`); process.exit(0);
