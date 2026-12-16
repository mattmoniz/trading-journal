#!/usr/bin/env node
// Safety net for GOLD_AUCTION_SHORT (1 MGC) on Sim1 (server/services/goldAuctionOrders.js, registers rows 514 / 536, design docs/GOLD_AUCTION_SIM1_DESIGN_20261214.md).
// PURE: no DB write, no python, no broker (the entry loop and the clock watcher run against a recording mock of query()). The DB-backed ladder / twin / stop-from-the-fill / clock-flatten / age-cap
// scenarios live in the order-path harness (scratch schema `harness`, scripts/test_order_path_harness.mjs, scenarios named GOLD AUCTION).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {
  GOLD_AUCTION_ORDERS, globexAccountMatches, T1_LABEL, T1_PLACEHOLDER_DIST, SETUP_TYPE, buildInsert, decideEntry, linkedInsertSql, stopDistanceOf, stopMatchesMultiplier, expectedTimes, shouldStartReader, readerArgs,
  maybeStartReader, considerEntries, syncExits, startReader, guardOcoBracket, getGoldAuctionOrdersStatus, startGoldAuctionOrders, stopGoldAuctionOrders, runGoldAuctionOrdersOnce, requestImmediateSweep,
} from '../server/services/goldAuctionOrders.js';
import { guardShadowSql } from '../server/services/strategyOrderCore.js';
import { contractSymbolForSetupType, resolveMgcSymbolFromLiveFile, resolveMgcSymbolsAnyFromEnv, GOLD_AUCTION_LIVE_DIR } from '../server/services/sierraChart/contractSymbol.js';
import { resolveStopPrice } from '../server/services/sierraChart/protection.js';
import { wantsMarketEntry, isCollarExempt } from '../server/services/sierraChart/orderSweep.js';
import { isSim1SwitchExempt } from '../server/services/sierraChart/sim1SwitchGate.js';
import { isPropPortfolioSetup } from '../server/services/sierraChart/propCushionSizing.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from '../server/services/setupEligibility.js';
import { INSTRUMENTS, instrumentForSetupType, tickFor } from '../server/config/instruments.js';
import {
  rootOfSetupType, isGoldAuctionType, isGoldMonthType, isAmtTellSimExempt, resolveDirection, getBetClass, DESIGNED_TIMEOUT_EXIT_PREFIXES, MARKET_MECHANICS_PREFIXES, GOLD_AUCTION_ENTRY_MAX_AGE_SEC, GOLD_AUCTION_STOP_MULT,
} from '../server/config/setupTypes.js';
import { markToMarketPnl } from '../server/services/setupExpiry.js';
import { hmsToSec, londonClock, londonSecToEtNaive, londonWallToUtcMs } from '../server/lib/londonClock.js';

let n = 0;
const t = (name, fn) => Promise.resolve(fn()).then(() => { n++; console.log('  ok ', name); });
// as the reader writes them (Mon 12-14: ADR20 114.585 -> stop = round_tick(STOP_MULT x ADR20, 0.1) = 11.5)
const ev = (o) => ({ id: 1, root: 'GC', trade_date: '2026-12-15', contract: 'GCG27', fired_at: '2026-12-15 05:25:00', expires_at: '2026-12-15 05:29:55', state: 'FIRE', side: 'SHORT', reason: null, why: '', px_ref: 3721.3, stop_dist: 11.5, adr20: 114.585, price_age_s: 4, age_sec: 3, ...o });
const sShort = ev({});
const ON = { ...GOLD_AUCTION_ORDERS, enabled: true }, OFF = { ...GOLD_AUCTION_ORDERS, enabled: false };
const okCtx = { off: false, sim: true, armed: true, earlyClose: false, busyRow: false, busyBroker: false, rosterLogOnly: false };
const withEnv = async (k, v, fn) => { const old = process.env[k]; if (v === undefined) delete process.env[k]; else process.env[k] = v; try { return await fn(); } finally { if (old === undefined) delete process.env[k]; else process.env[k] = old; } };
const lon = (dateStr, h, m, s = 0) => new Date(londonWallToUtcMs(dateStr, hmsToSec(h, m, s)));   // the instant at which London's clock reads h:m:s on dateStr

