#!/usr/bin/env node
// Safety net for GOLD_MONTH_LONG / _SHORT (MGC) on Sim1 (server/services/goldMonthOrders.js, step 2 of the gold build). PURE: no DB write, no python, no broker.
// The DB-backed ladder / twin / one-at-a-time scenarios live in the order-path harness (scratch schema `harness`, scripts/test_order_path_harness.mjs).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {
  GOLD_MONTH_ORDERS, T1_LABEL, T1_PLACEHOLDER_DIST, setupTypeOf, buildInsert, decideEntry, priceMismatch, ocoBracketEnvTruthy, maybePrep, maybeScan,
  considerEntries, syncExits, getGoldMonthOrdersStatus, startGoldMonthOrders, stopGoldMonthOrders, runGoldMonthOrdersOnce, guardOcoBracket, requestImmediateSweep,
} from '../server/services/goldMonthOrders.js';
import { guardShadowSql } from '../server/services/strategyOrderCore.js';
import { resolveMgcSymbolFromLiveFile, resolveMgcSymbolFromEnv, contractSymbolForSetupType } from '../server/services/sierraChart/contractSymbol.js';
import { resolveStopPrice } from '../server/services/sierraChart/protection.js';
import { wantsMarketEntry, isCollarExempt } from '../server/services/sierraChart/orderSweep.js';
import { isSim1SwitchExempt } from '../server/services/sierraChart/sim1SwitchGate.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from '../server/services/setupEligibility.js';
import { INSTRUMENTS, instrumentForSetupType, instrumentForSymbol, tickFor } from '../server/config/instruments.js';
import { rootOfSetupType, isGoldMonthType, isAmtTellSimExempt, resolveDirection, DESIGNED_TIMEOUT_EXIT_PREFIXES, GOLD_MONTH_PREFIX } from '../server/config/setupTypes.js';
import { markToMarketPnl } from '../server/services/setupExpiry.js';

let n = 0;
const t = (name, fn) => Promise.resolve(fn()).then(() => { n++; console.log('  ok ', name); });
const evLong = { id: 1, trade_date: '2026-12-15', contract: 'GCG27', level_name: 'MR1', fired_at: '2026-12-15 08:51:00', expires_at: '2026-12-15 13:29:50', state: 'OK', action: 'LONG', dir: 1, px_ref: 4101.4, stop_px: 4015.4, age_sec: 10 };
const evShort = { ...evLong, id: 2, level_name: 'MS1', action: 'SHORT', dir: -1, px_ref: 3949.3, stop_px: 4035.3 };
const okCtx = { off: false, sim: true, armed: true, earlyClose: false, ref: { close: 4101.6, age_sec: 5 }, busyRow: false, busyBroker: false, rosterLogOnly: false };
const withEnv = async (k, v, fn) => { const old = process.env[k]; if (v === undefined) delete process.env[k]; else process.env[k] = v; try { return await fn(); } finally { if (old === undefined) delete process.env[k]; else process.env[k] = old; } };

await t('PAPER on Sim1 (user 2026-12-15: delayed-feed setups on paper), rehearsal backup on, config sane', () => {
  assert.equal(GOLD_MONTH_ORDERS.enabled, false);
  assert.equal(GOLD_MONTH_ORDERS.scanWhenDisabled, true);
  assert.equal(getGoldMonthOrdersStatus().configuredEnabled, false);
  assert.equal(GOLD_MONTH_ORDERS.maxAgeSec, 90); assert.equal(GOLD_MONTH_ORDERS.refMaxAgeSec, 120); assert.equal(GOLD_MONTH_ORDERS.maxPriceGapFrac, 0.5);
  assert.equal(GOLD_MONTH_ORDERS.scanStartSec, 8 * 3600 + 21 * 60 + 5); assert.equal(GOLD_MONTH_ORDERS.scanEndSec, 13 * 3600 + 28 * 60); assert.equal(GOLD_MONTH_ORDERS.prepAtSec, 7 * 3600 + 30 * 60);
});

