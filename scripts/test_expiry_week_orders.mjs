#!/usr/bin/env node
// Safety net for EXPIRY_WEEK_AM_LONG / EXPIRY_WEEK_AM_MES_LONG / EXPIRY_FRIDAY_SHORT / EXPIRY_FRIDAY_MES_SHORT on Sim1 (server/services/expiryWeekOrders.js, register row 487).
// PURE: no DB write, no python, no broker. The DB-backed ladder / twin / stop-from-the-fill / clock-flatten scenarios live in the order-path harness (scratch schema `harness`,
// scripts/test_order_path_harness.mjs, scenarios named EXPIRY_).
import assert from 'node:assert/strict';
import {
  EXPIRY_WEEK_ORDERS, T1_LABELS, T1_PLACEHOLDER_DIST, buildInsert, decideEntry, linkedInsertSql, seatEnabled, stopUsdOf, shouldStartReader, readerArgs, maybeStartReaders,
  considerEntries, syncExits, startReader, guardOcoBracket, getExpiryWeekOrdersStatus, startExpiryWeekOrders, stopExpiryWeekOrders, runExpiryWeekOrdersOnce, requestImmediateSweep,
} from '../server/services/expiryWeekOrders.js';
import { guardShadowSql } from '../server/services/strategyOrderCore.js';
import { contractSymbolForSetupType } from '../server/services/sierraChart/contractSymbol.js';
import { resolveStopPrice } from '../server/services/sierraChart/protection.js';
import { wantsMarketEntry, isCollarExempt } from '../server/services/sierraChart/orderSweep.js';
import { isSim1SwitchExempt } from '../server/services/sierraChart/sim1SwitchGate.js';
import { isPropPortfolioSetup } from '../server/services/sierraChart/propCushionSizing.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from '../server/services/setupEligibility.js';
import { INSTRUMENTS, instrumentForSetupType, tickFor } from '../server/config/instruments.js';
import {
  rootOfSetupType, isMesSetupType, isExpiryTradeType, isExpiryMesType, isAmtTellSimExempt, resolveDirection, getBetClass, DESIGNED_TIMEOUT_EXIT_PREFIXES, MARKET_MECHANICS_PREFIXES,
} from '../server/config/setupTypes.js';
import { markToMarketPnl } from '../server/services/setupExpiry.js';

let n = 0;
const t = (name, fn) => Promise.resolve(fn()).then(() => { n++; console.log('  ok ', name); });
const TYPES = ['EXPIRY_WEEK_AM_LONG', 'EXPIRY_WEEK_AM_MES_LONG', 'EXPIRY_FRIDAY_SHORT', 'EXPIRY_FRIDAY_MES_SHORT'];
// px_ref / stop_dist as the reader writes them for Mon 12-14 (ADR20 NQ 889.6 / ES 159.94): NQ 0.25 x = 222.5, NQ 0.50 x = 444.75 (tick-rounded), ES 0.50 x = 80.0
const ev = (o) => ({ id: 1, root: 'NQ', trade_date: '2026-12-15', arm: 'K1A', contract: 'NQH27', expiring_contract: false, fired_at: '2026-12-15 10:00:00', expires_at: '2026-12-15 11:30:00', state: 'OK', age_sec: 6, ...o });
const nqLong = ev({ setup_type: 'EXPIRY_WEEK_AM_LONG', action: 'LONG', dir: 1, px_ref: 27500, stop_dist: 222.5, stop_px: 27277.5 });
const esLong = ev({ id: 2, root: 'ES', setup_type: 'EXPIRY_WEEK_AM_MES_LONG', action: 'LONG', dir: 1, px_ref: 7000, stop_dist: 80, stop_px: 6920 });
const nqShort = ev({ id: 3, arm: 'K1B', setup_type: 'EXPIRY_FRIDAY_SHORT', action: 'SHORT', dir: -1, px_ref: 27500, stop_dist: 444.75, stop_px: 27944.75, expires_at: '2026-12-18 16:00:00', trade_date: '2026-12-18', fired_at: '2026-12-18 10:00:00' });
const esShort = ev({ id: 4, root: 'ES', arm: 'K1B', setup_type: 'EXPIRY_FRIDAY_MES_SHORT', action: 'SHORT', dir: -1, px_ref: 7000, stop_dist: 80, stop_px: 7080, expires_at: '2026-12-18 16:00:00', trade_date: '2026-12-18', fired_at: '2026-12-18 10:00:00' });
const EVENTS = { EXPIRY_WEEK_AM_LONG: nqLong, EXPIRY_WEEK_AM_MES_LONG: esLong, EXPIRY_FRIDAY_SHORT: nqShort, EXPIRY_FRIDAY_MES_SHORT: esShort };
// a config with every seat ON (the shipped one is all off); the ladder reads the seat flag from the cfg it is handed
const seatsOn = (over = {}) => ({ ...EXPIRY_WEEK_ORDERS, seats: Object.fromEntries(Object.entries(EXPIRY_WEEK_ORDERS.seats).map(([k, v]) => [k, { ...v, enabled: true, ...(over[k] || {}) }])) });
const ON = seatsOn();
const okCtx = { off: false, sim: true, armed: true, earlyClose: false, busyRow: false, busyBroker: false, rosterLogOnly: false };
const withEnv = async (k, v, fn) => { const old = process.env[k]; if (v === undefined) delete process.env[k]; else process.env[k] = v; try { return await fn(); } finally { if (old === undefined) delete process.env[k]; else process.env[k] = old; } };
const et = (y, mo, d, h, mi, s = 0) => new Date(Date.UTC(y, mo - 1, d, h + 5, mi, s));   // EST = UTC-5 (December)