await t('config: ON by the user\'s word (env switch turns it off), rehearsal on, London reader window 10:24:40-10:24:55, entry 10:25:00, flatten 10:29:55, entry age cap and stop multiplier are the setupTypes.js copies', () => {
  assert.equal(GOLD_AUCTION_ORDERS.enabled, String(process.env.GOLD_AUCTION_ORDERS_ENABLED ?? 'false').toLowerCase() === 'true');   // PAPER by default since 2026-12-15
  assert.equal(GOLD_AUCTION_ORDERS.scanWhenDisabled, true); assert.equal(GOLD_AUCTION_ORDERS.root, 'MGC'); assert.equal(GOLD_AUCTION_ORDERS.eventRoot, 'GC');
  assert.deepEqual([GOLD_AUCTION_ORDERS.pollMs, GOLD_AUCTION_ORDERS.readerStartSec, GOLD_AUCTION_ORDERS.readerLastStartSec, GOLD_AUCTION_ORDERS.fireSec, GOLD_AUCTION_ORDERS.exitSec, GOLD_AUCTION_ORDERS.readerTimeoutMs, GOLD_AUCTION_ORDERS.immediateSweep],
    [2000, 10 * 3600 + 24 * 60 + 40, 10 * 3600 + 24 * 60 + 55, 10 * 3600 + 25 * 60, 10 * 3600 + 29 * 60 + 55, 60000, true]);
  assert.equal(GOLD_AUCTION_ORDERS.maxAgeSec, GOLD_AUCTION_ENTRY_MAX_AGE_SEC); assert.equal(GOLD_AUCTION_ENTRY_MAX_AGE_SEC, 30); assert.equal(GOLD_AUCTION_ORDERS.stopMult, GOLD_AUCTION_STOP_MULT); assert.equal(GOLD_AUCTION_STOP_MULT, 0.10);
  assert.equal(getGoldAuctionOrdersStatus().configuredEnabled, GOLD_AUCTION_ORDERS.enabled);
});

await t('London clock: 10:25:00 / 10:29:55 London is 05:25:00 / 05:29:55 ET normally and 06:25:00 / 06:29:55 ET in the US-summer / UK-winter weeks (2026-03-09..03-27, 2026-10-26..10-30); never a fixed offset', () => {
  const norm = ['2026-12-14', '2026-07-01', '2026-03-02', '2026-03-06', '2026-03-30', '2026-04-01', '2026-10-23', '2026-11-03', '2027-01-04', '2027-03-01', '2027-03-15'];   // 2027-03-15: US changed 03-14, UK 03-28 -> mismatch
  const mism = ['2026-03-09', '2026-03-10', '2026-03-20', '2026-03-27', '2026-10-26', '2026-10-28', '2026-10-30', '2027-03-15', '2027-03-26'];
  for (const d of norm.filter((x) => !mism.includes(x))) assert.deepEqual(Object.values(expectedTimes(d)), [`${d} 05:25:00`, `${d} 05:29:55`], d);
  for (const d of mism) assert.deepEqual(Object.values(expectedTimes(d)), [`${d} 06:25:00`, `${d} 06:29:55`], d);
  // the changeover days themselves: Sunday 2026-03-08 (US forward), Sunday 2026-03-29 (UK forward), Sunday 2026-10-25 (UK back), Sunday 2026-11-01 (US back): London weekday sessions around them
  assert.equal(londonSecToEtNaive('2026-03-06', hmsToSec(10, 25)), '2026-03-06 05:25:00'); assert.equal(londonSecToEtNaive('2026-03-09', hmsToSec(10, 25)), '2026-03-09 06:25:00');
  assert.equal(londonSecToEtNaive('2026-03-27', hmsToSec(10, 25)), '2026-03-27 06:25:00'); assert.equal(londonSecToEtNaive('2026-03-30', hmsToSec(10, 25)), '2026-03-30 05:25:00');
  assert.equal(londonSecToEtNaive('2026-10-23', hmsToSec(10, 25)), '2026-10-23 05:25:00'); assert.equal(londonSecToEtNaive('2026-10-26', hmsToSec(10, 25)), '2026-10-26 06:25:00');
  assert.equal(londonSecToEtNaive('2026-10-30', hmsToSec(10, 25)), '2026-10-30 06:25:00'); assert.equal(londonSecToEtNaive('2026-11-02', hmsToSec(10, 25)), '2026-11-02 05:25:00');
  // londonClock reads London's wall clock at an instant (UTC 10:24:50 in winter, 09:24:50 in summer time)
  assert.deepEqual(londonClock(new Date('2026-12-14T10:24:50Z')), { date: '2026-12-14', sec: 37490, dow: 1 }); assert.deepEqual(londonClock(new Date('2026-07-01T09:24:50Z')), { date: '2026-07-01', sec: 37490, dow: 3 });
  assert.equal(londonClock(new Date('2026-07-01T10:24:50Z')).sec, 11 * 3600 + 24 * 60 + 50, 'in summer 10:24:50 UTC is 11:24:50 London, not the window');
  assert.equal(londonWallToUtcMs('2026-07-01', hmsToSec(10, 25)) - Date.UTC(2026, 6, 1), (10 * 3600 + 25 * 60 - 3600) * 1000, 'BST: London 10:25 = 09:25 UTC');
  assert.equal(londonWallToUtcMs('2026-12-14', hmsToSec(10, 25)) - Date.UTC(2026, 11, 14), (10 * 3600 + 25 * 60) * 1000, 'GMT: London 10:25 = 10:25 UTC');
});

