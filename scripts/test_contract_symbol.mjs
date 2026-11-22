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
console.log(`ok: ${n} date x digit cases resolve${old ? `; ${same} identical to the pre-fix resolver where it worked, ${oldThrew} were throwing before` : ''}`);