await t('seats: the two Friday shorts ON (user 2026-12-13), the two morning longs OFF (paper only), rehearsal on, config sane', () => {
  assert.deepEqual(Object.keys(EXPIRY_WEEK_ORDERS.seats).sort(), [...TYPES].sort());
  for (const k of TYPES) { const on = k.startsWith('EXPIRY_FRIDAY_'); assert.equal(EXPIRY_WEEK_ORDERS.seats[k].enabled, on, `${k} ${on ? 'on' : 'off'}`); assert.equal(EXPIRY_WEEK_ORDERS.seats[k].maxStopUsd, null, `${k} no stop cap`); assert.equal(seatEnabled(k), on); }
  assert.deepEqual(TYPES.map((k) => EXPIRY_WEEK_ORDERS.seats[k].root), ['NQ', 'ES', 'NQ', 'ES']);
  assert.equal(EXPIRY_WEEK_ORDERS.scanWhenDisabled, true);
  assert.deepEqual([EXPIRY_WEEK_ORDERS.pollMs, EXPIRY_WEEK_ORDERS.readerStartSec, EXPIRY_WEEK_ORDERS.readerLastStartSec, EXPIRY_WEEK_ORDERS.readerTimeoutMs, EXPIRY_WEEK_ORDERS.maxAgeSec, EXPIRY_WEEK_ORDERS.immediateSweep], [2000, 36000, 36040, 90000, 60, true]);
  const st = getExpiryWeekOrdersStatus();
  assert.equal(st.configuredEnabled, true); assert.equal(st.enabled, true);   // any seat on
  assert.deepEqual(Object.entries(st.seats).filter(([, s]) => s.enabled).map(([k]) => k).sort(), ['EXPIRY_FRIDAY_MES_SHORT', 'EXPIRY_FRIDAY_SHORT']);
});

