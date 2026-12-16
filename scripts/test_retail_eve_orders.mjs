#!/usr/bin/env node
// Safety net for RETAIL_EVE_{NQ,MES}_LONG on Sim1 (server/services/retailEveOrders.js, register rows 595 / 598, a TRIAL seat shipped OFF).
// PURE: no DB write, no broker (the entry loop and the clock watcher run against a recording mock of query()); the python reader selftest is synthetic. The DB-backed ladder / twin / stop-from-the-fill /
// clock-flatten scenarios live in the order-path harness (scratch schema `harness`, scripts/test_order_path_harness.mjs, scenarios named RETAIL).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { execFileSync } from 'node:child_process';
import {
  RETAIL_EVE_ORDERS, MARKETS, T1_LABELS, T1_PLACEHOLDER_DIST, buildInsert, decideEntry, linkedInsertSql, stopDistanceOf, shouldStartReader, readerArgs, maybeStartReader, considerEntries, syncExits,
  startReader, guardOcoBracket, getRetailEveOrdersStatus, startRetailEveOrders, stopRetailEveOrders, runRetailEveOrdersOnce, requestImmediateSweep, reconcileRetailEveOrders, parseRetailDates, maybeEveDay,
} from '../server/services/retailEveOrders.js';
import { guardShadowSql, BUSY_ROOT_OF, BUSY_SETUP_SQL } from '../server/services/strategyOrderCore.js';
import { contractSymbolForSetupType } from '../server/services/sierraChart/contractSymbol.js';
import { resolveStopPrice } from '../server/services/sierraChart/protection.js';
import { wantsMarketEntry, isCollarExempt } from '../server/services/sierraChart/orderSweep.js';
import { isSim1SwitchExempt } from '../server/services/sierraChart/sim1SwitchGate.js';
import { isPropPortfolioSetup } from '../server/services/sierraChart/propCushionSizing.js';
import { dllBucketForRoot } from '../server/services/sierraChart/dllGate.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from '../server/services/setupEligibility.js';
import { instrumentForSetupType, tickFor, rootOfSymbol } from '../server/config/instruments.js';
import {
  rootOfSetupType, isRetailEveType, isRetailEveMesType, isMesSetupType, isAmtTellSimExempt, resolveDirection, getBetClass, isPayrollsAmType, isGapReversalType,
  DESIGNED_TIMEOUT_EXIT_PREFIXES, MARKET_MECHANICS_PREFIXES, RETAIL_EVE_STOP_MULT, RETAIL_EVE_ENTRY_MAX_AGE_SEC,
} from '../server/config/setupTypes.js';
import { markToMarketPnl } from '../server/services/setupExpiry.js';
import { isInRthOpenDeadZone } from '../server/services/acdShared.js';
import { RETAIL_EVE_EVENTS_DDL } from './migrate_retail_eve_events_20261215.mjs';

let n = 0;
const t = (name, fn) => Promise.resolve(fn()).then(() => { n++; console.log('  ok ', name); });
const BASES = { NQ: ['RETAIL_EVE_NQ', 'MNQ', 0.25, 2], ES: ['RETAIL_EVE_MES', 'MES', 0.25, 5] };
const TYPES = Object.values(BASES).map(([b]) => `${b}_LONG`);
// px_ref / stop_dist as the reader writes them (stop = 0.50 x the full-session ADR20)
const REF = { NQ: [27500, 450.0], ES: [6900, 41.0] };
const ev = (root, side = 'LONG', o = {}) => ({ id: 1, root, trade_date: '2027-01-14', report_date: '2027-01-15', contract: 'X', fired_at: '2027-01-14 09:30:00', expires_at: '2027-01-14 15:55:00', side, reason: null, why: '', px_ref: REF[root][0], stop_dist: REF[root][1], price_age_s: 4, age_sec: 3, ...o });
const sES = ev('ES'), sNQ = ev('NQ', 'LONG', { id: 2 });
const ON = { ...RETAIL_EVE_ORDERS, enabled: true, rootsOn: ['ES', 'NQ'] }, OFF = { ...RETAIL_EVE_ORDERS, enabled: false };   // ON = both legs, so the ladder tests cover the MNQ plumbing
const okCtx = { off: false, sim: true, armed: true, earlyClose: false, busyRow: false, busyBroker: false, rosterLogOnly: false };
const withEnv = async (k, v, fn) => { const old = process.env[k]; if (v === undefined) delete process.env[k]; else process.env[k] = v; try { return await fn(); } finally { if (old === undefined) delete process.env[k]; else process.env[k] = old; } };
const et = (y, mo, d, h, mi, s = 0) => new Date(Date.UTC(y, mo - 1, d, h + 5, mi, s));   // EST = UTC-5 (January)