GOLD_MONTH_ORDERS.enabled = true;   // the tests below exercise the ON path; the shipped default is PAPER since 2026-12-15

await t('root lookups: rootOfSetupType / type helpers / instruments / tick', () => {
  assert.equal(GOLD_MONTH_PREFIX, 'GOLD_MONTH_');
  assert.equal(rootOfSetupType('GOLD_MONTH_LONG'), 'MGC'); assert.equal(rootOfSetupType('GOLD_MONTH_SHORT'), 'MGC');
  assert.equal(rootOfSetupType('OOB_ORB_MES_LONG'), 'MES'); assert.equal(rootOfSetupType('OOB_ORB_LONG'), 'MNQ'); assert.equal(rootOfSetupType('PD_VAH_FADE_SHORT'), 'MNQ');
  assert.ok(isGoldMonthType('GOLD_MONTH_LONG') && !isGoldMonthType('GOLD_LONG') && !isGoldMonthType(null));
  assert.equal(instrumentForSetupType('GOLD_MONTH_LONG').dollarsPerPoint, INSTRUMENTS.MGC.dollarsPerPoint);
  assert.equal(instrumentForSymbol('MGCG27.COMEX').dollarsPerPoint, INSTRUMENTS.MGC.dollarsPerPoint);
  assert.equal(tickFor('MGCG27'), 0.1); assert.equal(tickFor('MNQZ6.CME'), 0.25);
  assert.ok(DESIGNED_TIMEOUT_EXIT_PREFIXES.includes('GOLD_MONTH_'));
  assert.deepEqual([setupTypeOf(1), setupTypeOf(-1)], ['GOLD_MONTH_LONG', 'GOLD_MONTH_SHORT']);
});

await t('buildInsert geometry: long and short, placeholder target on the correct side, resolveDirection agrees, no NQ fire tags', () => {
  const l = buildInsert(evLong), s = buildInsert(evShort);
  assert.equal(l.setupType, 'GOLD_MONTH_LONG'); assert.equal(s.setupType, 'GOLD_MONTH_SHORT');
  assert.ok(l.t1 > l.entry && l.stop < l.entry, 'long: target above, stop below'); assert.ok(s.t1 < s.entry && s.stop > s.entry, 'short: target below, stop above');
  assert.equal(l.t1, evLong.px_ref + T1_PLACEHOLDER_DIST); assert.equal(s.t1, evShort.px_ref - T1_PLACEHOLDER_DIST);
  assert.equal(resolveDirection({ setup_type: l.setupType, stop_level: l.stop, t1_level: l.t1 }), 'LONG');
  assert.equal(resolveDirection({ setup_type: s.setupType, stop_level: s.stop, t1_level: s.t1 }), 'SHORT');
  assert.equal(l.params[0], '2026-12-15'); assert.equal(l.params[2], evLong.fired_at); assert.equal(l.params[3], evLong.expires_at); assert.equal(l.params[4], 4101.4); assert.equal(l.params[5], 4015.4); assert.equal(l.params[7], T1_LABEL);
  assert.deepEqual(l.params.slice(8, 12), [null, null, null, null], 'the four NQ fire-tag columns are NULL');
  assert.match(l.sql, /entry_zone_low, entry_zone_high, stop_level, t1_level/); assert.match(l.sql, /\$5,\$5,\$6,\$7,\$8,\$5,NULL,/);
  assert.match(T1_LABEL, /GOLD MONTH LEVEL: with the move, out 13:29:50 ET/);
  for (const bad of [{ ...evLong, stop_px: 4200 }, { ...evShort, stop_px: 3900 }, { ...evLong, px_ref: null }, { ...evLong, stop_px: null }, { ...evLong, dir: 0 }]) assert.equal(buildInsert(bad), null);
});

