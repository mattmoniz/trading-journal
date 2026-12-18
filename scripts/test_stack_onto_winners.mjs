// Tests for server/services/stackOntoWinners.js (2026-12-17, register row 651; design docs/STACK_ONTO_WINNERS_DESIGN_20261217.md).
// Pure core (decideStack, tightenedStop, isStackSeatType), applyStackTightStop with stubbed checks / query (no writes), isBusyAcrossFamilies' switch,
// and a read-only real-DB parity check: rthAdr20 vs the noise band reader's stored adr20 for the latest day (the same 20-session RTH range, the book's own).
// Run: node scripts/test_stack_onto_winners.mjs
import assert from 'node:assert/strict';
import { decideStack, tightenedStop, isStackSeatType, applyStackTightStop, stackCheck, rthAdr20, bookAdr20, STACK_ONTO_WINNERS, STACK_SEAT_PREFIXES } from '../server/services/stackOntoWinners.js';
import pool from '../server/db.js';

let groups = 0;
const group = async (name, fn) => { await fn(); groups++; console.log(`  ok  ${name}`); };
const CFG = { ...STACK_ONTO_WINNERS, enabled: true };
const pos = (setup_id, side, fill, extra = {}) => ({ setup_id, side, purpose: 'ENTRY', avg_fill_price: fill, filled_quantity: 1, ...extra });

await group('decideStack: reasons in order, fail closed', async () => {
  const base = { direction: 'LONG', price: 100, adr: 600, cfg: CFG };
  assert.equal(decideStack({ ...base, direction: null }).reason, 'NO_DIRECTION');
  assert.deepEqual([decideStack(base).busy, decideStack(base).reason], [false, 'FLAT']);
  assert.equal(decideStack({ ...base, rows: [{ id: 1, setup_type: 'NOISE_BAND_SHORT' }], positions: [pos(1, 'SELL', 110)] }).reason, 'OPPOSITE_ROW');
  assert.equal(decideStack({ ...base, rows: [{ id: 1, setup_type: 'NOISE_BAND_LONG' }], positions: [pos(1, 'SELL', 90)] }).reason, 'OPPOSITE_OR_EXIT_POSITION');
  assert.equal(decideStack({ ...base, rows: [{ id: 1, setup_type: 'NOISE_BAND_LONG' }], positions: [pos(1, 'BUY', 90), { ...pos(1, 'SELL', null), purpose: 'EXIT' }] }).reason, 'OPPOSITE_OR_EXIT_POSITION');
  assert.equal(decideStack({ ...base, rows: [{ id: 1, setup_type: 'NOISE_BAND_LONG' }] }).reason, 'PENDING_ENTRY', 'an ACTIVE row with no filled position');
  assert.equal(decideStack({ ...base, rows: [{ id: 1, setup_type: 'NOISE_BAND_LONG' }], positions: [pos(1, 'BUY', null, { filled_quantity: 0 })] }).reason, 'PENDING_ENTRY', 'a working entry');
  assert.equal(decideStack({ ...base, positions: [pos(9, 'BUY', 90)] }).reason, 'EXITING_POSITION', 'a position whose row is no longer ACTIVE');
  for (const f of [null, '', 0]) assert.equal(decideStack({ ...base, price: 27500, rows: [{ id: 1, setup_type: 'NOISE_BAND_LONG' }], positions: [pos(1, 'BUY', f)] }).reason, 'PENDING_ENTRY', `review 12-17: filled qty but fill price ${f} is not a winning long`);
  assert.equal(decideStack({ ...base, rows: [{ id: 1, setup_type: 'VACUUM_EXP_LONG' }], positions: [pos(1, 'BUY', 90)] }).reason, 'OTHER_FAMILY_HOLDER', 'review 12-17: only the six seats are stacked onto');
  const one = { rows: [{ id: 1, setup_type: 'NOISE_BAND_LONG' }], positions: [pos(1, 'BUY', 90)] };
  assert.equal(decideStack({ ...base, ...one, price: null }).reason, 'STALE_PRICE');
  const sh = { direction: 'SHORT', rows: [{ id: 1, setup_type: 'NOISE_BAND_SHORT' }], positions: [pos(1, 'SELL', 27500)], adr: 600, cfg: CFG };
  for (const price of [null, undefined, '', 0, NaN]) assert.equal(decideStack({ ...sh, price }).reason, 'STALE_PRICE', `short with price ${price}`);
  assert.equal(decideStack({ ...base, ...one, adr: null }).reason, 'NO_ADR');
  assert.equal(decideStack({ ...base, ...one, adr: 0 }).reason, 'NO_ADR');
  assert.equal(decideStack({ ...base, ...one, price: 90 }).reason, 'HOLDER_NOT_WINNING', 'flat at the fill is not winning');
  assert.equal(decideStack({ ...base, ...one, price: 89.75 }).reason, 'HOLDER_NOT_WINNING');
});