await t('config: OFF at build (env switch turns it on), rehearsal on, reader window 09:27:00-09:28:30, age cap 60 s, stop mult 0.5 = the Python STOP_MULT, reader timeout >= wait + 60 s', () => {
  assert.equal(RETAIL_EVE_ORDERS.enabled, String(process.env.RETAIL_EVE_ORDERS_ENABLED ?? 'false').toLowerCase() === 'true');
  if (process.env.RETAIL_EVE_ORDERS_ENABLED === undefined) assert.equal(RETAIL_EVE_ORDERS.enabled, false);
  assert.equal(RETAIL_EVE_ORDERS.scanWhenDisabled, true); assert.equal(RETAIL_EVE_ORDERS.allowSameDirectionStack, false);
  assert.deepEqual([RETAIL_EVE_ORDERS.pollMs, RETAIL_EVE_ORDERS.readerStartSec, RETAIL_EVE_ORDERS.readerLastStartSec, RETAIL_EVE_ORDERS.readerTimeoutMs, RETAIL_EVE_ORDERS.maxAgeSec, RETAIL_EVE_ORDERS.immediateSweep], [2000, 34020, 34110, 300000, 60, true]);
  { // the inner timeout must cover the EARLIEST start through the 09:30:00.5 decision plus a 60 s prep margin (a timed reader's timeout >= wait + prep)
    const inner = Number(readerArgs({})[4]); const decide = 9 * 3600 + 30 * 60 + 0.5;
    assert.ok(inner >= decide - RETAIL_EVE_ORDERS.readerStartSec + 60, `inner timeout ${inner} s < wait ${decide - RETAIL_EVE_ORDERS.readerStartSec} s + 60 s`);
    assert.ok(RETAIL_EVE_ORDERS.readerTimeoutMs / 1000 >= decide - RETAIL_EVE_ORDERS.readerStartSec + 60 + 8, 'outer timeout covers the inner one plus its 8 s'); }
  assert.equal(RETAIL_EVE_STOP_MULT, 0.5); assert.equal(RETAIL_EVE_ENTRY_MAX_AGE_SEC, 60); assert.equal(RETAIL_EVE_ORDERS.stopMult, 0.5);
  const py = fs.readFileSync(new URL('./edge_plan/retail_eve_live.py', import.meta.url), 'utf8'); assert.match(py, /^STOP_MULT\s*=\s*0\.50\b/m);
  assert.match(py, /^ENTRY_SEC\s*=\s*9 \* 3600 \+ 30 \* 60\b/m); assert.match(py, /^EXIT_SEC\s*=\s*15 \* 3600 \+ 55 \* 60\b/m);
  assert.equal(getRetailEveOrdersStatus().configuredEnabled, RETAIL_EVE_ORDERS.enabled);
});

await t('roots on / off and the env switch: ES (MES) only by default, MNQ only with RETAIL_EVE_MNQ_ORDERS=true; RETAIL_EVE_ORDERS_ENABLED=true turns the seat on', async () => {
  const url = new URL('../server/services/retailEveOrders.js', import.meta.url).href;
  const fresh = (tag) => import(`${url}?env=${tag}${Date.now()}`);
  await withEnv('RETAIL_EVE_MNQ_ORDERS', undefined, async () => assert.deepEqual((await fresh('a')).RETAIL_EVE_ORDERS.rootsOn, ['ES']));
  await withEnv('RETAIL_EVE_MNQ_ORDERS', 'false', async () => assert.deepEqual((await fresh('b')).RETAIL_EVE_ORDERS.rootsOn, ['ES']));
  await withEnv('RETAIL_EVE_MNQ_ORDERS', 'true', async () => assert.deepEqual((await fresh('c')).RETAIL_EVE_ORDERS.rootsOn, ['ES', 'NQ']));
  await withEnv('RETAIL_EVE_ORDERS_ENABLED', 'true', async () => assert.equal((await fresh('d')).RETAIL_EVE_ORDERS.enabled, true));
  await withEnv('RETAIL_EVE_ORDERS_ENABLED', undefined, async () => assert.equal((await fresh('e')).RETAIL_EVE_ORDERS.enabled, false));
  assert.deepEqual(RETAIL_EVE_ORDERS.rootsOn, process.env.RETAIL_EVE_MNQ_ORDERS === 'true' ? ['ES', 'NQ'] : ['ES']);
  const DEF = { ...RETAIL_EVE_ORDERS, enabled: true, rootsOn: ['ES'] };
  assert.deepEqual(decideEntry(ev('ES'), okCtx, DEF), { action: 'INSERT' });
  assert.deepEqual(decideEntry(ev('NQ'), okCtx, DEF), { action: 'SKIP', state: 'SKIPPED_ROOT_OFF' }, 'the MNQ event is a SHADOW twin, never an order, by default');
  assert.equal(decideEntry(ev('NQ'), okCtx, { ...DEF, enabled: false }).state, 'SKIPPED_DISABLED', 'the disabled rung comes before the root rung');
  assert.deepEqual(decideEntry(ev('NQ'), okCtx, { ...DEF, rootsOn: ['ES', 'NQ'] }), { action: 'INSERT' });
  assert.equal(decideEntry(ev('ES', 'FLAT'), okCtx, DEF).action, 'NONE');
});