await t('guardShadowSql accepts the insert shape and keeps it exactly once; refuses a mangled one', () => {
  const l = buildInsert(evLong);
  const sh = guardShadowSql(l.sql, 'SKIPPED_BUSY');
  assert.ok(sh && sh.includes("'ACTIVE','SHADOW'") && sh.includes(",$5,'GUARD_SKIPPED_BUSY',") && !sh.includes("'ACTIVE','ACTIVE'"));
  assert.equal(guardShadowSql(l.sql.replace(',$5,NULL,', ',$5,$5,'), 'X'), null);
  assert.equal(guardShadowSql(l.sql, 'bad state'), null);
});

await t('decideEntry ladder: order is fixed, every rung fires alone and the earlier rung wins when two apply', () => {
  assert.deepEqual(decideEntry(evLong, okCtx), { action: 'INSERT' });
  assert.deepEqual(decideEntry(evShort, { ...okCtx, ref: { close: 3949.5, age_sec: 5 } }), { action: 'INSERT' });
  const st = (e, c) => decideEntry(e, { ...okCtx, ...c }).state;
  assert.equal(st(evLong, { off: true }), 'SKIPPED_DISABLED');
  assert.equal(st(evLong, { sim: false }), 'SKIPPED_NOT_SIM');
  assert.equal(st({ ...evLong, age_sec: 91 }, {}), 'SKIPPED_LATE'); assert.equal(st({ ...evLong, age_sec: 90 }, {}), undefined); assert.equal(st({ ...evLong, age_sec: null }, {}), 'SKIPPED_LATE');
  // review F6 (2026-12-13): fewer than 120 s to the 13:29:50 flatten at INSERT time is late too (the reader's TOO_LATE was measured at the touch)
  assert.equal(st({ ...evLong, to_expiry_sec: 119 }, {}), 'SKIPPED_LATE'); assert.equal(st({ ...evLong, to_expiry_sec: 120 }, {}), undefined); assert.equal(st({ ...evLong, to_expiry_sec: -5 }, {}), 'SKIPPED_LATE');
  assert.equal(st(evLong, { earlyClose: true }), 'SKIPPED_EARLY_CLOSE');
  assert.equal(st(evLong, { armed: false }), 'SKIPPED_DISARMED');
  assert.equal(st(evLong, { ref: null }), 'SKIPPED_PRICE_CHECK'); assert.equal(st(evLong, { ref: { close: 4101.6, age_sec: 121 } }), 'SKIPPED_PRICE_CHECK'); assert.equal(st(evLong, { ref: { close: 4101.6, age_sec: null } }), 'SKIPPED_PRICE_CHECK');
  assert.equal(st(evLong, { ref: { close: 4101.4 + 44, age_sec: 5 } }), 'SKIPPED_PRICE_CHECK', '44 pts away > 0.5 x 86 pt risk');
  assert.equal(st(evLong, { ref: { close: 4101.4 + 42, age_sec: 5 } }), undefined, '42 pts away is inside 0.5 x 86');
  assert.equal(st(evLong, { busyRow: true }), 'SKIPPED_BUSY'); assert.equal(st(evLong, { busyBroker: true }), 'SKIPPED_BUSY');
  assert.equal(st(evLong, { rosterLogOnly: true }), SIM1_TRADE_ROSTER.reason);
  // precedence: each rung beats every rung below it
  const all = { off: true, sim: false, armed: false, earlyClose: true, ref: null, busyRow: true, busyBroker: true, rosterLogOnly: true };
  const order = [['off', 'SKIPPED_DISABLED'], ['sim', 'SKIPPED_NOT_SIM'], ['late', 'SKIPPED_LATE'], ['earlyClose', 'SKIPPED_EARLY_CLOSE'], ['armed', 'SKIPPED_DISARMED'], ['ref', 'SKIPPED_PRICE_CHECK'], ['busyRow', 'SKIPPED_BUSY'], ['rosterLogOnly', SIM1_TRADE_ROSTER.reason]];
  const clear = { off: { off: false }, sim: { sim: true }, late: {}, earlyClose: { earlyClose: false }, armed: { armed: true }, ref: { ref: okCtx.ref }, busyRow: { busyRow: false, busyBroker: false }, rosterLogOnly: { rosterLogOnly: false } };
  let c = { ...all }, e = { ...evLong, age_sec: 500 };
  for (const [k, want] of order) { assert.equal(decideEntry(e, c).state, want, `rung ${k}`); c = { ...c, ...clear[k] }; if (k === 'late') e = { ...evLong, age_sec: 10 }; }
  assert.deepEqual(decideEntry(e, c), { action: 'INSERT' });
  // a non-OK event never trades; the state is recorded as-is
  for (const s of ['NOT_FRESH', 'TOO_LATE', 'NO_STOP']) assert.deepEqual(decideEntry({ ...evLong, state: s, action: 'NONE' }, okCtx), { action: 'NONE', state: s });
  assert.equal(decideEntry({ ...evLong, stop_px: 5000 }, okCtx).state, 'SKIPPED_GEOMETRY');
});

