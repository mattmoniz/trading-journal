// Unit & schema dry-run tests for server/services/odteOrbOrders.js (hr-031 phase 2).
// Usage: node scripts/test_odte_orb_orders.mjs
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {
  ODTE_ORB_ORDERS,
  expectedPriorTradingDate,
  computeDayFlag,
  computeOpeningRange,
  findNextBreakoutSignal,
  computeCapState,
  decideEntry,
  decideExit,
  expiresAtOf,
  lastEntryTimeOf,
  buildInsert,
  RESOLVE_SQL,
} from '../server/services/odteOrbOrders.js';
import { getClient } from '../server/db.js';
import { computeFireTags } from '../server/services/fireTags.js';
import { wantsMarketEntry } from '../server/services/sierraChart/orderSweep.js';
import {
  isAmtTellSimExempt,
  isOdteOrbType,
  DESIGNED_TIMEOUT_EXIT_PREFIXES,
  MARKET_MECHANICS_PREFIXES,
  resolveDirection,
  setupKind,
  getBetClass,
} from '../server/config/setupTypes.js';
import { computeSuppressionSets } from '../server/services/setupEligibility.js';
import { getEarlyCloseMinute } from '../server/services/marketCalendar.js';

let n = 0;
const ok = (name, fn) => { fn(); n++; console.log('ok', name); };

// 1. Holiday-aware expectedPriorTradingDate
ok('expectedPriorTradingDate: normal weekday -> previous day', () => {
  assert.equal(expectedPriorTradingDate('2026-11-25'), '2026-11-24');
});
ok('expectedPriorTradingDate: Monday -> Friday', () => {
  assert.equal(expectedPriorTradingDate('2026-11-23'), '2026-11-20');
});
ok('expectedPriorTradingDate: Friday after Thanksgiving (2026-11-26 holiday) -> Wednesday 2026-11-25', () => {
  assert.equal(expectedPriorTradingDate('2026-11-27'), '2026-11-25');
});

// 2. computeDayFlag & pct_trailing(60) parity against daily_doors.py:61
function makeIvRows(ratios, endDate = '2026-11-24') {
  const rows = [];
  let d = endDate;
  for (let i = ratios.length - 1; i >= 0; i--) {
    rows.unshift({ trade_date: d, vix1d: ratios[i] * 20, vix: 20 });
    d = expectedPriorTradingDate(d);
  }
  return rows;
}

ok('computeDayFlag: pct_trailing(60) exact parity — 40/60 strictly less = 0.6667 >= 2/3 -> flagged', () => {
  // 40 values = 0.80, 20 values = 0.95, current = 0.90 -> 40 strictly < 0.90 -> 40/60 = 2/3 -> true
  const prior = [...Array(40).fill(0.80), ...Array(20).fill(0.95)];
  const rows = makeIvRows([...prior, 0.90], '2026-11-24');
  const res = computeDayFlag(rows, '2026-11-24');
  assert.equal(res.ok, true);
  assert.equal(res.flag, true);
  assert.ok(Math.abs(res.pct - 2 / 3) < 1e-12);
});

ok('computeDayFlag: ties do NOT count as strictly less (pct_trailing parity: (x[:-1] < x[-1]).mean())', () => {
  // 39 values = 0.80, 21 values = 0.90, current = 0.90 -> 39/60 = 0.65 < 2/3 -> false
  const prior = [...Array(39).fill(0.80), ...Array(21).fill(0.90)];
  const rows = makeIvRows([...prior, 0.90], '2026-11-24');
  const res = computeDayFlag(rows, '2026-11-24');
  assert.equal(res.ok, true);
  assert.equal(res.flag, false);
  assert.ok(Math.abs(res.pct - 39 / 60) < 1e-12);
});

ok('computeDayFlag: missing expectedPriorDate fails closed', () => {
  const rows = makeIvRows(Array(61).fill(0.90), '2026-11-23');
  const res = computeDayFlag(rows, '2026-11-24');
  assert.equal(res.ok, false);
  assert.equal(res.reason, 'VIX1D_MISSING');
});