await t('root / instrument / contract lookups for all four names (MNQH27 / MESH27 with 2-digit years for 2026-12-15; the _MES_ names are MES, the others MNQ)', async () => {
  assert.deepEqual(TYPES.map(rootOfSetupType), ['MNQ', 'MES', 'MNQ', 'MES']);
  assert.deepEqual(TYPES.map(isMesSetupType), [false, true, false, true]); assert.deepEqual(TYPES.map(isExpiryMesType), [false, true, false, true]); assert.ok(TYPES.every(isExpiryTradeType));
  assert.ok(!isExpiryTradeType('OOB_ORB_LONG') && !isExpiryTradeType('GOLD_MONTH_LONG') && !isExpiryTradeType(null) && !isExpiryTradeType('EXPIRY_OTHER_LONG'));
  assert.deepEqual(TYPES.map((k) => instrumentForSetupType(k).dollarsPerPoint), [INSTRUMENTS.MNQ.dollarsPerPoint, INSTRUMENTS.MES.dollarsPerPoint, INSTRUMENTS.MNQ.dollarsPerPoint, INSTRUMENTS.MES.dollarsPerPoint]);
  assert.deepEqual(TYPES.map((k) => tickFor(rootOfSetupType(k))), [0.25, 0.25, 0.25, 0.25]);
  await withEnv('DTC_SYMBOL_YEAR_DIGITS', '2', () => assert.deepEqual(TYPES.map((k) => contractSymbolForSetupType(k, '2026-12-15').orderSymbol), ['MNQH27.CME', 'MESH27.CME', 'MNQH27.CME', 'MESH27.CME']));
  await withEnv('DTC_SYMBOL_YEAR_DIGITS', '1', () => assert.deepEqual(TYPES.map((k) => contractSymbolForSetupType(k, '2026-12-15').orderSymbol), ['MNQH7.CME', 'MESH7.CME', 'MNQH7.CME', 'MESH7.CME']));
  // every other type is untouched
  assert.equal(rootOfSetupType('OOB_ORB_MES_LONG'), 'MES'); assert.equal(rootOfSetupType('OOB_ORB_LONG'), 'MNQ'); assert.equal(rootOfSetupType('VOL_CONTROL_CLOSE_MES_SHORT'), 'MES'); assert.equal(rootOfSetupType('GOLD_MONTH_LONG'), 'MGC'); assert.equal(rootOfSetupType('PD_VAH_FADE_SHORT'), 'MNQ');
  assert.equal(getBetClass('EXPIRY_WEEK_AM_LONG'), getBetClass('OOB_ORB_LONG'), 'service-written types share the UNCLASSIFIED bet class');
});

await t('buildInsert geometry for all four types: long stop below / short stop above, placeholder target on the correct side, resolveDirection agrees, label fits VARCHAR(100), params in order', () => {
  for (const k of TYPES) {
    const e = EVENTS[k], b = buildInsert(e), dir = e.dir;
    assert.equal(b.setupType, k);
    assert.ok(dir === 1 ? (b.stop < b.entry && b.t1 > b.entry) : (b.stop > b.entry && b.t1 < b.entry), `${k}: stop on the losing side, placeholder target on the winning side`);
    assert.equal(b.t1, e.px_ref + dir * T1_PLACEHOLDER_DIST); assert.equal(b.entry, e.px_ref); assert.equal(b.stop, e.stop_px);
    assert.equal(resolveDirection({ setup_type: k, stop_level: b.stop, t1_level: b.t1 }), dir === 1 ? 'LONG' : 'SHORT');
    assert.deepEqual(b.params.slice(0, 8), [e.trade_date, k, e.fired_at, e.expires_at, e.px_ref, e.stop_px, b.t1, T1_LABELS[k]]);
    assert.deepEqual(b.params.slice(8, 12), [null, null, null, null], 'the four NQ fire-tag columns are NULL');
    assert.equal(b.params[12], getBetClass(k)); assert.ok(String(b.params[12]).length <= 24);
    assert.ok(T1_LABELS[k].length <= 100, `${k}: t1_label ${T1_LABELS[k].length} chars (column is VARCHAR(100))`);
    assert.match(b.sql, /entry_zone_low, entry_zone_high, stop_level, t1_level/); assert.match(b.sql, /\$5,\$5,\$6,\$7,\$8,\$5,NULL,/);
    // the stop distance is what protection re-measures from the fill
    assert.equal(Math.abs(b.entry - b.stop), e.stop_dist);
  }
  assert.match(T1_LABELS.EXPIRY_WEEK_AM_LONG, /^EXPIRY WEEK AM LONG: confirmed 10:00 entry, out 11:30, /); assert.match(T1_LABELS.EXPIRY_FRIDAY_MES_SHORT, /out 16:00/);
  // wrong geometry / wrong direction for the name / unknown type / missing prices: no insert
  for (const bad of [{ ...nqLong, stop_px: 27600 }, { ...nqShort, stop_px: 27000 }, { ...nqLong, dir: -1 }, { ...nqShort, dir: 1 }, { ...nqLong, setup_type: 'EXPIRY_OTHER_LONG' }, { ...nqLong, px_ref: null }, { ...nqLong, stop_px: null }, { ...nqLong, dir: 0 }]) assert.equal(buildInsert(bad), null);
});