await t('priceMismatch: stale / missing ref refuse; the gap is judged against the planned risk', () => {
  assert.equal(priceMismatch(evLong, null), true); assert.equal(priceMismatch(evLong, { close: NaN, age_sec: 1 }), true);
  assert.equal(priceMismatch(evLong, { close: 4101.4, age_sec: 120 }), false); assert.equal(priceMismatch(evLong, { close: 4101.4, age_sec: 120.5 }), true);
});

await t('SIERRA_USE_OCO_BRACKET startup guard predicate is stricter than orderSweep (anything but off)', () => {
  for (const v of ['true', 'TRUE', '1', 'yes', 'on', 'x']) assert.equal(ocoBracketEnvTruthy({ SIERRA_USE_OCO_BRACKET: v }), true, v);
  for (const v of [undefined, '', '0', 'false', 'FALSE', 'no', 'off', ' ']) assert.equal(ocoBracketEnvTruthy({ SIERRA_USE_OCO_BRACKET: v }), false, String(v));
});

await t('MGC symbol resolver: 1 and 2 year digits, exchange env, fails closed on no file / a bad contract / a bad date', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'gold-live-'));
  const put = (d, contract) => fs.writeFileSync(path.join(dir, `${d}.json`), JSON.stringify({ contract }));
  put('2026-12-15', 'GCG27');
  const one = resolveMgcSymbolFromLiveFile('2026-12-15', 1, { liveDir: dir }), two = resolveMgcSymbolFromLiveFile('2026-12-15', 2, { liveDir: dir });
  assert.deepEqual([one.orderSymbol, one.contractCode, one.letter, one.year, one.yearDigit, one.gcContract], ['MGCG7.COMEX', 'G7', 'G', 2027, '7', 'GCG27']);
  assert.deepEqual([two.orderSymbol, two.contractCode, two.yearDigit], ['MGCG27.COMEX', 'G27', '27']);
  assert.equal(resolveMgcSymbolFromLiveFile('2026-12-15', 2, { liveDir: dir, exchange: 'CME' }).orderSymbol, 'MGCG27.CME');
  for (const m of ['F', 'J', 'M', 'Q', 'V', 'Z']) { put('2026-12-16', `GC${m}26`); assert.equal(resolveMgcSymbolFromLiveFile('2026-12-16', 2, { liveDir: dir }).orderSymbol, `MGC${m}26.COMEX`); }
  assert.throws(() => resolveMgcSymbolFromLiveFile('2026-12-17', 1, { liveDir: dir }), /no usable gold prep file/);
  for (const bad of ['GCH27', 'GCG7', 'MGCG27', 'GCG2027', '', null, 'NQZ26']) { put('2026-12-18', bad); assert.throws(() => resolveMgcSymbolFromLiveFile('2026-12-18', 1, { liveDir: dir }), /failing closed/, String(bad)); }
  fs.writeFileSync(path.join(dir, '2026-12-19.json'), '{not json'); assert.throws(() => resolveMgcSymbolFromLiveFile('2026-12-19', 1, { liveDir: dir }));
  assert.throws(() => resolveMgcSymbolFromLiveFile('12/15/2026', 1, { liveDir: dir }), /YYYY-MM-DD/); assert.throws(() => resolveMgcSymbolFromLiveFile('2026-12-15', 3, { liveDir: dir }), /yearDigits/);
  assert.throws(() => resolveMgcSymbolFromLiveFile('2026-12-15', 1, { liveDir: dir, exchange: 'CO MEX' }), /invalid exchange/);
  // the env wrappers: DTC_SYMBOL_YEAR_DIGITS picks 1 or 2; the default exchange is COMEX and DTC_MGC_EXCHANGE overrides it (UNCONFIRMED until the first Sim1 order)
  return Promise.all([
    withEnv('DTC_SYMBOL_YEAR_DIGITS', '2', () => assert.equal(resolveMgcSymbolFromEnv('2026-12-15', { liveDir: dir }).orderSymbol, 'MGCG27.COMEX')),
    withEnv('DTC_SYMBOL_YEAR_DIGITS', undefined, () => assert.equal(resolveMgcSymbolFromEnv('2026-12-15', { liveDir: dir }).orderSymbol, 'MGCG7.COMEX')),
  ]).then(() => {
    // contractSymbolForSetupType for gold reads the REAL prep dir: no file for a far-future date = a throw (fail closed), and MNQ / MES are untouched
    assert.throws(() => contractSymbolForSetupType('GOLD_MONTH_LONG', '2099-01-04'), /no usable gold prep file/);
    assert.ok(contractSymbolForSetupType('OOB_ORB_LONG', '2026-12-14').orderSymbol.startsWith('MNQH')); assert.ok(contractSymbolForSetupType('OOB_ORB_MES_LONG', '2026-12-14').orderSymbol.startsWith('MESH'));
  });
});

