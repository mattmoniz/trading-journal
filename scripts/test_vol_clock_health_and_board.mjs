#!/usr/bin/env node
// Unit tests for J117 health check (detectorHealth.js), blind researchBoard wiring, and migration DDL.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { classifyVolClockHeartbeat, getDetectorHealth } from '../server/services/detectorHealth.js';
import { researchBoard } from './lib/researchBoard.mjs';

// 1) Pure classifyVolClockHeartbeat checks
const missingDuring = classifyVolClockHeartbeat(null, null, { duringSession: true });
assert.equal(missingDuring.state, 'DOWN');
assert.match(missingDuring.detail, /missing/);

const staleDuring = classifyVolClockHeartbeat({ state: 'LIVE', openWatched: 1, wouldClose: 0 }, 3.5, { duringSession: true });
assert.equal(staleDuring.state, 'DOWN');
assert.match(staleDuring.detail, /3\.5 min/);

const boundaryOk = classifyVolClockHeartbeat({ state: 'LIVE', openWatched: 2, wouldClose: 1 }, 2.9, { duringSession: true });
assert.equal(boundaryOk.state, 'OK');
assert.match(boundaryOk.detail, /2 open · 1 would-close/);

const staleBars = classifyVolClockHeartbeat({ state: 'STALE', barAgeMin: 4.0 }, 0.5, { duringSession: true });
assert.equal(staleBars.state, 'WARN');

const offHoursMissing = classifyVolClockHeartbeat(null, null, { duringSession: false });
assert.equal(offHoursMissing.state, 'IDLE');

// J121 #4 regression: active error cycle -> WARN; later healthy cycle (even with recent errors <10m) -> OK (clears WARN)
const activeErr = classifyVolClockHeartbeat(
  {
    ok: false,
    state: 'ERROR',
    errors: 1,
    consecutiveErrors: 1,
    lastError: 'OperationalError: connection reset',
    lastErrorTs: '2026-11-27T10:14:00-05:00',
  },
  0.2,
  { duringSession: true },
);
assert.equal(activeErr.state, 'WARN');
assert.match(activeErr.detail, /errors 1.*10:14:00.*OperationalError/);

const recoveredHealthy = classifyVolClockHeartbeat(
  {
    ok: true,
    state: 'LIVE',
    openWatched: 1,
    wouldClose: 0,
    errors: 1,
    consecutiveErrors: 0,
    lastError: 'OperationalError: connection reset',
    lastErrorTs: '2026-11-27T10:14:00-05:00',
  },
  0.2,
  { duringSession: true },
);
assert.equal(recoveredHealthy.state, 'OK');
assert.match(recoveredHealthy.detail, /1 open.*1 err \(10m\)/);

// 2) getDetectorHealth integration with temporary rootDir during active RTH session (2026-11-27 10:15 ET)
const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'vc-health-'));
try {
  const activeMs = Date.parse('2026-11-27T15:15:00Z'); // 10:15 ET Friday (non-holiday)
  const hMissing = await getDetectorHealth({ nowMs: activeMs, rootDir: tmpRoot });
  const vcMiss = hMissing.items.find((i) => i.key === 'volClock');
  assert.equal(vcMiss.state, 'DOWN');
  assert.ok(hMissing.down >= 1);

  fs.mkdirSync(path.join(tmpRoot, 'scratch', 'vol_clock_live'), { recursive: true });
  fs.writeFileSync(
    path.join(tmpRoot, 'scratch', 'vol_clock_live', 'heartbeat.json'),
    JSON.stringify({ ok: true, state: 'LIVE', epochMs: activeMs - 45_000, openWatched: 1, wouldClose: 2 }),
  );
  const hFresh = await getDetectorHealth({ nowMs: activeMs, rootDir: tmpRoot });
  const vcFresh = hFresh.items.find((i) => i.key === 'volClock');
  assert.equal(vcFresh.state, 'OK');

  // Stale heartbeat (4 min old) during active session -> DOWN (RED)
  fs.writeFileSync(
    path.join(tmpRoot, 'scratch', 'vol_clock_live', 'heartbeat.json'),
    JSON.stringify({ ok: true, state: 'LIVE', epochMs: activeMs - 4 * 60_000, openWatched: 1, wouldClose: 2 }),
  );
  const hStale = await getDetectorHealth({ nowMs: activeMs, rootDir: tmpRoot });
  const vcStale = hStale.items.find((i) => i.key === 'volClock');
  assert.equal(vcStale.state, 'DOWN');

  // Maintenance break (17:30 ET) -> IDLE even if heartbeat stale
  const gapMs = Date.parse('2026-11-27T22:30:00Z');
  const hGap = await getDetectorHealth({ nowMs: gapMs, rootDir: tmpRoot });
  const vcGap = hGap.items.find((i) => i.key === 'volClock');
  assert.equal(vcGap.state, 'IDLE');

  // J121 #4 integration: error heartbeat -> WARN, subsequent healthy heartbeat -> OK
  fs.writeFileSync(
    path.join(tmpRoot, 'scratch', 'vol_clock_live', 'heartbeat.json'),
    JSON.stringify({ ok: false, state: 'ERROR', epochMs: activeMs - 10_000, errors: 1, consecutiveErrors: 1, lastError: 'DB hiccup', lastErrorTs: '2026-11-27T10:14:50-05:00' }),
  );
  const hErr = await getDetectorHealth({ nowMs: activeMs, rootDir: tmpRoot });
  assert.equal(hErr.items.find((i) => i.key === 'volClock').state, 'WARN');

  fs.writeFileSync(
    path.join(tmpRoot, 'scratch', 'vol_clock_live', 'heartbeat.json'),
    JSON.stringify({ ok: true, state: 'LIVE', epochMs: activeMs - 5_000, openWatched: 1, wouldClose: 0, errors: 1, consecutiveErrors: 0, lastError: 'DB hiccup', lastErrorTs: '2026-11-27T10:14:50-05:00' }),
  );
  const hRec = await getDetectorHealth({ nowMs: activeMs, rootDir: tmpRoot });
  assert.equal(hRec.items.find((i) => i.key === 'volClock').state, 'OK');
} finally {
  fs.rmSync(tmpRoot, { recursive: true, force: true });
}

