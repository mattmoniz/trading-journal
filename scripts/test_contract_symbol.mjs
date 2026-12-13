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
assert.equal(resolveMnqFrontMonthSymbol('2026-12-12', 2).orderSymbol, 'MNQH27.CME');   // December roll week -> March next year
assert.equal(resolveMnqFrontMonthSymbol('2026-12-21', 2).orderSymbol, 'MNQH27.CME');   // after the December expiry
assert.equal(resolveMnqFrontMonthSymbol('2026-12-21', 1).orderSymbol, 'MNQH7.CME');
// 2026-12-13 fix: Tue-Fri of expiry week stay on the NEXT contract (the roll-week rule alone fell back to the expiring Z6 on 12-15..12-18)
assert.equal(resolveMnqFrontMonthSymbol('2026-12-09', 2).orderSymbol, 'MNQZ26.CME');   // the day before the roll
assert.equal(resolveMnqFrontMonthSymbol('2026-12-10', 2).orderSymbol, 'MNQH27.CME');   // roll day (2nd Thursday)
for (const s of ['2026-12-14', '2026-12-15', '2026-12-16', '2026-12-17', '2026-12-18']) {
  assert.equal(resolveMnqFrontMonthSymbol(s, 2).orderSymbol, 'MNQH27.CME', s); assert.equal(resolveMnqFrontMonthSymbol(s, 1).orderSymbol, 'MNQH7.CME', s);
}
// rule check on every date 2025-2028: the chosen contract never expires within 8 days (from the 2nd Thursday on, the order is on the next contract)
for (let d = new Date(Date.UTC(2025, 0, 1)); d <= new Date(Date.UTC(2028, 11, 31)); d.setUTCDate(d.getUTCDate() + 1)) {
  const s = iso(d); const r = resolveMnqFrontMonthSymbol(s, 2); const mi = 'HMUZ'.indexOf(r.letter); const yr = 2000 + Number(r.yearDigit);
  const first = new Date(Date.UTC(yr, [2, 5, 8, 11][mi], 1)); const fri3 = new Date(first); fri3.setUTCDate(1 + ((5 - first.getUTCDay() + 7) % 7) + 14);
  assert.ok((fri3 - d) / 86400000 > 8, `${s} -> ${r.orderSymbol} expires ${iso(fri3)}, within 8 days`);
}
console.log(`ok: ${n} date x digit cases resolve${old ? `; ${same} identical to the pre-fix resolver where it worked, ${oldThrew} were throwing before` : ''}`);
