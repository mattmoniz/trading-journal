#!/usr/bin/env node
// Safety net for PAYROLLS_AM_{NQ,MES,M2K}_{LONG,SHORT} on Sim1 (server/services/payrollsAmOrders.js, register row 593, a TRIAL seat shipped OFF).
// PURE: no DB write, no python, no broker (the entry loop and the clock watcher run against a recording mock of query()). The DB-backed ladder / twin / stop-from-the-fill / clock-flatten
// scenarios live in the order-path harness (scratch schema `harness`, scripts/test_order_path_harness.mjs, scenarios named PAYROLLS).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { execFileSync } from 'node:child_process';
import {
  PAYROLLS_AM_ORDERS, MARKETS, T1_LABELS, T1_PLACEHOLDER_DIST, buildInsert, decideEntry, linkedInsertSql, stopDistanceOf, shouldStartReader, readerArgs, maybeStartReader, considerEntries, syncExits,
  startReader, guardOcoBracket, getPayrollsAmOrdersStatus, startPayrollsAmOrders, stopPayrollsAmOrders, runPayrollsAmOrdersOnce, requestImmediateSweep, reconcilePayrollsAmOrders,
} from '../server/services/payrollsAmOrders.js';
import { guardShadowSql, BUSY_ROOT_OF, BUSY_SETUP_SQL } from '../server/services/strategyOrderCore.js';
import { contractSymbolForSetupType, liveM2kOrderSymbols } from '../server/services/sierraChart/contractSymbol.js';
import { resolveStopPrice } from '../server/services/sierraChart/protection.js';
import { wantsMarketEntry, isCollarExempt } from '../server/services/sierraChart/orderSweep.js';
import { isSim1SwitchExempt } from '../server/services/sierraChart/sim1SwitchGate.js';
import { isPropPortfolioSetup } from '../server/services/sierraChart/propCushionSizing.js';
import { dllBucketForRoot } from '../server/services/sierraChart/dllGate.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from '../server/services/setupEligibility.js';
import { instrumentForSetupType, tickFor, rootOfSymbol, INSTRUMENTS, symbolIsRootSql, sameRootAsSymbolSql } from '../server/config/instruments.js';
import {
  rootOfSetupType, isPayrollsAmType, isPayrollsAmMesType, isPayrollsAmM2kType, isMesSetupType, isAmtTellSimExempt, resolveDirection, getBetClass,
  DESIGNED_TIMEOUT_EXIT_PREFIXES, MARKET_MECHANICS_PREFIXES, PAYROLLS_AM_STOP_MULT, PAYROLLS_AM_ENTRY_MAX_AGE_SEC,
} from '../server/config/setupTypes.js';
import { markToMarketPnl } from '../server/services/setupExpiry.js';
import { isInRthOpenDeadZone } from '../server/services/acdShared.js';
import { PAYROLLS_AM_EVENTS_DDL } from './migrate_payrolls_am_events_20261215.mjs';

let n = 0;
const t = (name, fn) => Promise.resolve(fn()).then(() => { n++; console.log('  ok ', name); });
const BASES = { NQ: ['PAYROLLS_AM_NQ', 'MNQ', 0.25, 2], RTY: ['PAYROLLS_AM_M2K', 'M2K', 0.10, 5], ES: ['PAYROLLS_AM_MES', 'MES', 0.25, 5] };
const TYPES = Object.values(BASES).flatMap(([b]) => [`${b}_LONG`, `${b}_SHORT`]);
// px_ref / stop_dist as the reader writes them (stop = 0.25 x the full-session ADR20)
const REF = { NQ: [27500, 227.0], ES: [6900, 41.0], RTY: [2450.3, 14.6] };
const ev = (root, side, o = {}) => ({ id: 1, root, trade_date: '2027-01-08', contract: 'X', fired_at: '2027-01-08 08:35:00', expires_at: root === 'ES' ? '2027-01-08 10:30:00' : '2027-01-08 09:30:00', side, reason: null, why: '', px_ref: REF[root][0], stop_dist: REF[root][1], price_age_s: 4, age_sec: 3, ...o });
const sNQ = ev('NQ', 'SHORT'), sNQL = ev('NQ', 'LONG', { id: 2 });
const ON = { ...PAYROLLS_AM_ORDERS, enabled: true, rootsOn: ['NQ', 'ES', 'RTY'] }, OFF = { ...PAYROLLS_AM_ORDERS, enabled: false };   // ON = every market, so the ladder tests cover M2K plumbing
const okCtx = { off: false, sim: true, armed: true, earlyClose: false, busyRow: false, busyBroker: false, rosterLogOnly: false };
const withEnv = async (k, v, fn) => { const old = process.env[k]; if (v === undefined) delete process.env[k]; else process.env[k] = v; try { return await fn(); } finally { if (old === undefined) delete process.env[k]; else process.env[k] = old; } };
const et = (y, mo, d, h, mi, s = 0) => new Date(Date.UTC(y, mo - 1, d, h + 5, mi, s));   // EST = UTC-5 (January)