await t('types fit VARCHAR(30), predicates, roots, $/pt, ticks, order symbols (MNQH7 / MESH7 for 2027-01-14); other types untouched; busy lists carry both', async () => {
  assert.ok(TYPES.every((k) => k.length <= 30) && TYPES.every(isRetailEveType)); assert.ok(!isRetailEveType('GAP_REVERSAL_LONG') && !isRetailEveType(null) && !isRetailEveType('RETAIL_X') && !isPayrollsAmType('RETAIL_EVE_MES_LONG') && !isGapReversalType('RETAIL_EVE_NQ_LONG'));
  assert.deepEqual(TYPES.map(rootOfSetupType), ['MNQ', 'MES']); assert.deepEqual(TYPES.map((k) => isRetailEveMesType(k)), [false, true]); assert.deepEqual(TYPES.map((k) => isMesSetupType(k)), [false, true]);
  assert.deepEqual(TYPES.map((k) => instrumentForSetupType(k).dollarsPerPoint), [2, 5]); assert.deepEqual(TYPES.map((k) => tickFor(rootOfSetupType(k))), [0.25, 0.25]);
  assert.equal(rootOfSymbol('MESH7'), 'MES');
  await withEnv('DTC_SYMBOL_YEAR_DIGITS', '1', () => assert.deepEqual(TYPES.map((k) => contractSymbolForSetupType(k, '2027-01-14').orderSymbol), ['MNQH7.CME', 'MESH7.CME']));
  assert.equal(BUSY_ROOT_OF('ES'), 'MES'); assert.equal(BUSY_ROOT_OF('NQ'), 'MNQ');
  assert.ok(String(BUSY_SETUP_SQL.MES).includes('RETAIL\\_EVE\\_MES\\_%')); assert.ok(String(BUSY_SETUP_SQL.MNQ).includes('RETAIL\\_EVE\\_NQ\\_%'));
  assert.ok(!String(BUSY_SETUP_SQL.M2K).includes('RETAIL') && !String(BUSY_SETUP_SQL.MGC).includes('RETAIL'));
  assert.equal(dllBucketForRoot('MES'), 'EQUITY'); assert.equal(dllBucketForRoot('MNQ'), 'EQUITY', 'both legs join the EQUITY daily-loss bucket with the rest of the index seats');
  assert.equal(getBetClass('RETAIL_EVE_NQ_LONG'), getBetClass('NOISE_BAND_LONG'), 'service-written types share the UNCLASSIFIED bet class');
});

await t('buildInsert for both types: stop from px_ref - stop_dist on the market\'s own tick, placeholder target above, resolveDirection agrees (LONG), fits VARCHAR, bad geometry and a SHORT refused', () => {
  for (const root of Object.keys(MARKETS)) {
    const e = ev(root), b = buildInsert(e), k = `${MARKETS[root].stype}_LONG`, tick = BASES[root][2], ref = REF[root][0], d = REF[root][1];
    assert.equal(b.setupType, k); assert.equal(b.entry, ref); assert.ok(Math.abs(b.stop - (ref - d)) < 1e-9, `${k} stop ${b.stop}`); assert.ok(Math.abs(b.t1 - (ref + T1_PLACEHOLDER_DIST)) < 1e-9);
    assert.equal(resolveDirection({ setup_type: k, stop_level: b.stop, t1_level: b.t1 }), 'LONG');
    assert.ok(Math.abs(Math.round(b.stop / tick) * tick - b.stop) < 1e-9, `${k} stop on the ${tick} grid`);
    assert.deepEqual(b.params.slice(0, 8), [e.trade_date, k, e.fired_at, e.expires_at, ref, b.stop, b.t1, T1_LABELS[k]]); assert.deepEqual(b.params.slice(8, 12), [null, null, null, null]);
    assert.ok(T1_LABELS[k].length <= 100 && String(b.params[12]).length <= 24); assert.match(b.sql, /\$5,\$5,\$6,\$7,\$8,\$5,NULL,/);
  }
  assert.equal(stopDistanceOf(41.1, 0.25), 41.0); assert.equal(stopDistanceOf(0.01, 0.25), 0.25); assert.equal(stopDistanceOf(0), null); assert.equal(stopDistanceOf(null), null); assert.equal(stopDistanceOf('x'), null);
  for (const bad of [{ side: 'SHORT' }, { side: 'FLAT' }, { side: 'STALE' }, { side: null }, { px_ref: null }, { px_ref: 0 }, { stop_dist: null }, { stop_dist: -5 }, { root: 'ZZ' }, { root: 'RTY' }, { px_ref: 100, stop_dist: 227 }]) assert.equal(buildInsert({ ...sES, ...bad }), null, JSON.stringify(bad));
  assert.match(T1_LABELS.RETAIL_EVE_MES_LONG, /^RETAIL EVE MES LONG: eve of the retail-sales report/);
});

