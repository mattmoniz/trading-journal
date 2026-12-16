// Pure test of the MNQ front-month resolver (2026-11-22 December-roll fix). No broker, no DB.
import assert from 'node:assert/strict';
import { resolveMnqFrontMonthSymbol } from '../server/services/sierraChart/contractSymbol.js';
const oldPath = process.argv[2];   // optional: path to the pre-fix copy, for the unchanged-where-it-worked check
const old = oldPath ? await import(oldPath) : null;
let n = 0, same = 0, oldThrew = 0;
const iso = (d) => d.toISOString().slice(0, 10);
for (let d = new Date(Date.UTC(2025, 0, 1)); d <= new Date(Date.UTC(2028, 11, 31)); d.setUTCDate(d.getUTCDate() + 1)) {
  const s = iso(d);
  for (const yd of [1, 2]) {
    const r = resolveMnqFrontMonthSymbol(s, yd); n++;            // must never throw
    assert.match(r.orderSymbol, /^MNQ[HMUZ]\d{1,2}\.CME$/);
    if (old) { try { const o = old.resolveMnqFrontMonthSymbol(s, yd); assert.equal(r.orderSymbol, o.orderSymbol, s); same++; } catch { oldThrew++; } }
  }
}
assert.equal(resolveMnqFrontMonthSymbol('2026-11-22', 2).orderSymbol, 'MNQZ26.CME');
assert.equal(resolveMnqFrontMonthSymbol('2026-12-12', 2).orderSymbol, 'MNQZ26.CME');   // 2026-12-14 rule: the Saturday after roll Thursday is still December
assert.equal(resolveMnqFrontMonthSymbol('2026-12-21', 2).orderSymbol, 'MNQH27.CME');   // after the December expiry
assert.equal(resolveMnqFrontMonthSymbol('2026-12-21', 1).orderSymbol, 'MNQH7.CME');
// 2026-12-13 fix: Tue-Fri of expiry week stay on the NEXT contract (the roll-week rule alone fell back to the expiring Z6 on 12-15..12-18)
assert.equal(resolveMnqFrontMonthSymbol('2026-12-09', 2).orderSymbol, 'MNQZ26.CME');
// 2026-12-14 rule (claim roll_volume_crossover_monday_20261214): roll Thursday / Friday / the weekend stay on the old contract; the Monday of expiry week switches
for (const s of ['2026-12-10', '2026-12-11', '2026-12-13']) assert.equal(resolveMnqFrontMonthSymbol(s, 2).orderSymbol, 'MNQZ26.CME', s);
assert.equal(resolveMnqFrontMonthSymbol('2027-03-14', 2).orderSymbol, 'MNQH27.CME'); assert.equal(resolveMnqFrontMonthSymbol('2027-03-15', 2).orderSymbol, 'MNQM27.CME');
for (const s of ['2026-12-14', '2026-12-15', '2026-12-16', '2026-12-17', '2026-12-18']) {
  assert.equal(resolveMnqFrontMonthSymbol(s, 2).orderSymbol, 'MNQH27.CME', s); assert.equal(resolveMnqFrontMonthSymbol(s, 1).orderSymbol, 'MNQH7.CME', s);
}
// rule check on every date 2025-2028: the chosen contract never expires within 4 days (from the Monday of expiry week on, the order is on the next contract), and on
// the Monday itself it is always the next one (the switch is never later than that Monday)
for (let d = new Date(Date.UTC(2025, 0, 1)); d <= new Date(Date.UTC(2028, 11, 31)); d.setUTCDate(d.getUTCDate() + 1)) {
  const s = iso(d); const r = resolveMnqFrontMonthSymbol(s, 2); const mi = 'HMUZ'.indexOf(r.letter); const yr = 2000 + Number(r.yearDigit);
  const first = new Date(Date.UTC(yr, [2, 5, 8, 11][mi], 1)); const fri3 = new Date(first); fri3.setUTCDate(1 + ((5 - first.getUTCDay() + 7) % 7) + 14);
  assert.ok((fri3 - d) / 86400000 > 4, `${s} -> ${r.orderSymbol} expires ${iso(fri3)}, within 4 days`);
  if (d.getUTCDay() === 1 && [2, 5, 8, 11].includes(d.getUTCMonth()) && d.getUTCDate() >= 15 && d.getUTCDate() <= 21) assert.ok((fri3 - d) / 86400000 > 60, `${s}: the Monday of expiry week must already be on the next contract`);
}
console.log(`ok: ${n} date x digit cases resolve${old ? `; ${same} identical to the pre-fix resolver where it worked, ${oldThrew} were throwing before` : ''}`);