await t('config: ON by the owner word 2026-12-15 (env switch turns it off), rehearsal on, reader window 08:32:00-08:33:30, age cap 60 s, stop mult 0.25 = the Python STOP_MULT', () => {
  assert.equal(PAYROLLS_AM_ORDERS.enabled, String(process.env.PAYROLLS_AM_ORDERS_ENABLED ?? 'true').toLowerCase() !== 'false');
  if (process.env.PAYROLLS_AM_ORDERS_ENABLED === undefined) assert.equal(PAYROLLS_AM_ORDERS.enabled, true);   // ON 2026-12-15 (user's word)
  assert.equal(PAYROLLS_AM_ORDERS.scanWhenDisabled, true); assert.equal(PAYROLLS_AM_ORDERS.allowSameDirectionStack, false);
  assert.deepEqual([PAYROLLS_AM_ORDERS.pollMs, PAYROLLS_AM_ORDERS.readerStartSec, PAYROLLS_AM_ORDERS.readerLastStartSec, PAYROLLS_AM_ORDERS.readerTimeoutMs, PAYROLLS_AM_ORDERS.maxAgeSec, PAYROLLS_AM_ORDERS.immediateSweep], [2000, 30720, 30810, 300000, 60, true]);
  { // review 2026-12-15 blocker: the inner timeout must cover the LATEST start (readerLastStartSec) through the 08:35:00.5 decision plus a 60 s prep margin, measured from the EARLIEST start too
    const inner = Number(readerArgs({})[4]); const decide = 8 * 3600 + 35 * 60 + 0.5;
    assert.ok(inner >= decide - PAYROLLS_AM_ORDERS.readerStartSec + 60, `inner timeout ${inner} s < wait ${decide - PAYROLLS_AM_ORDERS.readerStartSec} s + 60 s`); }
  assert.equal(PAYROLLS_AM_STOP_MULT, 0.25); assert.equal(PAYROLLS_AM_ENTRY_MAX_AGE_SEC, 60);
  const py = fs.readFileSync(new URL('./edge_plan/payrolls_am_live.py', import.meta.url), 'utf8'); assert.match(py, /^STOP_MULT\s*=\s*0\.25\b/m);
  assert.equal(getPayrollsAmOrdersStatus().configuredEnabled, PAYROLLS_AM_ORDERS.enabled);
});

await t('types fit VARCHAR(30), predicates, roots, $/pt, ticks, order symbols (MNQH7 / MESH7 / M2KH7 for 2027-01-08); other types untouched', async () => {
  assert.ok(TYPES.every((k) => k.length <= 30) && TYPES.every(isPayrollsAmType)); assert.ok(!isPayrollsAmType('GAP_REVERSAL_LONG') && !isPayrollsAmType(null) && !isPayrollsAmType('PAYROLLS_X'));
  assert.deepEqual(TYPES.map(rootOfSetupType), ['MNQ', 'MNQ', 'M2K', 'M2K', 'MES', 'MES']);
  assert.deepEqual(TYPES.map((k) => isPayrollsAmMesType(k)), [false, false, false, false, true, true]); assert.deepEqual(TYPES.map((k) => isPayrollsAmM2kType(k)), [false, false, true, true, false, false]);
  assert.deepEqual(TYPES.map((k) => isMesSetupType(k)), [false, false, false, false, true, true]);
  assert.deepEqual(TYPES.map((k) => instrumentForSetupType(k).dollarsPerPoint), [2, 2, 5, 5, 5, 5]); assert.deepEqual(TYPES.map((k) => tickFor(rootOfSetupType(k))), [0.25, 0.25, 0.10, 0.10, 0.25, 0.25]);
  assert.equal(INSTRUMENTS.M2K.tick, 0.10); assert.equal(rootOfSymbol('M2KH7'), 'M2K'); assert.equal(rootOfSymbol('M2KH7.CME'), 'M2K'); assert.equal(rootOfSymbol('MNQH7'), 'MNQ');
  await withEnv('DTC_SYMBOL_YEAR_DIGITS', '1', () => assert.deepEqual(TYPES.map((k) => contractSymbolForSetupType(k, '2027-01-08').orderSymbol), ['MNQH7.CME', 'MNQH7.CME', 'M2KH7.CME', 'M2KH7.CME', 'MESH7.CME', 'MESH7.CME']));
  assert.ok(liveM2kOrderSymbols(et(2026, 12, 15, 9, 0)).every((s) => s.startsWith('M2K')));
  assert.equal(BUSY_ROOT_OF('RTY'), 'M2K'); assert.equal(BUSY_ROOT_OF('M2K'), 'M2K'); assert.ok(BUSY_SETUP_SQL.M2K && String(BUSY_SETUP_SQL.M2K).includes('PAYROLLS')); assert.ok(String(BUSY_SETUP_SQL.MES).includes('PAYROLLS'));
  assert.ok(String(BUSY_SETUP_SQL.MNQ).includes('PAYROLLS')); assert.equal(dllBucketForRoot('M2K'), 'EQUITY'); assert.equal(dllBucketForRoot('RTY'), 'EQUITY');
  assert.ok(symbolIsRootSql('M2K') && sameRootAsSymbolSql('$1'));
  assert.equal(getBetClass('PAYROLLS_AM_NQ_LONG'), getBetClass('NOISE_BAND_LONG'), 'service-written types share the UNCLASSIFIED bet class');
});