ok('computeDayFlag: fewer than 61 rows fails closed', () => {
  const rows = makeIvRows(Array(60).fill(0.90), '2026-11-24');
  const res = computeDayFlag(rows, '2026-11-24');
  assert.equal(res.ok, false);
  assert.equal(res.count, 60);
});

// 3. Opening range calculation
function makeOrBars(count, { include0959 = true, contract = 'NQZ26', contracts = null } = {}) {
  const bars = [];
  for (let i = 0; i < count; i++) {
    const m = 30 + i;
    const hhmm = m < 60 ? `09:${String(m).padStart(2, '0')}` : '09:59';
    bars.push({
      ts: `2026-11-25 ${include0959 && i === count - 1 ? '09:59' : hhmm}:00`,
      contract: contracts ? contracts[i] : contract,
      open: 25010,
      high: 25050 - (i === 0 ? 0 : 5),
      low: 25000 + (i === 0 ? 0 : 5),
      close: 25025,
    });
  }
  return bars;
}

ok('computeOpeningRange: 30 bars with 09:59 and single contract returns [orLow, orHigh]', () => {
  const or = computeOpeningRange(makeOrBars(30));
  assert.deepEqual(or, { orHigh: 25050, orLow: 25000, contract: 'NQZ26', barCount: 30 });
});

ok('computeOpeningRange: < 25 bars returns null', () => {
  assert.equal(computeOpeningRange(makeOrBars(24)), null);
});

ok('computeOpeningRange: missing 09:59 bar returns null', () => {
  assert.equal(computeOpeningRange(makeOrBars(29, { include0959: false })), null);
});

ok('computeOpeningRange: mixed contracts returns null', () => {
  const contracts = Array(30).fill('NQZ26');
  contracts[29] = 'NQH27';
  assert.equal(computeOpeningRange(makeOrBars(30, { contracts })), null);
});

// 4. expiresAtOf (normal vs early close Amendment 1)
ok('expiresAtOf: normal day -> 15:55:00', () => {
  assert.equal(expiresAtOf('2026-11-25'), '2026-11-25 15:55:00');
});
ok('expiresAtOf: early close 2026-11-27 (13:00 ET) -> 12:55:00 (5 min before close)', () => {
  assert.equal(getEarlyCloseMinute('2026-11-27'), 780);
  assert.equal(expiresAtOf('2026-11-27'), '2026-11-27 12:55:00');
});
ok('J80 fix 2: lastEntryTimeOf keeps a 25-min pre-flatten buffer (15:30 normal, 12:30 on the 2026-11-27 early close)', () => {
  assert.equal(lastEntryTimeOf('2026-11-24'), '15:30:00');
  assert.equal(lastEntryTimeOf('2026-11-27'), '12:30:00');
  const bars = ['12:31:00', '12:54:00', '12:55:00'].map((t) => ({ ts: `2026-11-27 ${t}`, close: 30000 }));
  assert.equal(findNextBreakoutSignal(bars, { tradeDate: '2026-11-27', orHigh: 29900, orLow: 29800, lastEntryTime: lastEntryTimeOf('2026-11-27') }), null);
  const ok1230 = findNextBreakoutSignal([{ ts: '2026-11-27 12:30:00', close: 30000 }], { tradeDate: '2026-11-27', orHigh: 29900, orLow: 29800, lastEntryTime: lastEntryTimeOf('2026-11-27') });
  assert.ok(ok1230 && ok1230.firedAt < expiresAtOf('2026-11-27'));
});
ok('J80 fix 3: decideExit on an ACTIVE row whose entry never filled -> NOT_FILLED / ORB_NO_FILL (not TIME_EXPIRED)', () => {
  const d = decideExit({ setup_type: 'ODTE_ORB_LONG', stop_level: 29800, expires_at: '2026-11-24 15:55:00' }, { entryFilled: false }, '2026-11-24 15:55:05');
  assert.equal(d.resolution, 'NOT_FILLED'); assert.equal(d.method, 'ORB_NO_FILL'); assert.equal(d.pnl, null);
});