// 3) researchBoard fwd_time60_no_progress counts-only blindness
const fq = async (sql) => ({
  rows: /FROM level_confluence_tags WHERE setup IN/.test(sql)
    ? [{ setup: 'VACUUM', track: 'RTH', days: 10 }, { setup: 'TURN', track: 'RTH', days: 10 }]
    : /setup = 'TELL'/.test(sql)
      ? [{ clear_n: 25, clear_days: 9, other_n: 40, other_days: 11 }]
      : [{ n: 0 }],
});
const md = '| 194 | VOLATILITY CLOCK | RUN | a | b | c | LEAD |';
const b5 = await researchBoard(
  { simForwardTest: { streams: [] } },
  {
    queryFn: fq,
    registerText: md,
    fwdCountsOverride: {
      volClockLive: {
        trades_watched: 12,
        open_watched: 2,
        would_close: 5,
        stale_minutes: 1,
        last_heartbeat: '2026-11-27T10:15:06-05:00',
      },
    },
  },
);
const it5 = b5.items.find((i) => i.slugKey === 'fwd_time60_no_progress');
assert.equal(it5.parts[0].count, 5);
assert.equal(it5.parts[0].target, 40);
assert.equal(it5.due, false);
assert.match(it5.what, /12 watched \(2 open\), 5 would-close, 1 stale min/);
assert.doesNotMatch(it5.what, /price_at_decision|actual_pnl|broker_pnl/);

const b40 = await researchBoard(
  { simForwardTest: { streams: [] } },
  {
    queryFn: fq,
    registerText: md,
    fwdCountsOverride: { volClockLive: { trades_watched: 80, open_watched: 0, would_close: 40, stale_minutes: 0, last_heartbeat: '2026-12-15T10:00:06-05:00' } },
  },
);
assert.equal(b40.items.find((i) => i.slugKey === 'fwd_time60_no_progress').due, true);

// 4) Migration DDL & service unit sanity check
const ddl = fs.readFileSync(new URL('../sql/vol_clock_shadow_events_20261126.sql', import.meta.url), 'utf8');
for (const token of [
  'CREATE TABLE IF NOT EXISTS public.vol_clock_shadow_events',
  'idx_vcse_one_would_close',
  'idx_vcse_one_missed_while_stale',
  'idx_vcse_one_closed',
  'idx_vcse_setup_min_state',
  'TIMESTAMP WITHOUT TIME ZONE',
  'CLOSED_BY_SYSTEM',
  'NO_RISK',
  'MISSED_WHILE_STALE',
  'decision_latency_sec DOUBLE PRECISION',
  'GRANT SELECT ON public.vol_clock_shadow_events TO gemini_readonly',
]) {
  assert.ok(ddl.includes(token), `DDL missing ${token}`);
}
const unit = fs.readFileSync(new URL('./vol_clock_live/vol-clock-watcher.service', import.meta.url), 'utf8');
assert.ok(unit.includes('ExecStartPre=/bin/mkdir -p /home/mmoniz/trading-journal/scratch/vol_clock_live'), 'service missing ExecStartPre mkdir');

console.log('vol_clock health, researchBoard, and DDL checks passed');
process.exit(0);
