#!/usr/bin/env node
// Safety net for CRUDE_API_LONG / CRUDE_API_SHORT (1 MCL) on Sim1 (server/services/crudeApiOrders.js, register row 542, design docs/CRUDE_API_SIM1_DESIGN_20261214.md, section 9).
// PURE: no DB write, no python, no broker (the entry loop and the clock watcher run against a recording mock of query()). The DB-backed ladder / twin / stop-from-the-fill / clock-flatten /
// midnight / busy-both-ways / kill-switch-exit scenarios live in the order-path harness (scratch schema `harness`, scripts/test_order_path_harness.mjs, scenarios named CRUDE API).
// Section A: MCL is a real root (the root-consumer walk, design 9.1). Section B: the service.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {
  CRUDE_API_ORDERS, T1_LABEL, SESSION_START_SQL, setupTypeOf, buildInsert, decideEntry, linkedInsertSql, stopDistanceOf, stopMatchesMultiplier, expectedTimes, readerSlotOf, shouldStartReader,
  readerArgs, maybeStartReader, considerEntries, syncExits, startReader, guardOcoBracket, symbolOfEvent, checkSymbol, precheckSymbols, missingDecisionKind, getCrudeApiOrdersStatus, startCrudeApiOrders,
  stopCrudeApiOrders, runCrudeApiOrdersOnce, requestImmediateSweep, reconcileCrudeApiOrders,
} from '../server/services/crudeApiOrders.js';
import { guardShadowSql, BUSY_ROOT_OF, BUSY_SETUP_SQL } from '../server/services/strategyOrderCore.js';
import {
  contractSymbolForSetupType, resolveMclSymbolFromLiveFile, resolveMclSymbolsForDates, mclFileDatesAt, CRUDE_API_LIVE_DIR,
} from '../server/services/sierraChart/contractSymbol.js';
import { resolveStopPrice } from '../server/services/sierraChart/protection.js';
import { wantsMarketEntry, isCollarExempt } from '../server/services/sierraChart/orderSweep.js';
import { isSim1SwitchExempt } from '../server/services/sierraChart/sim1SwitchGate.js';
import { isPropPortfolioSetup } from '../server/services/sierraChart/propCushionSizing.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from '../server/services/setupEligibility.js';
import { dllBucketForRoot, buildDllRowSql, DLL_ROW_SQL_MCL } from '../server/services/sierraChart/dllGate.js';
import { unlistedPositions } from '../server/services/sierraChart/mclSymbols.js';
import {
  INSTRUMENTS, rootOfSymbol, tickFor, instrumentForSymbol, instrumentForSetupType, symbolIsRootSql, sameRootAsSymbolSql,
} from '../server/config/instruments.js';
import {
  rootOfSetupType, isCrudeApiType, isAmtTellSimExempt, getBetClass, DESIGNED_TIMEOUT_EXIT_PREFIXES, MARKET_MECHANICS_PREFIXES, CRUDE_API_ENTRY_MAX_AGE_SEC, CRUDE_API_STOP_MULT,
} from '../server/config/setupTypes.js';
import { markToMarketPnl } from '../server/services/setupExpiry.js';
import { toTickPrice } from '../server/services/sierraChart/priceMultiplier.js';
import { etClock } from '../server/services/openHalfHourOrders.js';
import { etSessionDateOf, etDateOf } from '../server/lib/dateMath.js';
import { inCheckWindow, crudeFlatProblems, run as runFlatCheck, OPEN_MCL_SQL, ACTIVE_CRUDE_SQL } from './check_crude_flat.mjs';

let n = 0;
const t = (name, fn) => Promise.resolve(fn()).then(() => { n++; console.log('  ok ', name); });
const L = 'CRUDE_API_LONG', S = 'CRUDE_API_SHORT';
// as the reader writes them for Tuesday 2026-12-15 (ADR20 3.2675 -> stop = round_tick(0.60 x ADR20, 0.01) = 1.96); the row trades Wednesday 2026-12-16
const ev = (o) => ({ id: 1, root: 'CL', trade_date: '2026-12-15', session_date: '2026-12-16', fired_at: '2026-12-15 18:05:00', expires_at: '2026-12-16 10:25:00', state: 'FIRE', side: 'LONG', reason: null, why: '',
  px_ref: 78.27, stop_dist: 1.96, adr20: 3.2675, delayed_feed: false, age_sec: 3, ...o });
const eLong = ev({}), eShort = ev({ side: 'SHORT' });
const ON = { ...CRUDE_API_ORDERS, enabled: true }, OFF = { ...CRUDE_API_ORDERS, enabled: false };
const okCtx = { off: false, sim: true, accountOk: true, armed: true, earlyClose: false, symbolOk: true, busyRow: false, busyBroker: false, rosterLogOnly: false };
const withEnv = async (k, v, fn) => { const old = process.env[k]; if (v === undefined) delete process.env[k]; else process.env[k] = v; try { return await fn(); } finally { if (old === undefined) delete process.env[k]; else process.env[k] = old; } };

// ================================================================== A. MCL is a real root: every consumer, with an MCL input (design 9.1)
await t('instruments: MCL is $100 a point, tick 0.01, commission $1.00 a round trip (2 x the 0.50 spec fee, contract_specs.json), a root of its own; no MCL symbol is ever MNQ', () => {
  const spec = JSON.parse(fs.readFileSync(new URL('./quant/contract_specs.json', import.meta.url), 'utf8')); const fee = spec.prop_lucid.approved_micros_outside_panel.MCL;   // the per-side fee in dollars (a bare number in the spec)
  assert.deepEqual([INSTRUMENTS.MCL.dollarsPerPoint, INSTRUMENTS.MCL.tick, INSTRUMENTS.MCL.commissionPerRoundTrip], [100, 0.01, 2 * Number(fee)]);
  for (const s of ['MCLF27', 'MCLG7', 'MCLG27.NYMEX', 'MCLF7.NYMEX']) {
    assert.equal(rootOfSymbol(s), 'MCL', s); assert.equal(tickFor(s), 0.01); assert.equal(instrumentForSymbol(s), INSTRUMENTS.MCL); assert.notEqual(instrumentForSymbol(s).dollarsPerPoint, 2, `${s} is not an MNQ`);
    assert.equal(symbolIsRootSql('MNQ').includes("NOT LIKE 'MCL%'"), true);
  }
  assert.equal(tickFor('MCL'), 0.01); assert.equal(rootOfSymbol('MNQZ6'), 'MNQ'); assert.equal(rootOfSymbol(null), 'MNQ');
});

