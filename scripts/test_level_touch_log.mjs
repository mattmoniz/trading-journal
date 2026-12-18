// Unit test for server/services/levelTouchLog.js findTouchEpisodes (2026-12-17). Pure, no DB writes.
import assert from 'node:assert/strict';
import { findTouchEpisodes, rthBarsForTouchLog, mergeSameLevels } from '../server/services/levelTouchLog.js';

let n = 0;
const t = (name, fn) => { fn(); n++; console.log('PASS', name); };
const bar = (m, o, h, l, c) => ({ ts: `2026-12-17 10:${String(m).padStart(2, '0')}:00`, open: o, high: h, low: l, close: c });
const D = () => ({ bouncePts: 20, breakPts: 10 });
const L = 100, band = 5;

t('from above, bounces 20 pts -> BOUNCED, away not counted on the touch bar', () => {
  const bars = [bar(0, 120, 121, 110, 112), bar(1, 112, 125, 103, 104), bar(2, 104, 115, 101, 114), bar(3, 114, 121, 113, 120)];
  const e = findTouchEpisodes(bars, L, { band, distancesFor: D });
  assert.equal(e.length, 1); assert.equal(e[0].approach, 'FROM_ABOVE'); assert.equal(e[0].dir, 'LONG');
  assert.equal(e[0].touchedTs, bars[1].ts); assert.equal(e[0].outcome, 'BOUNCED'); assert.equal(e[0].resolvedTs, bars[3].ts);
});
t('from above, breaks 10 through -> BROKE (touch bar counts for through)', () => {
  const bars = [bar(0, 120, 121, 110, 112), bar(1, 112, 113, 89, 90)];
  const e = findTouchEpisodes(bars, L, { band, distancesFor: D });
  assert.equal(e[0].outcome, 'BROKE'); assert.equal(e[0].resolvedTs, bars[1].ts);
});
t('from below mirrors', () => {
  const bars = [bar(0, 80, 90, 79, 89), bar(1, 89, 98, 88, 97), bar(2, 97, 98, 79, 80)];
  const e = findTouchEpisodes(bars, L, { band, distancesFor: D });
  assert.equal(e[0].approach, 'FROM_BELOW'); assert.equal(e[0].outcome, 'BOUNCED');
});
t('same bar hits both -> AMBIGUOUS', () => {
  const bars = [bar(0, 120, 121, 110, 112), bar(1, 112, 113, 104, 105), bar(2, 105, 121, 89, 100)];
  assert.equal(findTouchEpisodes(bars, L, { band, distancesFor: D })[0].outcome, 'AMBIGUOUS');
});
t('a session that opens inside the band is not a touch until it leaves and comes back', () => {
  const bars = [bar(0, 101, 103, 99, 102), bar(1, 102, 104, 98, 100)];
  assert.equal(findTouchEpisodes(bars, L, { band, distancesFor: D }).length, 0);
});
t('undecided -> OPEN live, NO_DECISION after the close; re-arm needs a bar outside the band', () => {
  const bars = [bar(0, 120, 121, 110, 112), bar(1, 112, 113, 103, 104), bar(2, 104, 106, 98, 101)];
  assert.equal(findTouchEpisodes(bars, L, { band, distancesFor: D })[0].outcome, 'OPEN');
  assert.equal(findTouchEpisodes(bars, L, { band, distancesFor: D, sessionClosed: true })[0].outcome, 'NO_DECISION');
  const two = [bar(0, 120, 121, 110, 112), bar(1, 112, 113, 103, 104), bar(2, 104, 121, 103, 120), bar(3, 120, 121, 104, 105), bar(4, 105, 106, 104, 106), bar(5, 106, 112, 106, 111), bar(6, 111, 112, 104, 105)];
  const e = findTouchEpisodes(two, L, { band, distancesFor: D });
  // bar 2 resolves BOUNCED; bar 3 is still in the band (low 104) so no new touch; bar 5 is fully outside -> re-armed; bar 6 touches again
  assert.equal(e.length, 2); assert.equal(e[0].outcome, 'BOUNCED'); assert.equal(e[1].touchedTs, two[6].ts);
});
t('rthBarsForTouchLog drops the forming bar', () => {
  const r = rthBarsForTouchLog('2026-12-17', [{ et_min: 570, open: 1, high: 2, low: 0, close: 1 }, { et_min: 571, open: 1, high: 2, low: 0, close: 1 }], 571);
  assert.equal(r.length, 1); assert.equal(r[0].ts, '2026-12-17 09:30:00');
});
t('same level listed once per side (Globex overnight LONG + SHORT types) merges into one, each side keeps its own type + distances', () => {
  const mk = (dir, type, bp, kp) => ({ name: 'MPP', level: 100, refTypeFor: (d) => (d === dir ? type : null), distancesFor: () => ({ bouncePts: bp, breakPts: kp }) });
  const m = mergeSameLevels([mk('SHORT', 'MPP_FADE_SHORT_OVERNIGHT', 30, 12), mk('LONG', 'MPP_FADE_LONG_OVERNIGHT', 25, 9), { name: 'PD_VAH', level: 200, refTypeFor: () => null, distancesFor: D }]);
  assert.equal(m.length, 2);
  assert.equal(m[0].refTypeFor('SHORT'), 'MPP_FADE_SHORT_OVERNIGHT'); assert.equal(m[0].refTypeFor('LONG'), 'MPP_FADE_LONG_OVERNIGHT');
  assert.deepEqual(m[0].distancesFor('SHORT'), { bouncePts: 30, breakPts: 12 }); assert.deepEqual(m[0].distancesFor('LONG'), { bouncePts: 25, breakPts: 9 });
  const diffPx = mergeSameLevels([{ name: 'X', level: 1, distancesFor: D }, { name: 'X', level: 2, distancesFor: D }]);
  assert.equal(diffPx.length, 2, 'same name at a different price stays two levels');
});
console.log(`${n} passed`);
process.exit(0);