await t('root / instrument / contract lookups: MGC $10 a point, tick 0.1; the order symbol comes ONLY from the auction seat\'s own file (fails closed with none, never reads the month seat\'s prep file)', () => {
  assert.equal(SETUP_TYPE, 'GOLD_AUCTION_SHORT'); assert.equal(rootOfSetupType(SETUP_TYPE), 'MGC'); assert.ok(isGoldAuctionType(SETUP_TYPE) && !isGoldAuctionType('GOLD_MONTH_SHORT') && !isGoldAuctionType(null) && !isGoldMonthType(SETUP_TYPE));
  assert.equal(instrumentForSetupType(SETUP_TYPE).dollarsPerPoint, INSTRUMENTS.MGC.dollarsPerPoint); assert.equal(tickFor(rootOfSetupType(SETUP_TYPE)), 0.1); assert.equal(getBetClass(SETUP_TYPE), getBetClass('GOLD_MONTH_LONG'));
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'gaucts-')); fs.writeFileSync(path.join(tmp, '2026-12-15.json'), JSON.stringify({ contract: 'GCG27' }));
  assert.equal(resolveMgcSymbolFromLiveFile('2026-12-15', 1, { liveDir: tmp }).orderSymbol, 'MGCG7.COMEX'); assert.equal(resolveMgcSymbolFromLiveFile('2026-12-15', 2, { liveDir: tmp }).orderSymbol, 'MGCG27.COMEX');
  fs.rmSync(tmp, { recursive: true, force: true });
  assert.ok(GOLD_AUCTION_LIVE_DIR.endsWith(path.join('scratch', 'gold_crude', 'live_auction')));
  assert.throws(() => contractSymbolForSetupType(SETUP_TYPE, '2001-01-03'), /no usable gold prep file/);
  // a date for which the MONTH seat has a prep file but the auction seat has none: the auction type must still fail closed (it never borrows the month file)
  const monthDir = path.join(GOLD_AUCTION_LIVE_DIR, '..', 'live'); const monthFiles = fs.existsSync(monthDir) ? fs.readdirSync(monthDir).filter((f) => /^\d{4}-\d{2}-\d{2}\.json$/.test(f)).sort() : [];
  const lone = monthFiles.reverse().find((f) => !fs.existsSync(path.join(GOLD_AUCTION_LIVE_DIR, f)));
  if (lone) { const d = lone.slice(0, 10); assert.ok(contractSymbolForSetupType('GOLD_MONTH_LONG', d).orderSymbol.startsWith('MGC')); assert.throws(() => contractSymbolForSetupType(SETUP_TYPE, d), /no usable gold prep file/); }
  assert.ok(Array.isArray(resolveMgcSymbolsAnyFromEnv('2001-01-03')) && resolveMgcSymbolsAnyFromEnv('2001-01-03').length === 0);
});

await t('buildInsert: a SHORT, stop = px_ref + stop_dist on the MGC tick, placeholder target BELOW, resolveDirection agrees, label fits VARCHAR(100), no fire tags, bad geometry refused', () => {
  const b = buildInsert(sShort);
  assert.equal(b.setupType, SETUP_TYPE); assert.equal(b.entry, 3721.3); assert.equal(b.stop, 3732.8); assert.equal(b.t1, 3721.3 - T1_PLACEHOLDER_DIST); assert.ok(b.stop > b.entry && b.t1 < b.entry);
  assert.equal(resolveDirection({ setup_type: SETUP_TYPE, stop_level: b.stop, t1_level: b.t1 }), 'SHORT');
  assert.deepEqual(b.params.slice(0, 8), [sShort.trade_date, SETUP_TYPE, sShort.fired_at, sShort.expires_at, 3721.3, b.stop, b.t1, T1_LABEL]); assert.deepEqual(b.params.slice(8, 12), [null, null, null, null]);
  assert.ok(T1_LABEL.length <= 100 && String(b.params[12]).length <= 24); assert.match(b.sql, /\$5,\$5,\$6,\$7,\$8,\$5,NULL,/); assert.match(T1_LABEL, /^GOLD AUCTION SHORT: 10:25 London, out 10:29:55 London/);
  assert.equal(stopDistanceOf(11.46), 11.5); assert.equal(stopDistanceOf(0.01), 0.1); assert.equal(stopDistanceOf(0), null); assert.equal(stopDistanceOf(null), null); assert.equal(stopDistanceOf('x'), null);
  for (const bad of [{ side: 'LONG' }, { side: null }, { px_ref: null }, { px_ref: 0 }, { stop_dist: null }, { stop_dist: -5 }]) assert.equal(buildInsert({ ...sShort, ...bad }), null, JSON.stringify(bad));
});

