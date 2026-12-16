// DLL session-window regression (2026-11-26): the $1k daily loss gate counts the CURRENT CME session (entries submitted since
// 18:00 ET of the previous trading day), not the calendar day. Reproduces 2026-11-16 19:05 ET, when the calendar-day gate
// blocked 8 Globex entries on the previous session's -546 + one unresolved worst case -701.
import assert from 'node:assert';
import {
  evaluateDailyLossLimit, dllSessionWindowStart, dllBucketForRoot, DLL_ROW_SQL, DLL_ROW_SQL_EQUITY, DLL_ROW_SQL_MGC,
} from '../server/services/sierraChart/dllGate.js';

process.env.DTC_DLL_LIMIT_USD = '1000';
assert.match(DLL_ROW_SQL, /COALESCE\(e\.submitted_at, e\.created_at\) >= \$3::timestamp/, 'window filter on entry submit time');
assert.doesNotMatch(DLL_ROW_SQL, /trade_date = CURRENT_DATE/, 'no calendar-day filter left');

// Fake DB: two entries, one in the RTH session of 11-16 (prior session, known -546 + an unknown worst case),
// none yet in the new Globex session that started 11-16 18:00. The fake applies the window like the SQL does.
const rows = [
  { submitted: '2026-11-16 10:40:00', pnl: -546, unknown: false },
  { submitted: '2026-11-16 14:10:00', pnl: null, unknown: true, worst: 700.73 },
];
const fakeQuery = async (sql, params) => {
  if (/PNL_UNKNOWN_CAUSE/.test(sql)) return { rows: [] };
  const start = params[2];
  const inWin = rows.filter((r) => r.submitted >= start);
  return { rows: [{
    realized: inWin.reduce((t, r) => t + (r.pnl || 0), 0),
    unknown: inWin.filter((r) => r.unknown).length,
    unknown_worst: inWin.filter((r) => r.unknown).reduce((t, r) => t + r.worst, 0),
    unknown_no_stop: 0, unknown_price_estimated: 0,
    unknown_ids: inWin.filter((r) => r.unknown).map((_, i) => 168474 + i),
  }] };
};

// 1) Evening Globex of 11-16 (new session): the prior session's loss + unknown no longer block.
const eve = new Date('2026-11-16T19:05:00-05:00');
assert.equal(dllSessionWindowStart(eve), '2026-11-16 18:00:00');
const d1 = await evaluateDailyLossLimit('TEST', { now: eve, queryFn: fakeQuery });
assert.equal(d1.blocked, false, `new session must not inherit the prior session's loss: ${d1.reason}`);

// 2) Same RTH session (11-16 15:00): the gate still blocks on known -546 + worst case -701 (fail-closed intent kept).
const rth = new Date('2026-11-16T15:00:00-05:00');
assert.equal(dllSessionWindowStart(rth), '2026-11-13 18:00:00');   // Monday session: window from Friday 18:00 (no trading until Sunday 18:00)
const d2 = await evaluateDailyLossLimit('TEST', { now: rth, queryFn: fakeQuery });
assert.equal(d2.blocked, true, 'same session: worst case still blocks');

// 3) A loss in the new evening session counts immediately (it used to wait for midnight).
rows.push({ submitted: '2026-11-16 18:30:00', pnl: -1005, unknown: false });
const d3 = await evaluateDailyLossLimit('TEST', { now: new Date('2026-11-16T19:30:00-05:00'), queryFn: fakeQuery });
assert.equal(d3.blocked, true, 'a new-session loss past the limit blocks at once');