await group('decideStack: STACK vs STACK_TIGHT at triggerAdr x ADR20, every holder must win, longs and shorts', async () => {
  const two = { rows: [{ id: 1, setup_type: 'STRONG_OPEN_LONG' }, { id: 2, setup_type: 'BREAK_RUN_ON_LONG' }], positions: [pos(1, 'BUY', 100), pos(2, 'BUY', 150)] };
  const a = decideStack({ direction: 'LONG', ...two, price: 160, adr: 600, cfg: CFG });   // up 60 and 10; trigger 60
  assert.deepEqual([a.busy, a.reason, a.maxPnl, a.tightPts], [false, 'STACK_TIGHT', 60, 60]);
  const b = decideStack({ direction: 'LONG', ...two, price: 159.75, adr: 600, cfg: CFG });
  assert.deepEqual([b.busy, b.reason, b.tightPts], [false, 'STACK', null]);
  assert.equal(decideStack({ direction: 'LONG', ...two, price: 149, adr: 600, cfg: CFG }).reason, 'HOLDER_NOT_WINNING', 'one holder under water blocks');
  const s = decideStack({ direction: 'SHORT', rows: [{ id: 3, setup_type: 'OOB_ORB_SHORT' }], positions: [pos(3, 'SELL', 200)], price: 120, adr: 500, cfg: CFG });
  assert.deepEqual([s.reason, s.maxPnl, s.tightPts], ['STACK_TIGHT', 80, 50]);
  const d = decideStack({ direction: -1, rows: [{ id: 3, setup_type: 'OOB_ORB_SHORT' }], positions: [pos(3, 'SELL', 200)], price: 199, adr: 500, cfg: CFG });
  assert.equal(d.reason, 'STACK', 'numeric direction');
  const x = decideStack({ direction: 'LONG', rows: [{ id: 5, setup_type: 'NOISE_BAND_LONG' }], positions: [pos(5, 'BUY', 100)], excludeId: 5, price: 50, adr: 600, cfg: CFG });
  assert.equal(x.reason, 'FLAT', 'excludeId drops the row being entered');
});

await group('tightenedStop: on the tick, from the entry level, never looser', async () => {
  assert.equal(tightenedStop({ direction: 'LONG', entryLevel: 27500, stopLevel: 27350, tightPts: 65.15 }), 27434.75);
  assert.equal(tightenedStop({ direction: 'SHORT', entryLevel: 27500, stopLevel: 27650, tightPts: 65.15 }), 27565.25);
  assert.equal(tightenedStop({ direction: 'LONG', entryLevel: 27500, stopLevel: 27480, tightPts: 65 }), 27480, 'an already tighter stop stays');
  assert.equal(tightenedStop({ direction: 'SHORT', entryLevel: 27500, stopLevel: 27510, tightPts: 65 }), 27510);
  assert.equal(tightenedStop({ direction: 'LONG', entryLevel: 27500, stopLevel: 27350, tightPts: null }), 27350, 'no tight stop: unchanged');
  assert.equal(tightenedStop({ direction: 'LONG', entryLevel: null, stopLevel: 27350, tightPts: 65 }), 27350, 'no entry level: unchanged');
  assert.equal(tightenedStop({ direction: 'LONG', entryLevel: 27500, stopLevel: null, tightPts: 65 }), 27435);
  assert.equal(tightenedStop({ direction: 'SHORT', entryLevel: 27500, stopLevel: null, tightPts: 65 }), 27565, 'review 12-17: a null stop never becomes 0');
  assert.equal(tightenedStop({ direction: 'LONG', entryLevel: 27500, stopLevel: null, tightPts: null }), null);
});

await group('isStackSeatType: the six MNQ seats only (no MES twins, no other families)', async () => {
  for (const t of ['NOISE_BAND_LONG', 'STRONG_OPEN_SHORT', 'OOB_ORB_LONG', 'VOL_CONTROL_CLOSE_SHORT', 'GAP_REVERSAL_LONG', 'BREAK_RUN_IB_SHORT']) assert.ok(isStackSeatType(t), t);
  for (const t of ['OOB_ORB_MES_LONG', 'VOL_CONTROL_CLOSE_MES_SHORT', 'EXPIRY_WEEK_AM_MES_LONG', 'VACUUM_EXP_LONG', 'AMT_TELL_SHORT', 'EXPIRY_FRIDAY_SHORT', null]) assert.ok(!isStackSeatType(t), String(t));
  assert.equal(STACK_SEAT_PREFIXES.length, 6);
});