await t('guardShadowSql accepts the insert shape (twin keeps exactly one pair, ACTIVE -> SHADOW + GUARD reason) and refuses a mangled one; linkedInsertSql is ONE statement on gold_auction_events', () => {
  const b = buildInsert(sShort), sh = guardShadowSql(b.sql, 'SKIPPED_BUSY');
  assert.ok(sh && sh.includes("'ACTIVE','SHADOW'") && sh.includes(",$5,'GUARD_SKIPPED_BUSY',") && !sh.includes("'ACTIVE','ACTIVE'"));
  assert.equal(guardShadowSql(b.sql.replace(',$5,NULL,', ',$5,$5,'), 'X'), null); assert.equal(guardShadowSql(b.sql, 'bad state'), null);
  const nP = b.params.length, w = linkedInsertSql(b.sql, nP);
  assert.match(w, /^WITH ins AS \(\s*INSERT INTO active_setups/); assert.ok(w.includes('UPDATE gold_auction_events') && w.includes(`WHERE id = $${nP + 1} AND link_status IS NULL`) && w.includes('RETURNING setup_id, link_status'));
});

await t('stopMatchesMultiplier: the event\'s stop must be GOLD_AUCTION_STOP_MULT x its ADR20 on the tick (within one tick): a reader / service drift is refused', () => {
  assert.equal(stopMatchesMultiplier(sShort), true); assert.equal(stopMatchesMultiplier({ ...sShort, stop_dist: 11.6 }), true); assert.equal(stopMatchesMultiplier({ ...sShort, stop_dist: 11.3 }), false);
  assert.equal(stopMatchesMultiplier({ ...sShort, stop_dist: 57.3 }), false, 'a 0.5 x multiplier'); assert.equal(stopMatchesMultiplier({ ...sShort, adr20: null }), false); assert.equal(stopMatchesMultiplier({ ...sShort, adr20: 0 }), false);
  assert.equal(stopMatchesMultiplier({ ...sShort, stop_dist: 5.7 }, { ...ON, stopMult: 0.05 }), true);
});

await t('decideEntry ladder: fixed order, every rung alone, the earlier rung wins; the clock rung compares the event\'s times with the London times (a drift between the reader and this file is refused)', () => {
  assert.deepEqual(decideEntry(sShort, okCtx, ON), { action: 'INSERT' });
  const st = (e, c, cfg = ON) => decideEntry(e, { ...okCtx, ...c }, cfg).state;
  assert.equal(st(sShort, { off: true }), 'SKIPPED_DISABLED'); assert.equal(st(sShort, {}, OFF), 'SKIPPED_DISABLED'); assert.equal(st(sShort, { sim: false }), 'SKIPPED_NOT_SIM');
  assert.equal(st({ ...sShort, age_sec: 30.1 }, {}), 'SKIPPED_LATE'); assert.equal(st({ ...sShort, age_sec: 30 }, {}), undefined); assert.equal(st({ ...sShort, age_sec: null }, {}), 'SKIPPED_LATE');
  assert.equal(st(sShort, { earlyClose: true }), 'SKIPPED_EARLY_CLOSE'); assert.equal(st(sShort, { armed: false }), 'SKIPPED_DISARMED');
  assert.equal(st(sShort, { busyRow: true }), 'SKIPPED_BUSY'); assert.equal(st(sShort, { busyBroker: true }), 'SKIPPED_BUSY'); assert.equal(st(sShort, { rosterLogOnly: true }), SIM1_TRADE_ROSTER.reason);
  // clock rung: a mismatch-week date written with the normal 05:25 times is refused, the right 06:25 times pass, and so does a winter date with 05:25
  const mm = ev({ trade_date: '2026-03-10', fired_at: '2026-03-10 05:25:00', expires_at: '2026-03-10 05:29:55' });
  assert.equal(st(mm, {}), 'SKIPPED_CLOCK'); assert.deepEqual(decideEntry({ ...mm, fired_at: '2026-03-10 06:25:00', expires_at: '2026-03-10 06:29:55' }, okCtx, ON), { action: 'INSERT' });
  assert.equal(st({ ...sShort, expires_at: '2026-12-15 05:30:00' }, {}), 'SKIPPED_CLOCK'); assert.equal(st({ ...sShort, fired_at: '2026-12-15 05:25:00.000000' }, {}), undefined, 'fractional seconds are cut');
  const all = { off: true, sim: false, armed: false, earlyClose: true, busyRow: true, busyBroker: true, rosterLogOnly: true };
  const order = [['off', 'SKIPPED_DISABLED'], ['sim', 'SKIPPED_NOT_SIM'], ['late', 'SKIPPED_LATE'], ['clock', 'SKIPPED_CLOCK'], ['earlyClose', 'SKIPPED_EARLY_CLOSE'], ['armed', 'SKIPPED_DISARMED'], ['busy', 'SKIPPED_BUSY'], ['rosterLogOnly', SIM1_TRADE_ROSTER.reason]];
  const clear = { off: { off: false }, sim: { sim: true }, late: {}, clock: {}, earlyClose: { earlyClose: false }, armed: { armed: true }, busy: { busyRow: false, busyBroker: false }, rosterLogOnly: { rosterLogOnly: false } };
  let c = { ...all }, e = { ...sShort, age_sec: 500, expires_at: '2026-12-15 05:30:00' };
  for (const [k, want] of order) { assert.equal(decideEntry(e, c, ON).state, want, `rung ${k}`); c = { ...c, ...clear[k] }; if (k === 'late') e = { ...e, age_sec: 3 }; if (k === 'clock') e = { ...sShort, age_sec: 3 }; }
  assert.deepEqual(decideEntry(e, c, ON), { action: 'INSERT' });
  for (const s of ['STALE', 'NO_SESSION', 'ERROR']) assert.deepEqual(decideEntry({ ...sShort, state: s, side: null }, okCtx, ON), { action: 'NONE', state: s });
  assert.equal(decideEntry({ ...sShort, stop_dist: null }, okCtx, ON).state, 'SKIPPED_GEOMETRY'); assert.equal(decideEntry(sShort, { ...okCtx, accountOk: false }, ON).state, 'SKIPPED_ACCOUNT'); assert.equal(globexAccountMatches({ DTC_TRADE_ACCOUNT: 'A', DTC_GLOBEX_TRADE_ACCOUNT: 'A' }), true); assert.equal(globexAccountMatches({ DTC_TRADE_ACCOUNT: 'A' }), false); assert.equal(globexAccountMatches({ DTC_TRADE_ACCOUNT: 'A', DTC_GLOBEX_TRADE_ACCOUNT: 'B' }), false);
  assert.equal(decideEntry({ ...sShort, stop_dist: 40 }, okCtx, ON).state, 'SKIPPED_STOP_MULT'); assert.equal(decideEntry({ ...sShort, stop_dist: 40 }, okCtx, ON).action, 'SKIP');
});

await t('resolveStopPrice: the stop distance is re-measured FROM THE FILL on the MGC tick (a short filled 0.4 pts below px_ref gets its stop 11.5 above the FILL); fail closed until the fill price is known; other types untouched', () => {
  const s = resolveStopPrice({ entrySide: 'SELL', stopLevel: buildInsert(sShort).stop, entryLevel: 3721.3, fillPx: 3720.9, setupType: SETUP_TYPE });
  assert.equal(s.stopPrice, 3732.4); assert.equal(s.dist, 11.5); assert.equal(Math.round(s.stopPrice * 10) / 10, s.stopPrice);
  assert.equal(resolveStopPrice({ entrySide: 'SELL', stopLevel: 3732.8, entryLevel: 3721.3, fillPx: null, setupType: SETUP_TYPE }).awaitingFillPrice, true);
  assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 27277.5, entryLevel: 27500, fillPx: 27780, setupType: 'OOB_ORB_LONG' }).stopPrice, 27277.5);
});