await t('guardShadowSql accepts every insert shape (one pair, ACTIVE -> SHADOW + GUARD reason), refuses a mangled one; linkedInsertSql is ONE statement on retail_eve_events', () => {
  for (const root of Object.keys(MARKETS)) {
    const b = buildInsert(ev(root)), sh = guardShadowSql(b.sql, 'SKIPPED_BUSY');
    assert.ok(sh && sh.includes("'ACTIVE','SHADOW'") && sh.includes(",$5,'GUARD_SKIPPED_BUSY',") && !sh.includes("'ACTIVE','ACTIVE'"), root);
    assert.equal(guardShadowSql(b.sql.replace(',$5,NULL,', ',$5,$5,'), 'X'), null); assert.equal(guardShadowSql(b.sql, 'bad state'), null);
    const nP = b.params.length, w = linkedInsertSql(b.sql, nP);
    assert.match(w, /^WITH ins AS \(\s*INSERT INTO active_setups/); assert.ok(w.includes('UPDATE retail_eve_events') && w.includes(`WHERE id = $${nP + 1} AND link_status IS NULL`) && w.includes('RETURNING setup_id, link_status'));
  }
});

await t('decideEntry ladder: fixed order, every rung alone, the earlier rung wins; NO time-window rung (the 09:30:00 entry is INSIDE the RTH-open dead zone by design: the named exception, these types only)', () => {
  for (const root of Object.keys(MARKETS)) assert.deepEqual(decideEntry(ev(root), okCtx, ON), { action: 'INSERT' }, root);
  const st = (e, c, cfg = ON) => decideEntry(e, { ...okCtx, ...c }, cfg).state;
  assert.equal(st(sES, { off: true }), 'SKIPPED_DISABLED'); assert.equal(st(sES, {}, OFF), 'SKIPPED_DISABLED'); assert.equal(st(sES, { sim: false }), 'SKIPPED_NOT_SIM');
  assert.equal(st({ ...sES, age_sec: 60.1 }, {}), 'SKIPPED_LATE'); assert.equal(st({ ...sES, age_sec: 60 }, {}), undefined); assert.equal(st({ ...sES, age_sec: null }, {}), 'SKIPPED_LATE');
  assert.equal(st(sES, { earlyClose: true }), 'SKIPPED_EARLY_CLOSE'); assert.equal(st(sES, { armed: false }), 'SKIPPED_DISARMED');
  assert.equal(st(sES, { busyRow: true }), 'SKIPPED_BUSY'); assert.equal(st(sES, { busyBroker: true }), 'SKIPPED_BUSY'); assert.equal(st(sES, { rosterLogOnly: true }), SIM1_TRADE_ROSTER.reason);
  const all = { off: true, sim: false, armed: false, earlyClose: true, busyRow: true, busyBroker: true, rosterLogOnly: true };
  const order = [['off', 'SKIPPED_DISABLED'], ['sim', 'SKIPPED_NOT_SIM'], ['late', 'SKIPPED_LATE'], ['earlyClose', 'SKIPPED_EARLY_CLOSE'], ['armed', 'SKIPPED_DISARMED'], ['busy', 'SKIPPED_BUSY'], ['rosterLogOnly', SIM1_TRADE_ROSTER.reason]];
  const clear = { off: { off: false }, sim: { sim: true }, late: {}, earlyClose: { earlyClose: false }, armed: { armed: true }, busy: { busyRow: false, busyBroker: false }, rosterLogOnly: { rosterLogOnly: false } };
  let c = { ...all }, e = { ...sES, age_sec: 500 };
  for (const [k, want] of order) { assert.equal(decideEntry(e, c, ON).state, want, `rung ${k}`); c = { ...c, ...clear[k] }; if (k === 'late') e = { ...sES, age_sec: 3 }; }
  assert.deepEqual(decideEntry(e, c, ON), { action: 'INSERT' });
  for (const s of ['FLAT', 'STALE', 'NO_SESSION', 'ERROR', 'SHORT']) assert.deepEqual(decideEntry({ ...sES, side: s }, okCtx, ON), { action: 'NONE', state: s });
  assert.equal(decideEntry({ ...sES, stop_dist: null }, okCtx, ON).state, 'SKIPPED_GEOMETRY');
  assert.equal(isInRthOpenDeadZone(570), true, '09:30 is inside the dead zone and it STAYS there for every other entry'); assert.equal(isInRthOpenDeadZone(574), true); assert.equal(isInRthOpenDeadZone(575), false);
  const dz = fs.readFileSync(new URL('../server/services/acdShared.js', import.meta.url), 'utf8').match(/export function isInRthOpenDeadZone[\s\S]*?\n}/)[0]; assert.ok(!/RETAIL|GAP_REVERSAL|setup/i.test(dz), 'isInRthOpenDeadZone is untouched: no per-type exception inside it');
  const src = fs.readFileSync(new URL('../server/services/retailEveOrders.js', import.meta.url), 'utf8').replace(/\/\/[^\n]*/g, '');
  assert.ok(!/DeadZone|isInNewEntryDeadZone|LiveTimeWindow/.test(src));
});