await t('buildInsert for all six types: stop from px_ref -/+ stop_dist on the market\'s own tick, placeholder target on the winning side, resolveDirection agrees, fits VARCHAR, bad geometry refused', () => {
  for (const root of Object.keys(MARKETS)) for (const side of ['LONG', 'SHORT']) {
    const e = ev(root, side), b = buildInsert(e), dir = side === 'LONG' ? 1 : -1, k = `${MARKETS[root].stype}_${side}`, tick = BASES[root][2], ref = REF[root][0], d = REF[root][1];
    assert.equal(b.setupType, k); assert.equal(b.entry, ref); assert.ok(Math.abs(b.stop - (ref - dir * d)) < 1e-9, `${k} stop ${b.stop}`); assert.ok(Math.abs(b.t1 - (ref + dir * T1_PLACEHOLDER_DIST)) < 1e-9);
    assert.equal(resolveDirection({ setup_type: k, stop_level: b.stop, t1_level: b.t1 }), side);
    assert.ok(Math.abs(Math.round(b.stop / tick) * tick - b.stop) < 1e-9, `${k} stop on the ${tick} grid`);
    assert.deepEqual(b.params.slice(0, 8), [e.trade_date, k, e.fired_at, e.expires_at, ref, b.stop, b.t1, T1_LABELS[k]]); assert.deepEqual(b.params.slice(8, 12), [null, null, null, null]);
    assert.ok(T1_LABELS[k].length <= 100 && String(b.params[12]).length <= 24); assert.match(b.sql, /\$5,\$5,\$6,\$7,\$8,\$5,NULL,/);
  }
  assert.equal(stopDistanceOf(14.63, 0.10), 14.6); assert.equal(stopDistanceOf(0.01, 0.10), 0.10); assert.equal(stopDistanceOf(227.1), 227.0); assert.equal(stopDistanceOf(0), null); assert.equal(stopDistanceOf(null), null); assert.equal(stopDistanceOf('x'), null);
  for (const bad of [{ side: 'FLAT' }, { side: 'STALE' }, { side: null }, { px_ref: null }, { px_ref: 0 }, { stop_dist: null }, { stop_dist: -5 }, { root: 'ZZ' }, { px_ref: 100, stop_dist: 227, side: 'LONG' }]) assert.equal(buildInsert({ ...sNQ, ...bad }), null, JSON.stringify(bad));
  assert.match(T1_LABELS.PAYROLLS_AM_M2K_LONG, /^PAYROLLS AM M2K LONG: against the 08:30 move/);
});