await t('wiring predicates: switch-exempt, sim-only exemption, trial roster seat (row 514, since 2026-12-14), market entry, collar exemption, designed timeout, no mark-to-market off NQ, outside the prop portfolio', async () => {
  const k = SETUP_TYPE;
  assert.equal(isSim1SwitchExempt(k), true);
  await withEnv('DTC_AUTO_REARM_SAFE', 'false', () => assert.equal(isAmtTellSimExempt(k), false)); await withEnv('DTC_AUTO_REARM_SAFE', 'true', () => assert.equal(isAmtTellSimExempt(k), true));
  assert.equal(isSim1RosterLogOnly(k), false); const m = SIM1_TRADE_ROSTER.types.get(k); assert.equal(m.trial, true); assert.equal(m.since, '2026-12-14'); assert.equal(m.row, 514);
  assert.equal(wantsMarketEntry({ setup_type: k }), true); assert.equal(isCollarExempt(k), true);
  assert.ok(DESIGNED_TIMEOUT_EXIT_PREFIXES.some((p) => k.startsWith(p))); assert.ok(!MARKET_MECHANICS_PREFIXES.some((p) => k.startsWith(p))); assert.equal(isPropPortfolioSetup(k), false);
  assert.equal(markToMarketPnl({ setup_type: k, entry_zone_low: 3721.3, stop_level: 3732.8, t1_level: 2721.3 }, 26000), null);
  assert.notEqual(markToMarketPnl({ setup_type: 'PD_VAH_FADE_SHORT', entry_zone_low: 26100, stop_level: 26200, t1_level: 26000 }, 26050), null);
});