await t('resolveStopPrice re-measures the distance FROM THE FILL on each market\'s tick (MNQ 0.25, MES 0.25); fail closed until the fill price is known', () => {
  const cases = [['RETAIL_EVE_NQ_LONG', 'BUY', 'NQ', 27503.25, 0.25], ['RETAIL_EVE_MES_LONG', 'BUY', 'ES', 6898.5, 0.25], ['RETAIL_EVE_MES_LONG', 'BUY', 'ES', 6901.75, 0.25]];
  for (const [k, side, root, fill, tick] of cases) {
    const b = buildInsert(ev(root)), r = resolveStopPrice({ entrySide: side, stopLevel: b.stop, entryLevel: REF[root][0], fillPx: fill, setupType: k });
    const want = fill - REF[root][1];
    assert.ok(Math.abs(r.stopPrice - want) < 1e-9, `${k} ${r.stopPrice} vs ${want}`); assert.ok(Math.abs(Math.round(r.stopPrice / tick) * tick - r.stopPrice) < 1e-9, `${k} on the tick grid`);
  }
  for (const k of TYPES) assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 1, entryLevel: 2, fillPx: null, setupType: k }).awaitingFillPrice, true);
  assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 27277.5, entryLevel: 27500, fillPx: 27780, setupType: 'OOB_ORB_LONG' }).stopPrice, 27277.5, 'other types untouched');
});

await t('wiring predicates: switch-exempt, sim-only exemption, trial roster seats (row 598, since 2026-12-15, the user\'s words), market entry, collar exemption, designed timeout, no mark-to-market, outside prop cushion', async () => {
  for (const k of TYPES) {
    assert.equal(isSim1SwitchExempt(k), true, k);
    await withEnv('DTC_AUTO_REARM_SAFE', 'false', () => assert.equal(isAmtTellSimExempt(k), false)); await withEnv('DTC_AUTO_REARM_SAFE', 'true', () => assert.equal(isAmtTellSimExempt(k), true));
    assert.equal(isSim1RosterLogOnly(k), false); const m = SIM1_TRADE_ROSTER.types.get(k); assert.ok(m, `${k} on the roster`); assert.equal(m.trial, true); assert.equal(m.row, 598);
    assert.ok(!/\d+(\.\d+)?\s*%/.test(m.why), 'no hand-typed percentage in the why (hr-019)'); assert.ok(m.why.includes("Can't you just build it all now?"), 'the user\'s words are in the why');
    assert.equal(wantsMarketEntry({ setup_type: k }), true); assert.equal(isCollarExempt(k), true);
    assert.ok(DESIGNED_TIMEOUT_EXIT_PREFIXES.some((p) => k.startsWith(p))); assert.ok(!MARKET_MECHANICS_PREFIXES.some((p) => k.startsWith(p))); assert.equal(isPropPortfolioSetup(k), false);
    assert.equal(markToMarketPnl({ setup_type: k, entry_zone_low: 27500, stop_level: 27050, t1_level: 28500 }, 26000), null);
  }
  assert.ok(SIM1_TRADE_ROSTER.types.get('RETAIL_EVE_MES_LONG').why.includes('1 MES') && SIM1_TRADE_ROSTER.types.get('RETAIL_EVE_NQ_LONG').why.includes('NOT on by default'), 'the roster why records why MNQ is off');
  assert.notEqual(markToMarketPnl({ setup_type: 'PD_VAH_FADE_SHORT', entry_zone_low: 26100, stop_level: 26200, t1_level: 26000 }, 26050), null);
});

await t('blind registry carries both retail types (row 598, since 2026-12-15)', async () => {
  const m = await import('../scripts/lib/blindRegistry.mjs'); const keys = JSON.stringify(m.buildBlindRegistry());
  for (const k of TYPES) assert.ok(keys.includes(k), `${k} in the blind registry`);
});

await t('parseRetailDates / maybeEveDay: only RETAIL rows, a pre-filter window of 10 days ahead; the repo csv has the 2027-01-15 report', () => {
  const csv = 'date,report,clock_et,source\n2026-12-23,GDP,08:30,x\n2027-01-15,RETAIL,08:30,census\n2027-02-17,retail,08:30,x\nbad,RETAIL,08:30,x\n';
  assert.deepEqual(parseRetailDates(csv), ['2027-01-15', '2027-02-17']); assert.deepEqual(parseRetailDates(''), []); assert.deepEqual(parseRetailDates(undefined), []);
  assert.equal(maybeEveDay('2027-01-14', ['2027-01-15']), true); assert.equal(maybeEveDay('2027-01-15', ['2027-01-15']), false, 'the report day itself is not before the report'); assert.equal(maybeEveDay('2027-01-05', ['2027-01-15']), true);
  assert.equal(maybeEveDay('2027-01-04', ['2027-01-15']), false, 'more than 10 days ahead'); assert.equal(maybeEveDay('2027-01-29', ['2027-02-01']), true, 'Friday before a Monday report');
  const real = parseRetailDates(fs.readFileSync(new URL('./edge_plan/data/release_dates_forward.csv', import.meta.url), 'utf8')); assert.ok(real.includes('2027-01-15') && real.includes('2027-02-17'));
});