await t('guardShadowSql accepts every insert shape (one pair, ACTIVE -> SHADOW + GUARD reason), refuses a mangled one; linkedInsertSql is ONE statement on payrolls_am_events', () => {
  for (const root of Object.keys(MARKETS)) {
    const b = buildInsert(ev(root, 'LONG')), sh = guardShadowSql(b.sql, 'SKIPPED_BUSY');
    assert.ok(sh && sh.includes("'ACTIVE','SHADOW'") && sh.includes(",$5,'GUARD_SKIPPED_BUSY',") && !sh.includes("'ACTIVE','ACTIVE'"), root);
    assert.equal(guardShadowSql(b.sql.replace(',$5,NULL,', ',$5,$5,'), 'X'), null); assert.equal(guardShadowSql(b.sql, 'bad state'), null);
    const nP = b.params.length, w = linkedInsertSql(b.sql, nP);
    assert.match(w, /^WITH ins AS \(\s*INSERT INTO active_setups/); assert.ok(w.includes('UPDATE payrolls_am_events') && w.includes(`WHERE id = $${nP + 1} AND link_status IS NULL`) && w.includes('RETURNING setup_id, link_status'));
  }
});

await t('decideEntry ladder: fixed order, every rung alone, the earlier rung wins; NO time-window rung (08:35 is outside every dead zone)', () => {
  for (const root of Object.keys(MARKETS)) assert.deepEqual(decideEntry(ev(root, 'LONG'), okCtx, ON), { action: 'INSERT' }, root);
  const st = (e, c, cfg = ON) => decideEntry(e, { ...okCtx, ...c }, cfg).state;
  assert.equal(st(sNQ, { off: true }), 'SKIPPED_DISABLED'); assert.equal(st(sNQ, {}, OFF), 'SKIPPED_DISABLED'); assert.equal(st(sNQ, { sim: false }), 'SKIPPED_NOT_SIM');
  assert.equal(st({ ...sNQ, age_sec: 60.1 }, {}), 'SKIPPED_LATE'); assert.equal(st({ ...sNQ, age_sec: 60 }, {}), undefined); assert.equal(st({ ...sNQ, age_sec: null }, {}), 'SKIPPED_LATE');
  assert.equal(st(sNQ, { earlyClose: true }), 'SKIPPED_EARLY_CLOSE'); assert.equal(st(sNQ, { armed: false }), 'SKIPPED_DISARMED');
  assert.equal(st(sNQ, { busyRow: true }), 'SKIPPED_BUSY'); assert.equal(st(sNQ, { busyBroker: true }), 'SKIPPED_BUSY'); assert.equal(st(sNQ, { rosterLogOnly: true }), SIM1_TRADE_ROSTER.reason);
  const all = { off: true, sim: false, armed: false, earlyClose: true, busyRow: true, busyBroker: true, rosterLogOnly: true };
  const order = [['off', 'SKIPPED_DISABLED'], ['sim', 'SKIPPED_NOT_SIM'], ['late', 'SKIPPED_LATE'], ['earlyClose', 'SKIPPED_EARLY_CLOSE'], ['armed', 'SKIPPED_DISARMED'], ['busy', 'SKIPPED_BUSY'], ['rosterLogOnly', SIM1_TRADE_ROSTER.reason]];
  const clear = { off: { off: false }, sim: { sim: true }, late: {}, earlyClose: { earlyClose: false }, armed: { armed: true }, busy: { busyRow: false, busyBroker: false }, rosterLogOnly: { rosterLogOnly: false } };
  let c = { ...all }, e = { ...sNQ, age_sec: 500 };
  for (const [k, want] of order) { assert.equal(decideEntry(e, c, ON).state, want, `rung ${k}`); c = { ...c, ...clear[k] }; if (k === 'late') e = { ...sNQ, age_sec: 3 }; }
  assert.deepEqual(decideEntry(e, c, ON), { action: 'INSERT' });
  for (const s of ['FLAT', 'STALE', 'NO_SESSION', 'ERROR']) assert.deepEqual(decideEntry({ ...sNQ, side: s }, okCtx, ON), { action: 'NONE', state: s });
  assert.equal(decideEntry({ ...sNQ, stop_dist: null }, okCtx, ON).state, 'SKIPPED_GEOMETRY');
  assert.equal(isInRthOpenDeadZone(570), true); assert.equal(isInRthOpenDeadZone(525), false, '08:45 is outside the 09:30-09:34 dead zone');
  const src = fs.readFileSync(new URL('../server/services/payrollsAmOrders.js', import.meta.url), 'utf8').replace(/\/\/[^\n]*/g, '');
  assert.ok(!/DeadZone|isInNewEntryDeadZone|LiveTimeWindow/.test(src));
});

await t('resolveStopPrice re-measures the distance FROM THE FILL on each market\'s tick (MNQ 0.25, M2K 0.10, MES 0.25); fail closed until the fill price is known', () => {
  const cases = [['PAYROLLS_AM_NQ_SHORT', 'SELL', 'NQ', 27494, 0.25], ['PAYROLLS_AM_NQ_LONG', 'BUY', 'NQ', 27503.25, 0.25], ['PAYROLLS_AM_MES_SHORT', 'SELL', 'ES', 6898.5, 0.25],
    ['PAYROLLS_AM_M2K_LONG', 'BUY', 'RTY', 2450.7, 0.10], ['PAYROLLS_AM_M2K_SHORT', 'SELL', 'RTY', 2449.9, 0.10]];
  for (const [k, side, root, fill, tick] of cases) {
    const b = buildInsert(ev(root, k.endsWith('LONG') ? 'LONG' : 'SHORT')), r = resolveStopPrice({ entrySide: side, stopLevel: b.stop, entryLevel: REF[root][0], fillPx: fill, setupType: k });
    const want = side === 'SELL' ? fill + REF[root][1] : fill - REF[root][1];
    assert.ok(Math.abs(r.stopPrice - want) < 1e-9, `${k} ${r.stopPrice} vs ${want}`); assert.ok(Math.abs(Math.round(r.stopPrice / tick) * tick - r.stopPrice) < 1e-9, `${k} on the tick grid`);
  }
  for (const k of TYPES) assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 1, entryLevel: 2, fillPx: null, setupType: k }).awaitingFillPrice, true);
  assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 27277.5, entryLevel: 27500, fillPx: 27780, setupType: 'OOB_ORB_LONG' }).stopPrice, 27277.5, 'other types untouched');
});

