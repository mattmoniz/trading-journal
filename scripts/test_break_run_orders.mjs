#!/usr/bin/env node
// Safety net for BREAK_RUN_ON_ / BREAK_RUN_IB_ LONG / SHORT Sim1 orders (server/services/breakRunOrders.js; docs/BREAK_RUN_SIM1_DESIGN_20261205.md, register rows 325 / 328).
// Writes NOTHING that persists: every INSERT runs against the real schema inside a transaction that is always rolled back (cv-076); no alarm path is exercised.
import assert from 'node:assert/strict';
import { BREAK_RUN_ORDERS, T1_LABEL, TICK, setupTypeOf, addMin, grid, firstCross, geometry, detectBreaks, buildEventInsert, buildInsert, priceMismatch, decideEntry, shouldScan, detectStep, priorClosePlace, priorCloseRef, priorDays, isoWeekOf, priorWeekDown, priorDaySegments,
  considerEntries, isShortSession, buildRetestInsert, RETEST_T1_LABEL, retestTypeOf } from '../server/services/breakRunOrders.js';
import { simulateFill, walkExit, decideRetest, deadlineOf, floorMinute } from '../server/services/breakRetest.js';
import { NO_ESCALATION_PREFIXES } from '../server/services/sierraChart/orderSweep.js';
import { guardShadowSql } from '../server/services/strategyOrderCore.js';
import { getClient } from '../server/db.js';
import { isOrderEligible } from '../server/services/sierraChart/orderEligibility.js';
import { wantsMarketEntry, isCollarExempt } from '../server/services/sierraChart/orderSweep.js';
import { isSim1SwitchExempt } from '../server/services/sierraChart/sim1SwitchGate.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from '../server/services/setupEligibility.js';
import { isBreakRetestType, isAmtTellSimExempt, isBreakRunType, isOpenHalfHourType, DESIGNED_TIMEOUT_EXIT_PREFIXES, MARKET_MECHANICS_PREFIXES, setupKind, resolveDirection } from '../server/config/setupTypes.js';
import { classifySimExitModel } from '../server/lib/simExitModel.js';

let n = 0;
const t = (name, fn) => Promise.resolve(fn()).then(() => { n++; console.log('  ok ', name); });
const D = '2026-12-07', P = '2026-12-06', TYPES = ['BREAK_RUN_ON_LONG', 'BREAK_RUN_ON_SHORT', 'BREAK_RUN_IB_LONG', 'BREAK_RUN_IB_SHORT'];
const bar = (ts, o, h, l, c, contract = 'NQH27') => ({ ts, contract, open: o, high: h, low: l, close: c });
// A night of `nb` one-minute bars from 18:00 with the range [27500, 27600] and a last close of 27550, then the cash bars given as [o, h, l, c] from 09:30.
const session = (cash, { nb = 320, contract = 'NQH27' } = {}) => {
  const night = Array.from({ length: nb }, (_, k) => bar(addMin(`${P} 18:00:00`, k), 27550, k === 5 ? 27600 : 27560, k === 9 ? 27500 : 27540, 27550, contract));
  return [...night, ...cash.map((b, k) => bar(addMin(`${D} 09:30:00`, k), ...b))];
};
const inside = (k) => Array.from({ length: k }, () => [27550, 27560, 27540, 27550]);