await t('setup types: CRUDE_API_ is MCL by every root lookup; not MES / gold; the $/pt of the row is 100; not MARKET_MECHANICS; DESIGNED_TIMEOUT_EXIT; amtTell sim exempt only on a sim profile', async () => {
  for (const k of [L, S]) {
    assert.equal(isCrudeApiType(k), true); assert.equal(rootOfSetupType(k), 'MCL'); assert.equal(instrumentForSetupType(k).dollarsPerPoint, 100); assert.equal(instrumentForSetupType(k), INSTRUMENTS.MCL);
    assert.ok(DESIGNED_TIMEOUT_EXIT_PREFIXES.some((p) => k.startsWith(p))); assert.ok(!MARKET_MECHANICS_PREFIXES.some((p) => k.startsWith(p)));
    await withEnv('DTC_AUTO_REARM_SAFE', 'false', () => assert.equal(isAmtTellSimExempt(k), false)); await withEnv('DTC_AUTO_REARM_SAFE', 'true', () => assert.equal(isAmtTellSimExempt(k), true));
  }
  assert.equal(isCrudeApiType('GOLD_AUCTION_SHORT'), false); assert.equal(isCrudeApiType(null), false); assert.equal(rootOfSetupType('GOLD_MONTH_LONG'), 'MGC'); assert.equal(rootOfSetupType('OOB_ORB_MES_LONG'), 'MES'); assert.equal(rootOfSetupType('OOB_ORB_LONG'), 'MNQ');
  assert.equal(typeof getBetClass(L), 'string');
});

await t('busy family: BUSY_ROOT_OF knows MCL, maps null to MNQ, and THROWS on an unknown root (fail closed); the MCL busy SQL matches crude rows only; no other root\'s SQL matches a crude row', () => {
  assert.equal(BUSY_ROOT_OF('MCL'), 'MCL'); assert.equal(BUSY_ROOT_OF('CL'), 'MCL'); assert.equal(BUSY_ROOT_OF(null), 'MNQ'); assert.equal(BUSY_ROOT_OF('MNQ'), 'MNQ'); assert.equal(BUSY_ROOT_OF('MGC'), 'MGC'); assert.equal(BUSY_ROOT_OF('MES'), 'MES');
  assert.throws(() => BUSY_ROOT_OF('XYZ'), /unknown|root/i);
  assert.match(BUSY_SETUP_SQL.MCL, /CRUDE\\_API\\_%/); for (const r of ['MNQ', 'MES', 'MGC']) assert.ok(!String(BUSY_SETUP_SQL[r] ?? '').includes('CRUDE'), `${r} busy SQL does not name crude`);
});

await t('SQL predicates: MNQ excludes MCL; MCL is its own root; sameRootAsSymbolSql routes an MCL param to MCL only (an MCL position never blocks an MNQ / MES / MGC order, and the reverse)', () => {
  assert.equal(symbolIsRootSql('MCL'), "symbol LIKE 'MCL%'"); assert.match(symbolIsRootSql('MNQ'), /NOT LIKE 'MCL%'/);
  const sql = sameRootAsSymbolSql('$4'); assert.match(sql, /WHEN \$4 LIKE 'MCL%' THEN symbol LIKE 'MCL%'/); assert.match(sql, /ELSE \(symbol NOT LIKE 'MES%' AND symbol NOT LIKE 'MGC%' AND symbol NOT LIKE 'MCL%'\)/);
  const like = (v, pat) => typeof v === 'string' && new RegExp(`^${pat.replace(/%/g, '.*')}$`).test(v);
  const same = (p, c) => (like(p, 'MES%') ? like(c, 'MES%') : like(p, 'MGC%') ? like(c, 'MGC%') : like(p, 'MCL%') ? like(c, 'MCL%') : (!like(c, 'MES%') && !like(c, 'MGC%') && !like(c, 'MCL%')));
  for (const o of ['MNQZ6', 'MNQH7.CME', 'MESH7', 'MGCG27']) { assert.equal(same('MCLG7.NYMEX', o), false); assert.equal(same(o, 'MCLG7.NYMEX'), false); }
  assert.equal(same('MCLG7.NYMEX', 'MCLF7.NYMEX'), true);
});

await t('daily loss limit: MCL has its own bucket (MCL / CL / CRUDE), $100 a point, its own slippage pool, and is out of the EQUITY scope', () => {
  for (const r of ['MCL', 'CL', 'CRUDE']) assert.equal(dllBucketForRoot(r), 'MCL'); assert.notEqual(dllBucketForRoot('MNQ'), 'MCL'); assert.notEqual(dllBucketForRoot('MGC'), 'MCL');
  assert.match(DLL_ROW_SQL_MCL, /MCL/); assert.match(DLL_ROW_SQL_MCL, /\* 100|THEN 100/);
  const eq = buildDllRowSql(2, 10); assert.match(eq, /NOT LIKE 'MCL%'|NOT \(x\.symbol LIKE 'MCL%'\)|MCL/); assert.match(eq, /slip_crude/);
});

await t('symbols: an MCL position is read from the crude file keyed by the WEDNESDAY session; the list for Tuesday 18:10, Tuesday 23:30 and Wednesday 02:00 all contain it; an unknown root fails closed (never MNQ)', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'crude-')); fs.writeFileSync(path.join(dir, '2026-12-16.json'), JSON.stringify({ date: '2026-12-16', contract: 'CLG27' }));
  const r1 = resolveMclSymbolFromLiveFile('2026-12-16', 1, { liveDir: dir, exchange: 'NYMEX' }), r2 = resolveMclSymbolFromLiveFile('2026-12-16', 2, { liveDir: dir, exchange: 'NYMEX' });
  assert.equal(r1.orderSymbol, 'MCLG7.NYMEX'); assert.equal(r2.orderSymbol, 'MCLG27.NYMEX'); assert.equal(r1.clContract, 'CLG27');
  for (const bad of ['CLA27', 'GCG27', 'CLG7', 'MCLG27', '']) { fs.writeFileSync(path.join(dir, '2026-12-17.json'), JSON.stringify({ contract: bad })); assert.throws(() => resolveMclSymbolFromLiveFile('2026-12-17', 1, { liveDir: dir }), /failing closed/, bad); }
  assert.throws(() => resolveMclSymbolFromLiveFile('2026-12-18', 1, { liveDir: dir }), /no usable crude file/); assert.throws(() => resolveMclSymbolFromLiveFile('12/16', 1, { liveDir: dir }), /YYYY-MM-DD/);
  for (const [iso, why] of [['2026-12-15T23:10:00Z', 'Tuesday 18:10 ET'], ['2026-12-16T04:30:00Z', 'Tuesday 23:30 ET'], ['2026-12-16T07:00:00Z', 'Wednesday 02:00 ET'], ['2026-12-16T15:00:00Z', 'Wednesday 10:00 ET']]) {
    const dates = mclFileDatesAt(new Date(iso)); assert.ok(dates.includes('2026-12-16'), `${why}: the Wednesday-keyed file is in the date list (${dates.join(',')})`);
    assert.deepEqual(resolveMclSymbolsForDates(dates, { liveDir: dir, exchange: 'NYMEX' }).map((x) => x.orderSymbol).filter((s) => s.startsWith('MCLG')), ['MCLG27.NYMEX'].filter(() => process.env.DTC_SYMBOL_YEAR_DIGITS === '2').length ? ['MCLG27.NYMEX'] : ['MCLG7.NYMEX'], why);
  }
  const csrc = fs.readFileSync(new URL('../server/services/sierraChart/contractSymbol.js', import.meta.url), 'utf8');
  assert.match(csrc.slice(csrc.indexOf('export function contractSymbolForSetupType')), /no contract resolver for root[\s\S]*failing closed/, 'a root the resolver does not know throws instead of falling through to MNQ');
  assert.throws(() => contractSymbolForSetupType(L, '2099-01-01'), /no usable crude file/, 'a crude row with no reader file fails closed');
  assert.equal(contractSymbolForSetupType('OOB_ORB_LONG', '2026-12-14').orderSymbol.startsWith('MNQ'), true);
});