await t('stop from the fill on the MGC 0.10 tick: x.10 and x.30 fills give clean stops, never an MNQ 0.25-grid price', () => {
  const dist = 86.1;
  const a = resolveStopPrice({ entrySide: 'BUY', stopLevel: 4015.3, entryLevel: 4101.4, fillPx: 4101.1, setupType: 'GOLD_MONTH_LONG' });
  assert.equal(a.stopPrice, 4015.0); assert.equal(a.adjusted, true);
  const b = resolveStopPrice({ entrySide: 'BUY', stopLevel: 4015.3, entryLevel: 4101.4, fillPx: 4101.3, setupType: 'GOLD_MONTH_LONG' });
  assert.equal(b.stopPrice, 4015.2);
  const c = resolveStopPrice({ entrySide: 'SELL', stopLevel: 4035.3 + dist - 86, entryLevel: 3949.3, fillPx: 3949.1, setupType: 'GOLD_MONTH_SHORT' });
  assert.equal(c.stopPrice, Number((3949.1 + Math.abs(3949.3 - (4035.3 + dist - 86))).toFixed(1)));
  for (const r of [a, b, c]) assert.equal(Math.round(r.stopPrice * 10), r.stopPrice * 10, 'on the 0.10 grid exactly');
  assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 4015.3, entryLevel: 4101.4, fillPx: null, setupType: 'GOLD_MONTH_LONG' }).awaitingFillPrice, true);
  // MNQ is untouched
  assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 27320, entryLevel: 27400, fillPx: 27401, setupType: 'OOB_ORB_LONG' }).stopPrice, 27320);
});