// 4) Weekend: Monday morning still sees Sunday evening's trades (window from Friday 18:00).
assert.equal(dllSessionWindowStart(new Date('2026-11-30T10:00:00-05:00')), '2026-11-27 18:00:00');
// 5) J127 finding 1 (holidays): CME trades a short session on NYSE holidays, so the window must NOT skip them.
assert.equal(dllSessionWindowStart(new Date('2026-11-26T21:05:00-05:00')), '2026-11-26 18:00:00', 'Thanksgiving evening = new 11-27 session');
assert.equal(dllSessionWindowStart(new Date('2026-11-27T10:00:00-05:00')), '2026-11-26 18:00:00', 'Black Friday RTH');
assert.equal(dllSessionWindowStart(new Date('2026-11-26T10:00:00-05:00')), '2026-11-25 18:00:00', 'Thanksgiving morning session');
assert.equal(dllSessionWindowStart(new Date('2026-07-06T10:00:00-04:00')), '2026-07-03 18:00:00', 'Monday after observed July 3');
assert.equal(dllSessionWindowStart(new Date('2026-11-29T18:05:00-05:00')), '2026-11-27 18:00:00', 'Sunday open');
assert.equal(dllSessionWindowStart(new Date('2026-11-27T17:30:00-05:00')), '2026-11-26 18:00:00', '17:00-18:00 gap stays in the closing session');
assert.equal(dllSessionWindowStart(new Date('2026-03-09T09:00:00-04:00')), '2026-03-06 18:00:00', 'DST spring Monday');
assert.equal(dllSessionWindowStart(new Date('2026-11-02T19:00:00-05:00')), '2026-11-02 18:00:00', 'DST fall Monday evening');
// 6) J127 findings 2-3 (fail-closed SQL): closed-in-session trades, partial fills, broker-flat positions still ACTIVE.
assert.match(DLL_ROW_SQL, /a\.resolved_at >= \$3::timestamp/, 'a trade closed in this session counts');
assert.match(DLL_ROW_SQL, /e\.filled_quantity > 0/, 'partial fills count as filled');
assert.match(DLL_ROW_SQL, /a\.status <> 'ACTIVE' OR e\.position_open = FALSE/, 'broker-flat with no P&L counts as unknown');
assert.doesNotMatch(DLL_ROW_SQL, /AND a\.status <> 'ACTIVE'(?! OR)/, 'no bare status-only unknown filter left');

// 7) Per-root DLL scoping (2026-12-14): MGC is isolated from EQUITY (MNQ + MES).
assert.equal(dllBucketForRoot('MGC'), 'MGC');
assert.equal(dllBucketForRoot('GC'), 'MGC');
assert.equal(dllBucketForRoot('gold'), 'MGC');
for (const r of ['MNQ', 'MES', 'NQ', 'ES', 'EQUITY']) assert.equal(dllBucketForRoot(r), 'EQUITY');
for (const r of [null, undefined, '', 'OTHER']) assert.equal(dllBucketForRoot(r), 'ALL');

assert.match(DLL_ROW_SQL_MGC, /e\.symbol LIKE 'MGC%'/, 'MGC SQL scopes to MGC rows');
assert.match(DLL_ROW_SQL_EQUITY, /NOT \(\s*e\.symbol LIKE 'MGC%'\s*\)/, 'EQUITY SQL excludes MGC rows');

const scopedRows = [
  { submitted: '2026-11-16 10:00:00', symbol: 'MGCG27.COMEX', pnl: -860, unknown: false },
];
const scopedFakeQuery = async (sql, params) => {
  if (/PNL_UNKNOWN_CAUSE/.test(sql)) return { rows: [] };
  const start = params[2];
  const isMgcOnly = /AND\s+e\.symbol LIKE 'MGC%'/.test(sql);
  const isEquityOnly = /AND NOT\s*\(\s*e\.symbol LIKE 'MGC%'\s*\)/.test(sql);
  const inWin = scopedRows.filter((r) => {
    if (r.submitted < start) return false;
    const isMgc = r.symbol.startsWith('MGC');
    if (isMgcOnly) return isMgc;
    if (isEquityOnly) return !isMgc;
    return true;
  });
  return {
    rows: [{
      realized: inWin.reduce((t, r) => t + (r.pnl || 0), 0),
      unknown: inWin.filter((r) => r.unknown).length,
      unknown_worst: 0,
      unknown_no_stop: 0,
      unknown_price_estimated: 0,
      unknown_ids: [],
    }],
  };
};