await t('shouldStartReader / maybeStartReader on the LONDON clock: weekdays, 10:24:40-10:24:55 London (a different New York time in each DST regime), once per London date, simulated profile only, not with a row present; off + no rehearsal = no reader', async () => {
  const clk = (h, m, s, date = '2026-12-15', dow = 2) => ({ date, dow, sec: h * 3600 + m * 60 + s });
  const base = { startedDate: null, hasEvent: false, sim: true };
  assert.equal(shouldStartReader({ ...base, clock: clk(10, 24, 40) }), true); assert.equal(shouldStartReader({ ...base, clock: clk(10, 24, 55) }), true);
  assert.equal(shouldStartReader({ ...base, clock: clk(10, 24, 39) }), false); assert.equal(shouldStartReader({ ...base, clock: clk(10, 24, 56) }), false); assert.equal(shouldStartReader({ ...base, clock: clk(10, 25, 0) }), false);
  assert.equal(shouldStartReader({ ...base, clock: clk(10, 24, 45, '2026-12-19', 6) }), false); assert.equal(shouldStartReader({ ...base, clock: clk(10, 24, 45, '2026-12-20', 0) }), false);
  assert.equal(shouldStartReader({ ...base, clock: clk(10, 24, 45), startedDate: '2026-12-15' }), false); assert.equal(shouldStartReader({ ...base, clock: clk(10, 24, 45), startedDate: '2026-12-14' }), true);
  assert.equal(shouldStartReader({ ...base, clock: clk(10, 24, 45), hasEvent: true }), false); assert.equal(shouldStartReader({ ...base, clock: clk(10, 24, 45), sim: false }), false);
  assert.equal(shouldStartReader({ ...base, clock: clk(10, 24, 45) }, { ...OFF, scanWhenDisabled: false }), false); assert.equal(shouldStartReader({ ...base, clock: clk(10, 24, 45) }, { ...OFF, scanWhenDisabled: true }), true);
  const calls = []; let hasRow = false;
  const q = async () => ({ rows: hasRow ? [{ one: 1 }] : [] }); const readerFn = async (o) => { calls.push(o.timeoutMs); return { state: 'NO_SESSION', reason: 'CME_CLOSED' }; };
  const run = (now, extra = {}) => maybeStartReader(now, { q, readerFn, simFn: () => true, awaitReader: true, ...extra });
  assert.equal(await run(lon('2026-12-19', 10, 24, 45)), false, 'Saturday'); assert.equal(await run(lon('2026-12-15', 10, 24, 39)), false); assert.equal(await run(lon('2026-12-15', 10, 25, 0)), false);
  assert.equal(await run(new Date('2026-12-15T10:24:45Z')), true, 'winter: 10:24:45 UTC = 05:24:45 ET'); assert.deepEqual(calls, [60000]); assert.equal(await run(new Date('2026-12-15T10:24:50Z')), false, 'once per London date');
  assert.equal(await run(new Date('2026-07-01T09:24:45Z')), true, 'summer: 09:24:45 UTC = 05:24:45 ET = 10:24:45 BST'); assert.equal(await run(new Date('2026-07-02T10:24:45Z')), false, 'summer: 10:24:45 UTC is 11:24:45 London');
  // the US/UK mismatch weeks: London 10:24:45 is 06:24:45 ET, and 05:24:45 ET is NOT the window
  assert.equal(await run(new Date('2026-03-10T09:24:45Z')), false, '05:24:45 ET on 2026-03-10 is 09:24:45 London: not the window'); assert.equal(await run(new Date('2026-03-10T10:24:45Z')), true, '06:24:45 ET on 2026-03-10 is 10:24:45 London');
  assert.equal(await run(new Date('2026-10-27T09:24:45Z')), false); assert.equal(await run(new Date('2026-10-27T10:24:45Z')), true);
  hasRow = true; assert.equal(await run(lon('2026-12-16', 10, 24, 45)), false, 'the event row is already there'); hasRow = false;
  assert.equal(await run(lon('2026-12-17', 10, 24, 45), { simFn: () => false }), false);
  const a = readerArgs(); assert.equal(a[0], '1500'); assert.deepEqual(a.slice(1, 5), ['timeout', '-k', '5', '52']); assert.deepEqual(a.slice(-2), ['fire', '--write']);
  assert.ok(a.some((x) => x.endsWith('scripts/gold_crude/gold_auction_live.py')) && a.some((x) => x.endsWith('scratch/.venv/bin/python')));
});

// ---- a recording mock of query() for the entry loop and the clock watcher
const mkDb = (events, { busyRow = false } = {}) => {
  const log = []; let nextId = 70;
  const q = async (sql, params = []) => {
    const s = String(sql); log.push({ sql: s, params });
    if (/FROM gold_auction_events\s+WHERE setup_id IS NULL/.test(s)) return { rows: events.filter((e) => e.link_status == null).map((e) => ({ is_old: false, ...e })) };
    if (/^SELECT id FROM active_setups WHERE trade_date/.test(s.trim())) return { rows: [] };
    if (/status = 'ACTIVE' AND origin_status = 'ACTIVE' LIMIT 1/.test(s)) return { rows: busyRow ? [{ one: 1 }] : [] };
    if (/^WITH ins AS/.test(s.trim())) { const id = nextId++; const e = events.find((x) => x.id === params[params.length - 2]); e.link_status = params[params.length - 1]; e.setup_id = id; return { rows: [{ setup_id: id, link_status: params[params.length - 1] }] }; }
    if (/^UPDATE gold_auction_events SET link_status/.test(s.trim())) { const e = events.find((x) => x.id === params[0]); if (e.link_status == null) { e.link_status = params[1]; e.setup_id = params[2]; } return { rows: [] }; }
    throw new Error(`unexpected SQL in mock: ${s.slice(0, 120)}`);
  };
  return { q, log };
};
const baseDeps = (db, over = {}) => ({ q: db.q, busyFn: async () => false, earlyCloseFn: () => false, armedFn: () => true, simFn: () => true, offFn: () => false, rosterFn: () => false, sweepFn: (id) => sweeps.push(id), timelineFn: async () => {}, alarmFn: async (k, d, p) => alarms.push([k, d, p]), ...over });
let sweeps = [], alarms = [];
GOLD_AUCTION_ORDERS.enabled = true;   // the loop tests below exercise the ON path; the shipped default is PAPER since 2026-12-15

