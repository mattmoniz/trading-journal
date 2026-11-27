// DLL session-window regression (2026-11-26): the $1k daily loss gate counts the CURRENT CME session (entries submitted since
// 18:00 ET of the previous trading day), not the calendar day. Reproduces 2026-11-16 19:05 ET, when the calendar-day gate
// blocked 8 Globex entries on the previous session's -546 + one unresolved worst case -701.
import assert from 'node:assert';
import { evaluateDailyLossLimit, dllSessionWindowStart, DLL_ROW_SQL } from '../server/services/sierraChart/dllGate.js';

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
console.log('DLL session-window tests ok');