await t('broker positions: a position in a symbol the reconciler does not list is reported (any symbol), a listed one (bare or combined) is not, flat ones are not', () => {
  const pos = (Symbol, Quantity, TradeAccount = 'SIM1') => ({ Symbol, Quantity, TradeAccount });
  const u = unlistedPositions([pos('MCLG7.NYMEX', 1), pos('MNQH7.CME', 1), pos('MGCG7.COMEX', 0), pos('ZNH7', 2)], ['MNQH7.CME', 'MNQH7'], 'SIM1');
  assert.deepEqual(u.map((x) => x.symbol).sort(), ['MCLG7.NYMEX', 'ZNH7']);
  assert.deepEqual(unlistedPositions([pos('MCLG7.NYMEX', 1)], ['MCLG7.NYMEX'], 'SIM1'), []); assert.deepEqual(unlistedPositions([pos('MCLG7.NYMEX', 1)], ['MCLG7'], 'SIM1'), []);
});

await t('order path predicates: market entry, collar exemption, switch exempt, roster trial seat (row 542), no mark-to-market off the NQ feed, outside the prop portfolio', () => {
  for (const k of [L, S]) {
    assert.equal(wantsMarketEntry({ setup_type: k }), true); assert.equal(isCollarExempt(k), true); assert.equal(isSim1SwitchExempt(k), true); assert.equal(isPropPortfolioSetup(k), false);
    assert.equal(isSim1RosterLogOnly(k), false); const m = SIM1_TRADE_ROSTER.types.get(k); assert.equal(m.trial, true); assert.equal(m.since, '2026-12-14'); assert.equal(m.row, 542);
    assert.equal(markToMarketPnl({ setup_type: k, entry_zone_low: 78.27, stop_level: 76.31, t1_level: 117.4 }, 26000), null);
  }
  assert.notEqual(markToMarketPnl({ setup_type: 'PD_VAH_FADE_SHORT', entry_zone_low: 26100, stop_level: 26200, t1_level: 26000 }, 26050), null);
});

await t('resolveStopPrice: the stop is re-measured FROM THE FILL on the MCL tick 0.01 (a long filled 0.04 above px_ref gets its stop 1.96 below the FILL, never rounded to 0.25); fail closed until the fill price is known', () => {
  const ins = buildInsert(eLong);
  const s = resolveStopPrice({ entrySide: 'BUY', stopLevel: ins.stop, entryLevel: 78.27, fillPx: 78.31, setupType: L });
  assert.equal(s.stopPrice, 76.35); assert.ok(Math.abs(s.dist - 1.96) < 1e-9); assert.equal(Math.round(s.stopPrice * 100) / 100, s.stopPrice); assert.notEqual(s.stopPrice % 0.25, 0, 'a 0.25 rounding would be a bug');
  const sh = resolveStopPrice({ entrySide: 'SELL', stopLevel: buildInsert(eShort).stop, entryLevel: 78.27, fillPx: 78.21, setupType: S }); assert.equal(sh.stopPrice, 80.17);
  assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 76.31, entryLevel: 78.27, fillPx: null, setupType: L }).awaitingFillPrice, true);
  assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 27277.5, entryLevel: 27500, fillPx: 27780, setupType: 'OOB_ORB_LONG' }).stopPrice, 27277.5);
  assert.equal(toTickPrice(78.1349, tickFor('MCLG7')), 78.13);
});

// ================================================================== B. the service
await t('config: ON (env switch turns it off), rehearsal on, reader slots 17:15 / 17:30 / 17:45 New York on Tuesday, entry 18:05:00, exit 10:25:00, decision deadline 17:50, age cap and stop multiplier are the setupTypes.js copies', () => {
  assert.equal(CRUDE_API_ORDERS.enabled, String(process.env.CRUDE_API_ORDERS_ENABLED ?? 'false').toLowerCase() === 'true');   // PAPER by default since 2026-12-15
  assert.equal(CRUDE_API_ORDERS.scanWhenDisabled, true); assert.equal(CRUDE_API_ORDERS.root, 'MCL'); assert.equal(CRUDE_API_ORDERS.eventRoot, 'CL'); assert.equal(CRUDE_API_ORDERS.eventDow, 2);
  assert.deepEqual(CRUDE_API_ORDERS.readerSlotsSec, [62100, 63000, 63900]); assert.equal(CRUDE_API_ORDERS.fireSec, 18 * 3600 + 5 * 60); assert.equal(CRUDE_API_ORDERS.exitSec, 10 * 3600 + 25 * 60); assert.equal(CRUDE_API_ORDERS.decisionDeadlineSec, 17 * 3600 + 50 * 60);
  assert.equal(CRUDE_API_ORDERS.maxAgeSec, CRUDE_API_ENTRY_MAX_AGE_SEC); assert.equal(CRUDE_API_ENTRY_MAX_AGE_SEC, 300); assert.equal(CRUDE_API_ORDERS.stopMult, CRUDE_API_STOP_MULT); assert.equal(CRUDE_API_STOP_MULT, 0.60);
  assert.equal(getCrudeApiOrdersStatus().configuredEnabled, CRUDE_API_ORDERS.enabled);
});

await t('the reader\'s stop multiple is the JS constant (crude_api_live.py STOP_MULT, setupTypes.js CRUDE_API_STOP_MULT, the service) and its TICK is the MCL tick; the reader window sits inside the service slots', () => {
  const py = fs.readFileSync(new URL('./gold_crude/crude_api_live.py', import.meta.url), 'utf8');
  assert.match(py, new RegExp(`^STOP_MULT = ${CRUDE_API_STOP_MULT.toFixed(2)} `, 'm')); assert.match(py, new RegExp(`^TICK = ${INSTRUMENTS.MCL.tick.toFixed(2)} `, 'm'));
  assert.match(py, /^WIN_START, WIN_END = \(17, 5, 0\), \(17, 58, 0\)/m); assert.match(py, /^FRESH_AFTER = \(16, 58, 0\)/m);
  assert.ok(CRUDE_API_ORDERS.readerSlotsSec[0] >= 17 * 3600 + 5 * 60 && CRUDE_API_ORDERS.readerSlotsSec[2] + CRUDE_API_ORDERS.readerSlotWindowSec <= 17 * 3600 + 58 * 60, 'every slot start is inside the reader\'s own window');
});