// 2026-12-14 roll-week process: the session date (18:00 ET opens the next day's session) picks the quarterly contract.
{
  const cs = await import('../server/services/sierraChart/contractSymbol.js');
  const dm = await import('../server/lib/dateMath.js');
  const prev = process.env.DTC_SYMBOL_YEAR_DIGITS; process.env.DTC_SYMBOL_YEAR_DIGITS = '1';
  // Roll eve = Sunday 2026-12-13 (EST, UTC-5): 17:59 ET still December, 18:00 ET March, both contracts listed for reconciliation until midnight.
  let L = cs.liveQuarterlyOrderSymbols(new Date('2026-12-13T22:59:00Z'));
  assert.equal(L.mnq, 'MNQZ6.CME'); assert.deepEqual(L.all, ['MNQZ6.CME', 'MESZ6.CME']);
  L = cs.liveQuarterlyOrderSymbols(new Date('2026-12-13T23:00:00Z'));
  assert.equal(L.sessionDate, '2026-12-14'); assert.equal(L.mnq, 'MNQH7.CME'); assert.equal(L.mes, 'MESH7.CME');
  assert.deepEqual(L.all, ['MNQH7.CME', 'MESH7.CME', 'MNQZ6.CME', 'MESZ6.CME']);
  L = cs.liveQuarterlyOrderSymbols(new Date('2026-12-14T05:00:00Z'));   // Monday 00:00 ET: orders March; December stays reconciled for a week (review fix)
  assert.deepEqual(L.all, ['MNQH7.CME', 'MESH7.CME', 'MNQZ6.CME', 'MESZ6.CME']); assert.deepEqual(L.mnqAll, ['MNQH7.CME', 'MNQZ6.CME']);
  assert.deepEqual(cs.liveQuarterlyOrderSymbols(new Date('2026-12-20T15:00:00Z')).all, ['MNQH7.CME', 'MESH7.CME', 'MNQZ6.CME', 'MESZ6.CME'], 'Sunday 12-20: still inside the week');
  L = cs.liveQuarterlyOrderSymbols(new Date('2026-12-22T15:00:00Z'));   // a week after the switch: one contract per root
  assert.deepEqual(L.all, ['MNQH7.CME', 'MESH7.CME']); assert.deepEqual(L.mnqAll, ['MNQH7.CME']);
  // March roll eve = Sunday 2027-03-14, the DST start day (EDT from 02:00): 18:00 ET = 22:00Z. June roll eve Sunday 2027-06-13 (EDT): 22:00Z.
  assert.equal(cs.liveQuarterlyOrderSymbols(new Date('2027-03-14T21:59:00Z')).mnq, 'MNQH7.CME');
  assert.equal(cs.liveQuarterlyOrderSymbols(new Date('2027-03-14T22:00:00Z')).mnq, 'MNQM7.CME');
  assert.equal(cs.liveQuarterlyOrderSymbols(new Date('2027-03-11T15:00:00Z')).mnq, 'MNQH7.CME');   // roll Thursday itself: still the old contract (H)
  assert.equal(cs.liveQuarterlyOrderSymbols(new Date('2027-06-13T21:59:00Z')).mnq, 'MNQM7.CME');
  assert.equal(cs.liveQuarterlyOrderSymbols(new Date('2027-06-13T22:00:00Z')).mnq, 'MNQU7.CME');
  // Row contract date: max(trade_date, session date of fired_at).
  assert.equal(cs.quarterlyContractDateForRow({ trade_date: '2026-12-13', fired_at: '2026-12-13 18:04:00' }), '2026-12-14');   // GLOBEX_FLUSH-style row (trade_date = calendar day)
  assert.equal(cs.quarterlyContractDateForRow({ trade_date: '2026-12-14', fired_at: '2026-12-13 18:30:00' }), '2026-12-14');   // most Globex rows already carry the next day
  assert.equal(cs.quarterlyContractDateForRow({ trade_date: '2026-11-25', fired_at: '2026-11-25 10:15:00.123' }), '2026-11-25');
  assert.equal(cs.quarterlyContractDateForRow({ trade_date: '2026-11-25', fired_at: null }), '2026-11-25');
  assert.equal(cs.quarterlyContractDateForRow({ trade_date: '2026-11-25' }), '2026-11-25');
  assert.equal(cs.contractSymbolForSetupType('GLOBEX_FLUSH_LONG', cs.quarterlyContractDateForRow({ trade_date: '2026-12-13', fired_at: '2026-12-13 18:04:00' })).orderSymbol, 'MNQH7.CME');
  assert.equal(dm.sessionDateOfNaiveEt('2026-12-11 18:00:00'), '2026-12-12');   // Friday evening -> Saturday: no contract change on a weekend
  assert.equal(cs.resolveMnqFrontMonthSymbol('2026-12-12', 1).orderSymbol, cs.resolveMnqFrontMonthSymbol('2026-12-11', 1).orderSymbol);
  if (prev === undefined) delete process.env.DTC_SYMBOL_YEAR_DIGITS; else process.env.DTC_SYMBOL_YEAR_DIGITS = prev;
  console.log('ok: session-date contract choice (roll eve 18:00 switch, both contracts reconciled until midnight, DST, row contract date)');
}