await t('shouldStartReader / maybeStartReader: weekdays only, 09:27:00-09:28:30 ET, only when a retail date lies ahead, once per ET date, not on a short session, not off a simulated profile, not with a row present', async () => {
  const clk = (h, m, s, date = '2027-01-14', dow = 4) => ({ date, dow, sec: h * 3600 + m * 60 + s });
  const base = { startedDate: null, hasEvent: false, maybeEve: true, shortSession: false, sim: true };
  assert.equal(shouldStartReader({ ...base, clock: clk(9, 27, 0) }), true); assert.equal(shouldStartReader({ ...base, clock: clk(9, 28, 30) }), true);
  assert.equal(shouldStartReader({ ...base, clock: clk(9, 26, 59) }), false); assert.equal(shouldStartReader({ ...base, clock: clk(9, 28, 31) }), false); assert.equal(shouldStartReader({ ...base, clock: clk(9, 30, 0) }), false);
  assert.equal(shouldStartReader({ ...base, maybeEve: false, clock: clk(9, 27, 5) }), false, 'no retail date ahead'); assert.equal(shouldStartReader({ ...base, maybeEve: undefined, clock: clk(9, 27, 5) }), false);
  assert.equal(shouldStartReader({ ...base, clock: clk(9, 27, 5, '2027-01-16', 6) }), false); assert.equal(shouldStartReader({ ...base, clock: clk(9, 27, 5, '2027-01-17', 0) }), false);
  assert.equal(shouldStartReader({ ...base, clock: clk(9, 27, 5), startedDate: '2027-01-14' }), false); assert.equal(shouldStartReader({ ...base, clock: clk(9, 27, 5), startedDate: '2027-01-13' }), true);
  assert.equal(shouldStartReader({ ...base, clock: clk(9, 27, 5), hasEvent: true }), false); assert.equal(shouldStartReader({ ...base, clock: clk(9, 27, 5), shortSession: true }), false); assert.equal(shouldStartReader({ ...base, clock: clk(9, 27, 5), sim: false }), false);
  assert.equal(shouldStartReader({ ...base, clock: clk(9, 27, 5) }, { ...OFF, scanWhenDisabled: false }), false); assert.equal(shouldStartReader({ ...base, clock: clk(9, 27, 5) }, { ...OFF, scanWhenDisabled: true }), true);
  const calls = []; let hasRow = false; let dates = ['2027-01-15'];
  const q = async () => ({ rows: hasRow ? [{ one: 1 }] : [] });
  const readerFn = async (o) => { calls.push(o.timeoutMs); return { eve: true, events: [{ root: 'ES', side: 'FLAT' }] }; };
  const run = (now, extra = {}) => maybeStartReader(now, { q, readerFn, simFn: () => true, shortFn: () => false, datesFn: () => dates, awaitReader: true, ...extra });
  assert.equal(await run(et(2027, 1, 16, 9, 27, 5)), false, 'Saturday'); assert.equal(await run(et(2027, 1, 14, 9, 26, 59)), false); assert.equal(await run(et(2027, 1, 14, 9, 30, 0)), false);
  assert.equal(await run(et(2027, 1, 14, 9, 27, 5)), true); assert.deepEqual(calls, [300000]); assert.equal(await run(et(2027, 1, 14, 9, 27, 20)), false, 'once per ET date');
  assert.equal(await run(et(2027, 3, 3, 9, 27, 5)), false, 'no retail date within 10 days: no reader, no query'); assert.equal(calls.length, 1);
  hasRow = true; assert.equal(await run(et(2027, 1, 29, 9, 27, 5), { datesFn: () => ['2027-02-01'] }), false, 'the event row is already there'); hasRow = false;
  assert.equal(await run(et(2027, 2, 12, 9, 27, 5), { datesFn: () => ['2027-02-17'], simFn: () => false }), false); assert.equal(await run(et(2027, 3, 12, 9, 27, 6), { datesFn: () => ['2027-03-16'], shortFn: () => true }), false);
  const a = readerArgs({ contracts: 'NQH27,ESH27' }); assert.equal(a[0], '1500'); assert.deepEqual(a.slice(1, 5), ['timeout', '-k', '5', '292']);
  assert.deepEqual(a.slice(-3), ['fire', '--contracts', 'NQH27,ESH27']); assert.deepEqual(readerArgs().slice(-1), ['fire']);
  assert.ok(a.some((x) => x.endsWith('scripts/edge_plan/retail_eve_live.py')) && a.some((x) => x.endsWith('scratch/.venv/bin/python')));
});

// ---- a recording mock of query() for the entry loop and the clock watcher
const mkDb = (events, { busyRow = false } = {}) => {
  const log = []; let nextId = 70;
  const q = async (sql, params = []) => {
    const s = String(sql); log.push({ sql: s, params });
    if (/FROM retail_eve_events\s+WHERE trade_date = CURRENT_DATE/.test(s)) return { rows: events.filter((e) => e.link_status == null).map((e) => ({ ...e })) };
    if (/^SELECT id FROM active_setups WHERE trade_date/.test(s.trim())) return { rows: [] };
    if (/status = 'ACTIVE' AND origin_status = 'ACTIVE' LIMIT 1/.test(s)) return { rows: busyRow ? [{ one: 1 }] : [] };
    if (/^WITH ins AS/.test(s.trim())) { const id = nextId++; const e = events.find((x) => x.id === params[params.length - 2]); e.link_status = params[params.length - 1]; e.setup_id = id; return { rows: [{ setup_id: id, link_status: params[params.length - 1] }] }; }
    if (/^UPDATE retail_eve_events SET link_status/.test(s.trim())) { const e = events.find((x) => x.id === params[0]); if (e.link_status == null) { e.link_status = params[1]; e.setup_id = params[2]; } return { rows: [] }; }
    throw new Error(`unexpected SQL in mock: ${s.slice(0, 120)}`);
  };
  return { q, log };
};
let sweeps = [], alarms = [];
const baseDeps = (db, over = {}) => ({ cfg: ON, q: db.q, busyFn: async () => false, earlyCloseFn: () => false, armedFn: () => true, simFn: () => true, offFn: () => false, rosterFn: () => false, sweepFn: (id) => sweeps.push(id), timelineFn: async () => {}, alarmFn: async (k, d, p) => alarms.push([k, d, p]), ...over });
const fresh = (e) => ({ ...e, link_status: null, setup_id: null });