await group('applyStackTightStop: off / other type / flat = null; stacked tightens + records; not stacked records and keeps the stop', async () => {
  const writes = []; const q = async (sql, p) => { writes.push([sql, p]); return { rows: [{ id: p?.[0] }] }; };
  const row = { id: 77, setup_type: 'NOISE_BAND_LONG', entry_zone_low: 27500, stop_level: 27350 };
  assert.equal(await applyStackTightStop(row, { q, cfg: { ...CFG, enabled: false }, checkFn: async () => { throw new Error('must not run'); } }), null);
  assert.equal(await applyStackTightStop({ ...row, setup_type: 'OOB_ORB_MES_LONG' }, { q, cfg: CFG, checkFn: async () => { throw new Error('must not run'); } }), null);
  assert.equal(await applyStackTightStop({ ...row }, { q, cfg: CFG, checkFn: async () => ({ busy: false, reason: 'FLAT', stacked: false, holders: [] }) }), null);
  assert.equal(writes.length, 0);
  let seen = null;
  const r1 = { ...row };
  const rec = await applyStackTightStop(r1, { q, cfg: CFG, checkFn: async (dir, o) => { seen = [dir, o.excludeId]; return { busy: false, reason: 'STACK_TIGHT', stacked: true, holders: [{ setup_id: 5, fill: 27400, pnl_pts: 100 }], maxPnl: 100, tightPts: 65, price: 27500, priceTs: 't', adr: 650 }; } });
  assert.deepEqual(seen, ['LONG', 77]);
  assert.deepEqual([rec.stop_before, rec.stop_after, r1.stop_level, rec.trigger_pts], [27350, 27435, 27435, 65]);
  assert.equal(writes.length, 1); assert.match(writes[0][0], /UPDATE active_setups SET stop_level = \$2, stack_entry = \$3::jsonb WHERE id = \$1 AND status = 'ACTIVE' RETURNING id/);
  assert.equal(JSON.parse(writes[0][1][2]).reason, 'STACK_TIGHT');
  const r2 = { ...row }; const n0 = writes.length;
  const rec2 = await applyStackTightStop(r2, { q, cfg: CFG, checkFn: async () => ({ busy: true, reason: 'HOLDER_NOT_WINNING', stacked: false, holders: [{ setup_id: 5, pnl_pts: -3 }], maxPnl: -3, tightPts: null, price: 1, adr: 650 }) });
  assert.deepEqual([rec2.block, rec2.reason, r2.stop_level, writes.length], [true, 'HOLDER_NOT_WINNING', 27350, n0], 'review 12-17: an order-time failure BLOCKS the entry (no write, no wide-stop add)');
  const rec4 = await applyStackTightStop({ ...row }, { q: async () => ({ rows: [] }), cfg: CFG, checkFn: async () => ({ busy: false, reason: 'STACK_TIGHT', stacked: true, holders: [], maxPnl: 100, tightPts: 65, adr: 650 }) });
  assert.equal(rec4.recorded, false, 'review 12-17: a row no longer ACTIVE is not reported as tightened');
  const r3 = { ...row };
  await applyStackTightStop(r3, { q: async () => { throw new Error('db down'); }, cfg: CFG, checkFn: async () => ({ busy: false, reason: 'STACK_TIGHT', stacked: true, holders: [], maxPnl: 100, tightPts: 65, adr: 650 }) });
  assert.equal(r3.stop_level, 27350, 'a failed write leaves the row stop untouched');
});

await group('stackCheck: an error is busy (the one-position answer); MES root is busy', async () => {
  const e = await stackCheck('LONG', { q: async () => { throw new Error('x'); }, cfg: CFG });
  assert.deepEqual([e.busy, e.reason], [true, 'ERROR']);
  assert.equal((await stackCheck('LONG', { root: 'ES', cfg: CFG })).reason, 'NOT_MNQ');
  const calls = []; const q = async (sql) => { calls.push(sql); return { rows: [] }; };
  const f = await stackCheck('LONG', { q, cfg: CFG, priceFn: async () => { throw new Error('flat needs no price'); }, adrFn: async () => { throw new Error('no adr'); } });
  assert.deepEqual([f.busy, f.reason], [false, 'FLAT']);
  assert.match(calls[0], /^SELECT id, setup_type FROM active_setups/);
});

await group('the shipped switch is ON (user Yes 2026-12-17 13:25; off again = false + a restart)', async () => {
  assert.equal(STACK_ONTO_WINNERS.enabled, true);
});

await group('bookAdr20 / rthAdr20 (real DB, read-only): the reader value when present; the SQL fallback within 1% of it', async () => {
  const nb = (await pool.query(`SELECT trade_date::text AS d, adr20::float AS a FROM noise_band_events WHERE adr20 IS NOT NULL AND trade_date = CURRENT_DATE ORDER BY id DESC LIMIT 1`)).rows[0];
  const sql = await rthAdr20(), book = await bookAdr20();
  if (!nb) { console.log('      (no noise band reader row today: parity skipped)', sql, book); assert.equal(book.source, sql ? 'RTH_SQL_FALLBACK' : null); return; }
  console.log(`      noise band ${nb.d} adr20 ${nb.a.toFixed(2)}; bookAdr20 ${book.adr?.toFixed(2)} (${book.source}); SQL fallback ${sql?.toFixed(2)}`);
  assert.deepEqual([book.adr, book.source], [nb.a, 'NOISE_BAND_READER']);
  assert.ok(sql != null && Math.abs(sql - nb.a) / nb.a < 0.01, `rthAdr20 ${sql} vs reader ${nb.a}`);
  const fb = await bookAdr20(async (q, p) => (/noise_band_events/.test(q) ? { rows: [] } : pool.query(q, p)));
  assert.deepEqual([fb.source, fb.adr], ['RTH_SQL_FALLBACK', sql], 'before the first reader check: the SQL range');
});

await pool.end();
console.log(`\n${groups} stack-onto-winners checks pass`);