await t('buildInsert: MIDNIGHT CROSSING: the row\'s trade_date is the WEDNESDAY session, fired_at stays Tuesday 18:05:00, expires_at is Wednesday 10:25:00; LONG stop below, SHORT stop above, far placeholder target on the right side, ACTIVE origin, no NQ tags', () => {
  const l = buildInsert(eLong), s = buildInsert(eShort);
  assert.equal(l.params[0], '2026-12-16'); assert.equal(l.params[2], '2026-12-15 18:05:00'); assert.equal(l.params[3], '2026-12-16 10:25:00'); assert.equal(l.params[1], L); assert.equal(s.params[1], S);
  assert.equal(l.stop, 76.31); assert.equal(l.dist, 1.96); assert.ok(l.stop < l.entry && l.t1 > l.entry && l.t1 > 0); assert.equal(s.stop, 80.23); assert.ok(s.stop > s.entry && s.t1 < s.entry && s.t1 > 0, 'a short placeholder stays positive at crude\'s price');
  assert.ok(l.sql.includes("'ACTIVE','ACTIVE'") && l.sql.includes(',$5,NULL,')); assert.equal(l.params.at(-1), getBetClass(L));
  assert.equal(buildInsert({ ...eLong, delayed_feed: true }).params[7], `${T1_LABEL} [DELAYED_FEED]`); assert.equal(l.params[7], T1_LABEL);
  for (const bad of [{ side: null }, { side: 'FLAT' }, { px_ref: null }, { px_ref: 0 }, { stop_dist: null }, { stop_dist: 0 }, { stop_dist: -1 }, { session_date: null }]) assert.equal(buildInsert({ ...eLong, ...bad }), null, JSON.stringify(bad));
  assert.equal(setupTypeOf('LONG'), L); assert.equal(setupTypeOf('SHORT'), S); assert.equal(setupTypeOf(null), null);
  assert.deepEqual(expectedTimes('2026-12-15', '2026-12-16'), { firedAt: '2026-12-15 18:05:00', expiresAt: '2026-12-16 10:25:00' });
  // the New York clock the service runs on: 18:10 Tuesday is the Wednesday session, 23:30 Tuesday and 02:00 Wednesday too
  assert.equal(etSessionDateOf(new Date('2026-12-15T23:10:00Z')), '2026-12-16'); assert.equal(etDateOf(new Date('2026-12-15T23:10:00Z')), '2026-12-15'); assert.equal(etSessionDateOf(new Date('2026-12-16T07:00:00Z')), '2026-12-16');
  assert.deepEqual(etClock(new Date('2026-12-15T22:15:00Z')), { date: '2026-12-15', sec: 17 * 3600 + 15 * 60, dow: 2 });
});

await t('stopDistanceOf / stopMatchesMultiplier: on the 0.01 tick, never below one tick, fail closed on junk; a reader / service multiplier drift (0.50 or 0.45 instead of 0.60) is refused', () => {
  assert.equal(stopDistanceOf(1.96), 1.96); assert.equal(stopDistanceOf(0.004), 0.01); assert.equal(stopDistanceOf(null), null); assert.equal(stopDistanceOf(0), null); assert.equal(stopDistanceOf('x'), null); assert.equal(stopDistanceOf(1.234), 1.23);
  assert.equal(stopMatchesMultiplier(eLong, ON), true); assert.equal(stopMatchesMultiplier({ ...eLong, stop_dist: 1.63 }, ON), false); assert.equal(stopMatchesMultiplier({ ...eLong, stop_dist: 1.47 }, ON), false); assert.equal(stopMatchesMultiplier({ ...eLong, adr20: null }, ON), false);
  assert.equal(stopMatchesMultiplier({ ...eLong, stop_dist: 1.97 }, ON), true, 'one tick of rounding is allowed');
});

await t('decideEntry ladder: fixed order, every rung alone, the earlier rung wins; NEAR_EXPIRY is a twin only; the account and symbol rungs exist', () => {
  assert.deepEqual(decideEntry(eLong, okCtx, ON), { action: 'INSERT' }); assert.deepEqual(decideEntry(eShort, okCtx, ON), { action: 'INSERT' });
  const st = (e, c, cfg = ON) => decideEntry(e, { ...okCtx, ...c }, cfg).state;
  assert.equal(st(eLong, { off: true }), 'SKIPPED_DISABLED'); assert.equal(st(eLong, {}, OFF), 'SKIPPED_DISABLED'); assert.equal(st(eLong, { sim: false }), 'SKIPPED_NOT_SIM'); assert.equal(st(eLong, { accountOk: false }), 'SKIPPED_ACCOUNT');
  assert.equal(st({ ...eLong, age_sec: 300.1 }, {}), 'SKIPPED_LATE'); assert.equal(st({ ...eLong, age_sec: 300 }, {}), undefined); assert.equal(st({ ...eLong, age_sec: null }, {}), 'SKIPPED_LATE');
  assert.equal(st(eLong, { earlyClose: true }), 'SKIPPED_EARLY_CLOSE'); assert.equal(st(eLong, { armed: false }), 'SKIPPED_DISARMED'); assert.equal(st(eLong, { symbolOk: false }), 'SKIPPED_SYMBOL');
  assert.equal(st(eLong, { busyRow: true }), 'SKIPPED_BUSY'); assert.equal(st(eLong, { busyBroker: true }), 'SKIPPED_BUSY'); assert.equal(st(eLong, { rosterLogOnly: true }), SIM1_TRADE_ROSTER.reason);
  assert.equal(st({ ...eLong, expires_at: '2026-12-16 10:30:00' }, {}), 'SKIPPED_CLOCK'); assert.equal(st({ ...eLong, fired_at: '2026-12-15 18:06:00' }, {}), 'SKIPPED_CLOCK'); assert.equal(st({ ...eLong, session_date: '2026-12-17' }, {}), 'SKIPPED_CLOCK');
  assert.equal(st({ ...eLong, fired_at: '2026-12-15 18:05:00.000000' }, {}), undefined, 'fractional seconds are cut');
  const all = { off: true, sim: false, accountOk: false, armed: false, earlyClose: true, symbolOk: false, busyRow: true, busyBroker: true, rosterLogOnly: true };
  const order = [['off', 'SKIPPED_DISABLED'], ['sim', 'SKIPPED_NOT_SIM'], ['account', 'SKIPPED_ACCOUNT'], ['late', 'SKIPPED_LATE'], ['clock', 'SKIPPED_CLOCK'], ['earlyClose', 'SKIPPED_EARLY_CLOSE'], ['armed', 'SKIPPED_DISARMED'], ['symbol', 'SKIPPED_SYMBOL'], ['busy', 'SKIPPED_BUSY'], ['rosterLogOnly', SIM1_TRADE_ROSTER.reason]];
  const clear = { off: { off: false }, sim: { sim: true }, account: { accountOk: true }, late: {}, clock: {}, earlyClose: { earlyClose: false }, armed: { armed: true }, symbol: { symbolOk: true }, busy: { busyRow: false, busyBroker: false }, rosterLogOnly: { rosterLogOnly: false } };
  let c = { ...all }, e = { ...eLong, age_sec: 500, expires_at: '2026-12-16 10:30:00' };
  for (const [k, want] of order) { assert.equal(decideEntry(e, c, ON).state, want, `rung ${k}`); c = { ...c, ...clear[k] }; if (k === 'late') e = { ...e, age_sec: 3 }; if (k === 'clock') e = { ...eLong, age_sec: 3 }; }
  assert.deepEqual(decideEntry(e, c, ON), { action: 'INSERT' });
  for (const s of ['STALE', 'NO_EVENT', 'ZERO_REACTION', 'ERROR']) assert.deepEqual(decideEntry({ ...eLong, state: s, side: null }, okCtx, ON), { action: 'NONE', state: s });
  assert.deepEqual(decideEntry({ ...eLong, state: 'NEAR_EXPIRY' }, okCtx, ON), { action: 'SKIP', state: 'SKIPPED_NEAR_EXPIRY' }); assert.deepEqual(decideEntry({ ...eLong, state: 'NEAR_EXPIRY', side: null }, okCtx, ON), { action: 'NONE', state: 'NEAR_EXPIRY' });
  assert.equal(decideEntry({ ...eLong, stop_dist: null }, okCtx, ON).state, 'SKIPPED_GEOMETRY'); const sm = decideEntry({ ...eLong, stop_dist: 1.0 }, okCtx, ON); assert.deepEqual(sm, { action: 'SKIP', state: 'SKIPPED_STOP_MULT' });
});