// 5. findNextBreakoutSignal
ok('findNextBreakoutSignal: LONG above orHigh, firedAt = barTs + 1 min, stop = orLow', () => {
  const bars = [
    { ts: '2026-11-25 10:00:00', close: 25040 },
    { ts: '2026-11-25 10:05:00', close: 25060 },
  ];
  const sig = findNextBreakoutSignal(bars, { tradeDate: '2026-11-25', orHigh: 25050, orLow: 25000 });
  assert.equal(sig.setupType, 'ODTE_ORB_LONG');
  assert.equal(sig.direction, 1);
  assert.equal(sig.firedAt, '2026-11-25 10:06:00');
  assert.equal(sig.stop, 25000);
});

ok('findNextBreakoutSignal: Try 2 respects afterTs and lastEntryTime', () => {
  const bars = [
    { ts: '2026-11-25 10:05:00', close: 25060 },
    { ts: '2026-11-25 10:15:00', close: 24990 },
    { ts: '2026-11-25 15:31:00', close: 25060 },
  ];
  const sig2 = findNextBreakoutSignal(bars, { tradeDate: '2026-11-25', orHigh: 25050, orLow: 25000, afterTs: '2026-11-25 10:10:00' });
  assert.equal(sig2.setupType, 'ODTE_ORB_SHORT');
  assert.equal(sig2.firedAt, '2026-11-25 10:16:00');
  assert.equal(sig2.stop, 25050);

  const after1530 = findNextBreakoutSignal(bars, { tradeDate: '2026-11-25', orHigh: 25050, orLow: 25000, afterTs: '2026-11-25 10:20:00' });
  assert.equal(after1530, null);
});

// 6. $500 daily cap
ok('computeCapState: Try 1 wide OR (> 249 pts -> $522 risk) exceeds $500 cap', () => {
  const c = computeCapState([], 25260, 25000);
  assert.equal(c.ok, true);
  assert.equal(c.riskUsd, 522);
  assert.equal(c.capExceeded, true);
});

ok('computeCapState: Try 1 -$322 + Try 2 risk $322 = -$644 < -$500 -> capExceeded', () => {
  const c = computeCapState([{ setup_type: 'ODTE_ORB_LONG', broker_pnl: -322 }], 24990, 25150);
  assert.equal(c.realizedUsd, -322);
  assert.equal(c.riskUsd, 322);
  assert.equal(c.projectedUsd, -644);
  assert.equal(c.capExceeded, true);
});

ok('computeCapState: Try 1 -$122 + Try 2 risk $122 = -$244 >= -$500 -> allowed', () => {
  const c = computeCapState([{ setup_type: 'ODTE_ORB_LONG', broker_pnl: -122 }], 24990, 25050);
  assert.equal(c.projectedUsd, -244);
  assert.equal(c.capExceeded, false);
});

ok('computeCapState: missing broker_pnl & fills fails closed (pendingPnl=true)', () => {
  const c = computeCapState([{ setup_type: 'ODTE_ORB_LONG', broker_pnl: null, entry_avg: null, exit_avg: null }], 24990, 25050);
  assert.equal(c.ok, false);
  assert.equal(c.pendingPnl, true);
});

// 7. decideEntry & decideExit & VARCHAR bounds
const baseSig = { tradeDate: '2026-11-25', barTs: '2026-11-25 10:05:00', firedAt: '2026-11-25 10:06:00', direction: 1, setupType: 'ODTE_ORB_LONG', signalClose: 25060, stop: 25000 };
const baseCtx = { dayFlag: true, ageSec: 20, capState: { ok: true, pendingPnl: false, capExceeded: false }, simProfile: true, stepdownDemoted: false, busyOpposite: false, eventBlackout: false, armed: true, disabled: false };