await t('wiring predicates: switch-exempt, sim-only exemption, trial roster seats (row 593, since 2026-12-15), market entry, collar exemption, designed timeout, no mark-to-market, outside prop cushion', async () => {
  for (const k of TYPES) {
    assert.equal(isSim1SwitchExempt(k), true, k);
    await withEnv('DTC_AUTO_REARM_SAFE', 'false', () => assert.equal(isAmtTellSimExempt(k), false)); await withEnv('DTC_AUTO_REARM_SAFE', 'true', () => assert.equal(isAmtTellSimExempt(k), true));
    assert.equal(isSim1RosterLogOnly(k), false); const m = SIM1_TRADE_ROSTER.types.get(k); assert.ok(m, `${k} on the roster`); assert.equal(m.trial, true); assert.equal(m.row, 593);
    assert.ok(!/\d+(\.\d+)?\s*%/.test(m.why), 'no hand-typed percentage in the why (hr-019)');
    assert.equal(wantsMarketEntry({ setup_type: k }), true); assert.equal(isCollarExempt(k), true);
    assert.ok(DESIGNED_TIMEOUT_EXIT_PREFIXES.some((p) => k.startsWith(p))); assert.ok(!MARKET_MECHANICS_PREFIXES.some((p) => k.startsWith(p))); assert.equal(isPropPortfolioSetup(k), false);
    assert.equal(markToMarketPnl({ setup_type: k, entry_zone_low: 27500, stop_level: 27988, t1_level: 26500 }, 26000), null);
  }
  assert.notEqual(markToMarketPnl({ setup_type: 'PD_VAH_FADE_SHORT', entry_zone_low: 26100, stop_level: 26200, t1_level: 26000 }, 26050), null);
});

await t('blind registry carries all six payrolls types (row 593, since 2026-12-15)', async () => {
  const m = await import('../scripts/lib/blindRegistry.mjs'); const fn = () => m.buildBlindRegistry();
  const keys = JSON.stringify(fn());
  for (const k of TYPES) assert.ok(keys.includes(k), `${k} in the blind registry`);
});