await t('slots: Tuesday only, 17:15:00-17:19:00 / 17:30:00-17:34:00 / 17:45:00-17:49:00 New York, once per slot, simulated profile only, not once a non-STALE decision exists; off + no rehearsal = no reader', async () => {
  const clk = (h, m, s, date = '2026-12-15', dow = 2) => ({ date, dow, sec: h * 3600 + m * 60 + s });
  assert.equal(readerSlotOf(clk(17, 15, 0)), 0); assert.equal(readerSlotOf(clk(17, 19, 0)), 0); assert.equal(readerSlotOf(clk(17, 19, 1)), -1); assert.equal(readerSlotOf(clk(17, 14, 59)), -1); assert.equal(readerSlotOf(clk(17, 30, 30)), 1); assert.equal(readerSlotOf(clk(17, 45, 5)), 2); assert.equal(readerSlotOf(clk(17, 50, 0)), -1);
  assert.equal(readerSlotOf(clk(17, 15, 0, '2026-12-16', 3)), -1); assert.equal(readerSlotOf(clk(17, 15, 0, '2026-12-14', 1)), -1);
  const base = { startedSlots: new Set(), hasDecision: false, sim: true };
  assert.equal(shouldStartReader({ ...base, clock: clk(17, 16, 0) }), true); assert.equal(shouldStartReader({ ...base, clock: clk(17, 16, 0), startedSlots: new Set(['2026-12-15#0']) }), false); assert.equal(shouldStartReader({ ...base, clock: clk(17, 31, 0), startedSlots: new Set(['2026-12-15#0']) }), true);
  assert.equal(shouldStartReader({ ...base, clock: clk(17, 16, 0), startedSlots: new Set(['2026-12-08#0']) }), true, 'last week\'s slot does not count'); assert.equal(shouldStartReader({ ...base, clock: clk(17, 16, 0), hasDecision: true }), false); assert.equal(shouldStartReader({ ...base, clock: clk(17, 16, 0), sim: false }), false);
  assert.equal(shouldStartReader({ ...base, clock: clk(17, 16, 0) }, { ...OFF, scanWhenDisabled: false }), false); assert.equal(shouldStartReader({ ...base, clock: clk(17, 16, 0) }, { ...OFF, scanWhenDisabled: true }), true);
  const calls = []; let hasRow = false; const q = async () => ({ rows: hasRow ? [{ one: 1 }] : [] }); const readerFn = async (o) => { calls.push(o.timeoutMs); return { state: 'STALE', reason: 'FEED_STALE' }; };
  const run = (iso, extra = {}) => maybeStartReader(new Date(iso), { q, readerFn, simFn: () => true, awaitReader: true, ...extra });
  assert.equal(await run('2026-12-16T22:16:00Z'), false, 'Wednesday'); assert.equal(await run('2026-12-15T22:14:00Z'), false, '17:14 ET'); assert.equal(await run('2026-12-15T22:16:00Z'), true, '17:16 ET (winter)'); assert.deepEqual(calls, [240000]);
  assert.equal(await run('2026-12-15T22:17:00Z'), false, 'once per slot'); assert.equal(await run('2026-12-15T22:31:00Z'), true, 'the 17:30 slot retries after a STALE answer'); assert.equal(await run('2026-12-15T22:46:00Z'), true);
  assert.equal(await run('2026-07-14T21:16:00Z'), true, 'summer: 21:16 UTC = 17:16 EDT'); assert.equal(await run('2026-07-14T22:16:00Z'), false, 'summer: 22:16 UTC is 18:16 EDT');
  hasRow = true; assert.equal(await run('2026-12-22T22:16:00Z'), false, 'a decision row is already there'); hasRow = false; assert.equal(await run('2026-12-29T22:16:00Z', { simFn: () => false }), false);
  const a = readerArgs(); assert.equal(a[0], '1500'); assert.deepEqual(a.slice(1, 5), ['timeout', '-k', '5', '232']); assert.deepEqual(a.slice(-2), ['decide', '--write']);
  assert.ok(a.some((x) => x.endsWith('scripts/gold_crude/crude_api_live.py')) && a.some((x) => x.endsWith('scratch/.venv/bin/python')));
});