await t('guardShadowSql accepts the insert shape for every type (twin keeps exactly one pair, ACTIVE -> SHADOW + GUARD reason) and refuses a mangled one; linkedInsertSql puts the row and the event link in ONE statement', () => {
  for (const k of TYPES) {
    const b = buildInsert(EVENTS[k]);
    const sh = guardShadowSql(b.sql, 'SKIPPED_BUSY');
    assert.ok(sh && sh.includes("'ACTIVE','SHADOW'") && sh.includes(",$5,'GUARD_SKIPPED_BUSY',") && !sh.includes("'ACTIVE','ACTIVE'"), k);
    assert.equal(guardShadowSql(b.sql.replace(',$5,NULL,', ',$5,$5,'), 'X'), null); assert.equal(guardShadowSql(b.sql, 'bad state'), null);
    const nP = b.params.length, w = linkedInsertSql(b.sql, nP), w2 = linkedInsertSql(sh, nP);
    assert.match(w, /^WITH ins AS \(\s*INSERT INTO active_setups/); assert.ok(w.includes(`WHERE id = $${nP + 1} AND link_status IS NULL`) && w.includes(`THEN $${nP + 2}::varchar`) && w.includes('RETURNING setup_id, link_status'));
    assert.ok(w2.includes("'ACTIVE','SHADOW'") && w2.includes('UPDATE expiry_week_events'));
  }
});

await t('decideEntry ladder: order is fixed, every rung fires alone and the earlier rung wins when two apply', () => {
  assert.deepEqual(decideEntry(nqLong, okCtx, ON), { action: 'INSERT' });
  for (const k of TYPES) assert.deepEqual(decideEntry(EVENTS[k], okCtx, ON), { action: 'INSERT' }, k);
  const st = (e, c, cfg = ON) => decideEntry(e, { ...okCtx, ...c }, cfg).state;
  assert.equal(st(nqLong, { off: true }), 'SKIPPED_DISABLED', 'self-paused');
  assert.equal(st(nqLong, {}, EXPIRY_WEEK_ORDERS), 'SKIPPED_DISABLED', 'the shipped config: every seat off');
  assert.equal(st(nqLong, { sim: false }), 'SKIPPED_NOT_SIM');
  assert.equal(st({ ...nqLong, age_sec: 61 }, {}), 'SKIPPED_LATE'); assert.equal(st({ ...nqLong, age_sec: 60 }, {}), undefined); assert.equal(st({ ...nqLong, age_sec: null }, {}), 'SKIPPED_LATE');
  assert.equal(st(nqLong, { earlyClose: true }), 'SKIPPED_EARLY_CLOSE');
  assert.equal(st(nqLong, { armed: false }), 'SKIPPED_DISARMED');
  assert.equal(st(nqLong, { busyRow: true }), 'SKIPPED_BUSY'); assert.equal(st(nqLong, { busyBroker: true }), 'SKIPPED_BUSY');
  assert.equal(st(nqLong, { rosterLogOnly: true }), SIM1_TRADE_ROSTER.reason);
  // SKIPPED_STOP_CAP sits between DISARMED and BUSY
  const capped = seatsOn({ EXPIRY_WEEK_AM_LONG: { maxStopUsd: 100 } });
  assert.equal(st(nqLong, {}, capped), 'SKIPPED_STOP_CAP'); assert.equal(st(nqLong, { busyRow: true }, capped), 'SKIPPED_STOP_CAP', 'cap beats busy'); assert.equal(st(nqLong, { armed: false }, capped), 'SKIPPED_DISARMED', 'disarmed beats cap');
  // precedence: each rung beats every rung below it
  const all = { off: true, sim: false, armed: false, earlyClose: true, busyRow: true, busyBroker: true, rosterLogOnly: true };
  const order = [['off', 'SKIPPED_DISABLED'], ['sim', 'SKIPPED_NOT_SIM'], ['late', 'SKIPPED_LATE'], ['earlyClose', 'SKIPPED_EARLY_CLOSE'], ['armed', 'SKIPPED_DISARMED'], ['cap', 'SKIPPED_STOP_CAP'], ['busy', 'SKIPPED_BUSY'], ['rosterLogOnly', SIM1_TRADE_ROSTER.reason]];
  const clear = { off: { off: false }, sim: { sim: true }, late: {}, earlyClose: { earlyClose: false }, armed: { armed: true }, cap: {}, busy: { busyRow: false, busyBroker: false }, rosterLogOnly: { rosterLogOnly: false } };
  let c = { ...all }, e = { ...nqLong, age_sec: 500 }, cfg = capped;
  for (const [k, want] of order) { assert.equal(decideEntry(e, c, cfg).state, want, `rung ${k}`); c = { ...c, ...clear[k] }; if (k === 'late') e = { ...nqLong, age_sec: 10 }; if (k === 'cap') cfg = ON; }
  assert.deepEqual(decideEntry(e, c, cfg), { action: 'INSERT' });
  // a non-OK event never trades; the state is recorded as-is (NO_TRIGGER is normal)
  for (const s of ['NO_TRIGGER', 'STALE', 'NO_SCID', 'NO_SESSION', 'ADR_STALE']) assert.deepEqual(decideEntry({ ...nqLong, state: s, action: 'FLAT' }, okCtx, ON), { action: 'NONE', state: s });
  assert.equal(decideEntry({ ...nqLong, stop_px: 28000 }, okCtx, ON).state, 'SKIPPED_GEOMETRY');
});

await t('per-seat enable: an ES seat off while the NQ seat is on gives SKIPPED_DISABLED for ES only, and the reverse', () => {
  const nqOnly = seatsOn({ EXPIRY_WEEK_AM_MES_LONG: { enabled: false }, EXPIRY_FRIDAY_MES_SHORT: { enabled: false } });
  assert.deepEqual(decideEntry(nqLong, okCtx, nqOnly), { action: 'INSERT' }); assert.equal(decideEntry(esLong, okCtx, nqOnly).state, 'SKIPPED_DISABLED');
  assert.deepEqual(decideEntry(nqShort, okCtx, nqOnly), { action: 'INSERT' }); assert.equal(decideEntry(esShort, okCtx, nqOnly).state, 'SKIPPED_DISABLED');
  const esOnly = seatsOn({ EXPIRY_WEEK_AM_LONG: { enabled: false }, EXPIRY_FRIDAY_SHORT: { enabled: false } });
  assert.equal(decideEntry(nqLong, okCtx, esOnly).state, 'SKIPPED_DISABLED'); assert.deepEqual(decideEntry(esLong, okCtx, esOnly), { action: 'INSERT' });
  assert.equal(seatEnabled('EXPIRY_WEEK_AM_LONG', nqOnly), true); assert.equal(seatEnabled('EXPIRY_WEEK_AM_MES_LONG', nqOnly), false); assert.equal(seatEnabled('NOPE', nqOnly), false);
  // the AM long and the Friday short are separate seats of one root
  const amOnly = seatsOn({ EXPIRY_FRIDAY_SHORT: { enabled: false } });
  assert.deepEqual(decideEntry(nqLong, okCtx, amOnly), { action: 'INSERT' }); assert.equal(decideEntry(nqShort, okCtx, amOnly).state, 'SKIPPED_DISABLED');
});

await t('SKIPPED_STOP_CAP only when maxStopUsd is a number; dollars per point from instruments.js (MNQ $2, MES $5), never a literal', () => {
  assert.equal(stopUsdOf(nqLong), 222.5 * INSTRUMENTS.MNQ.dollarsPerPoint); assert.equal(stopUsdOf(esLong), 80 * INSTRUMENTS.MES.dollarsPerPoint); assert.equal(stopUsdOf(nqShort), 444.75 * INSTRUMENTS.MNQ.dollarsPerPoint);
  assert.equal(stopUsdOf({ ...nqLong, stop_dist: null }), 222.5 * INSTRUMENTS.MNQ.dollarsPerPoint, 'falls back to |px_ref - stop_px|');
  assert.equal(stopUsdOf({ ...nqLong, stop_dist: null, stop_px: null, px_ref: null }), null);
  for (const k of TYPES) assert.deepEqual(decideEntry(EVENTS[k], okCtx, ON), { action: 'INSERT' }, `${k}: no cap, no skip (null means no cap)`);
  for (const [cap, wantNq, wantEs] of [[445, 'INSERT', 'INSERT'], [444.99, 'SKIPPED_STOP_CAP', 'INSERT'], [400, 'SKIPPED_STOP_CAP', 'INSERT'], [399.99, 'SKIPPED_STOP_CAP', 'SKIPPED_STOP_CAP'], [200, 'SKIPPED_STOP_CAP', 'SKIPPED_STOP_CAP']]) {
    const cfg = seatsOn({ EXPIRY_WEEK_AM_LONG: { maxStopUsd: cap }, EXPIRY_WEEK_AM_MES_LONG: { maxStopUsd: cap } });
    const a = decideEntry(nqLong, okCtx, cfg), b = decideEntry(esLong, okCtx, cfg);
    assert.equal(a.action === 'INSERT' ? 'INSERT' : a.state, wantNq, `cap ${cap} NQ ($445 stop)`); assert.equal(b.action === 'INSERT' ? 'INSERT' : b.state, wantEs, `cap ${cap} ES ($400 stop)`);
  }
});

await t('resolveStopPrice for each type: the stop is the planned distance FROM THE FILL, not from px_ref (a long MNQ filled 280 pts above px_ref gets its stop 222.5 below the FILL)', () => {
  const longNq = resolveStopPrice({ entrySide: 'BUY', stopLevel: nqLong.stop_px, entryLevel: nqLong.px_ref, fillPx: 27500 + 280, setupType: 'EXPIRY_WEEK_AM_LONG' });
  assert.equal(longNq.stopPrice, 27780 - 222.5); assert.equal(longNq.dist, 222.5); assert.ok(longNq.stopPrice > nqLong.px_ref, 'a stop off px_ref (27277.5) would be ~500 pts away from the fill');
  const longEs = resolveStopPrice({ entrySide: 'BUY', stopLevel: esLong.stop_px, entryLevel: esLong.px_ref, fillPx: 7060.25, setupType: 'EXPIRY_WEEK_AM_MES_LONG' });
  assert.equal(longEs.stopPrice, 7060.25 - 80);
  const shortNq = resolveStopPrice({ entrySide: 'SELL', stopLevel: nqShort.stop_px, entryLevel: nqShort.px_ref, fillPx: 27500 - 280, setupType: 'EXPIRY_FRIDAY_SHORT' });
  assert.equal(shortNq.stopPrice, 27220 + 444.75);
  const shortEs = resolveStopPrice({ entrySide: 'SELL', stopLevel: esShort.stop_px, entryLevel: esShort.px_ref, fillPx: 6940.5, setupType: 'EXPIRY_FRIDAY_MES_SHORT' });
  assert.equal(shortEs.stopPrice, 6940.5 + 80);
  for (const r of [longNq, longEs, shortNq, shortEs]) assert.equal(Math.round(r.stopPrice / 0.25) * 0.25, r.stopPrice, 'on the 0.25 grid');
  // a fill that lands on a half tick off the grid is rounded onto the grid, never sent off-grid
  assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 27277.5, entryLevel: 27500, fillPx: 27500.1, setupType: 'EXPIRY_WEEK_AM_LONG' }).stopPrice % 0.25, 0);
  // fail closed until the fill price is known
  for (const k of TYPES) assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 1, entryLevel: 2, fillPx: null, setupType: k }).awaitingFillPrice, true);
  // every other type is untouched: the MNQ branch keeps its old behaviour (stop stays at stop_level unless inverted), OOB_ORB_MES keeps the MES branch
  assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 27277.5, entryLevel: 27500, fillPx: 27780, setupType: 'OOB_ORB_LONG' }).stopPrice, 27277.5);
  assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 6920, entryLevel: 7000, fillPx: 7060.25, setupType: 'OOB_ORB_MES_LONG' }).stopPrice, 7060.25 - 80);
});