const savedMgcDll = process.env.DTC_DLL_LIMIT_MGC_USD;
try {
  process.env.DTC_DLL_LIMIT_USD = '1000';
  process.env.DTC_DLL_LIMIT_MGC_USD = '1000';

  // MGC -$860 does NOT block MNQ, MES, or MGC under $1,000 cap.
  for (const rt of ['MNQ', 'MES', 'MGC']) {
    const res = await evaluateDailyLossLimit('TEST', { now: rth, queryFn: scopedFakeQuery, root: rt });
    assert.equal(res.blocked, false, `${rt} should be allowed after -$860 MGC loss: ${res.reason}`);
  }

  // MGC -$1,050 blocks MGC, leaves MNQ and MES unblocked.
  scopedRows.push({ submitted: '2026-11-16 11:00:00', symbol: 'MGCG27.COMEX', pnl: -190, unknown: false });
  const mgcBlocked = await evaluateDailyLossLimit('TEST', { now: rth, queryFn: scopedFakeQuery, root: 'MGC' });
  assert.equal(mgcBlocked.blocked, true);
  assert.ok(mgcBlocked.reason.startsWith('[MGC] '), `expected [MGC] prefix, got: ${mgcBlocked.reason}`);
  for (const rt of ['MNQ', 'MES']) {
    const eqOk = await evaluateDailyLossLimit('TEST', { now: rth, queryFn: scopedFakeQuery, root: rt });
    assert.equal(eqOk.blocked, false, `${rt} must not be blocked by MGC loss: ${eqOk.reason}`);
  }

  // MNQ -$1,050 blocks MNQ and MES, leaves MGC unblocked (resetting MGC rows to 0).
  scopedRows.length = 0;
  scopedRows.push({ submitted: '2026-11-16 11:30:00', symbol: 'MNQH27.CME', pnl: -1050, unknown: false });
  for (const rt of ['MNQ', 'MES']) {
    const eqBlocked = await evaluateDailyLossLimit('TEST', { now: rth, queryFn: scopedFakeQuery, root: rt });
    assert.equal(eqBlocked.blocked, true, `${rt} must be blocked after -$1,050 MNQ loss`);
    assert.ok(eqBlocked.reason.startsWith('[EQUITY] '), `expected [EQUITY] prefix, got: ${eqBlocked.reason}`);
  }
  const mgcOk = await evaluateDailyLossLimit('TEST', { now: rth, queryFn: scopedFakeQuery, root: 'MGC' });
  assert.equal(mgcOk.blocked, false, `MGC must not be blocked by MNQ loss: ${mgcOk.reason}`);

  // DTC_DLL_LIMIT_MGC_USD fallback & fail-closed behavior & custom cap
  scopedRows.length = 0;
  scopedRows.push({ submitted: '2026-11-16 12:00:00', symbol: 'MGCG27.COMEX', pnl: -950, unknown: false });
  scopedRows.push({ submitted: '2026-11-16 12:05:00', symbol: 'MNQH27.CME', pnl: -950, unknown: false });
  delete process.env.DTC_DLL_LIMIT_MGC_USD;
  assert.equal((await evaluateDailyLossLimit('TEST', { now: rth, queryFn: scopedFakeQuery, root: 'MGC' })).blocked, false, 'falls back to DTC_DLL_LIMIT_USD=1000 when MGC env unset');
  for (const bad of ['0', '-50', 'abc']) {
    process.env.DTC_DLL_LIMIT_MGC_USD = bad;
    const fb = await evaluateDailyLossLimit('TEST', { now: rth, queryFn: scopedFakeQuery, root: 'MGC' });
    assert.equal(fb.blocked, true, `invalid DTC_DLL_LIMIT_MGC_USD=${bad} must fail closed`);
  }
  process.env.DTC_DLL_LIMIT_MGC_USD = '900';
  assert.equal((await evaluateDailyLossLimit('TEST', { now: rth, queryFn: scopedFakeQuery, root: 'MGC' })).blocked, true, '-$950 MGC loss blocks under MGC $900 cap');
  assert.equal((await evaluateDailyLossLimit('TEST', { now: rth, queryFn: scopedFakeQuery, root: 'MNQ' })).blocked, false, '-$950 MNQ loss remains allowed under equity $1,000 cap');
} finally {
  if (savedMgcDll === undefined) delete process.env.DTC_DLL_LIMIT_MGC_USD;
  else process.env.DTC_DLL_LIMIT_MGC_USD = savedMgcDll;
}
console.log('DLL session-window tests ok');