// ---- a recording mock of query() for the entry loop and the clock watcher
const mkDb = (events, { busyRow = false } = {}) => {
  const log = []; let nextId = 70;
  const q = async (sql, params = []) => {
    const s = String(sql); log.push({ sql: s, params });
    if (/FROM crude_api_events\s+WHERE setup_id IS NULL/.test(s)) return { rows: events.filter((e) => e.link_status == null).map((e) => ({ is_old: false, ...e })) };
    if (/^SELECT id FROM active_setups WHERE trade_date/.test(s.trim())) return { rows: [] };
    if (/status = 'ACTIVE' AND origin_status = 'ACTIVE' LIMIT 1/.test(s)) return { rows: busyRow ? [{ one: 1 }] : [] };
    if (/^WITH ins AS/.test(s.trim())) { const id = nextId++; const e = events.find((x) => x.id === params[params.length - 2]); e.link_status = params[params.length - 1]; e.setup_id = id; return { rows: [{ setup_id: id, link_status: params[params.length - 1] }] }; }
    if (/^UPDATE crude_api_events SET link_status/.test(s.trim())) { const e = events.find((x) => x.id === params[0]); if (e.link_status == null) { e.link_status = params[1]; e.setup_id = params[2]; } return { rows: [] }; }
    throw new Error(`unexpected SQL in mock: ${s.slice(0, 120)}`);
  };
  return { q, log };
};
let sweeps = [], alarms = [];
const baseDeps = (db, over = {}) => ({ q: db.q, busyFn: async () => false, earlyCloseFn: () => false, armedFn: () => true, simFn: () => true, offFn: () => false, accountFn: () => true, symbolFn: async () => ({ ok: true }), rosterFn: () => false,
  sweepFn: (id) => sweeps.push(id), timelineFn: async () => {}, alarmFn: async (k, d, p) => alarms.push([k, d, p]), ...over });
const ids = (db) => db.log.find((x) => /^WITH ins AS/.test(x.sql.trim()));
CRUDE_API_ORDERS.enabled = true;   // the loop tests below exercise the ON path; the shipped default is PAPER since 2026-12-15

await t('considerEntries: a FIRE becomes ONE ACTIVE row on the WEDNESDAY session (LONG and SHORT), linked, immediate sweep; the busy read asks the MCL root with allowSameDirection=false; the select waits for fired_at (18:05:00)', async () => {
  for (const [e0, dir, type] of [[eLong, 1, L], [eShort, -1, S]]) {
    sweeps = []; alarms = []; const events = [{ ...e0, link_status: null, setup_id: null }]; const db = mkDb(events); const busyArgs = [];
    await considerEntries(baseDeps(db, { busyFn: async (...a) => { busyArgs.push(a); return false; } }));
    assert.match(db.log[0].sql, /fired_at <= NOW\(\)::timestamp OR state NOT IN \('FIRE'\)/); assert.match(db.log[0].sql, /link_status IS NULL/); assert.match(db.log[0].sql, /interval '12 hours'/);
    const w = ids(db); assert.ok(w && w.sql.includes("'ACTIVE','ACTIVE'") && !w.sql.includes("'ACTIVE','SHADOW'")); assert.equal(w.params[0], '2026-12-16', 'trade_date = the session'); assert.equal(w.params[1], type); assert.equal(w.params.at(-1), 'LINKED');
    assert.equal(events[0].link_status, 'LINKED'); assert.deepEqual(sweeps, [70]); assert.equal(alarms.length, 0); assert.deepEqual(busyArgs, [[dir, { root: 'MCL', allowSameDirection: false }]]);
    assert.ok(db.log.some((x) => /status = 'ACTIVE' AND origin_status = 'ACTIVE' LIMIT 1/.test(x.sql) && x.params[0] === type && x.params[1] === '2026-12-16'), 'the one-row-a-day check is on the session date');
  }
});

await t('considerEntries: EVERY skip writes a GUARD SHADOW twin (cv-127), never an ACTIVE row and never "no row": disabled, not-sim, account, late, early close, disarmed, symbol, busy row, busy broker, roster, clock, stop multiple, NEAR_EXPIRY', async () => {
  const cases = [
    ['SKIPPED_DISABLED', {}, { offFn: () => true }], ['SKIPPED_NOT_SIM', {}, { simFn: () => false }], ['SKIPPED_ACCOUNT', {}, { accountFn: () => false }], ['SKIPPED_LATE', { age_sec: 301 }, {}],
    ['SKIPPED_EARLY_CLOSE', {}, { earlyCloseFn: () => true }], ['SKIPPED_DISARMED', {}, { armedFn: () => false }], ['SKIPPED_SYMBOL', {}, { symbolFn: async () => ({ ok: false }) }], ['SKIPPED_BUSY', {}, { busyFn: async () => true }],
    [SIM1_TRADE_ROSTER.reason, {}, { rosterFn: () => true }], ['SKIPPED_CLOCK', { expires_at: '2026-12-16 10:30:00' }, {}], ['SKIPPED_STOP_MULT', { stop_dist: 1.0 }, {}], ['SKIPPED_NEAR_EXPIRY', { state: 'NEAR_EXPIRY', age_sec: -600 }, {}],
  ];
  for (const [want, evOver, depOver] of cases) {
    sweeps = []; alarms = []; const events = [{ ...eLong, ...evOver, link_status: null, setup_id: null }]; const db = mkDb(events);
    await considerEntries(baseDeps(db, depOver)); const w = ids(db);
    assert.ok(w, `${want}: a twin statement ran`); assert.ok(w.sql.includes("'ACTIVE','SHADOW'") && w.sql.includes(`'${want.startsWith('GUARD_') ? want : 'GUARD_' + want}'`) && !w.sql.includes("'ACTIVE','ACTIVE'"), want);
    assert.equal(events[0].link_status, want.slice(0, 24)); assert.deepEqual(sweeps, [], `${want}: no order requested`);
    assert.equal(alarms.some((a) => a[0] === 'CRUDE_GEOMETRY'), want === 'SKIPPED_STOP_MULT', `${want}: the geometry alarm is for the multiple drift only`); assert.ok(alarms.every((a) => a[2] === false), 'no alarm here pauses');
    if (want === 'SKIPPED_SYMBOL') assert.ok(alarms.some((a) => a[0] === 'CRUDE_SYMBOL'));
  }
  sweeps = []; const e2 = [{ ...eLong, link_status: null, setup_id: null }], d2 = mkDb(e2, { busyRow: true }); await considerEntries(baseDeps(d2));
  assert.ok(ids(d2).sql.includes("'GUARD_SKIPPED_BUSY'")); assert.deepEqual(sweeps, []);
});