await t('wiring predicates: switch-exempt, sim-only exemption, roster seats (trial, since 2026-12-14, row 487), market entry, collar exemption, no mark-to-market off NQ, outside the step-down family and the prop cushion', async () => {
  for (const k of TYPES) {
    assert.equal(isSim1SwitchExempt(k), true, k);
    await withEnv('DTC_AUTO_REARM_SAFE', 'false', () => assert.equal(isAmtTellSimExempt(k), false, `${k}: no exemption off a simulated profile`));
    await withEnv('DTC_AUTO_REARM_SAFE', 'true', () => assert.equal(isAmtTellSimExempt(k), true, k));
    assert.equal(isSim1RosterLogOnly(k), false, `${k} is on the roster`);
    const m = SIM1_TRADE_ROSTER.types.get(k); assert.equal(m.trial, true); assert.equal(m.since, '2026-12-14'); assert.equal(m.row, 487); assert.match(m.why, /row 485 K1A \/ K1B confirmed entries/);
    assert.equal(wantsMarketEntry({ setup_type: k }), true, k); assert.equal(isCollarExempt(k), true, k);
    assert.ok(DESIGNED_TIMEOUT_EXIT_PREFIXES.some((p) => k.startsWith(p)), `${k}: designed timeout exit`);
    assert.ok(!MARKET_MECHANICS_PREFIXES.some((p) => k.startsWith(p)), `${k}: never evaluated by the nightly step-down`);
    assert.equal(isPropPortfolioSetup(k), false, `${k}: not cushion-sized (always qty 1)`);
    assert.equal(markToMarketPnl({ setup_type: k, entry_zone_low: 27500, stop_level: 27277.5, t1_level: 28500 }, 26000), null, `${k}: never marked to the NQ close`);
  }
  assert.equal(SIM1_TRADE_ROSTER.types.get('EXPIRY_WEEK_AM_LONG').name, 'Expiry week morning long (MNQ)'); assert.equal(SIM1_TRADE_ROSTER.types.get('EXPIRY_WEEK_AM_MES_LONG').name, 'Expiry week morning long (MES)');
  assert.equal(SIM1_TRADE_ROSTER.types.get('EXPIRY_FRIDAY_SHORT').name, 'Expiry Friday short (MNQ)'); assert.equal(SIM1_TRADE_ROSTER.types.get('EXPIRY_FRIDAY_MES_SHORT').name, 'Expiry Friday short (MES)');
  assert.notEqual(markToMarketPnl({ setup_type: 'PD_VAH_FADE_SHORT', entry_zone_low: 26100, stop_level: 26200, t1_level: 26000 }, 26050), null, 'other types still mark to market');
});