await t('considerEntries: selected only from fired_at (09:30:00) unless not a trade; two markets become TWO independent ACTIVE rows, linked, one sweep each; busy is asked per micro root', async () => {
  sweeps = []; alarms = []; const events = [fresh(ev('ES')), fresh(ev('NQ', 'LONG', { id: 2 }))]; const db = mkDb(events); const roots = [];
  await considerEntries(baseDeps(db, { busyFn: async (dir, o) => { roots.push(o.root); return false; } }));
  assert.match(db.log[0].sql, /fired_at <= NOW\(\)::timestamp OR side <> 'LONG'/); assert.match(db.log[0].sql, /FROM retail_eve_events/);
  const ws = db.log.filter((x) => /^WITH ins AS/.test(x.sql.trim())); assert.equal(ws.length, 2); assert.ok(ws.every((w) => w.sql.includes("'ACTIVE','ACTIVE'") && !w.sql.includes("'ACTIVE','SHADOW'")));
  assert.deepEqual(ws.map((w) => w.params[1]), ['RETAIL_EVE_MES_LONG', 'RETAIL_EVE_NQ_LONG']); assert.deepEqual(roots, ['MES', 'MNQ']);
  assert.ok(events.every((e) => e.link_status === 'LINKED')); assert.deepEqual(sweeps, [70, 71]); assert.equal(alarms.length, 0);
});

await t('considerEntries with the DEFAULT cfg (ES only): the MNQ event is a SKIPPED_ROOT_OFF GUARD twin (no busy read, no sweep), the MES event a live row', async () => {
  sweeps = []; alarms = []; const events = [fresh(ev('NQ')), fresh(ev('ES', 'LONG', { id: 2 }))]; const db = mkDb(events); const roots = [];
  await considerEntries(baseDeps(db, { cfg: { ...RETAIL_EVE_ORDERS, enabled: true, rootsOn: ['ES'] }, busyFn: async (dir, o) => { roots.push(o.root); return false; } }));
  assert.equal(events[0].link_status, 'SKIPPED_ROOT_OFF'); assert.equal(events[1].link_status, 'LINKED'); assert.deepEqual(roots, ['MES']); assert.deepEqual(sweeps, [71]);
  const tw = db.log.find((x) => /^WITH ins AS/.test(x.sql.trim()) && x.sql.includes("'ACTIVE','SHADOW'")); assert.ok(tw && tw.sql.includes("'GUARD_SKIPPED_ROOT_OFF'") && tw.params[1] === 'RETAIL_EVE_NQ_LONG');
});

await t('considerEntries: EVERY skip writes a GUARD SHADOW twin (cv-127) with its state, never an ACTIVE row and never "no row"; a busy MES does not block MNQ', async () => {
  const cases = [['SKIPPED_DISABLED', {}, { offFn: () => true }], ['SKIPPED_NOT_SIM', {}, { simFn: () => false }], ['SKIPPED_LATE', { age_sec: 75 }, {}], ['SKIPPED_EARLY_CLOSE', {}, { earlyCloseFn: () => true }],
    ['SKIPPED_DISARMED', {}, { armedFn: () => false }], ['SKIPPED_BUSY', {}, { busyFn: async () => true }], [SIM1_TRADE_ROSTER.reason, {}, { rosterFn: () => true }]];
  for (const [want, evOver, depOver] of cases) {
    sweeps = []; const events = [fresh(ev('NQ', 'LONG', evOver))]; const db = mkDb(events);
    await considerEntries(baseDeps(db, depOver)); const w = db.log.find((x) => /^WITH ins AS/.test(x.sql.trim()));
    assert.ok(w, `${want}: a twin statement ran`); assert.ok(w.sql.includes("'ACTIVE','SHADOW'") && w.sql.includes(`'${want.startsWith('GUARD_') ? want : 'GUARD_' + want}'`) && !w.sql.includes("'ACTIVE','ACTIVE'"), want);
    assert.equal(events[0].link_status, want.slice(0, 24)); assert.deepEqual(sweeps, [], `${want}: no order requested`);
  }
  sweeps = []; const e2 = [fresh(ev('ES')), fresh(ev('NQ', 'LONG', { id: 2 }))], d2 = mkDb(e2);
  await considerEntries(baseDeps(d2, { busyFn: async (dir, o) => o.root === 'MES' }));
  assert.equal(e2[0].link_status, 'SKIPPED_BUSY'); assert.equal(e2[1].link_status, 'LINKED'); assert.equal(sweeps.length, 1);
  sweeps = []; const e3 = [fresh(ev('ES'))], d3 = mkDb(e3, { busyRow: true }); await considerEntries(baseDeps(d3));
  assert.ok(d3.log.find((x) => /^WITH ins AS/.test(x.sql.trim())).sql.includes("'GUARD_SKIPPED_BUSY'")); assert.deepEqual(sweeps, []);
});