await t('shouldStartReader / maybeStartReader: weekdays only, 08:32:00-08:33:30 ET, NFP days only, once per ET date, not on a short session, not off a simulated profile, not with a row present', async () => {
  const clk = (h, m, s, date = '2027-01-08', dow = 5) => ({ date, dow, sec: h * 3600 + m * 60 + s });
  const base = { startedDate: null, hasEvent: false, isNfp: true, shortSession: false, sim: true };
  assert.equal(shouldStartReader({ ...base, clock: clk(8, 32, 0) }), true); assert.equal(shouldStartReader({ ...base, clock: clk(8, 33, 30) }), true);
  assert.equal(shouldStartReader({ ...base, clock: clk(8, 31, 59) }), false); assert.equal(shouldStartReader({ ...base, clock: clk(8, 33, 31) }), false); assert.equal(shouldStartReader({ ...base, clock: clk(8, 35, 0) }), false);
  assert.equal(shouldStartReader({ ...base, isNfp: false, clock: clk(8, 32, 5) }), false, 'not an NFP day'); assert.equal(shouldStartReader({ ...base, isNfp: undefined, clock: clk(8, 32, 5) }), false);
  assert.equal(shouldStartReader({ ...base, clock: clk(8, 32, 5, '2027-01-09', 6) }), false); assert.equal(shouldStartReader({ ...base, clock: clk(8, 32, 5, '2027-01-10', 0) }), false);
  assert.equal(shouldStartReader({ ...base, clock: clk(8, 32, 5), startedDate: '2027-01-08' }), false); assert.equal(shouldStartReader({ ...base, clock: clk(8, 32, 5), startedDate: '2027-01-07' }), true);
  assert.equal(shouldStartReader({ ...base, clock: clk(8, 32, 5), hasEvent: true }), false); assert.equal(shouldStartReader({ ...base, clock: clk(8, 32, 5), shortSession: true }), false); assert.equal(shouldStartReader({ ...base, clock: clk(8, 32, 5), sim: false }), false);
  assert.equal(shouldStartReader({ ...base, clock: clk(8, 32, 5) }, { ...OFF, scanWhenDisabled: false }), false); assert.equal(shouldStartReader({ ...base, clock: clk(8, 32, 5) }, { ...OFF, scanWhenDisabled: true }), true);
  const calls = []; let hasRow = false, nfp = true;
  const q = async (sql) => ({ rows: /event_calendar/.test(sql) ? (nfp ? [{ '?column?': 1 }] : []) : (hasRow ? [{ one: 1 }] : []) });
  const readerFn = async (o) => { calls.push(o.timeoutMs); return { nfp: true, events: [{ root: 'NQ', side: 'FLAT' }] }; };
  const run = (now, extra = {}) => maybeStartReader(now, { q, readerFn, simFn: () => true, shortFn: () => false, awaitReader: true, ...extra });
  assert.equal(await run(et(2027, 1, 9, 8, 32, 5)), false, 'Saturday'); assert.equal(await run(et(2027, 1, 8, 8, 31, 59)), false); assert.equal(await run(et(2027, 1, 8, 8, 35, 0)), false);
  assert.equal(await run(et(2027, 1, 8, 8, 32, 5)), true); assert.deepEqual(calls, [300000]); assert.equal(await run(et(2027, 1, 8, 8, 32, 20)), false, 'once per ET date');
  nfp = false; assert.equal(await run(et(2027, 1, 15, 8, 32, 5)), false, 'a non-NFP Friday starts no reader'); assert.equal(calls.length, 1); nfp = true;
  hasRow = true; assert.equal(await run(et(2027, 2, 5, 8, 32, 5)), false, 'the event row is already there'); hasRow = false;
  assert.equal(await run(et(2027, 3, 5, 8, 32, 5), { simFn: () => false }), false); assert.equal(await run(et(2027, 3, 12, 8, 32, 6), { shortFn: () => true }), false);
  const a = readerArgs({ contracts: 'NQH27,ESH27,RTYH27' }); assert.equal(a[0], '1500'); assert.deepEqual(a.slice(1, 5), ['timeout', '-k', '5', '292']);
  assert.deepEqual(a.slice(-3), ['fire', '--contracts', 'NQH27,ESH27,RTYH27']); assert.deepEqual(readerArgs().slice(-1), ['fire']);
  assert.ok(a.some((x) => x.endsWith('scripts/edge_plan/payrolls_am_live.py')) && a.some((x) => x.endsWith('scratch/.venv/bin/python')));
});

// ---- a recording mock of query() for the entry loop and the clock watcher
const mkDb = (events, { busyRow = false } = {}) => {
  const log = []; let nextId = 70;
  const q = async (sql, params = []) => {
    const s = String(sql); log.push({ sql: s, params });
    if (/FROM payrolls_am_events\s+WHERE trade_date = CURRENT_DATE/.test(s)) return { rows: events.filter((e) => e.link_status == null).map((e) => ({ ...e })) };
    if (/^SELECT id FROM active_setups WHERE trade_date/.test(s.trim())) return { rows: [] };
    if (/status = 'ACTIVE' AND origin_status = 'ACTIVE' LIMIT 1/.test(s)) return { rows: busyRow ? [{ one: 1 }] : [] };
    if (/^WITH ins AS/.test(s.trim())) { const id = nextId++; const e = events.find((x) => x.id === params[params.length - 2]); e.link_status = params[params.length - 1]; e.setup_id = id; return { rows: [{ setup_id: id, link_status: params[params.length - 1] }] }; }
    if (/^UPDATE payrolls_am_events SET link_status/.test(s.trim())) { const e = events.find((x) => x.id === params[0]); if (e.link_status == null) { e.link_status = params[1]; e.setup_id = params[2]; } return { rows: [] }; }
    throw new Error(`unexpected SQL in mock: ${s.slice(0, 120)}`);
  };
  return { q, log };
};
let sweeps = [], alarms = [];
const baseDeps = (db, over = {}) => ({ cfg: ON, q: db.q, busyFn: async () => false, earlyCloseFn: () => false, armedFn: () => true, simFn: () => true, offFn: () => false, rosterFn: () => false, sweepFn: (id) => sweeps.push(id), timelineFn: async () => {}, alarmFn: async (k, d, p) => alarms.push([k, d, p]), ...over });
const fresh = (e) => ({ ...e, link_status: null, setup_id: null });