ok('decideEntry: all clear -> ACTIVE', () => assert.deepEqual(decideEntry(baseSig, baseCtx), { action: 'ACTIVE', suppressionReason: null }));
ok('decideEntry: non-flagged day -> SHADOW NON_FLAGGED_DAY', () => assert.deepEqual(decideEntry(baseSig, { ...baseCtx, dayFlag: false }), { action: 'SHADOW', suppressionReason: 'NON_FLAGGED_DAY' }));
ok('decideEntry: stale -> SHADOW SKIPPED_STALE', () => assert.deepEqual(decideEntry(baseSig, { ...baseCtx, ageSec: 151 }), { action: 'SHADOW', suppressionReason: 'SKIPPED_STALE' }));
ok('decideEntry: cap exceeded -> SHADOW SKIPPED_CAP', () => assert.deepEqual(decideEntry(baseSig, { ...baseCtx, capState: { ok: true, capExceeded: true } }), { action: 'SHADOW', suppressionReason: 'SKIPPED_CAP' }));
ok('decideEntry: pendingPnl -> WAIT', () => assert.deepEqual(decideEntry(baseSig, { ...baseCtx, capState: { ok: false, pendingPnl: true } }), { action: 'WAIT', suppressionReason: null }));
ok('decideEntry: non-Sim1 profile -> SHADOW NON_SIM_PROFILE', () => assert.deepEqual(decideEntry(baseSig, { ...baseCtx, simProfile: false }), { action: 'SHADOW', suppressionReason: 'NON_SIM_PROFILE' }));
ok('decideEntry: stepdown demoted -> SHADOW SIM1_STEPDOWN', () => assert.deepEqual(decideEntry(baseSig, { ...baseCtx, stepdownDemoted: true }), { action: 'SHADOW', suppressionReason: 'SIM1_STEPDOWN' }));
ok('decideEntry: opposite open -> SHADOW OPPOSITE_POSITION_OPEN', () => assert.deepEqual(decideEntry(baseSig, { ...baseCtx, busyOpposite: true }), { action: 'SHADOW', suppressionReason: 'OPPOSITE_POSITION_OPEN' }));

ok('decideExit: stopFilled -> STOP_HIT / ORB_BROKER_STOP and VARCHAR(20) bounds', () => {
  const d = decideExit({ setup_type: 'ODTE_ORB_LONG', stop_level: 25000, expires_at: '2026-11-25 15:55:00' }, { entryFilled: true, entryAvg: 25060, stopFilled: true, stopAvg: 25000, stopUpdatedAt: '2026-11-25 10:15:00' }, '2026-11-25 10:15:05');
  assert.equal(d.resolution, 'STOP_HIT');
  assert.equal(d.method, 'ORB_BROKER_STOP');
  assert.equal(d.pnl, -122);
  assert.ok(d.resolution.length <= 20 && d.method.length <= 20);
});

ok('decideExit: timed exit -> TIME_EXPIRED / TIMEOUT_EXIT', () => {
  const d = decideExit({ setup_type: 'ODTE_ORB_LONG', stop_level: 25000, expires_at: '2026-11-25 15:55:00' }, { entryFilled: true, entryAvg: 25060, exitFilled: true, exitAvg: 25100, exitUpdatedAt: '2026-11-25 15:55:02' }, '2026-11-25 15:55:05');
  assert.equal(d.resolution, 'TIME_EXPIRED');
  assert.equal(d.method, 'TIMEOUT_EXIT');
  assert.equal(d.pnl, 78);
});

// 8. Wiring & Sim1-only exemption checks
ok('wiring: ODTE_ORB_ market entry, designed-timeout, market-mechanics, continuation bet_class', () => {
  assert.equal(wantsMarketEntry({ setup_type: 'ODTE_ORB_LONG' }), true);
  assert.equal(wantsMarketEntry({ setup_type: 'ODTE_ORB_SHORT' }), true);
  assert.ok(DESIGNED_TIMEOUT_EXIT_PREFIXES.includes('ODTE_ORB_'));
  assert.ok(MARKET_MECHANICS_PREFIXES.includes('ODTE_ORB_'));
  assert.equal(setupKind('ODTE_ORB_LONG'), 'MARKET_MECHANICS');
  assert.equal(getBetClass('ODTE_ORB_LONG'), 'CONTINUATION_LEGACY');
  assert.equal(resolveDirection({ setup_type: 'ODTE_ORB_LONG', entry_zone_low: 25060, stop_level: 25000, t1_level: 30060 }), 'LONG');
  assert.equal(resolveDirection({ setup_type: 'ODTE_ORB_SHORT', entry_zone_low: 24990, stop_level: 25050, t1_level: 19990 }), 'SHORT');
});