await t('considerEntries: the FIRE event is selected only from fired_at (10:25:00 London) unless it is not a trade; a SHORT FIRE becomes ONE ACTIVE row, linked, immediate sweep requested; the busy read asks MGC with allowSameDirection=false', async () => {
  sweeps = []; alarms = []; const events = [{ ...sShort, link_status: null, setup_id: null }]; const db = mkDb(events); const busyArgs = [];
  await considerEntries(baseDeps(db, { busyFn: async (...a) => { busyArgs.push(a); return false; } }));
  assert.match(db.log[0].sql, /fired_at <= NOW\(\)::timestamp OR state <> 'FIRE'/); assert.match(db.log[0].sql, /trade_date < CURRENT_DATE/); assert.match(db.log[0].sql, /link_status IS NULL/);
  const w = db.log.find((x) => /^WITH ins AS/.test(x.sql.trim())); assert.ok(w && w.sql.includes("'ACTIVE','ACTIVE'") && !w.sql.includes("'ACTIVE','SHADOW'")); assert.equal(w.params[1], SETUP_TYPE); assert.equal(w.params.at(-1), 'LINKED');
  assert.equal(events[0].link_status, 'LINKED'); assert.deepEqual(sweeps, [70]); assert.equal(alarms.length, 0); assert.deepEqual(busyArgs, [[-1, { root: 'MGC', allowSameDirection: false }]]);
});

await t('considerEntries: EVERY skip writes a GUARD SHADOW twin (cv-127) with its state, never an ACTIVE row and never "no row": disabled, not-sim, late, early close, disarmed, busy row, busy broker, roster log-only, clock drift', async () => {
  const cases = [
    ['SKIPPED_DISABLED', {}, { offFn: () => true }], ['SKIPPED_NOT_SIM', {}, { simFn: () => false }], ['SKIPPED_LATE', { age_sec: 45 }, {}], ['SKIPPED_EARLY_CLOSE', {}, { earlyCloseFn: () => true }],
    ['SKIPPED_DISARMED', {}, { armedFn: () => false }], ['SKIPPED_BUSY', {}, { busyFn: async () => true }], [SIM1_TRADE_ROSTER.reason, {}, { rosterFn: () => true }], ['SKIPPED_CLOCK', { expires_at: '2026-12-15 05:30:00' }, {}],
  ];
  for (const [want, evOver, depOver] of cases) {
    sweeps = []; const events = [{ ...sShort, ...evOver, link_status: null, setup_id: null }]; const db = mkDb(events);
    await considerEntries(baseDeps(db, depOver)); const w = db.log.find((x) => /^WITH ins AS/.test(x.sql.trim()));
    assert.ok(w, `${want}: a twin statement ran`); assert.ok(w.sql.includes("'ACTIVE','SHADOW'") && w.sql.includes(`'${want.startsWith('GUARD_') ? want : 'GUARD_' + want}'`) && !w.sql.includes("'ACTIVE','ACTIVE'"), want);
    assert.equal(events[0].link_status, want.slice(0, 24)); assert.deepEqual(sweeps, [], `${want}: no order requested`);
  }
  sweeps = []; const e2 = [{ ...sShort, link_status: null, setup_id: null }], d2 = mkDb(e2, { busyRow: true }); await considerEntries(baseDeps(d2));
  assert.ok(d2.log.find((x) => /^WITH ins AS/.test(x.sql.trim())).sql.includes("'GUARD_SKIPPED_BUSY'")); assert.deepEqual(sweeps, []);
});

await t('considerEntries: NO_SESSION is marked with no row and no alarm; STALE raises AUCTION_STALE and ERROR raises AUCTION_ERROR (non-pausing); an unhandled FIRE of an EARLIER date is SKIPPED_LATE with no row; nothing trades', async () => {
  for (const [state, alarm] of [['NO_SESSION', null], ['STALE', 'AUCTION_STALE'], ['ERROR', 'AUCTION_ERROR']]) {
    sweeps = []; alarms = []; const events = [{ ...sShort, state, side: null, reason: 'X', link_status: null, setup_id: null }]; const db = mkDb(events);
    await considerEntries(baseDeps(db)); assert.equal(events[0].link_status, state); assert.ok(!db.log.some((x) => /^WITH ins AS/.test(x.sql.trim())), state);
    assert.deepEqual(alarms.map((a) => [a[0], a[2]]), alarm ? [[alarm, false]] : []); assert.deepEqual(sweeps, []);
  }
  sweeps = []; const old = [{ ...sShort, is_old: true, link_status: null, setup_id: null }], dbo = mkDb(old); await considerEntries(baseDeps(dbo));
  assert.equal(old[0].link_status, 'SKIPPED_LATE'); assert.ok(!dbo.log.some((x) => /^WITH ins AS/.test(x.sql.trim()))); assert.deepEqual(sweeps, []);
});