await t('considerEntries: FLAT / NO_SESSION marked with no row and no alarm; STALE raises RET_STALE and ERROR raises RET_ERROR (non-pausing); nothing trades', async () => {
  for (const [side, alarm] of [['FLAT', null], ['NO_SESSION', null], ['STALE', 'RET_STALE'], ['ERROR', 'RET_ERROR']]) {
    sweeps = []; alarms = []; const events = [fresh(ev('ES', side, { reason: 'X' }))]; const db = mkDb(events);
    await considerEntries(baseDeps(db)); assert.equal(events[0].link_status, side); assert.ok(!db.log.some((x) => /^WITH ins AS/.test(x.sql.trim())), side);
    assert.deepEqual(alarms.map((a) => [a[0], a[2]]), alarm ? [[alarm, false]] : []); assert.deepEqual(sweeps, []);
  }
});

await t('syncExits: a FILLED row past expires_at is marked RESOLVED / TIME_EXPIRED / TIMEOUT_EXIT and a sweep is requested; a row not yet expired is left alone', async () => {
  for (const [expired, want] of [[true, 1], [false, 0]]) {
    const log = [], swept = []; const q = async (sql, params) => { log.push(String(sql)); if (/FROM active_setups a/.test(sql)) return { rows: [{ id: 91, setup_type: 'RETAIL_EVE_MES_LONG', is_expired: expired }] }; return { rows: [{ id: params[0] }] }; };
    await syncExits({ q, sweepFn: (id) => swept.push(id) });
    assert.match(log[0], /LIKE 'RETAIL\\_EVE\\_%'/); assert.match(log[0], /purpose = 'ENTRY' AND COALESCE\(o\.filled_quantity, 0\) > 0/);
    assert.equal(log.filter((s) => /^UPDATE active_setups SET status = 'RESOLVED'/.test(s.trim())).length, want); assert.deepEqual(swept, want ? [91] : []);
    if (want) assert.ok(log.some((s) => s.includes("resolution = 'TIME_EXPIRED', resolution_method = 'TIMEOUT_EXIT'")));
  }
});

await t('migration DDL: columns match what the reader inserts and what the service reads (one source: retail_eve_live.py EVENT_COLS)', () => {
  const py = fs.readFileSync(new URL('./edge_plan/retail_eve_live.py', import.meta.url), 'utf8');
  const cols = [...py.match(/EVENT_COLS = \[([^\]]*)\]/s)[1].matchAll(/'([a-z0-9_]+)'/g)].map((m) => m[1]);
  for (const c of cols) assert.ok(new RegExp(`\\b${c} `).test(RETAIL_EVE_EVENTS_DDL), `column ${c} in the DDL`);
  for (const c of ['setup_id', 'link_status', 'linked_at', 'detected_at', 'UNIQUE (root, trade_date)']) assert.ok(RETAIL_EVE_EVENTS_DDL.includes(c), c);
  assert.ok(/side varchar\(10\) NOT NULL/.test(RETAIL_EVE_EVENTS_DDL));
  const svc = fs.readFileSync(new URL('../server/services/retailEveOrders.js', import.meta.url), 'utf8');
  for (const c of ['p_ref', 'stop_points', 'fired_at', 'expires_at', 'price_age_s', 'adr20_full', 'adr20_cash', 'report_date']) assert.ok(cols.includes(c), `service reads ${c}`);
  assert.ok(svc.includes('retail_eve_events'));
});

await t('python reader selftest passes (every check)', () => {
  const out = execFileSync('scratch/.venv/bin/python', ['-I', '-W', 'ignore', 'scripts/edge_plan/retail_eve_live.py', 'selftest'], { encoding: 'utf8', cwd: new URL('..', import.meta.url).pathname });
  const m = out.match(/^(\d+)\/(\d+)$/m); assert.ok(m && m[1] === m[2] && Number(m[2]) >= 30, `selftest tail: ${out.slice(-80)}`); assert.ok(!/^FAIL/m.test(out));
});

await t('every export is a real function / value (cv-095)', () => {
  for (const f of [buildInsert, decideEntry, linkedInsertSql, stopDistanceOf, shouldStartReader, readerArgs, maybeStartReader, considerEntries, syncExits, startReader, guardOcoBracket, getRetailEveOrdersStatus,
    startRetailEveOrders, stopRetailEveOrders, runRetailEveOrdersOnce, requestImmediateSweep, reconcileRetailEveOrders, parseRetailDates, maybeEveDay]) assert.equal(typeof f, 'function');
  assert.equal(typeof RETAIL_EVE_ORDERS, 'object'); assert.equal(T1_PLACEHOLDER_DIST, 1000);
});

console.log(`\nALL RETAIL EVE ORDER TESTS PASSED (${n} checks)`);
process.exit(0);