await t('type helpers: four types, sim-only exemption, designed timeout, market entry without the collar, switch-exempt, on the roster, NOT in the step-down family', () => {
  assert.deepEqual([setupTypeOf('ON', 1), setupTypeOf('ON', -1), setupTypeOf('IB', 1), setupTypeOf('IB', -1)], TYPES);
  for (const st of TYPES) {
    assert.ok(isBreakRunType(st) && !isOpenHalfHourType(st) && st.length <= 60);
    assert.ok(!MARKET_MECHANICS_PREFIXES.some((p) => st.startsWith(p)), 'must stay out of the nightly step-down family'); assert.notEqual(setupKind(st), 'MARKET_MECHANICS');
    assert.equal(isSim1SwitchExempt(st), true); assert.equal(wantsMarketEntry({ setup_type: st }), true); assert.equal(isCollarExempt(st), true);
    assert.equal(isSim1RosterLogOnly(st), false, 'on the Sim1 trade roster'); assert.ok(SIM1_TRADE_ROSTER.types.get(st).leaves.length > 10);
  }
  assert.ok(!isBreakRunType('BRACKET_BREAKOUT_LONG') && DESIGNED_TIMEOUT_EXIT_PREFIXES.includes('BREAK_RUN_'));
  process.env.DTC_AUTO_REARM_SAFE = 'false'; assert.equal(isAmtTellSimExempt('BREAK_RUN_ON_LONG'), false, 'no exemption off a simulated profile');
  process.env.DTC_AUTO_REARM_SAFE = 'true'; assert.equal(isAmtTellSimExempt('BREAK_RUN_IB_SHORT'), true);
  assert.equal(classifySimExitModel({ setup_type: 'BREAK_RUN_ON_LONG', price_at_detection: 27599, entry_zone_low: 27599, entry_zone_high: 27599, t1_level: 27698 }), 'STOP_TARGET_EXPIRY');
  assert.equal(resolveDirection({ setup_type: 'BREAK_RUN_IB_SHORT', entry_zone_low: 100, entry_zone_high: 100, stop_level: 110, t1_level: 90 }), 'SHORT');
  assert.ok(T1_LABEL.length <= 100 && TICK === 0.25);
});
await t('grid, geometry and firstCross: the research rules (a tick beyond the edge with the prior close inside; target and stop moved away from the entry)', () => {
  assert.deepEqual([grid(100.1, true), grid(100.1, false), grid(100.25, true), grid(100.25, false)], [100.25, 100, 100.25, 100.25]);
  assert.deepEqual(geometry(27599, 1, 27600, 27500), { dist: 99, target: 27698, stop: 27574.25 });
  assert.deepEqual(geometry(27499.5, -1, 27600, 27500), { dist: 100.5, target: 27399, stop: 27524.75 });   // short: a stop of 27524.625 moves up to the grid, away from the entry
  assert.equal(geometry(27490, 1, 27600, 27500), null);
  const fc = (bars, p0 = 27550) => firstCross(bars.map((b) => ({ open: b[0], high: b[1], low: b[2], close: b[3] })), 27600, 27500, p0);
  assert.equal(fc([[27550, 27600, 27540, 27590]]), null, 'a touch of the edge is not a break');
  assert.deepEqual(fc([[27550, 27590, 27540, 27580], [27580, 27600.25, 27570, 27598]]), { j: 1, kind: ['BO', 'H'] });
  assert.deepEqual(fc([[27550, 27560, 27499.75, 27510]]), { j: 0, kind: ['BO', 'L'] });
  assert.deepEqual(fc([[27550, 27601, 27499, 27550]]), { j: 0, kind: null }, 'both edges in one bar');
  assert.deepEqual(fc([[27610, 27620, 27599.75, 27605]], 27610), { j: 0, kind: ['RE', 'H'] }, 'from outside, coming back in is a re-entry, not a break');
});
await t('detectBreaks: a break is recorded only once its bar has closed; the entry reference is the next bar\'s open; every no-trade state', () => {
  const cashA = [[27550, 27590, 27545, 27585], [27585, 27600.25, 27580, 27598], [27599, 27601, 27597, 27600]];
  let r = detectBreaks(session(cashA.slice(0, 2)), { tradeDate: D, nowEt: `${D} 09:31:30` });
  assert.deepEqual([r.ON, r.IB], [null, null], 'the break bar is still forming: nothing yet');
  r = detectBreaks(session(cashA), { tradeDate: D, nowEt: `${D} 09:32:03` });
  assert.deepEqual(r.ON, { state: 'OK', H: 27600, L: 27500, n: 320, breakTs: `${D} 09:31:00`, contract: 'NQH27', edge: 'H', dir: 1, action: 'LONG', firedAt: `${D} 09:32:00`, expiresAt: `${D} 16:00:00`,
    pxRef: 27599, pxFrom: 'NEXT_OPEN', dist: 99, stop: 27574.25, target: 27698 });
  assert.equal(r.IB, null, 'the first hour is not over');
  r = detectBreaks(session(cashA.slice(0, 2)), { tradeDate: D, nowEt: `${D} 09:32:21` });
  assert.deepEqual([r.ON.state, r.ON.pxFrom, r.ON.pxRef], ['OK', 'BREAK_CLOSE', 27598], 'no next bar 20 s into the next minute: the break bar\'s close is the reference');
  assert.equal(detectBreaks(session([[27550, 27601, 27499, 27550], [27550, 27560, 27540, 27550]]), { tradeDate: D, nowEt: `${D} 09:31:05` }).ON.state, 'TWO_AT_ONCE');
  assert.equal(detectBreaks(session(cashA, { nb: 250 }), { tradeDate: D, nowEt: `${D} 09:32:03` }).ON.state, 'THIN_NIGHT');
  const sh = detectBreaks(session(cashA), { tradeDate: D, nowEt: `${D} 09:32:03`, shortSession: true }); assert.deepEqual([sh.ON, sh.IB], [{ state: 'SHORT_SESSION' }, null], 'a holiday or half day is recorded, never traded');
  assert.deepEqual([isShortSession('2026-12-07'), isShortSession('2026-12-24'), isShortSession('2026-11-26'), isShortSession('2025-01-20')], [false, true, true, true], 'the market calendar marks half days and holiday sessions');
  const mixed = session(cashA); mixed[10].contract = 'NQZ26'; assert.equal(detectBreaks(mixed, { tradeDate: D, nowEt: `${D} 09:32:03` }).ON.state, 'MIXED_CONTRACT');
  const ib = [...Array.from({ length: 60 }, (_, k) => [27550, k === 3 ? 27580 : 27560, k === 7 ? 27520 : 27540, 27550]), ...inside(14), [27550, 27555, 27519.75, 27525], [27524, 27530, 27520, 27522]];
  r = detectBreaks(session(ib), { tradeDate: D, nowEt: `${D} 10:45:04` });
  assert.deepEqual([r.ON, r.IB.state, r.IB.action, r.IB.H, r.IB.L, r.IB.breakTs, r.IB.firedAt, r.IB.pxRef, r.IB.dist, r.IB.target, r.IB.stop],
    [null, 'OK', 'SHORT', 27580, 27520, `${D} 10:44:00`, `${D} 10:45:00`, 27524, 56, 27468, 27538], 'first-hour range broken down; the overnight range still unbroken');
  const gap = [...inside(58), ...inside(3)].map((b, k) => bar(addMin(`${D} 09:30:00`, k < 58 ? k : k + 2), ...b));   // two minutes of the first hour are missing
  assert.equal(detectBreaks([...session([]), ...gap], { tradeDate: D, nowEt: `${D} 10:33:00` }).IB.state, 'IB_INCOMPLETE');
  const quiet = detectBreaks(session(inside(331)), { tradeDate: D, nowEt: `${D} 15:01:30` });
  assert.deepEqual([quiet.ON.state, quiet.IB.state], ['NO_BREAK', 'NO_BREAK'], 'no break before 15:00: one final no-trade row for each range');
  assert.deepEqual([detectBreaks(session(inside(200)), { tradeDate: D, nowEt: `${D} 12:50:00` }).ON, detectBreaks([], { tradeDate: D, nowEt: `${D} 12:50:00` }).ON], [null, null]);
});
await t('shouldScan: weekdays, each range from its own watch start (ON 09:30, IB 10:30) to 15:06:00, and only while it has no row yet', () => {
  const c = (sec, dow = 1) => ({ sec, dow });
  assert.equal(shouldScan({ clock: c(570 * 60 - 1), recorded: new Set() }), false); assert.equal(shouldScan({ clock: c(570 * 60), recorded: new Set() }), true);
  assert.equal(shouldScan({ clock: c(900 * 60 + 360), recorded: new Set() }), true); assert.equal(shouldScan({ clock: c(900 * 60 + 361), recorded: new Set() }), false); assert.equal(shouldScan({ clock: c(700 * 60, 6), recorded: new Set() }), false);
  assert.equal(shouldScan({ clock: c(700 * 60), recorded: new Set(['ON']) }), true); assert.equal(shouldScan({ clock: c(630 * 60 - 1), recorded: new Set(['ON']) }), false, 'no bar query between the overnight reading and 10:30'); assert.equal(shouldScan({ clock: c(630 * 60), recorded: new Set(['ON']) }), true); assert.equal(shouldScan({ clock: c(700 * 60), recorded: new Set(['ON', 'IB']) }), false);
});
const ev0 = { id: 1, root: 'NQ', trade_date: D, range_kind: 'ON', fired_at: `${D} 09:32:00`, expires_at: `${D} 16:00:00`, state: 'OK', action: 'LONG', dir: 1, px_ref: 27599, stop_px: 27574.25, target_px: 27698, px_from: 'NEXT_OPEN', late_sec: 3, age_sec: 5 };
const ok = { off: false, sim: true, armed: true, busy: false, lastClose: 27601, earlyClose: false, rosterLogOnly: false, place: 0.5, weekDown: true };
await t('decideEntry and priceMismatch: every branch; every state fits link_status varchar(24); the roster check is last', () => {
  assert.equal(priceMismatch(ev0, 27601), false); assert.equal(priceMismatch(ev0, 27599 + 12.5), true, 'more than half the stop distance away'); assert.equal(priceMismatch(ev0, null), true);
  const d = (e, c) => decideEntry({ ...ev0, ...e }, { ...ok, ...c });
  assert.deepEqual(d({}, {}), { action: 'INSERT' });
  // 2026-12-07: the feed shows a minute only after it ends, so a fresh break whose entry bar has not arrived is ordered on the break bar's close (orderOnBreakBar)
  assert.deepEqual(d({ px_from: 'BREAK_CLOSE', late_sec: 21, age_sec: 23 }, {}), { action: 'INSERT' }, 'the complete break bar, 21 s after the tested entry: ordered');
  assert.deepEqual(decideEntry({ ...ev0, px_from: 'BREAK_CLOSE' }, ok, { ...BREAK_RUN_ORDERS, orderOnBreakBar: false }), { action: 'SKIP', state: 'SKIPPED_NO_NEXT_BAR' }, 'the switch off: the old rule');
  for (const [c, want] of [[{ armed: false }, 'SKIPPED_DISARMED'], [{ sim: false }, 'SKIPPED_NOT_SIM'], [{ busy: true }, 'SKIPPED_BUSY'], [{ lastClose: null }, 'SKIPPED_PRICE_CHECK'], [{ off: true }, 'SKIPPED_DISABLED'], [{ rosterLogOnly: true }, SIM1_TRADE_ROSTER.reason], [{ earlyClose: true }, 'SKIPPED_EARLY_CLOSE']])
    assert.deepEqual(d({ px_from: 'BREAK_CLOSE' }, c), { action: 'SKIP', state: want }, `break-bar path keeps every other guard: ${want}`);
  for (const [e, c, want] of [[{ state: 'NO_BREAK', action: 'NONE' }, {}, ['NONE', 'NO_BREAK']], [{ stop_px: 27700 }, {}, ['NONE', 'SKIPPED_GEOMETRY']], [{}, { off: true }, ['SKIP', 'SKIPPED_DISABLED']],
    [{}, { sim: false }, ['SKIP', 'SKIPPED_NOT_SIM']], [{ age_sec: 31 }, {}, ['SKIP', 'SKIPPED_LATE']], [{ late_sec: null }, {}, ['SKIP', 'SKIPPED_LATE']], [{ px_from: 'BREAK_CLOSE', late_sec: 31 }, {}, ['SKIP', 'SKIPPED_LATE']], [{ px_from: 'OTHER' }, {}, ['SKIP', 'SKIPPED_NO_NEXT_BAR']], [{ px_from: null }, {}, ['SKIP', 'SKIPPED_NO_NEXT_BAR']], [{}, { earlyClose: true }, ['SKIP', 'SKIPPED_EARLY_CLOSE']],
    [{}, { armed: false }, ['SKIP', 'SKIPPED_DISARMED']], [{}, { lastClose: null }, ['SKIP', 'SKIPPED_PRICE_CHECK']], [{}, { busy: true }, ['SKIP', 'SKIPPED_BUSY']],
    [{}, { rosterLogOnly: true }, ['SKIP', SIM1_TRADE_ROSTER.reason]], [{}, { rosterLogOnly: true, busy: true }, ['SKIP', 'SKIPPED_BUSY']]]) {
    const r = d(e, c); assert.deepEqual([r.action, r.state], want); assert.ok(r.state.length <= 24);
  }
});
await t('row 391 prior-close filter: longs at or under the frozen cut-off, or with no reading, are not ordered; shorts untouched; the switch turns it off', async () => {
  const d = (e, c, cfg) => decideEntry({ ...ev0, ...e }, { ...ok, ...c }, cfg), cut = BREAK_RUN_ORDERS.longMinAbovePriorClose;
  assert.equal(cut, 0.16829074858764467, 'the tested cut-off (power.json q1), unchanged');
  for (const [c, want] of [[{ place: 0.10 }, 'SKIPPED_PRIOR_CLOSE'], [{ place: cut }, 'SKIPPED_PRIOR_CLOSE'], [{ place: -0.3 }, 'SKIPPED_PRIOR_CLOSE'], [{ place: null }, 'SKIPPED_NO_PRIOR_CLOSE'], [{ place: NaN }, 'SKIPPED_NO_PRIOR_CLOSE'],
    [{ place: 0.10, busy: true }, 'SKIPPED_BUSY'], [{ place: 0.10, rosterLogOnly: true }, 'SKIPPED_PRIOR_CLOSE']]) { const r = d({}, c); assert.deepEqual(r, { action: 'SKIP', state: want }, JSON.stringify(c)); assert.ok(`GUARD_${want}`.length <= 40 && want.length <= 24); }
  assert.deepEqual(d({}, { place: cut + 1e-6 }), { action: 'INSERT' }, 'just above the cut-off: ordered');
  assert.deepEqual(d({ action: 'SHORT', dir: -1, stop_px: 27623.75, target_px: 27500 }, { place: null }), { action: 'INSERT' }, 'a short is never filtered');
  assert.deepEqual(d({}, { place: 0.10 }, { ...BREAK_RUN_ORDERS, longPriorCloseFilter: false }), { action: 'INSERT' }, 'the switch off: as before');
  assert.equal(priorClosePlace({ range_high: 27600, contract: 'NQZ6' }, { adr: 400, prevClose: 27500, contract: 'NQZ6' }), 0.25);
  assert.equal(priorClosePlace({ range_high: 27600, contract: 'NQH7' }, { adr: 400, prevClose: 27500, contract: 'NQZ6' }), null, 'a roll between the two days: no reading');
  assert.equal(priorClosePlace({ range_high: 27600 }, null), null); assert.equal(priorClosePlace({ range_high: null }, { adr: 400, prevClose: 1 }), null);
  const days = Array.from({ length: 21 }, (_, i) => ({ td: `d${i}`, h: 100 + i, l: 100 - i, c: 50 + i, contract: 'NQZ6' }));
  const ref = priorCloseRef(days); assert.deepEqual([ref.prevClose, ref.prevDate, ref.contract], [50, 'd0', 'NQZ6']); assert.equal(ref.adr, days.slice(0, 20).reduce((a, x) => a + (x.h - x.l), 0) / 20, 'ADR20 = the 20 dates before today only');
  assert.equal(priorCloseRef(days.slice(0, 19)), null, 'fewer than 20 dates: no reading');
  const real = await priorDays(new Date().toLocaleString('sv-SE', { timeZone: 'America/New_York' }).slice(0, 10));                     // read-only on the real bars
  assert.ok(real.length >= 20, 'the real bars give 20 prior trade dates'); assert.ok(real.every((r, i) => i === 0 || r.td < real[i - 1].td), 'newest first'); assert.ok(real.every((r) => ![0, 6].includes(new Date(`${r.td}T12:00:00Z`).getUTCDay())), 'no weekend trade date');
});
await t('down-week gate (2026-12-17): ISO weeks, the prior-week reading (week_flag parity rules), decideEntry order, fail-closed', async () => {
  assert.deepEqual(['2026-12-17', '2027-01-01', '2021-01-04', '2024-12-30', '2026-12-14', '2026-12-13'].map(isoWeekOf), ['2026-51', '2026-53', '2021-01', '2025-01', '2026-51', '2026-50']);
  // pieces as priorDaySegments() returns them: one per trade date and contract; a full day runs 18:00 the evening before to the 16:59 bar
  const seg = (td, c, { o = null, contract = 'NQH7', t0 = '00:00:00', t1 = '16:59:00' } = {}) => ({ td, c, o: o ?? c, contract, t0: `${td} ${t0}`, t1: `${td} ${t1}` });
  const wk = [seg('2026-12-04', 100), seg('2026-12-07', 98), seg('2026-12-08', 97), seg('2026-12-09', 99), seg('2026-12-10', 96), seg('2026-12-11', 95), seg('2026-12-14', 120)];
  assert.deepEqual(priorWeekDown(wk, '2026-12-15'), { down: true, week: '2026-50', n: 5, net: -5 }, 'Tuesday: last week (12-07..12-11) closed 5 lower; this Monday is ignored');
  assert.deepEqual(priorWeekDown([...wk].reverse(), '2026-12-15'), { down: true, week: '2026-50', n: 5, net: -5 }, 'order-free');
  assert.equal(priorWeekDown(wk.map((x) => (x.td === '2026-12-11' ? { ...x, c: 110 } : x)), '2026-12-14').down, false, 'closed higher: an up week');
  assert.equal(priorWeekDown(wk.filter((x) => !['2026-12-08', '2026-12-09'].includes(x.td)), '2026-12-14').down, null, '3 trade dates: no reading');
  assert.equal(priorWeekDown(wk.slice(1), '2026-12-14').down, null, 'the week\'s first day has no day before it: no reading');
  assert.equal(priorWeekDown(wk.map((x) => (x.td === '2026-12-11' ? { ...x, c: 100 } : x)), '2026-12-14').down, null, 'net exactly 0: no reading');
  assert.equal(priorWeekDown([], '2026-12-14').down, null); assert.equal(priorWeekDown(null, '2026-12-14').down, null);
  // review finding 1: the DB rolls at MIDNIGHT inside a session: old contract 18:00-23:59, new contract from 00:00; both pieces count, the spread never does
  const split = [seg('2026-12-04', 100, { contract: 'NQZ6' }), seg('2026-12-07', 98, { contract: 'NQZ6' }), seg('2026-12-08', 97, { contract: 'NQZ6' }),
    { td: '2026-12-09', contract: 'NQZ6', o: 97, c: 95, t0: '2026-12-08 18:00:00', t1: '2026-12-08 23:59:00' },            // old contract, evening: 95 - 97 = -2
    { td: '2026-12-09', contract: 'NQH7', o: 395, c: 390, t0: '2026-12-09 00:00:00', t1: '2026-12-09 16:59:00' },           // new contract (+300 spread): 390 - 395 = -5
    seg('2026-12-10', 392), seg('2026-12-11', 391), seg('2026-12-14', 400)];
  assert.deepEqual(priorWeekDown(split, '2026-12-14'), { down: true, week: '2026-50', n: 5, net: -2 + -1 + (-2 + -5) + 2 + -1 }, 'a midnight roll: both pieces, no spread');
  // review finding 2: a week missing from the DB is not replaced by an older one
  assert.equal(priorWeekDown(wk.filter((x) => x.td < '2026-12-07'), '2026-12-15').down, null, 'no bars for last week: no reading');
  assert.equal(priorWeekDown(wk, '2026-12-22').down, null, 'the week before is 2026-51, absent here: no reading (never 2026-50)');
  // review finding 3: a cut-short day (ingest gap / sleep) gives no reading unless the calendar says it is a half day
  const cut = wk.map((x) => (x.td === '2026-12-10' ? { ...x, t1: '2026-12-10 11:12:00' } : x));
  assert.equal(priorWeekDown(cut, '2026-12-14').down, null, 'a day ending 11:12: no reading');
  assert.equal(priorWeekDown(cut, '2026-12-14', (td) => td === '2026-12-10').down, true, 'the same day on the half-day calendar: counted');
  assert.equal(priorWeekDown(wk.map((x) => (x.td === '2026-12-10' ? { ...x, t1: '2026-12-09 23:59:00' } : x)), '2026-12-14').down, null, 'a day with only evening bars: no reading');
  const d = (c, cfg) => decideEntry(ev0, { ...ok, ...c }, cfg);
  assert.equal(BREAK_RUN_ORDERS.downWeekOnly, true); assert.equal(BREAK_RUN_ORDERS.enabled, true);
  assert.deepEqual(d({ weekDown: false }), { action: 'SKIP', state: 'SKIPPED_UP_WEEK' }); assert.deepEqual(d({ weekDown: null }), { action: 'SKIP', state: 'SKIPPED_NO_WEEK' }); assert.deepEqual(d({ weekDown: undefined }), { action: 'SKIP', state: 'SKIPPED_NO_WEEK' });
  assert.deepEqual(d({ weekDown: true }), { action: 'INSERT' }); assert.deepEqual(d({ weekDown: false }, { ...BREAK_RUN_ORDERS, downWeekOnly: false }), { action: 'INSERT' }, 'the switch off: every week');
  assert.deepEqual(d({ weekDown: false, busy: true }), { action: 'SKIP', state: 'SKIPPED_BUSY' }, 'busy keeps its own reason'); assert.deepEqual(d({ weekDown: false, place: 0.01 }), { action: 'SKIP', state: 'SKIPPED_UP_WEEK' }, 'the week before the prior-close filter');
  assert.deepEqual(d({ weekDown: false, sim: false }), { action: 'SKIP', state: 'SKIPPED_NOT_SIM' });
  for (const st of ['SKIPPED_UP_WEEK', 'SKIPPED_NO_WEEK']) assert.ok(st.length <= 24 && `GUARD_${st}`.length <= 40 && /^[A-Z0-9_]+$/.test(st));
});
await t('isOrderEligible: refused outright off a simulated profile; on one, never refused by the roster or the Sim1 switch (only the kill switch may refuse)', async () => {
  const was = process.env.DTC_AUTO_REARM_SAFE;
  try {
    process.env.DTC_AUTO_REARM_SAFE = 'false';
    for (const st of TYPES) { const r = await isOrderEligible(st, null); assert.equal(r.eligible, false); assert.match(r.reason, /Sim1-only forward test \(breakRunOrders/); }
    process.env.DTC_AUTO_REARM_SAFE = 'true';
    for (const st of TYPES) { const r = await isOrderEligible(st, null); if (!r.eligible) assert.match(r.reason, /kill switch/, `${st} may only be refused by the kill switch, got: ${r.reason}`); }
  } finally { process.env.DTC_AUTO_REARM_SAFE = was; }
});
await t('the WHOLE loop on the real schema (rolled back): detection writes one event a range, once; a fresh break -> ONE ACTIVE row, linked, one sweep; both ranges may be open in one direction; every non-order path', async () => {
  const c = await getClient();
  try {
    await c.query('BEGIN');
    const q = c.query.bind(c); let sweeps = 0;
    // 2026-12-07: real rows of this type now exist, so the loop runs on a root of its own (ZZ) and counts / deletes ONLY the rows it makes: no real row is read, locked or deleted.
    BREAK_RUN_ORDERS.retestAddOn = false;   // 2026-12-08: this test is break and run alone; the retest add-on has its own test below
    BREAK_RUN_ORDERS.root = 'ZZ'; const baseId = Number((await q('SELECT COALESCE(max(id), 0) AS m FROM active_setups')).rows[0].m);
    const cashA = [[27550, 27590, 27545, 27585], [27585, 27600.25, 27580, 27598], [27599, 27601, 27597, 27600]];
    const dd = { q, now: new Date(`${D}T14:32:03Z`), barsFn: async () => session(cashA) };                                             // 09:32:03 New York on a Monday no real row exists for
    assert.equal(await detectStep(dd), 1); assert.equal(await detectStep(dd), 0, 'the same reading is never written twice');
    const e1 = (await q(`SELECT range_kind, state, action, dir, break_ts::text AS b, fired_at::text AS f, expires_at::text AS x, px_ref::float AS p, stop_px::float AS s, target_px::float AS t, range_high::float AS h, range_low::float AS l, px_from, n_range_bars AS n
      FROM break_run_events WHERE root = 'ZZ' AND trade_date = $1`, [D])).rows;
    assert.deepEqual(e1, [{ range_kind: 'ON', state: 'OK', action: 'LONG', dir: 1, b: `${D} 09:31:00`, f: `${D} 09:32:00`, x: `${D} 16:00:00`, p: 27599, s: 27574.25, t: 27698, h: 27600, l: 27500, px_from: 'NEXT_OPEN', n: 320 }]);
    const again = buildEventInsert('ON', { state: 'NO_BREAK' }, { root: 'ZZ', tradeDate: D }); assert.equal((await q(again.sql, again.params)).rows.length, 0, 'one row per session and range');
    await q(`DELETE FROM break_run_events WHERE root = 'ZZ' AND trade_date = $1`, [D]);
    const deps = (over = {}) => ({ q, weekFn: async () => ({ down: true, week: '2026-50', n: 5, net: -100 }), lastCloseFn: async () => 27601, busyFn: async () => false, earlyCloseFn: () => false, armedFn: () => true, simFn: () => true, offFn: () => false, rosterFn: () => false,
      fireTagsFn: async () => ({}), sweepFn: () => { sweeps++; }, timelineFn: async () => {}, priorRefFn: async () => ({ adr: 100, prevClose: 27500, contract: null }), ...over });
    const ev = (o = {}) => q(`INSERT INTO break_run_events (root, trade_date, range_kind, state, action, dir, edge, break_ts, fired_at, expires_at, range_high, range_low, px_ref, px_from, dist, stop_px, target_px, detected_at)
        VALUES ('ZZ', ${o.day ?? 'CURRENT_DATE'}, $1, $2, $3, $4, 'H', NOW()::timestamp - make_interval(secs => $5 + 60), NOW()::timestamp - make_interval(secs => $5), NOW()::timestamp + interval '2 hours', 27600, 27500, $6, $9, 99, $7, $8,
          NOW()::timestamp - make_interval(secs => $5) + interval '3 seconds') RETURNING id`,
      [o.kind ?? 'ON', o.state ?? 'OK', o.action ?? 'LONG', o.action === 'NONE' ? null : (o.dir ?? 1), o.age ?? 6, o.action === 'NONE' ? null : 27599, o.action === 'NONE' ? null : (o.dir === -1 ? 27623.75 : 27574.25), o.action === 'NONE' ? null : (o.dir === -1 ? 27500 : 27698), o.pxFrom ?? 'NEXT_OPEN']);
    const evRow = async (id) => (await q('SELECT link_status, setup_id FROM break_run_events WHERE id = $1', [id])).rows[0];
    const setup = async (id) => (await q('SELECT setup_type, status, origin_status, suppression_reason, stop_level::float AS s, t1_level::float AS t, entry_zone_low::float AS e, t1_label FROM active_setups WHERE id = $1', [id])).rows[0];
    const mine = async () => Number((await q(`SELECT count(*) AS n FROM active_setups WHERE setup_type LIKE 'BREAK\\_RUN\\_%' AND id > $1`, [baseId])).rows[0].n);
    const wipe = async () => { await q(`DELETE FROM active_setups WHERE setup_type LIKE 'BREAK\\_RUN\\_%' AND id > $1`, [baseId]); await q(`DELETE FROM break_run_events WHERE root = 'ZZ'`); };
    assert.equal(await mine(), 0, 'no row made by this loop yet');
    let id = (await ev()).rows[0].id; await considerEntries(deps()); let r = await evRow(id);
    assert.equal(r.link_status, 'LINKED');
    assert.deepEqual(await setup(r.setup_id), { setup_type: 'BREAK_RUN_ON_LONG', status: 'ACTIVE', origin_status: 'ACTIVE', suppression_reason: null, s: 27574.25, t: 27698, e: 27599, t1_label: T1_LABEL });
    assert.deepEqual([sweeps, await mine()], [1, 1]); await considerEntries(deps()); assert.deepEqual([sweeps, await mine()], [1, 1], 'a second pass does nothing');
    await q('UPDATE break_run_events SET link_status = NULL, setup_id = NULL WHERE id = $1', [id]); await considerEntries(deps());
    assert.deepEqual([(await evRow(id)).link_status, (await evRow(id)).setup_id, await mine(), sweeps], ['LINKED', r.setup_id, 1, 1], 'a crash between insert and link re-links, never duplicates');
    const id2 = (await ev({ kind: 'IB' })).rows[0].id; await considerEntries(deps()); const r2 = await evRow(id2);
    assert.deepEqual([r2.link_status, (await setup(r2.setup_id)).setup_type, await mine(), sweeps], ['LINKED', 'BREAK_RUN_IB_LONG', 2, 2], 'the first-hour trade may open beside the overnight-range trade');
    { await wipe(); const b0 = sweeps, idc = (await ev({ pxFrom: 'BREAK_CLOSE', age: 21 })).rows[0].id; await considerEntries(deps()); const rc = await evRow(idc), sc = await setup(rc.setup_id);     // 2026-12-07: the break-bar path
      assert.deepEqual([rc.link_status, sc.setup_type, sc.status, sc.origin_status, sc.suppression_reason, sc.e, sweeps - b0, await mine()], ['LINKED', 'BREAK_RUN_ON_LONG', 'ACTIVE', 'ACTIVE', null, 27599, 1, 1], 'a fresh break whose entry bar has not arrived is ordered on the break bar close'); }
    for (const [o, d, want, twin] of [[{ state: 'NO_BREAK', action: 'NONE' }, {}, 'NO_BREAK', false], [{ state: 'TWO_AT_ONCE', action: 'NONE' }, {}, 'TWO_AT_ONCE', false], [{ age: 60 }, {}, 'SKIPPED_LATE', true], [{ pxFrom: 'OTHER' }, {}, 'SKIPPED_NO_NEXT_BAR', true], [{ pxFrom: 'BREAK_CLOSE', age: 60 }, {}, 'SKIPPED_LATE', true],
      [{ dir: -1, action: 'SHORT' }, { busyFn: async () => true }, 'SKIPPED_BUSY', true], [{}, { armedFn: () => false }, 'SKIPPED_DISARMED', true], [{}, { simFn: () => false }, 'SKIPPED_NOT_SIM', true],
      [{}, { offFn: () => true }, 'SKIPPED_DISABLED', true], [{}, { lastCloseFn: async () => null }, 'SKIPPED_PRICE_CHECK', true], [{}, { earlyCloseFn: () => true }, 'SKIPPED_EARLY_CLOSE', true],
      [{}, { rosterFn: () => true }, SIM1_TRADE_ROSTER.reason, true], [{ day: 'CURRENT_DATE - 3' }, {}, 'SKIPPED_LATE', false],
      [{}, { priorRefFn: async () => ({ adr: 100, prevClose: 27590, contract: null }) }, 'SKIPPED_PRIOR_CLOSE', true], [{}, { priorRefFn: async () => null }, 'SKIPPED_NO_PRIOR_CLOSE', true],
      [{}, { priorRefFn: async () => { throw new Error('db down'); } }, 'SKIPPED_NO_PRIOR_CLOSE', true],
      [{}, { weekFn: async () => ({ down: false, week: '2026-50', n: 5, net: 80 }) }, 'SKIPPED_UP_WEEK', true], [{ dir: -1, action: 'SHORT' }, { weekFn: async () => ({ down: false, week: '2026-50', n: 5, net: 40 }) }, 'SKIPPED_UP_WEEK', true],
      [{}, { weekFn: async () => ({ down: null, week: '2026-50', n: 3, net: null }) }, 'SKIPPED_NO_WEEK', true], [{}, { weekFn: async () => { throw new Error('db down'); } }, 'SKIPPED_NO_WEEK', true]]) {
      await wipe(); const before = sweeps; id = (await ev(o)).rows[0].id; await considerEntries(deps(d)); r = await evRow(id);
      assert.equal(r.link_status, want, JSON.stringify(o)); assert.equal(sweeps, before, `${want}: no sweep may be requested`);
      if (twin) { const s = await setup(r.setup_id); assert.deepEqual([s.status, s.origin_status, s.suppression_reason], ['ACTIVE', 'SHADOW', want.startsWith('GUARD_') ? want : `GUARD_${want}`], want); }
      else assert.deepEqual([r.setup_id, await mine()], [null, 0], `${want}: no row at all`);
    }
    BREAK_RUN_ORDERS.orderOnBreakBar = false;                                                             // the switch off, through the whole loop (review J228): logged with its SHADOW twin, not ordered
    try {
      await wipe(); const before = sweeps, ido = (await ev({ pxFrom: 'BREAK_CLOSE', age: 21 })).rows[0].id; await considerEntries(deps()); const ro = await evRow(ido), so = await setup(ro.setup_id);
      assert.deepEqual([ro.link_status, so.status, so.origin_status, so.suppression_reason, sweeps - before], ['SKIPPED_NO_NEXT_BAR', 'ACTIVE', 'SHADOW', 'GUARD_SKIPPED_NO_NEXT_BAR', 0], 'orderOnBreakBar false: the old rule end to end');
    } finally { BREAK_RUN_ORDERS.orderOnBreakBar = true; }
    const b = buildInsert({ ...ev0, trade_date: P, fired_at: `${P} 09:32:00`, expires_at: `${P} 16:00:00` }, {}); assert.ok(guardShadowSql(b.sql, 'SKIPPED_BUSY'), 'the SHADOW twin can be built from the INSERT');
  } finally { BREAK_RUN_ORDERS.root = 'NQ'; BREAK_RUN_ORDERS.retestAddOn = true; await c.query('ROLLBACK'); c.release(); }
});

// ---- 2026-12-08: the long RETEST add-on (docs/BREAK_RETEST_SIM1_DESIGN_20261208.md) ----
await t('retest: types, label fits VARCHAR(100), sim-only, switch-exempt, on the roster, LIMIT (not market, not collar-exempt), never escalated, designed timeout', async () => {
  const types = ['BREAK_RETEST_ON_LONG', 'BREAK_RETEST_IB_LONG'];
  assert.deepEqual([retestTypeOf('ON'), retestTypeOf('IB')], types);
  assert.ok(RETEST_T1_LABEL.length <= 100);
  assert.ok(NO_ESCALATION_PREFIXES.includes('BREAK_RETEST_') && DESIGNED_TIMEOUT_EXIT_PREFIXES.includes('BREAK_RETEST_'));
  const was = process.env.DTC_AUTO_REARM_SAFE;
  try {
    process.env.DTC_AUTO_REARM_SAFE = 'true';
    for (const st of types) {
      assert.ok(isBreakRetestType(st) && !isBreakRunType(st) && isAmtTellSimExempt(st) && isSim1SwitchExempt(st) && !isSim1RosterLogOnly(st));
      assert.equal(wantsMarketEntry({ setup_type: st, is_rth: true }), false); assert.equal(isCollarExempt(st), false);
      const r = await isOrderEligible(st, null); if (!r.eligible) assert.match(r.reason, /kill switch/, `${st}: ${r.reason}`);
    }
    process.env.DTC_AUTO_REARM_SAFE = 'false';
    for (const st of types) { const r = await isOrderEligible(st, null); assert.equal(r.eligible, false); assert.match(r.reason, /Sim1-only|roster|simulated/); }
  } finally { process.env.DTC_AUTO_REARM_SAFE = was; }
});
await t('retest: the insert = limit one tick through the high, break and run geometry from that price; shorts and bad geometry get none', () => {
  const e = { dir: 1, range_kind: 'ON', range_high: 27600, range_low: 27500, trade_date: D, fired_at: `${D} 09:32:00`, expires_at: `${D} 16:00:00` };
  const ins = buildRetestInsert(e, {});
  assert.deepEqual([ins.setupType, ins.entry, ins.stop, ins.t1], ['BREAK_RETEST_ON_LONG', 27599.75, 27574.75, 27699.5]);
  assert.deepEqual([ins.params[1], ins.params[4], ins.params[7]], ['BREAK_RETEST_ON_LONG', 27599.75, RETEST_T1_LABEL]);
  assert.ok(guardShadowSql(ins.sql, 'SKIPPED_BUSY'));
  assert.equal(buildRetestInsert({ ...e, dir: -1 }), null); assert.equal(buildRetestInsert({ ...e, range_low: 27600 }), null);
});
await t('retest resolver (pure): simulated fill, 30-minute deadline, fill-minute walk, target not on an intrabar fill minute, stop first, timeout', () => {
  const b = (ts, o, h, l, c) => ({ ts: `${D} ${ts}`, open: o, high: h, low: l, close: c });
  assert.equal(deadlineOf(`${D} 09:32:00`), `${D} 10:02:00`); assert.equal(floorMinute(`${D} 09:47:20.503`), `${D} 09:47:00`);
  const bars = [b('09:32:00', 27610, 27620, 27605, 27615), b('09:33:00', 27615, 27616, 27599.5, 27601), b('09:34:00', 27601, 27700, 27600, 27690)];
  assert.deepEqual(simulateFill(bars, 27599.75, `${D} 10:02:00`), { i: 1, px: 27599.75, intrabar: true });
  assert.deepEqual(simulateFill([b('09:32:00', 27599, 27605, 27598, 27600)], 27599.75, `${D} 10:02:00`), { i: 0, px: 27599, intrabar: false }, 'opens through the limit: fills at that open');
  assert.equal(simulateFill([b('10:02:00', 27590, 27600, 27580, 27590)], 27599.75, `${D} 10:02:00`), null, 'a bar at the deadline is too late');
  const g = { stop: 27574.75, t1: 27699.5, expiresAt: `${D} 16:00:00`, nowEt: `${D} 12:00:00` };
  assert.equal(walkExit([b('09:33:00', 27615, 27720, 27599.5, 27601)], { ...g, intrabar: true }), null, 'target on the intrabar fill minute does not count');
  assert.equal(walkExit([b('09:33:00', 27599, 27720, 27599, 27701)], { ...g, intrabar: false }).resolution, 'TARGET_HIT', 'a gap fill counts the target on its minute');
  assert.equal(walkExit([b('09:33:00', 27610, 27720, 27570, 27700)], { ...g, intrabar: true }).resolution, 'STOP_HIT', 'stop first, and on the fill minute');
  assert.deepEqual(walkExit([b('15:59:00', 27610, 27620, 27600, 27612)], { ...g, intrabar: false, nowEt: `${D} 16:00:05` }), { resolution: 'TIME_EXPIRED', method: 'TIMEOUT_EXIT', px: 27612, ts: `${D} 15:59:00` });
  const row = { status: 'ACTIVE', origin_status: 'ACTIVE', suppression_reason: null, fired_at: `${D} 09:32:00`, expires_at: `${D} 16:00:00`, entry_zone_low: 27599.75, stop_level: 27574.75, t1_level: 27699.5 };
  // a target touched BEFORE the real fill must not resolve it (the pre-fill target, Hydrogen J251 item 4)
  const pre = [b('09:32:00', 27610, 27705, 27605, 27700), b('09:40:00', 27650, 27651, 27599, 27610), b('09:41:00', 27610, 27620, 27600, 27615)];
  assert.deepEqual(decideRetest(row, { order: { status: 'FILLED', filled_quantity: 1, avg_fill_price: 27599.75 }, fillTs: `${D} 09:40:12.1`, bars: pre, nowEt: `${D} 09:42:00` }), { kind: 'WAIT' });
  assert.deepEqual(decideRetest(row, { order: { status: 'OPEN', filled_quantity: 0 }, fillTs: null, bars: [], nowEt: `${D} 10:01:59` }), { kind: 'WAIT' });
  assert.deepEqual(decideRetest(row, { order: { status: 'OPEN', filled_quantity: 0 }, fillTs: null, bars: [], nowEt: `${D} 10:02:00` }), { kind: 'UNFILLED' });
  assert.deepEqual(decideRetest(row, { order: null, fillTs: null, bars: [], nowEt: `${D} 10:02:00` }), { kind: 'UNFILLED' }, 'no order ever placed: no trade at the deadline');
  const sh = { ...row, status: 'ACTIVE', origin_status: 'SHADOW', suppression_reason: 'GUARD_SKIPPED_BUSY' };
  assert.deepEqual(decideRetest(sh, { order: null, fillTs: null, bars: pre, nowEt: `${D} 09:42:00` }), { kind: 'WAIT' }, 'SHADOW: simulated fill at 09:40, the 09:32 target before it does not count');
});
await t('retest on the real schema (rolled back): ACTIVE beside the market entry with a second sweep; a skipped break gives the SAME SHADOW reason; a short gives none; the switch off gives none', async () => {
  const c = await getClient();
  try {
    await c.query('BEGIN');
    const q = c.query.bind(c); let sweeps = 0;
    BREAK_RUN_ORDERS.root = 'ZZ'; const baseId = Number((await q('SELECT COALESCE(max(id), 0) AS m FROM active_setups')).rows[0].m);
    const deps = (over = {}) => ({ q, weekFn: async () => ({ down: true, week: '2026-50', n: 5, net: -100 }), lastCloseFn: async () => 27601, busyFn: async () => false, earlyCloseFn: () => false, armedFn: () => true, simFn: () => true, offFn: () => false, rosterFn: () => false,
      fireTagsFn: async () => ({}), sweepFn: () => { sweeps++; }, timelineFn: async () => {}, priorRefFn: async () => ({ adr: 100, prevClose: 27500, contract: null }), ...over });
    const ev = (o = {}) => q(`INSERT INTO break_run_events (root, trade_date, range_kind, state, action, dir, edge, break_ts, fired_at, expires_at, range_high, range_low, px_ref, px_from, dist, stop_px, target_px, detected_at)
        VALUES ('ZZ', CURRENT_DATE, $1, 'OK', $2, $3, 'H', NOW()::timestamp - interval '66 seconds', NOW()::timestamp - interval '6 seconds', NOW()::timestamp + interval '2 hours', 27600, 27500, 27599, 'NEXT_OPEN', 99, $4, $5,
          NOW()::timestamp - interval '3 seconds') RETURNING id`, [o.kind ?? 'ON', o.dir === -1 ? 'SHORT' : 'LONG', o.dir ?? 1, o.dir === -1 ? 27623.75 : 27574.25, o.dir === -1 ? 27500 : 27698]);
    const rows = async () => (await q(`SELECT setup_type, status, origin_status, suppression_reason, entry_zone_low::float AS e, stop_level::float AS s, t1_level::float AS t FROM active_setups
      WHERE (setup_type LIKE 'BREAK\\_RUN\\_%' OR setup_type LIKE 'BREAK\\_RETEST\\_%') AND id > $1 ORDER BY id`, [baseId])).rows;
    const wipe = async () => { await q(`DELETE FROM active_setups WHERE (setup_type LIKE 'BREAK\\_RUN\\_%' OR setup_type LIKE 'BREAK\\_RETEST\\_%') AND id > $1`, [baseId]); await q(`DELETE FROM break_run_events WHERE root = 'ZZ'`); };
    // 2026-12-17 one MNQ position (live default): the market entry is ordered, the retest add-on (a second MNQ) is a SHADOW twin, one sweep only; busy asked with no same-side stacking
    assert.equal(BREAK_RUN_ORDERS.allowSameDirectionStack, false); let busyArgs = null;
    await ev(); await considerEntries(deps({ busyFn: async (dir, o) => { busyArgs = [dir, o]; return false; } }));
    assert.deepEqual(busyArgs, [1, { root: 'ZZ', allowSameDirection: false, stackOntoWinners: true }], 'the busy read refuses same-side stacking');
    assert.deepEqual(await rows(), [
      { setup_type: 'BREAK_RUN_ON_LONG', status: 'ACTIVE', origin_status: 'ACTIVE', suppression_reason: null, e: 27599, s: 27574.25, t: 27698 },
      { setup_type: 'BREAK_RETEST_ON_LONG', status: 'ACTIVE', origin_status: 'SHADOW', suppression_reason: 'GUARD_SKIPPED_ONE_POSITION', e: 27599.75, s: 27574.75, t: 27699.5 }]);
    assert.equal(sweeps, 1, 'one sweep: the market entry only'); assert.ok('SKIPPED_ONE_POSITION'.length <= 24);
    await wipe(); sweeps = 0; BREAK_RUN_ORDERS.allowSameDirectionStack = true;                            // the switch on: the old same-side add-on
    await ev(); await considerEntries(deps());
    assert.deepEqual(await rows(), [
      { setup_type: 'BREAK_RUN_ON_LONG', status: 'ACTIVE', origin_status: 'ACTIVE', suppression_reason: null, e: 27599, s: 27574.25, t: 27698 },
      { setup_type: 'BREAK_RETEST_ON_LONG', status: 'ACTIVE', origin_status: 'ACTIVE', suppression_reason: null, e: 27599.75, s: 27574.75, t: 27699.5 }]);
    assert.equal(sweeps, 2); await considerEntries(deps()); assert.deepEqual([(await rows()).length, sweeps], [2, 2], 'a second pass adds nothing');
    await wipe(); await ev(); await considerEntries(deps({ priorRefFn: async () => ({ adr: 100, prevClose: 27590, contract: null }) }));
    assert.deepEqual((await rows()).map((r) => [r.setup_type, r.origin_status, r.suppression_reason]), [['BREAK_RUN_ON_LONG', 'SHADOW', 'GUARD_SKIPPED_PRIOR_CLOSE'], ['BREAK_RETEST_ON_LONG', 'SHADOW', 'GUARD_SKIPPED_PRIOR_CLOSE']]);
    assert.equal(sweeps, 2, 'no sweep for SHADOW rows');
    await wipe(); await ev({ kind: 'IB', dir: -1 }); await considerEntries(deps());
    assert.deepEqual((await rows()).map((r) => r.setup_type), ['BREAK_RUN_IB_SHORT'], 'a short break has no retest');
    await wipe(); BREAK_RUN_ORDERS.retestAddOn = false; await ev(); await considerEntries(deps());
    assert.deepEqual((await rows()).map((r) => r.setup_type), ['BREAK_RUN_ON_LONG'], 'retestAddOn false: no retest row');
  } finally { BREAK_RUN_ORDERS.root = 'NQ'; BREAK_RUN_ORDERS.retestAddOn = true; BREAK_RUN_ORDERS.allowSameDirectionStack = false; await c.query('ROLLBACK'); c.release(); }
});
assert.equal(BREAK_RUN_ORDERS.root, 'NQ'); assert.equal(BREAK_RUN_ORDERS.allowSameDirectionStack, false);
console.log(`\n${n} break-run order checks pass`);
process.exit(0);