await t('syncExits: a FILLED row past expires_at (10:29:55 London) is marked RESOLVED / TIME_EXPIRED / TIMEOUT_EXIT and a sweep is requested; a row not yet expired is left alone', async () => {
  for (const [expired, want] of [[true, 1], [false, 0]]) {
    const log = [], swept = []; const q = async (sql, params) => { log.push(String(sql)); if (/FROM active_setups a/.test(sql)) return { rows: [{ id: 91, setup_type: SETUP_TYPE, is_expired: expired }] }; return { rows: [{ id: params[0] }] }; };
    await syncExits({ q, sweepFn: (id) => swept.push(id) });
    assert.match(log[0], /LIKE 'GOLD\\_AUCTION\\_%'/); assert.match(log[0], /purpose = 'ENTRY' AND COALESCE\(o\.filled_quantity, 0\) > 0/);
    assert.equal(log.filter((s) => /^UPDATE active_setups SET status = 'RESOLVED'/.test(s.trim())).length, want); assert.deepEqual(swept, want ? [91] : []);
    if (want) assert.ok(log.some((s) => s.includes("resolution = 'TIME_EXPIRED', resolution_method = 'TIMEOUT_EXIT'")));
  }
});

await t('startReader keeps the last reader line and exit; guardOcoBracket is silent when the env is off (raises nothing)', async () => {
  const clock = { date: '2026-12-15', dow: 2, sec: 37490 };
  assert.equal(await guardOcoBracket({ SIERRA_USE_OCO_BRACKET: 'false' }), false); assert.equal(await guardOcoBracket({}), false); assert.equal(getGoldAuctionOrdersStatus().selfPaused, null);
  const r = await startReader(clock, { readerFn: async () => ({ state: 'FIRE', side: 'SHORT' }) }); assert.equal(r.state, 'FIRE'); assert.equal(getGoldAuctionOrdersStatus().reader.lastExit, 'code 0');
  // the crash / unusable-answer branches call the real raiseAlarm (a live amt_tell_alarms insert): covered by the harness scratch schema, not here
});

await t('the reader\'s columns, the migration and the service\'s SELECT agree (EVENT_COLS in gold_auction_live.py, scripts/migrate_gold_auction_events_20261214.mjs, considerEntries), and the reader\'s numbers are the server\'s', () => {
  const py = fs.readFileSync(new URL('./gold_crude/gold_auction_live.py', import.meta.url), 'utf8'), mig = fs.readFileSync(new URL('./migrate_gold_auction_events_20261214.mjs', import.meta.url), 'utf8');
  const cols = [...(/EVENT_COLS = \[([^\]]+)\]/.exec(py)[1]).matchAll(/'([a-z0-9_]+)'/g)].map((m) => m[1]);
  assert.ok(cols.length >= 14); for (const c of cols) assert.match(mig, new RegExp(`\\n\\s+${c} `), `column ${c} in the migration`);
  const svc = fs.readFileSync(new URL('../server/services/goldAuctionOrders.js', import.meta.url), 'utf8');
  for (const c of ['state', 'side', 'reason', 'live_price', 'stop_points', 'adr20', 'price_age_s', 'fired_at', 'expires_at', 'trade_date', 'setup_id', 'link_status', 'linked_at', 'detected_at']) assert.match(mig, new RegExp(`\\n\\s+${c} `), `column ${c} in the migration`);
  assert.ok(svc.includes('FROM gold_auction_events') && svc.includes("setup_type LIKE '${TYPE_LIKE}'"));
  assert.match(py, new RegExp(`STOP_MULT = ${GOLD_AUCTION_STOP_MULT.toFixed(2)} `)); assert.match(mig, /UNIQUE \(root, trade_date\)/);
  const stripped = svc.replace(/\/\/[^\n]*/g, ''); assert.ok(!/DeadZone|isShortSession/.test(stripped), 'no time-window / short-session gate in the service');
});

await t('every export is a real function / value (cv-095)', () => {
  for (const f of [buildInsert, decideEntry, linkedInsertSql, stopDistanceOf, stopMatchesMultiplier, expectedTimes, shouldStartReader, readerArgs, maybeStartReader, considerEntries, syncExits, startReader, guardOcoBracket,
    getGoldAuctionOrdersStatus, startGoldAuctionOrders, stopGoldAuctionOrders, runGoldAuctionOrdersOnce, requestImmediateSweep, isGoldAuctionType, londonClock, londonSecToEtNaive]) assert.equal(typeof f, 'function');
  assert.equal(typeof GOLD_AUCTION_ORDERS, 'object'); assert.equal(T1_PLACEHOLDER_DIST, 1000);
});

console.log(`\nALL GOLD AUCTION ORDER TESTS PASSED (${n} checks)`);
process.exit(0);