await t('considerEntries: NO_EVENT / ZERO_REACTION are marked with no row and no alarm; ERROR alarms CRUDE_ERROR (non-pausing); STALE is marked and NOT alarmed per call (the day-end check does); an unhandled FIRE older than 12 h is SKIPPED_LATE with no row; nothing trades', async () => {
  for (const [state, alarm] of [['NO_EVENT', null], ['ZERO_REACTION', null], ['STALE', null], ['ERROR', 'CRUDE_ERROR']]) {
    sweeps = []; alarms = []; const events = [{ ...eLong, state, side: null, reason: 'X', link_status: null, setup_id: null }]; const db = mkDb(events);
    await considerEntries(baseDeps(db)); assert.equal(events[0].link_status, state); assert.ok(!ids(db), state);
    assert.deepEqual(alarms.map((a) => [a[0], a[2]]), alarm ? [[alarm, false]] : []); assert.deepEqual(sweeps, []);
  }
  sweeps = []; const old = [{ ...eLong, is_old: true, link_status: null, setup_id: null }], dbo = mkDb(old); await considerEntries(baseDeps(dbo));
  assert.equal(old[0].link_status, 'SKIPPED_LATE'); assert.ok(!ids(dbo)); assert.deepEqual(sweeps, []);
});

await t('missingDecisionKind: only on the event Tuesday after 17:50; NO_DECISION when no row exists, STALE when only STALE rows, nothing once a non-STALE row exists (an ERROR / NO_EVENT / NEAR_EXPIRY row ends the day)', () => {
  const c = (h, m, dow = 2) => ({ date: '2026-12-15', dow, sec: h * 3600 + m * 60 });
  assert.equal(missingDecisionKind({ clock: c(17, 49), rows: [] }), null); assert.equal(missingDecisionKind({ clock: c(17, 50), rows: [] }), 'NO_DECISION'); assert.equal(missingDecisionKind({ clock: c(18, 30), rows: [{ state: 'STALE' }, { state: 'STALE' }] }), 'STALE');
  for (const s of ['FIRE', 'NO_EVENT', 'ZERO_REACTION', 'NEAR_EXPIRY', 'ERROR']) assert.equal(missingDecisionKind({ clock: c(18, 30), rows: [{ state: 'STALE' }, { state: s }] }), null, s);
  assert.equal(missingDecisionKind({ clock: c(18, 30, 3), rows: [] }), null, 'Wednesday');
});

await t('syncExits: a FILLED row past expires_at (Wednesday 10:25:00 New York) is marked RESOLVED / TIME_EXPIRED / TIMEOUT_EXIT and a sweep is requested, with no kill-switch read; a row not yet expired is left alone', async () => {
  for (const [expired, want] of [[true, 1], [false, 0]]) {
    const log = [], swept = []; const q = async (sql, params) => { log.push(String(sql)); if (/FROM active_setups a/.test(sql)) return { rows: [{ id: 91, setup_type: L, is_expired: expired }] }; return { rows: [{ id: params[0] }] }; };
    await syncExits({ q, sweepFn: (id) => swept.push(id) });
    assert.match(log[0], /LIKE 'CRUDE\\_API\\_%'/); assert.match(log[0], /purpose = 'ENTRY' AND COALESCE\(o\.filled_quantity, 0\) > 0/);
    assert.equal(log.filter((s) => /^UPDATE active_setups SET status = 'RESOLVED'/.test(s.trim())).length, want); assert.deepEqual(swept, want ? [91] : []);
    if (want) assert.ok(log.some((s) => s.includes("resolution = 'TIME_EXPIRED', resolution_method = 'TIMEOUT_EXIT'")));
  }
  const src = fs.readFileSync(new URL('../server/services/crudeApiOrders.js', import.meta.url), 'utf8'); const body = src.slice(src.indexOf('export async function syncExits'), src.indexOf('export function missingDecisionKind'));
  assert.ok(!/killSwitch|isArmed/.test(body), 'the exit path never reads the kill switch (design 9.12)');
});

await t('symbol check (design 9.8): the symbol resolves from the Wednesday file, the broker must answer a multiplier; no client / no answer / no file is ok:false (never a guess); precheck alarms once per bad event', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'crude-')); fs.writeFileSync(path.join(dir, '2026-12-16.json'), JSON.stringify({ contract: 'CLG27' }));
  const resolveFn = (type, d) => resolveMclSymbolFromLiveFile(d, 1, { liveDir: dir, exchange: 'NYMEX' }).orderSymbol;
  assert.deepEqual(symbolOfEvent(eLong, resolveFn), { symbol: 'MCLG7.NYMEX', error: null }); assert.equal(symbolOfEvent({ ...eLong, session_date: '2026-12-23' }, resolveFn).symbol, null); assert.equal(symbolOfEvent({ ...eLong, side: null }, resolveFn).symbol, null);
  assert.equal((await checkSymbol(eLong, { resolveFn, clientFn: () => ({}), multFn: async (c, s) => (s === 'MCLG7.NYMEX' ? 1 : null) })).ok, true);
  const bad = await checkSymbol(eLong, { resolveFn, clientFn: () => null, multFn: async () => null }); assert.equal(bad.ok, false); assert.match(bad.why, /SecurityDefinition/);
  assert.equal((await checkSymbol({ ...eLong, session_date: '2026-12-23' }, { resolveFn, clientFn: () => ({}), multFn: async () => 1 })).ok, false);
  assert.equal((await checkSymbol(eLong, { resolveFn, clientFn: () => ({}), multFn: async () => { throw new Error('x'); } })).ok, false);
  alarms = []; const q = async () => ({ rows: [{ id: 9001, trade_date: '2026-12-15', session_date: '2026-12-16', side: 'LONG' }] }); let calls = 0;
  await precheckSymbols({ q, checkFn: async () => { calls++; return { ok: false, symbol: 'MCLG7.NYMEX', why: 'no answer' }; }, alarmFn: async (k, d, p) => alarms.push([k, d, p]) });
  assert.deepEqual(alarms.map((a) => [a[0], a[2]]), [['CRUDE_SYMBOL', false]]); assert.equal(calls, 1);
  alarms = []; await precheckSymbols({ q: async () => ({ rows: [{ id: 9002, trade_date: '2026-12-15', session_date: '2026-12-16', side: 'LONG' }] }), checkFn: async () => ({ ok: true }), alarmFn: async (k, d, p) => alarms.push([k, d, p]) }); assert.deepEqual(alarms, []);
});

await t('self-pause restore keys on the SESSION start (18:00 ET), not midnight (nit N1); startReader keeps the last line and exit; guardOcoBracket is silent when the env is off', async () => {
  assert.match(SESSION_START_SQL, /18:00/); assert.match(SESSION_START_SQL, /interval '18 hours'/); assert.match(SESSION_START_SQL, /interval '6 hours'/);
  const clock = { date: '2026-12-15', dow: 2, sec: 62100 };
  assert.equal(await guardOcoBracket({ SIERRA_USE_OCO_BRACKET: 'false' }), false); assert.equal(await guardOcoBracket({}), false); assert.equal(getCrudeApiOrdersStatus().selfPaused, null);
  const r = await startReader(clock, 0, { readerFn: async () => ({ state: 'FIRE', side: 'LONG' }) }); assert.equal(r.state, 'FIRE'); assert.equal(getCrudeApiOrdersStatus().reader.lastExit, 'code 0'); assert.ok(getCrudeApiOrdersStatus().reader.startedSlots.includes('2026-12-15#0'));
});