await t('considerEntries: selected only from fired_at (08:35:00) unless not a trade; three markets become THREE independent ACTIVE rows, linked, one sweep each; busy is asked per micro root', async () => {
  sweeps = []; alarms = []; const events = [fresh(ev('NQ', 'SHORT')), fresh(ev('ES', 'LONG', { id: 2 })), fresh(ev('RTY', 'LONG', { id: 3 }))]; const db = mkDb(events); const roots = [];
  await considerEntries(baseDeps(db, { busyFn: async (dir, o) => { roots.push(o.root); return false; } }));
  assert.match(db.log[0].sql, /fired_at <= NOW\(\)::timestamp OR side NOT IN \('LONG', 'SHORT'\)/); assert.match(db.log[0].sql, /FROM payrolls_am_events/);
  const ws = db.log.filter((x) => /^WITH ins AS/.test(x.sql.trim())); assert.equal(ws.length, 3); assert.ok(ws.every((w) => w.sql.includes("'ACTIVE','ACTIVE'") && !w.sql.includes("'ACTIVE','SHADOW'")));
  assert.deepEqual(ws.map((w) => w.params[1]), ['PAYROLLS_AM_NQ_SHORT', 'PAYROLLS_AM_MES_LONG', 'PAYROLLS_AM_M2K_LONG']); assert.deepEqual(roots, ['MNQ', 'MES', 'M2K']);
  assert.ok(events.every((e) => e.link_status === 'LINKED')); assert.deepEqual(sweeps, [70, 71, 72]); assert.equal(alarms.length, 0);
});

await t('considerEntries: EVERY skip writes a GUARD SHADOW twin (cv-127) with its state, never an ACTIVE row and never "no row"; a busy NQ does not block M2K', async () => {
  const cases = [['SKIPPED_DISABLED', {}, { offFn: () => true }], ['SKIPPED_NOT_SIM', {}, { simFn: () => false }], ['SKIPPED_LATE', { age_sec: 75 }, {}], ['SKIPPED_EARLY_CLOSE', {}, { earlyCloseFn: () => true }],
    ['SKIPPED_DISARMED', {}, { armedFn: () => false }], ['SKIPPED_BUSY', {}, { busyFn: async () => true }], [SIM1_TRADE_ROSTER.reason, {}, { rosterFn: () => true }]];
  for (const [want, evOver, depOver] of cases) {
    sweeps = []; const events = [fresh(ev('RTY', 'SHORT', evOver))]; const db = mkDb(events);
    await considerEntries(baseDeps(db, depOver)); const w = db.log.find((x) => /^WITH ins AS/.test(x.sql.trim()));
    assert.ok(w, `${want}: a twin statement ran`); assert.ok(w.sql.includes("'ACTIVE','SHADOW'") && w.sql.includes(`'${want.startsWith('GUARD_') ? want : 'GUARD_' + want}'`) && !w.sql.includes("'ACTIVE','ACTIVE'"), want);
    assert.equal(events[0].link_status, want.slice(0, 24)); assert.deepEqual(sweeps, [], `${want}: no order requested`);
  }
  sweeps = []; const e2 = [fresh(ev('NQ', 'LONG')), fresh(ev('RTY', 'LONG', { id: 2 }))], d2 = mkDb(e2);
  await considerEntries(baseDeps(d2, { busyFn: async (dir, o) => o.root === 'MNQ' }));
  assert.equal(e2[0].link_status, 'SKIPPED_BUSY'); assert.equal(e2[1].link_status, 'LINKED'); assert.equal(sweeps.length, 1);
  sweeps = []; const e3 = [fresh(ev('ES', 'LONG'))], d3 = mkDb(e3, { busyRow: true }); await considerEntries(baseDeps(d3));
  assert.ok(d3.log.find((x) => /^WITH ins AS/.test(x.sql.trim())).sql.includes("'GUARD_SKIPPED_BUSY'")); assert.deepEqual(sweeps, []);
});

await t('considerEntries: FLAT / NO_SESSION marked with no row and no alarm; STALE raises PAY_STALE and ERROR raises PAY_ERROR (non-pausing); nothing trades', async () => {
  for (const [side, alarm] of [['FLAT', null], ['NO_SESSION', null], ['STALE', 'PAY_STALE'], ['ERROR', 'PAY_ERROR']]) {
    sweeps = []; alarms = []; const events = [fresh(ev('NQ', side, { reason: 'X' }))]; const db = mkDb(events);
    await considerEntries(baseDeps(db)); assert.equal(events[0].link_status, side); assert.ok(!db.log.some((x) => /^WITH ins AS/.test(x.sql.trim())), side);
    assert.deepEqual(alarms.map((a) => [a[0], a[2]]), alarm ? [[alarm, false]] : []); assert.deepEqual(sweeps, []);
  }
});