await t('wiring predicates: switch-exempt, sim-only exemption, roster seats, market entry, collar exemption, mark-to-market never prices gold off NQ', async () => {
  assert.equal(isSim1SwitchExempt('GOLD_MONTH_LONG'), true); assert.equal(isSim1SwitchExempt('GOLD_MONTH_SHORT'), true);
  await withEnv('DTC_AUTO_REARM_SAFE', 'false', () => assert.equal(isAmtTellSimExempt('GOLD_MONTH_LONG'), false, 'no exemption off a simulated profile'));
  await withEnv('DTC_AUTO_REARM_SAFE', 'true', () => assert.equal(isAmtTellSimExempt('GOLD_MONTH_LONG'), true));
  for (const ty of ['GOLD_MONTH_LONG', 'GOLD_MONTH_SHORT']) { assert.equal(isSim1RosterLogOnly(ty), false, `${ty} is on the roster`); const m = SIM1_TRADE_ROSTER.types.get(ty); assert.equal(m.trial, true); assert.equal(m.name, 'Gold month levels (MGC)'); assert.equal(m.since, '2026-12-13'); }
  assert.equal(wantsMarketEntry({ setup_type: 'GOLD_MONTH_LONG' }), true); assert.equal(isCollarExempt('GOLD_MONTH_SHORT'), true);
  assert.equal(markToMarketPnl({ setup_type: 'GOLD_MONTH_LONG', entry_zone_low: 4101.4, stop_level: 4015.4, t1_level: 5101.4 }, 26000), null);
  assert.notEqual(markToMarketPnl({ setup_type: 'PD_VAH_FADE_SHORT', entry_zone_low: 26100, stop_level: 26200, t1_level: 26000 }, 26050), null);
});

await t('maybePrep / maybeScan: weekday + window + short-session gates, prep once per date, scan cadence (python mocked)', async () => {
  const calls = [];
  const readerFn = async (stage, date, opts) => { calls.push([stage, date, !!opts?.write]); return stage === 'prep' ? { contract: 'GCG27', levels: { MP: 1 }, stop_pts: 86.1 } : { ok: true, state: 'SCANNED', events: [] }; };
  const tue = (h, m = 0) => new Date(Date.UTC(2026, 11, 15, h + 5, m, 0));   // 2026-12-15 is a Tuesday; EST = UTC-5
  const sat = new Date(Date.UTC(2026, 11, 19, 14, 0, 0));
  assert.equal(await maybePrep(sat, { readerFn }), 'WEEKEND');
  assert.equal(await maybePrep(tue(7, 29), { readerFn }), 'OUT_OF_WINDOW');
  assert.equal(await maybePrep(tue(14, 0), { readerFn }), 'OUT_OF_WINDOW');
  assert.equal(await maybePrep(tue(7, 31), { readerFn, existsFn: () => false }), 'PREPPED');
  assert.equal(await maybePrep(tue(7, 32), { readerFn, existsFn: () => false }), 'DONE', 'once per ET date');
  assert.deepEqual(calls, [['prep', '2026-12-15', false]]);
  assert.equal(await maybeScan(sat, { readerFn }), 'WEEKEND');
  assert.equal(await maybeScan(tue(8, 20), { readerFn }), 'OUT_OF_WINDOW');
  assert.equal(await maybeScan(tue(13, 29), { readerFn }), 'OUT_OF_WINDOW');
  assert.equal(await maybeScan(tue(9, 0), { readerFn }), 'SCANNED');
  assert.equal(await maybeScan(tue(9, 0, 5), { readerFn }), 'BUSY', 'scanEveryMs cadence');
  assert.deepEqual(calls[1], ['scan', '2026-12-15', true], 'scan always writes the events');
  // the day after Thanksgiving is a short session: neither prep nor scan
  const blackFri = (h) => new Date(Date.UTC(2026, 10, 27, h + 5, 0, 0));
  assert.equal(await maybePrep(blackFri(8), { readerFn }), 'SHORT_SESSION'); assert.equal(await maybeScan(blackFri(9), { readerFn }), 'SHORT_SESSION');
});

await t('every new export is a real function (cv-095)', () => {
  for (const f of [buildInsert, decideEntry, priceMismatch, ocoBracketEnvTruthy, maybePrep, maybeScan, considerEntries, syncExits, getGoldMonthOrdersStatus, startGoldMonthOrders, stopGoldMonthOrders, runGoldMonthOrdersOnce, guardOcoBracket, requestImmediateSweep, setupTypeOf]) assert.equal(typeof f, 'function');
});

console.log(`\nALL GOLD MONTH ORDER TESTS PASSED (${n} checks)`);
process.exit(0);