await t('the reader\'s columns, the migration and the service\'s SELECT agree (EVENT_COLS in crude_api_live.py, scripts/migrate_crude_api_events_20261214.mjs, considerEntries), and the migration is idempotent and append-only shaped', () => {
  const py = fs.readFileSync(new URL('./gold_crude/crude_api_live.py', import.meta.url), 'utf8'), mig = fs.readFileSync(new URL('./migrate_crude_api_events_20261214.mjs', import.meta.url), 'utf8');
  const cols = [...(/EVENT_COLS = \[([^\]]+)\]/.exec(py)[1]).matchAll(/'([a-z0-9_]+)'/g)].map((m) => m[1]);
  assert.ok(cols.length >= 20); for (const c of cols) assert.match(mig, new RegExp(`\\n\\s+${c} `), `column ${c} in the migration`);
  const svc = fs.readFileSync(new URL('../server/services/crudeApiOrders.js', import.meta.url), 'utf8');
  for (const c of ['state', 'side', 'reason', 'p_1700', 'stop_points', 'adr20', 'session_date', 'fired_at', 'expires_at', 'trade_date', 'setup_id', 'link_status', 'linked_at', 'detected_at', 'delayed_feed', 'tape_1805', 'tape_1025']) assert.match(mig, new RegExp(`\\n\\s+${c} `), `column ${c} in the migration`);
  assert.ok(svc.includes('FROM crude_api_events') && svc.includes("setup_type LIKE '${TYPE_LIKE}'")); assert.match(mig, /CREATE TABLE IF NOT EXISTS crude_api_events/); assert.match(mig, /UNIQUE \(root, trade_date, attempt\)/); assert.match(mig, /CREATE INDEX IF NOT EXISTS/); assert.ok(!/DROP |DELETE |UPDATE /.test(mig));
  assert.match(py, /ON CONFLICT \(root, trade_date, attempt\) DO NOTHING/);
});

await t('the 10:26 Wednesday flat check (outside the server, design 9.12): window 10:26:00-17:45:00 on weekdays; an open MCL entry or an ACTIVE crude row past expires_at alarms (log + amt_tell_alarms + phone); flat = silent; outside the window nothing is read', async () => {
  const c = (h, m, s, dow = 3) => ({ dow, sec: h * 3600 + m * 60 + s });
  assert.equal(inCheckWindow(c(10, 25, 59)), false); assert.equal(inCheckWindow(c(10, 26, 0)), true); assert.equal(inCheckWindow(c(17, 45, 0)), true); assert.equal(inCheckWindow(c(17, 45, 1)), false); assert.equal(inCheckWindow(c(10, 30, 0, 0)), false); assert.equal(inCheckWindow(c(10, 30, 0, 6)), false);
  assert.deepEqual(crudeFlatProblems({}), []);
  const p = crudeFlatProblems({ openMcl: [{ id: 5, setup_id: 9, symbol: 'MCLG7.NYMEX', filled_quantity: 1 }], activeCrude: [{ id: 9, setup_type: L, expires_at: '2026-12-16 10:25:00' }] });
  assert.deepEqual(p.map((x) => x.kind), ['MCL_POSITION_OPEN', 'CRUDE_ROW_ACTIVE']); assert.match(OPEN_MCL_SQL, /position_open = TRUE AND symbol LIKE 'MCL%'/); assert.match(ACTIVE_CRUDE_SQL, /CRUDE\\_API\\_%/);
  const mk = (open, act) => { const calls = []; return { calls, q: async (sql) => { calls.push(String(sql)); if (/FROM order_placements/.test(sql)) return { rows: open }; if (/FROM active_setups/.test(sql)) return { rows: act }; return { rows: [] }; } }; };
  const wed1030 = new Date('2026-12-16T15:30:00Z'), wed0900 = new Date('2026-12-16T14:00:00Z'), sent = [];
  let m = mk([], []); let r = await runFlatCheck({ now: wed1030, queryFn: m.q, write: true, logFn: () => {}, alertFn: async (...a) => sent.push(a) }); assert.deepEqual([r.checked, r.problems.length, sent.length], [true, 0, 0]); assert.ok(!m.calls.some((x) => /INSERT INTO amt_tell_alarms/.test(x)));
  m = mk([{ id: 5, setup_id: 9, symbol: 'MCLG7.NYMEX', filled_quantity: 1 }], []); r = await runFlatCheck({ now: wed1030, queryFn: m.q, write: true, logFn: () => {}, alertFn: async (...a) => sent.push(a) });
  assert.equal(r.problems.length, 1); assert.equal(sent.length, 1); assert.match(sent[0][1], /CRUDE NOT FLAT/); assert.ok(m.calls.some((x) => /INSERT INTO amt_tell_alarms[\s\S]*CRUDE_NOT_FLAT/.test(x)));
  m = mk([{ id: 5 }], []); r = await runFlatCheck({ now: wed0900, queryFn: m.q, write: true, logFn: () => {}, alertFn: async (...a) => sent.push(a) }); assert.equal(r.checked, false); assert.equal(m.calls.length, 0, 'outside the window nothing is read');
  m = mk([{ id: 5 }], []); sent.length = 0; r = await runFlatCheck({ now: wed1030, queryFn: m.q, write: false, alertFn: async (...a) => sent.push(a) }); assert.equal(r.problems.length, 1); assert.equal(sent.length, 0, 'a replay / dry run alarms nothing');
  const src = fs.readFileSync(new URL('./check_crude_flat.mjs', import.meta.url), 'utf8').replace(/\/\/[^\n]*/g, ''); assert.ok(!/DELETE |UPDATE |placeOrder|cancel/i.test(src), 'read-only: no order or row is ever changed');
});

await t('every export is a real function / value (cv-095)', () => {
  for (const f of [buildInsert, decideEntry, linkedInsertSql, stopDistanceOf, stopMatchesMultiplier, expectedTimes, readerSlotOf, shouldStartReader, readerArgs, maybeStartReader, considerEntries, syncExits, startReader, guardOcoBracket, symbolOfEvent, checkSymbol,
    precheckSymbols, missingDecisionKind, getCrudeApiOrdersStatus, startCrudeApiOrders, stopCrudeApiOrders, runCrudeApiOrdersOnce, requestImmediateSweep, reconcileCrudeApiOrders, guardShadowSql, isCrudeApiType, setupTypeOf]) assert.equal(typeof f, 'function');
  assert.equal(typeof CRUDE_API_ORDERS, 'object'); assert.equal(typeof CRUDE_API_LIVE_DIR, 'string');
});

console.log(`\nALL CRUDE API ORDER TESTS PASSED (${n} checks)`);
process.exit(0);