await t('syncExits: a FILLED row past expires_at is marked RESOLVED / TIME_EXPIRED / TIMEOUT_EXIT and a sweep is requested; a row not yet expired is left alone', async () => {
  for (const [expired, want] of [[true, 1], [false, 0]]) {
    const log = [], swept = []; const q = async (sql, params) => { log.push(String(sql)); if (/FROM active_setups a/.test(sql)) return { rows: [{ id: 91, setup_type: 'PAYROLLS_AM_M2K_SHORT', is_expired: expired }] }; return { rows: [{ id: params[0] }] }; };
    await syncExits({ q, sweepFn: (id) => swept.push(id) });
    assert.match(log[0], /LIKE 'PAYROLLS\\_AM\\_%'/); assert.match(log[0], /purpose = 'ENTRY' AND COALESCE\(o\.filled_quantity, 0\) > 0/);
    assert.equal(log.filter((s) => /^UPDATE active_setups SET status = 'RESOLVED'/.test(s.trim())).length, want); assert.deepEqual(swept, want ? [91] : []);
    if (want) assert.ok(log.some((s) => s.includes("resolution = 'TIME_EXPIRED', resolution_method = 'TIMEOUT_EXIT'")));
  }
});

await t('migration DDL: columns match what the reader inserts and what the service reads (one source: payrolls_am_live.py EVENT_COLS)', () => {
  const py = fs.readFileSync(new URL('./edge_plan/payrolls_am_live.py', import.meta.url), 'utf8');
  const cols = [...py.match(/EVENT_COLS = \[([^\]]*)\]/s)[1].matchAll(/'([a-z0-9_]+)'/g)].map((m) => m[1]);
  for (const c of cols) assert.ok(new RegExp(`\\b${c} `).test(PAYROLLS_AM_EVENTS_DDL), `column ${c} in the DDL`);
  for (const c of ['setup_id', 'link_status', 'linked_at', 'detected_at', 'UNIQUE (root, trade_date)']) assert.ok(PAYROLLS_AM_EVENTS_DDL.includes(c), c);
  assert.ok(/side varchar\(10\) NOT NULL/.test(PAYROLLS_AM_EVENTS_DDL));
  const svc = fs.readFileSync(new URL('../server/services/payrollsAmOrders.js', import.meta.url), 'utf8');
  for (const c of ['live_price', 'stop_points', 'fired_at', 'expires_at', 'price_age_s', 'adr20_full', 'adr20_cash']) assert.ok(cols.includes(c), `service reads ${c}`);
  assert.ok(svc.includes('payrolls_am_events'));
});

await t('python reader selftest passes (34 checks)', () => {
  const out = execFileSync('scratch/.venv/bin/python', ['-I', '-W', 'ignore', 'scripts/edge_plan/payrolls_am_live.py', 'selftest'], { encoding: 'utf8', cwd: new URL('..', import.meta.url).pathname });
  assert.match(out, /35\/35|ALL .*PASS/i);
});

await t('every export is a real function / value (cv-095)', () => {
  for (const f of [buildInsert, decideEntry, linkedInsertSql, stopDistanceOf, shouldStartReader, readerArgs, maybeStartReader, considerEntries, syncExits, startReader, guardOcoBracket, getPayrollsAmOrdersStatus,
    startPayrollsAmOrders, stopPayrollsAmOrders, runPayrollsAmOrdersOnce, requestImmediateSweep, reconcilePayrollsAmOrders]) assert.equal(typeof f, 'function');
  assert.equal(typeof PAYROLLS_AM_ORDERS, 'object'); assert.equal(T1_PLACEHOLDER_DIST, 1000);
});

await t('the user 2026-12-15 ~21:20 MNQ only: the default config orders NQ; ES / RTY become SKIPPED_ROOT_OFF twins unless their env is true (after the disabled rung)', () => {
  const exp = ['NQ', ...(process.env.PAYROLLS_AM_MES_ORDERS === 'true' ? ['ES'] : []), ...(process.env.PAYROLLS_AM_M2K_ORDERS === 'true' ? ['RTY'] : [])];
  assert.deepEqual(PAYROLLS_AM_ORDERS.rootsOn, exp);
  const DEF = { ...PAYROLLS_AM_ORDERS, enabled: true, rootsOn: ['NQ'] };
  assert.deepEqual(decideEntry(ev('NQ', 'LONG'), okCtx, DEF), { action: 'INSERT' }); assert.deepEqual(decideEntry(ev('ES', 'SHORT'), okCtx, DEF), { action: 'SKIP', state: 'SKIPPED_ROOT_OFF' });
  assert.deepEqual(decideEntry(ev('RTY', 'LONG'), okCtx, DEF), { action: 'SKIP', state: 'SKIPPED_ROOT_OFF' });
  assert.equal(decideEntry(ev('RTY', 'LONG'), okCtx, { ...DEF, enabled: false }).state, 'SKIPPED_DISABLED');
  assert.equal(decideEntry(ev('RTY', 'FLAT'), okCtx, DEF).action, 'NONE');
});

console.log(`\nALL PAYROLLS AM ORDER TESTS PASSED (${n} checks)`);
process.exit(0);
