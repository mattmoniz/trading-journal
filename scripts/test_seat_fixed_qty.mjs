// Unit checks for the fixed per-seat Sim1 size (propCushionSizing.js SEAT_FIXED_QTY, 2026-12-17, register row 654). No DB writes.
import assert from 'node:assert/strict';
import { resolveEntryQuantity, seatFixedQty, SEAT_FIXED_QTY } from '../server/services/sierraChart/propCushionSizing.js';
const noDb = async () => { throw new Error('no DB expected'); };
let n = 0; const ok = (c, m) => { assert.ok(c, m); n++; };
ok(SEAT_FIXED_QTY.enabled === true, 'switch on');
ok(seatFixedQty('NOISE_BAND_LONG')?.qty === 2 && seatFixedQty('NOISE_BAND_SHORT')?.qty === 2, 'noise band long and short = 2');
ok(seatFixedQty('STRONG_OPEN_LONG') === null && seatFixedQty('BREAK_RUN_ON_LONG') === null && seatFixedQty(null) === null, 'other seats untouched');
ok(seatFixedQty('NOISE_BAND_LONG', { ...SEAT_FIXED_QTY, enabled: false }) === null, 'off = no rule');
let r = await resolveEntryQuantity('NOISE_BAND_LONG', { q: noDb, simFn: () => true });
ok(r.qty === 2 && r.reason.startsWith('seat_fixed_2'), `Sim1 noise band -> 2 (${JSON.stringify(r)})`);
r = await resolveEntryQuantity('NOISE_BAND_LONG', { q: noDb, simFn: () => false });
ok(r.qty === 1 && r.reason === 'default_1', 'off Sim1 -> 1');
r = await resolveEntryQuantity('NOISE_BAND_SHORT', { q: noDb, simFn: () => true, fixedCfg: { ...SEAT_FIXED_QTY, enabled: false } });
ok(r.qty === 1, 'switch off -> 1 (noise band is not a cushion seat)');
r = await resolveEntryQuantity('GAP_REVERSAL_LONG', { q: noDb, simFn: () => true });
ok(r.qty === 1 && r.reason === 'default_1', 'gap reversal stays 1');
console.log(`test_seat_fixed_qty: ${n} passed`); process.exit(0);