await t('shouldStartReader / maybeStartReaders: weekdays only, 10:00:00-10:00:40 ET, once per ET date and root, not on a short session, not off a simulated profile, not when the row is already there; a root with no seat on only while scanWhenDisabled', async () => {
  const clk = (h, m, s, date = '2026-12-15', dow = 2) => ({ date, dow, sec: h * 3600 + m * 60 + s });
  const base = { root: 'NQ', startedDate: null, hasEvent: false, shortSession: false, sim: true };
  assert.equal(shouldStartReader({ ...base, clock: clk(10, 0, 0) }), true); assert.equal(shouldStartReader({ ...base, clock: clk(10, 0, 40) }), true);
  assert.equal(shouldStartReader({ ...base, clock: clk(9, 59, 59) }), false); assert.equal(shouldStartReader({ ...base, clock: clk(10, 0, 41) }), false);
  assert.equal(shouldStartReader({ ...base, clock: clk(10, 0, 5, '2026-12-19', 6) }), false); assert.equal(shouldStartReader({ ...base, clock: clk(10, 0, 5, '2026-12-20', 0) }), false);
  assert.equal(shouldStartReader({ ...base, clock: clk(10, 0, 5), startedDate: '2026-12-15' }), false); assert.equal(shouldStartReader({ ...base, clock: clk(10, 0, 5), startedDate: '2026-12-14' }), true);
  assert.equal(shouldStartReader({ ...base, clock: clk(10, 0, 5), hasEvent: true }), false); assert.equal(shouldStartReader({ ...base, clock: clk(10, 0, 5), shortSession: true }), false); assert.equal(shouldStartReader({ ...base, clock: clk(10, 0, 5), sim: false }), false);
  const noScan = { ...EXPIRY_WEEK_ORDERS, seats: Object.fromEntries(Object.entries(EXPIRY_WEEK_ORDERS.seats).map(([k, v]) => [k, { ...v, enabled: false }])), scanWhenDisabled: false };   // every seat off explicitly (two ship on since 2026-12-13)
  assert.equal(shouldStartReader({ ...base, clock: clk(10, 0, 5) }, noScan), false, 'no seat on and no rehearsal: no reader');
  assert.equal(shouldStartReader({ ...base, clock: clk(10, 0, 5) }, seatsOn({}) ), true);
  assert.equal(shouldStartReader({ ...base, root: 'ES', clock: clk(10, 0, 5) }, { ...seatsOn({ EXPIRY_WEEK_AM_MES_LONG: { enabled: false }, EXPIRY_FRIDAY_MES_SHORT: { enabled: false } }), scanWhenDisabled: false }), false, 'ES seats off, NQ on: only NQ starts');
  // maybeStartReaders with the python and the DB mocked: both roots start once at 10:00:00, never again that day, nothing on a Saturday or outside the window or with a row present
  const calls = [], rowsFor = new Set();
  const q = async (_sql, [root]) => ({ rows: rowsFor.has(root) ? [{ one: 1 }] : [] });
  const readerFn = async (root, o) => { calls.push([root, o.timeoutMs]); return { state: 'NOT_EXPIRY_DAY', root }; };
  const run = (now, extra = {}) => maybeStartReaders(now, { q, readerFn, simFn: () => true, shortFn: () => false, awaitReaders: true, ...extra });
  assert.deepEqual(await run(et(2026, 12, 19, 10, 0, 1)), [], 'Saturday'); assert.deepEqual(await run(et(2026, 12, 15, 9, 59, 59)), []); assert.deepEqual(await run(et(2026, 12, 15, 10, 1, 0)), []);
  assert.deepEqual(await run(et(2026, 12, 15, 10, 0, 1)), ['NQ', 'ES']); assert.deepEqual(calls, [['NQ', 90000], ['ES', 90000]]);
  assert.deepEqual(await run(et(2026, 12, 15, 10, 0, 3)), [], 'once per ET date and root');
  rowsFor.add('NQ'); assert.deepEqual(await run(et(2026, 12, 16, 10, 0, 1)), ['ES'], 'the NQ row is already in expiry_week_events');
  assert.deepEqual(await run(et(2026, 12, 17, 10, 0, 1), { simFn: () => false }), [], 'not a simulated profile'); assert.deepEqual(await run(et(2026, 12, 17, 10, 0, 2), { shortFn: () => true }), [], 'short session');
  assert.deepEqual(readerArgs('ES').slice(-4), ['fire', '--root', 'ES', '--write']); assert.equal(readerArgs('NQ')[0], '1500'); assert.deepEqual(readerArgs('NQ').slice(1, 5), ['timeout', '-k', '5', '82']);
  assert.ok(readerArgs('NQ').some((a) => a.endsWith('scripts/mining/expiry_week_live.py')) && readerArgs('NQ').some((a) => a.endsWith('scratch/.venv/bin/python')));
});