const savedSim = process.env.DTC_AUTO_REARM_SAFE;
process.env.DTC_AUTO_REARM_SAFE = 'true';
ok('wiring: isAmtTellSimExempt true on Sim1, false on non-Sim1', () => {
  assert.equal(isOdteOrbType('ODTE_ORB_LONG'), true);
  assert.equal(isOdteOrbType('XODTE_ORB_LONG'), false);
  assert.equal(isAmtTellSimExempt('ODTE_ORB_LONG'), true);
  process.env.DTC_AUTO_REARM_SAFE = 'false';
  assert.equal(isAmtTellSimExempt('ODTE_ORB_LONG'), false);
});
process.env.DTC_AUTO_REARM_SAFE = 'true';
const sets = await computeSuppressionSets(1);
n++;
assert.ok(!sets.suppressedSetups.has('ODTE_ORB_LONG') && !sets.rosterBlocked.has('ODTE_ORB_LONG'));
console.log('ok suppression sets exempt ODTE_ORB_* on Sim1');
process.env.DTC_AUTO_REARM_SAFE = savedSim;

ok('wiring: resolver and expiry source mention ODTE_ORB_', () => {
  const r = fs.readFileSync(new URL('../server/services/resolveSetups.js', import.meta.url), 'utf8');
  const x = fs.readFileSync(new URL('../server/services/setupExpiry.js', import.meta.url), 'utf8');
  assert.ok((r.match(/ODTE_ORB_/g) || []).length >= 3);
  assert.ok(x.includes("startsWith('ODTE_ORB_')"));
});

// 9. Rolled-back real-schema dry-run of buildInsert & RESOLVE_SQL
const client = await getClient();
try {
  await client.query('BEGIN');
  const tags = await computeFireTags('2026-11-25', 'RTH', 606);
  const b = buildInsert(baseSig, { originStatus: 'ACTIVE', fireTags: tags });
  const ins = await client.query(b.sql, b.params);
  assert.equal(ins.rows.length, 1);
  const id = ins.rows[0].id;
  const row = (await client.query(`SELECT setup_type, status, origin_status, stop_level::float, t1_level::float, expires_at::text, bet_class FROM active_setups WHERE id = $1`, [id])).rows[0];
  assert.equal(row.setup_type, 'ODTE_ORB_LONG');
  assert.equal(row.status, 'ACTIVE');
  assert.equal(row.origin_status, 'ACTIVE');
  assert.equal(row.stop_level, 25000);
  assert.equal(row.t1_level, 30060);
  assert.equal(row.expires_at, '2026-11-25 15:55:00');
  assert.equal(row.bet_class, 'CONTINUATION_LEGACY');
  assert.equal((await client.query(b.sql, b.params)).rows.length, 0, 'touch-instant dedup prevents duplicate');
  assert.equal((await client.query(RESOLVE_SQL, [id, 'STOP_HIT', 'ORB_BROKER_STOP', -122, 25000, '2026-11-25 10:15:00'])).rows.length, 1);
  assert.equal((await client.query(RESOLVE_SQL, [id, 'TIME_EXPIRED', 'TIMEOUT_EXIT', 50, 25085, '2026-11-25 15:55:00'])).rows.length, 0);
  n++;
  console.log('ok real-schema dry-run: buildInsert, dedup, RESOLVE_SQL, no double-resolve');
} finally {
  await client.query('ROLLBACK');
  client.release();
}

console.log(`\nALL ${n} PASS`);
process.exit(0);