await t('startup guard predicate: anything but off counts as SIERRA_USE_OCO_BRACKET on; with it off the guard returns false and raises nothing', async () => {
  assert.equal(await guardOcoBracket({ SIERRA_USE_OCO_BRACKET: 'false' }), false); assert.equal(await guardOcoBracket({}), false); assert.equal(await guardOcoBracket({ SIERRA_USE_OCO_BRACKET: '0' }), false);
  assert.equal(getExpiryWeekOrdersStatus().selfPaused, null);
});

await t('every new export is a real function / value (cv-095)', () => {
  for (const f of [buildInsert, decideEntry, linkedInsertSql, seatEnabled, stopUsdOf, shouldStartReader, readerArgs, maybeStartReaders, considerEntries, syncExits, startReader, guardOcoBracket, getExpiryWeekOrdersStatus,
    startExpiryWeekOrders, stopExpiryWeekOrders, runExpiryWeekOrdersOnce, requestImmediateSweep, isExpiryTradeType, isExpiryMesType]) assert.equal(typeof f, 'function');
  assert.equal(typeof EXPIRY_WEEK_ORDERS, 'object'); assert.equal(T1_PLACEHOLDER_DIST, 1000);
});

console.log(`\nALL EXPIRY WEEK ORDER TESTS PASSED (${n} checks)`);
process.exit(0);
