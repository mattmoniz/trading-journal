#!/usr/bin/env node
// Safety net for NOISE_BAND_LONG / NOISE_BAND_SHORT on Sim1 (server/services/noiseBandOrders.js, registers rows 500 / 505, design docs/NOISE_BAND_SIM1_DESIGN_20261213.md).
// PURE: no DB write, no python, no broker (the one DB-free fake `q` below scripts the SQL answers). The DB-backed scenarios (stop from the fill, rule exit, reversal, stop-out count, daily cap, Q4 unfilled
// entry, one-working-stop invariant) live in the order-path harness (scratch schema `harness`, scripts/test_order_path_harness.mjs, scenarios named NOISE_BAND).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import * as NB from '../server/services/noiseBandOrders.js';
import {
  NOISE_BAND_ORDERS, T1_LABELS, T1_PLACEHOLDER_DIST, RULE_EXIT_METHOD, buildInsert, buildEvent, decideEntry, decisionOf, linkedInsertSql, stopDistanceOf, shouldStartReader, currentCheck, checkMinutes, hhmm, readerArgs,
  considerEntries, getNoiseBandOrdersStatus,
} from '../server/services/noiseBandOrders.js';
import { guardShadowSql } from '../server/services/strategyOrderCore.js';
import { contractSymbolForSetupType } from '../server/services/sierraChart/contractSymbol.js';
import { resolveStopPrice } from '../server/services/sierraChart/protection.js';
import { wantsMarketEntry, isCollarExempt } from '../server/services/sierraChart/orderSweep.js';
import { isSim1SwitchExempt } from '../server/services/sierraChart/sim1SwitchGate.js';
import { isPropPortfolioSetup } from '../server/services/sierraChart/propCushionSizing.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from '../server/services/setupEligibility.js';
import { INSTRUMENTS, instrumentForSetupType, tickFor } from '../server/config/instruments.js';
import { rootOfSetupType, isMesSetupType, isNoiseBandType, isAmtTellSimExempt, resolveDirection, getBetClass, DESIGNED_TIMEOUT_EXIT_PREFIXES, MARKET_MECHANICS_PREFIXES } from '../server/config/setupTypes.js';
import { markToMarketPnl } from '../server/services/setupExpiry.js';
import { classifySimExitModel } from '../server/lib/simExitModel.js';

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
let n = 0;
const t = (name, fn) => Promise.resolve(fn()).then(() => { n++; console.log('  ok ', name); });
const TYPES = ['NOISE_BAND_LONG', 'NOISE_BAND_SHORT'];
const ON = { ...NOISE_BAND_ORDERS, enabled: true };   // the shipped config is OFF; the ladder reads the flag from the cfg it is handed
const okCtx = { off: false, sim: true, armed: true, earlyClose: false, stopOuts: 0, notFlat: false, busy: false, rosterLogOnly: false };
const ev = (o) => ({ id: 1, trade_date: '2026-12-15', fired_at: '2026-12-15 10:30:00', expires_at: '2026-12-15 16:00:00', state: 'OK', age_sec: 6, adr20: 624, px_ref: 27500, stop_dist: 156, dir: 1, ...o });
const nbLong = ev({}), nbShort = ev({ dir: -1, id: 2 });

await t('config: ON since 2026-12-14 (user) with scanWhenDisabled, stopAdrShare and dailyStopOutCap in the ONE config object (row 505 / prereg 11.5 and 11.7), sane clock, MNQ root, status shape', () => {
  assert.equal(NOISE_BAND_ORDERS.enabled, true); assert.equal(NOISE_BAND_ORDERS.scanWhenDisabled, true);   // switched on 2026-12-14 (user)
  assert.equal(NOISE_BAND_ORDERS.stopAdrShare, 0.25); assert.equal(NOISE_BAND_ORDERS.dailyStopOutCap, 2);
  assert.deepEqual([NOISE_BAND_ORDERS.pollMs, NOISE_BAND_ORDERS.readerTimeoutMs, NOISE_BAND_ORDERS.maxAgeSec, NOISE_BAND_ORDERS.immediateSweep, NOISE_BAND_ORDERS.root], [2000, 90000, 60, true, 'NQ']);
  const st = getNoiseBandOrdersStatus();
  assert.equal(st.configuredEnabled, true); assert.equal(st.enabled, true); assert.equal(st.stopAdrShare, NOISE_BAND_ORDERS.stopAdrShare); assert.equal(st.dailyStopOutCap, NOISE_BAND_ORDERS.dailyStopOutCap); assert.equal(st.selfPaused, null);
  assert.equal(RULE_EXIT_METHOD, 'RULE_EXIT');
  // no other literal for the two numbers: the service source never writes 0.25 or a cap number outside the config object
  const src = fs.readFileSync(path.join(REPO, 'server/services/noiseBandOrders.js'), 'utf8').split('\n').filter((l) => !/^\s*\/\//.test(l)).map((l) => l.replace(/\s\/\/.*$/, '')).join('\n');
  assert.equal((src.match(/stopAdrShare: 0\.25/g) || []).length, 1); assert.equal((src.match(/dailyStopOutCap: 2/g) || []).length, 1);
  assert.ok(!/\b0\.25\b/.test(src.replace(/stopAdrShare: 0\.25/, '')), 'no other 0.25 literal (the tick comes from instruments.js)');
});

await t('the 12 checks: 10:00 .. 15:30 on the half hour, 12 distinct fired_at (idx_as_unique_touch_instant), HH:MM:00 each, expires 16:00:00', () => {
  const cm = checkMinutes();
  assert.equal(cm.length, 12); assert.deepEqual([cm[0], cm[11]], [600, 930]); assert.deepEqual(cm.map(hhmm).slice(0, 3), ['10:00', '10:30', '11:00']); assert.equal(hhmm(cm[11]), '15:30');
  const fired = cm.map((m) => buildEvent({ date: '2026-12-15', checkMin: m, r: { status: 'OK', transition: 'enter', target_position: 1, seat_state: null, adr20: 600, price: 27500 }, seatState: null }).fired_at);
  assert.equal(new Set(fired).size, 12); for (const f of fired) assert.match(f, /^2026-12-15 \d\d:(00|30):00$/);
  assert.equal(buildEvent({ date: '2026-12-15', checkMin: 600, r: { status: 'OK' }, seatState: null }).expires_at, '2026-12-15 16:00:00');
});

await t('root / instrument / contract lookups: MNQ, $2 a point and the 0.25 tick from instruments.js, the same order symbol as OOB_ORB_LONG (MNQH27 for 2026-12-15)', () => {
  assert.deepEqual(TYPES.map(rootOfSetupType), ['MNQ', 'MNQ']); assert.deepEqual(TYPES.map(isMesSetupType), [false, false]); assert.ok(TYPES.every(isNoiseBandType));
  assert.ok(!isNoiseBandType('OOB_ORB_LONG') && !isNoiseBandType(null) && !isNoiseBandType('NOISE_LONG') && !isNoiseBandType('EXPIRY_FRIDAY_SHORT'));
  assert.deepEqual(TYPES.map((k) => instrumentForSetupType(k).dollarsPerPoint), [INSTRUMENTS.MNQ.dollarsPerPoint, INSTRUMENTS.MNQ.dollarsPerPoint]); assert.equal(tickFor('MNQ'), 0.25);
  for (const k of TYPES) assert.equal(contractSymbolForSetupType(k, '2026-12-15').orderSymbol, contractSymbolForSetupType('OOB_ORB_LONG', '2026-12-15').orderSymbol);
  assert.equal(getBetClass('NOISE_BAND_LONG'), getBetClass('OOB_ORB_LONG')); assert.equal(rootOfSetupType('OOB_ORB_LONG'), 'MNQ'); assert.equal(rootOfSetupType('EXPIRY_WEEK_AM_MES_LONG'), 'MES'); assert.equal(rootOfSetupType('GOLD_MONTH_LONG'), 'MGC');
});

await t('stop distance = stopAdrShare x the reader adr20, on the 0.25 tick, never below one tick; a bad adr20 (non-finite, zero, negative, empty, missing) fails closed (null)', () => {
  const share = NOISE_BAND_ORDERS.stopAdrShare;
  // hand-computed: 624 -> 156; 889.6 -> 222.4 -> 222.5 (nearest tick); 1000 -> 250; 453.37 -> 113.3425 -> 113.25; 701.1 -> 175.275 -> 175.25; 0.4 -> 0.1 -> one tick
  for (const [adr, want] of [[624, 156], [889.6, 222.5], [1000, 250], [453.37, 113.25], [701.1, 175.25], [1333.33, 333.25], [0.4, 0.25], [100, 25]]) assert.equal(stopDistanceOf(adr), want, `adr20 ${adr}`);
  for (const [adr, want] of [[624, 156], [889.6, 222.5], [453.37, 113.25]]) assert.equal(Math.round(share * adr / 0.25) * 0.25, want);
  for (const bad of [null, undefined, NaN, Infinity, -Infinity, 0, -5, '', 'abc']) assert.equal(stopDistanceOf(bad), null, `bad adr20 ${String(bad)}`);
  assert.equal(stopDistanceOf('624'), 156, 'a numeric string is read as the number (the reader writes JSON numbers; the DB returns floats)');
  assert.equal(stopDistanceOf(800, { stopAdrShare: 0.5 }), 400, 'the share comes from the cfg it is handed');
  for (const adr of [624, 889.6, 453.37, 1000]) { const d = stopDistanceOf(adr); assert.equal(Math.round(d / 0.25) * 0.25, d, `${adr}: on the grid`); }
});

await t('buildInsert geometry: long stop below / short stop above by exactly stop_dist, placeholder target on the correct side (>= 1000 pts so the simulators class it PLACEHOLDER_TARGET), resolveDirection agrees, label fits VARCHAR(100), NULL fire tags', () => {
  for (const [k, e] of [['NOISE_BAND_LONG', nbLong], ['NOISE_BAND_SHORT', nbShort]]) {
    const b = buildInsert(e), dir = e.dir;
    assert.equal(b.setupType, k); assert.ok(dir === 1 ? (b.stop < b.entry && b.t1 > b.entry) : (b.stop > b.entry && b.t1 < b.entry), k);
    assert.equal(Math.abs(b.entry - b.stop), e.stop_dist, 'the stored distance is what protection re-measures from the fill'); assert.equal(b.entry, e.px_ref); assert.equal(b.t1, e.px_ref + dir * T1_PLACEHOLDER_DIST);
    assert.equal(resolveDirection({ setup_type: k, stop_level: b.stop, t1_level: b.t1 }), dir === 1 ? 'LONG' : 'SHORT');
    assert.deepEqual(b.params.slice(0, 8), [e.trade_date, k, e.fired_at, e.expires_at, e.px_ref, b.stop, b.t1, T1_LABELS[k]]); assert.deepEqual(b.params.slice(8, 12), [null, null, null, null]);
    assert.equal(b.params[12], getBetClass(k)); assert.ok(T1_LABELS[k].length <= 100, `${k} label ${T1_LABELS[k].length}`); assert.match(b.sql, /\$5,\$5,\$6,\$7,\$8,\$5,NULL,/);
    assert.equal(classifySimExitModel({ setup_type: k, price_at_detection: b.entry, entry_zone_low: b.entry, entry_zone_high: b.entry, t1_level: b.t1, stop_level: b.stop }), 'PLACEHOLDER_TARGET');
  }
  for (const bad of [{ ...nbLong, stop_dist: 0 }, { ...nbLong, stop_dist: -3 }, { ...nbLong, stop_dist: null }, { ...nbLong, dir: 0 }, { ...nbLong, dir: 2 }, { ...nbLong, px_ref: null }, { ...nbLong, px_ref: 0 }, { ...nbLong, px_ref: 100, stop_dist: 150 }]) assert.equal(buildInsert(bad), null);
});

await t('stop geometry from the FILL for several adr20 values: the stored distance is kept and re-measured from the fill on the 0.25 grid (fill 280 away from px_ref: the expiring-contract case), long below / short above', () => {
  for (const adr of [624, 889.6, 453.37, 1000, 1333.33]) {
    const dist = stopDistanceOf(adr);
    for (const [e, side, fillPx] of [[ev({ adr20: adr, stop_dist: dist }), 'BUY', 27780.25], [ev({ adr20: adr, stop_dist: dist, dir: -1 }), 'SELL', 27219.75], [ev({ adr20: adr, stop_dist: dist }), 'BUY', 27500]]) {
      const b = buildInsert(e), r = resolveStopPrice({ entrySide: side, stopLevel: b.stop, entryLevel: b.entry, fillPx, setupType: b.setupType });
      assert.equal(r.dist, dist, `adr20 ${adr}: distance kept`); assert.equal(r.stopPrice, side === 'BUY' ? fillPx - dist : fillPx + dist, `adr20 ${adr} ${side}`);
      assert.equal(Math.round(r.stopPrice / 0.25) * 0.25, r.stopPrice, 'on the grid'); assert.ok(side === 'BUY' ? r.stopPrice < fillPx : r.stopPrice > fillPx);
    }
  }
  // an off-grid fill is rounded onto the grid; the stop is never sent off-grid; no fill price yet = fail closed
  assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 27344, entryLevel: 27500, fillPx: 27500.1, setupType: 'NOISE_BAND_LONG' }).stopPrice % 0.25, 0);
  for (const k of TYPES) assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 1, entryLevel: 2, fillPx: null, setupType: k }).awaitingFillPrice, true);
  assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 27277.5, entryLevel: 27500, fillPx: 27780, setupType: 'OOB_ORB_LONG' }).stopPrice, 27277.5, 'OOB_ORB_ keeps its old behaviour');
});

await t('VARCHAR widths (cv-071): every string the service writes fits its column', () => {
  const widths = { resolution_method: 20, resolution: 20, status: 10, suppression_reason_is_text: Infinity, setup_type: 30, t1_label: 100, link_status: 24, state: 24, transition: 12, seat_state: 8, at_time: 5, contract: 16, alarm_kind: 30, gate_name: 30 };
  for (const m of [RULE_EXIT_METHOD, 'TIMEOUT_EXIT', 'PRIMARY_UNFILLED', 'NO_NB_FEED', 'NO_PRICE_DATA', 'PRICE_CLEAN']) assert.ok(m.length <= widths.resolution_method, m);
  for (const r of ['TIME_EXPIRED', 'NOT_FILLED', 'STOP_HIT']) assert.ok(r.length <= widths.resolution, r);
  for (const s of ['RESOLVED', 'EXPIRED', 'ACTIVE', 'SHADOW']) assert.ok(s.length <= widths.status, s);
  for (const k of TYPES) { assert.ok(k.length <= widths.setup_type); assert.ok(T1_LABELS[k].length <= widths.t1_label); }
  const states = ['OK', 'HOLD', 'EXITED', 'EXIT_NO_ROW', 'AWAIT_FLAT', 'LINKED', 'SKIPPED_DUP', 'READER_ERROR', 'BAD_ADR20', 'SEAT_NOT_FLAT', 'SEAT_STATE_AMBIGUOUS', 'SKIPPED_GEOMETRY', 'SKIPPED_DISABLED', 'SKIPPED_NOT_SIM', 'SKIPPED_LATE',
    'SKIPPED_EARLY_CLOSE', 'SKIPPED_DISARMED', 'SKIPPED_DAILY_CAP', 'SKIPPED_NOT_FLAT', 'SKIPPED_BUSY', SIM1_TRADE_ROSTER.reason, 'NOT_TRADING_DAY', 'SHORT_SESSION', 'CALENDAR_UNAVAILABLE', 'BANDS_STALE', 'OPEN_MISSING', 'NO_BAND', 'NO_SCID', 'STALE', 'TOO_EARLY', 'BAD_AT', 'BAD_STATE'];
  for (const s of states) { assert.ok(s.length <= widths.state, `${s} (${s.length}) fits VARCHAR(24)`); assert.ok(`NB_${s}`.length <= widths.alarm_kind, `alarm NB_${s}`); }
  for (const tr of ['enter', 'exit', 'reverse']) assert.ok(tr.length <= widths.transition); for (const s of ['flat', 'long', 'short']) assert.ok(s.length <= widths.seat_state);
  // the event row built from a real-looking reading has every string within its column
  const e = buildEvent({ date: '2026-12-15', checkMin: 930, r: { status: 'OK', contract: 'NQZ26-AAAAAAAAAAAAAAAAAAAAAA', prior_contract: 'NQZ26', transition: 'enter', target_position: 1, adr20: 624, why: 'x'.repeat(900) }, seatState: 'flat' });
  assert.ok(e.contract.length <= widths.contract && e.at_time.length <= 5 && e.status_why.length <= 300 && e.seat_state.length <= 8);
});

await t('guardShadowSql accepts the insert shape (twin keeps one pair, ACTIVE -> SHADOW + GUARD reason) and refuses a mangled one; linkedInsertSql puts the row and the event link in ONE statement', () => {
  for (const e of [nbLong, nbShort]) {
    const b = buildInsert(e), sh = guardShadowSql(b.sql, 'SKIPPED_BUSY');
    assert.ok(sh && sh.includes("'ACTIVE','SHADOW'") && sh.includes(",$5,'GUARD_SKIPPED_BUSY',") && !sh.includes("'ACTIVE','ACTIVE'"));
    assert.equal(guardShadowSql(b.sql.replace(',$5,NULL,', ',$5,$5,'), 'X'), null); assert.equal(guardShadowSql(b.sql, 'bad state'), null);
    const nP = b.params.length, w = linkedInsertSql(b.sql, nP), w2 = linkedInsertSql(sh, nP);
    assert.match(w, /^WITH ins AS \(\s*INSERT INTO active_setups/); assert.ok(w.includes(`WHERE id = $${nP + 1} AND (link_status IS NULL OR link_status = 'AWAIT_FLAT')`) && w.includes(`THEN $${nP + 2}::varchar`) && w.includes('RETURNING setup_id, link_status'));
    assert.ok(w2.includes("'ACTIVE','SHADOW'") && w2.includes('UPDATE noise_band_events'));
  }
});

await t('decideEntry ladder: order is fixed, each rung fires alone with its twin state, the earlier rung wins when two apply', () => {
  assert.deepEqual(decideEntry(nbLong, okCtx, ON), { action: 'INSERT' }); assert.deepEqual(decideEntry(nbShort, okCtx, ON), { action: 'INSERT' });
  const st = (e, c, cfg = ON) => { const d = decideEntry(e, { ...okCtx, ...c }, cfg); return d.action === 'INSERT' ? 'INSERT' : d.state; };
  assert.equal(st(nbLong, {}, { ...NOISE_BAND_ORDERS, enabled: false }), 'SKIPPED_DISABLED', 'seat off -> every entry is a SKIPPED_DISABLED twin (the rehearsal)');
  assert.equal(st(nbLong, {}, NOISE_BAND_ORDERS), 'INSERT', 'the live config (ON since 2026-12-14, user) orders a clean entry');
  assert.equal(st(nbLong, { off: true }), 'SKIPPED_DISABLED', 'self-paused');
  assert.equal(st(nbLong, { sim: false }), 'SKIPPED_NOT_SIM');
  assert.equal(st({ ...nbLong, age_sec: 61 }, {}), 'SKIPPED_LATE'); assert.equal(st({ ...nbLong, age_sec: 60 }, {}), 'INSERT'); assert.equal(st({ ...nbLong, age_sec: null }, {}), 'SKIPPED_LATE');
  assert.equal(st(nbLong, { earlyClose: true }), 'SKIPPED_EARLY_CLOSE'); assert.equal(st(nbLong, { armed: false }), 'SKIPPED_DISARMED');
  // the daily cap: stop-outs 0 and 1 trade, the 2nd stop-out benches the rest of the session (the cap number comes from the config)
  const cap = ON.dailyStopOutCap;
  assert.equal(st(nbLong, { stopOuts: cap - 1 }), 'INSERT'); assert.equal(st(nbLong, { stopOuts: cap }), 'SKIPPED_DAILY_CAP'); assert.equal(st(nbLong, { stopOuts: cap + 3 }), 'SKIPPED_DAILY_CAP'); assert.equal(st(nbLong, { stopOuts: cap }, { ...ON, dailyStopOutCap: cap + 1 }), 'INSERT');
  assert.equal(st(nbLong, { notFlat: true }), 'SKIPPED_NOT_FLAT'); assert.equal(st({ ...nbLong, age_sec: 500 }, { notFlat: true }), 'SKIPPED_NOT_FLAT', 'a reversal leg that never saw the account go flat reports NOT_FLAT, not LATE');
  assert.equal(st(nbLong, { busy: true }), 'SKIPPED_BUSY'); assert.equal(st(nbLong, { rosterLogOnly: true }), SIM1_TRADE_ROSTER.reason);
  // precedence: each rung beats every rung below it (sequence A: no reversal; sequence B: a reversal leg, where NOT_FLAT sits before BUSY and replaces LATE)
  const walk = (steps, startCtx, startEv) => {
    let c = { ...startCtx }, e = { ...startEv };
    for (const [k, want, fix] of steps) { assert.equal(decideEntry(e, c, ON).state, want, `rung ${k}`); if (fix.ctx) c = { ...c, ...fix.ctx }; if (fix.ev) e = { ...e, ...fix.ev }; }
    assert.deepEqual(decideEntry(e, c, ON), { action: 'INSERT' });
  };
  walk([['off', 'SKIPPED_DISABLED', { ctx: { off: false } }], ['sim', 'SKIPPED_NOT_SIM', { ctx: { sim: true } }], ['late', 'SKIPPED_LATE', { ev: { age_sec: 10 } }], ['earlyClose', 'SKIPPED_EARLY_CLOSE', { ctx: { earlyClose: false } }],
    ['armed', 'SKIPPED_DISARMED', { ctx: { armed: true } }], ['cap', 'SKIPPED_DAILY_CAP', { ctx: { stopOuts: 0 } }], ['busy', 'SKIPPED_BUSY', { ctx: { busy: false } }], ['roster', SIM1_TRADE_ROSTER.reason, { ctx: { rosterLogOnly: false } }]],
  { off: true, sim: false, earlyClose: true, armed: false, stopOuts: cap, notFlat: false, busy: true, rosterLogOnly: true }, { ...nbLong, age_sec: 500 });
  walk([['off', 'SKIPPED_DISABLED', { ctx: { off: false } }], ['sim', 'SKIPPED_NOT_SIM', { ctx: { sim: true } }], ['earlyClose', 'SKIPPED_EARLY_CLOSE', { ctx: { earlyClose: false } }], ['armed', 'SKIPPED_DISARMED', { ctx: { armed: true } }],
    ['cap', 'SKIPPED_DAILY_CAP', { ctx: { stopOuts: 0 } }], ['notFlat', 'SKIPPED_NOT_FLAT', { ctx: { notFlat: false }, ev: { age_sec: 10 } }], ['busy', 'SKIPPED_BUSY', { ctx: { busy: false } }], ['roster', SIM1_TRADE_ROSTER.reason, { ctx: { rosterLogOnly: false } }]],
  { off: true, sim: false, earlyClose: true, armed: false, stopOuts: cap, notFlat: true, busy: true, rosterLogOnly: true }, { ...nbLong, age_sec: 500 });
  // every refusal has a GUARD twin: guardShadowSql builds one from the real insert for every ladder state
  for (const s of ['SKIPPED_DISABLED', 'SKIPPED_NOT_SIM', 'SKIPPED_LATE', 'SKIPPED_EARLY_CLOSE', 'SKIPPED_DISARMED', 'SKIPPED_DAILY_CAP', 'SKIPPED_NOT_FLAT', 'SKIPPED_BUSY', SIM1_TRADE_ROSTER.reason]) assert.ok(guardShadowSql(buildInsert(nbLong).sql, s)?.includes(`'GUARD_${s.replace(/^GUARD_/, '')}'`), s);
});

await t('fail closed: a reader status other than OK, or a bad adr20, never trades and writes no row (no twin): the state is recorded; there is NO range-guard and NO stat-book-ADR rung', () => {
  for (const s of ['STALE', 'NO_SCID', 'BANDS_STALE', 'OPEN_MISSING', 'NO_BAND', 'SHORT_SESSION', 'NOT_TRADING_DAY', 'CALENDAR_UNAVAILABLE', 'BAD_AT', 'BAD_STATE', 'TOO_EARLY']) assert.deepEqual(decideEntry({ ...nbLong, state: s }, okCtx, ON), { action: 'NONE', state: s });
  for (const bad of [null, undefined, NaN, 0, -1, Infinity]) assert.deepEqual(decideEntry({ ...nbLong, adr20: bad }, okCtx, ON), { action: 'NONE', state: 'BAD_ADR20' }, `adr20 ${String(bad)}`);
  assert.equal(decideEntry({ ...nbLong, px_ref: 100, stop_dist: 150 }, okCtx, ON).state, 'SKIPPED_GEOMETRY');
  for (const huge of [1333, 1334, 5000, 889.6]) assert.deepEqual(decideEntry({ ...nbLong, adr20: huge, stop_dist: stopDistanceOf(huge) }, okCtx, ON), { action: 'INSERT' }, `no range guard at adr20 ${huge}`);
  const src = fs.readFileSync(path.join(REPO, 'server/services/noiseBandOrders.js'), 'utf8').split('\n').filter((l) => !/^\s*\/\//.test(l)).join('\n');
  for (const gone of ['SKIPPED_RANGE_GUARD', 'SKIPPED_ADR_STALE', 'stopUsd', 'adr20_next', 'stat-book', 'statbook']) assert.ok(!src.includes(gone), `${gone} is not in the code`);
});

await t('decisionOf: the SEAT steps the rule when it passed a state (seat_*), the published rule is read otherwise (rehearsal while OFF); a non-OK reading decides nothing (Q3: a held position is untouched)', () => {
  const R = (o) => ({ status: 'OK', transition: null, target_position: 0, seat_state: null, seat_target: null, seat_transition: null, ...o });
  assert.deepEqual(decisionOf(R({ transition: 'enter', target_position: 1 })), { exit: false, dir: 1 });
  assert.deepEqual(decisionOf(R({ transition: 'enter', target_position: -1 })), { exit: false, dir: -1 });
  assert.deepEqual(decisionOf(R({ transition: 'exit', target_position: 0 })), { exit: true, dir: null });
  assert.deepEqual(decisionOf(R({ transition: 'reverse', target_position: -1 })), { exit: true, dir: -1 });
  assert.deepEqual(decisionOf(R({})), { exit: false, dir: null });
  // seat mode: the seat's own transition wins over the published one (a stop-out left the seat flat while the published rule still holds)
  assert.deepEqual(decisionOf(R({ transition: null, target_position: 1, seat_state: 'flat', seat_target: 1, seat_transition: 'enter' })), { exit: false, dir: 1 });
  assert.deepEqual(decisionOf(R({ transition: 'enter', target_position: 1, seat_state: 'long', seat_target: 1, seat_transition: null })), { exit: false, dir: null });
  assert.deepEqual(decisionOf(R({ seat_state: 'short', seat_target: 1, seat_transition: 'reverse' })), { exit: true, dir: 1 });
  assert.deepEqual(decisionOf(R({ seat_state: 'long', seat_target: 0, seat_transition: 'exit' })), { exit: true, dir: null });
  for (const s of ['STALE', 'NO_SCID', 'BANDS_STALE']) assert.deepEqual(decisionOf(R({ status: s, seat_state: 'long', seat_target: 0, seat_transition: 'exit', transition: 'exit' })), { exit: false, dir: null });
  assert.deepEqual(decisionOf(null), { exit: false, dir: null }); assert.deepEqual(decisionOf(R({ transition: 'enter', target_position: 0 })), { exit: false, dir: null }, 'an entry with no side is ignored');
});

await t('buildEvent: stop distance stored from the reader adr20; holds and failed reads are never left pending; a reader failure is READER_ERROR; a bad adr20 keeps the exit leg but loses the entry leg', () => {
  const base = { date: '2026-12-15', checkMin: 630 };
  const a = buildEvent({ ...base, r: { status: 'OK', transition: 'enter', target_position: 1, adr20: 624, price: 27500.25, upper: 27510, lower: 27400, vwap: 27450, open: 27420, n_bars: 62, last_tick_age_s: 3.1, contract: 'NQZ26', prior_contract: 'NQZ26', gap_term: true, prior_position: 0, seat_state: 'flat', seat_target: 1, seat_transition: 'enter' }, seatState: 'flat' });
  assert.deepEqual([a.act_exit, a.act_dir, a.stop_dist, a.adr20, a.price, a.link_status, a.state, a.seat_state, a.check_min, a.at_time, a.gap_term, a.bars], [false, 1, 156, 624, 27500.25, null, 'OK', 'flat', 630, '10:30', true, 62]);
  const hold = buildEvent({ ...base, r: { status: 'OK', transition: null, target_position: 1, adr20: 624 }, seatState: null }); assert.equal(hold.link_status, 'HOLD'); assert.equal(hold.act_dir, null); assert.equal(hold.stop_dist, null);
  const ex = buildEvent({ ...base, r: { status: 'OK', seat_state: 'long', seat_target: 0, seat_transition: 'exit', adr20: 624 }, seatState: 'long' }); assert.deepEqual([ex.act_exit, ex.act_dir, ex.link_status], [true, null, null]);
  const rev = buildEvent({ ...base, r: { status: 'OK', seat_state: 'long', seat_target: -1, seat_transition: 'reverse', adr20: 889.6 }, seatState: 'long' }); assert.deepEqual([rev.act_exit, rev.act_dir, rev.stop_dist], [true, -1, 222.5]);
  const badAdr = buildEvent({ ...base, r: { status: 'OK', seat_state: 'long', seat_target: -1, seat_transition: 'reverse', adr20: null }, seatState: 'long' }); assert.deepEqual([badAdr.act_exit, badAdr.act_dir, badAdr.stop_dist, badAdr.state], [true, -1, null, 'OK']);
  const stale = buildEvent({ ...base, r: { status: 'STALE', why: 'old tick', seat_state: 'long', seat_transition: 'exit' }, seatState: 'long' }); assert.deepEqual([stale.state, stale.link_status, stale.act_exit, stale.act_dir, stale.status_why], ['STALE', 'STALE', false, null, 'old tick']);
  const bad = buildEvent({ ...base, r: null, seatState: 'flat', failure: 'timeout' }); assert.deepEqual([bad.state, bad.link_status, bad.status_why, bad.act_exit], ['READER_ERROR', 'READER_ERROR', 'timeout', false]);
});

await t('reader windows: each of the 12 checks opens at T+2 s and closes at T+40 s, weekdays only, once per (date, check), not on a short session, not off a simulated profile, not when the event is already there; argv names decide / --at / optional --state', () => {
  const clk = (h, m, s, date = '2026-12-15', dow = 2) => ({ date, dow, sec: h * 3600 + m * 60 + s });
  for (const m of checkMinutes()) { const h = Math.floor(m / 60), mi = m % 60; assert.equal(currentCheck(clk(h, mi, 2)), m); assert.equal(currentCheck(clk(h, mi, 40)), m); assert.equal(currentCheck(clk(h, mi, 1)), null); assert.equal(currentCheck(clk(h, mi, 41)), null); }
  assert.equal(currentCheck(clk(9, 59, 59)), null); assert.equal(currentCheck(clk(16, 0, 5)), null, '16:00 is the clock exit, not a check'); assert.equal(currentCheck(clk(10, 15, 5)), null); assert.equal(currentCheck(clk(10, 0, 5, '2026-12-19', 6)), null); assert.equal(currentCheck(clk(10, 0, 5, '2026-12-20', 0)), null);
  const base = { clock: clk(10, 30, 5), startedKey: null, hasEvent: false, shortSession: false, sim: true };
  assert.equal(shouldStartReader(base), true); assert.equal(shouldStartReader({ ...base, startedKey: '2026-12-15|630' }), false); assert.equal(shouldStartReader({ ...base, startedKey: '2026-12-15|600' }), true, 'another check');
  assert.equal(shouldStartReader({ ...base, startedKey: '2026-12-14|630' }), true, 'another date'); assert.equal(shouldStartReader({ ...base, hasEvent: true }), false); assert.equal(shouldStartReader({ ...base, shortSession: true }), false); assert.equal(shouldStartReader({ ...base, sim: false }), false);
  assert.equal(shouldStartReader(base, { ...NOISE_BAND_ORDERS, enabled: false, scanWhenDisabled: false }), false, 'seat off and no rehearsal: no reader'); assert.equal(shouldStartReader(base, { ...NOISE_BAND_ORDERS, enabled: true, scanWhenDisabled: false }), true);
  const a = readerArgs('NQ', '10:30', null), b = readerArgs('NQ', '10:30', 'long');
  assert.equal(a[0], '1500'); assert.deepEqual(a.slice(1, 5), ['timeout', '-k', '5', '82']); assert.deepEqual(a.slice(-5), ['decide', '--root', 'NQ', '--at', '10:30']); assert.deepEqual(b.slice(-7), ['decide', '--root', 'NQ', '--at', '10:30', '--state', 'long']);
  assert.ok(a.some((x) => x.endsWith('scripts/edge_plan/noise_band_live.py')) && a.some((x) => x.endsWith('scratch/.venv/bin/python')) && a.includes('-I'));
});

// ---- a scripted DB-free `q` for the entry loop: it answers the exact statements considerEntries / markRuleExits issue and records every write in order
function fakeDb({ events, held = [], open = false, stopOuts = 0 }) {
  const log = [];
  const norm = (s) => s.replace(/\s+/g, ' ').trim();
  const db = { log, events, held: [...held], open, stopOuts, nextId: 900 };
  db.q = async (sql, params = []) => {
    const s = norm(sql);
    if (/^SELECT id, root, trade_date::text AS trade_date, check_min.* FROM noise_band_events WHERE trade_date = CURRENT_DATE AND \(link_status IS NULL OR link_status = 'AWAIT_FLAT'\) ORDER BY id$/.test(s)) return { rows: db.events.filter((e) => e.link_status == null || e.link_status === 'AWAIT_FLAT').map((e) => ({ ...e })) };
    if (/^SELECT a\.id, a\.setup_type FROM active_setups a JOIN order_placements o .* ORDER BY a\.id$/.test(s)) { log.push({ k: 'heldQuery', sql: s }); return { rows: db.held.map((h) => ({ ...h })) }; }
    if (/^UPDATE active_setups SET status = 'RESOLVED', resolution = 'TIME_EXPIRED', resolution_method = 'RULE_EXIT'/.test(s)) { const i = db.held.findIndex((h) => h.id === params[0]); if (i < 0) return { rows: [] }; db.held.splice(i, 1); log.push({ k: 'exit', id: params[0] }); return { rows: [{ id: params[0] }] }; }
    if (/^UPDATE noise_band_events SET exit_setup_id = \$2 WHERE id = \$1$/.test(s)) { db.events.find((e) => e.id === params[0]).exit_setup_id = params[1]; return { rows: [] }; }
    if (/^UPDATE noise_band_events SET link_status = 'AWAIT_FLAT' WHERE id = \$1 AND link_status IS NULL$/.test(s)) { const e = db.events.find((x) => x.id === params[0]); if (e.link_status == null) { e.link_status = 'AWAIT_FLAT'; log.push({ k: 'await', id: e.id }); } return { rows: [] }; }
    if (/^SELECT 1 FROM order_placements o JOIN active_setups a ON a\.id = o\.setup_id/.test(s)) return { rows: db.open ? [{ '?column?': 1 }] : [] };
    if (/COUNT\(DISTINCT a\.id\)::int AS n FROM active_setups a JOIN order_placements o ON o\.setup_id = a\.id AND o\.purpose = 'STOP' AND o\.status = 'FILLED'/.test(s)) return { rows: [{ n: db.stopOuts }] };
    if (/^SELECT id FROM active_setups WHERE trade_date = \$1 AND fired_at = \$2 AND setup_type = \$3$/.test(s)) return { rows: [] };
    if (/^UPDATE noise_band_events SET link_status = \$2, setup_id = COALESCE\(\$3, setup_id\)/.test(s)) { const e = db.events.find((x) => x.id === params[0]); if (e.link_status == null || e.link_status === 'AWAIT_FLAT') { e.link_status = params[1]; if (params[2] != null) e.setup_id = params[2]; log.push({ k: 'mark', id: e.id, status: params[1] }); } return { rows: [] }; }
    if (/^WITH ins AS \(\s*INSERT INTO active_setups/.test(s)) {
      const nP = params.length - 2, twin = s.includes("'ACTIVE','SHADOW'"), id = db.nextId++, e = db.events.find((x) => x.id === params[nP]);
      e.setup_id = id; e.link_status = params[nP + 1];
      log.push({ k: twin ? 'twin' : 'insert', setupType: params[1], reason: (s.match(/,\$5,'(GUARD_[A-Z_0-9]+)',/) || [])[1] ?? null, stop: params[5], entry: params[4], eventId: e.id, openAtInsert: db.open, heldAtInsert: db.held.length });
      return { rows: [{ setup_id: id, link_status: params[nP + 1] }] };
    }
    throw new Error(`fakeDb: unexpected SQL ${s.slice(0, 160)}`);
  };
  return db;
}
const loopDeps = (db, o = {}) => ({ q: db.q, cfg: ON, busyFn: async () => false, earlyCloseFn: () => false, armedFn: () => true, simFn: () => true, offFn: () => false, rosterFn: () => false, sweepFn: (id) => db.log.push({ k: 'sweep', id }), timelineFn: async () => {}, ...o });
const pendingEv = (o) => ({ id: 1, root: 'NQ', trade_date: '2026-12-15', check_min: 660, at_time: '11:00', state: 'OK', contract: 'NQZ26', px_ref: 27500, adr20: 624, stop_dist: 156, act_exit: false, act_dir: 1, fired_at: '2026-12-15 11:00:00', expires_at: '2026-12-15 16:00:00', link_status: null, exit_setup_id: null, age_sec: 8, ...o });

await t('considerEntries (scripted DB): an entry INSERTs the row once with stop_level = px_ref -/+ the stored distance and links the event; a refusal writes the GUARD twin (never no row) and links it', async () => {
  let db = fakeDb({ events: [pendingEv({})] }); await considerEntries(loopDeps(db));
  assert.deepEqual(db.log.filter((l) => l.k !== 'sweep').map((l) => [l.k, l.setupType, l.stop]), [['insert', 'NOISE_BAND_LONG', 27344]]); assert.equal(db.events[0].link_status, 'LINKED'); assert.ok(db.log.some((l) => l.k === 'sweep'), 'immediate sweep requested');
  db = fakeDb({ events: [pendingEv({ act_dir: -1 })] }); await considerEntries(loopDeps(db)); assert.deepEqual(db.log.filter((l) => l.k === 'insert').map((l) => l.stop), [27656]);
  for (const [why, over, want] of [['seat OFF (rehearsal config)', { cfg: { ...NOISE_BAND_ORDERS, enabled: false } }, 'GUARD_SKIPPED_DISABLED'], ['self-paused', { offFn: () => true }, 'GUARD_SKIPPED_DISABLED'], ['not sim', { simFn: () => false }, 'GUARD_SKIPPED_NOT_SIM'],
    ['early close', { earlyCloseFn: () => true }, 'GUARD_SKIPPED_EARLY_CLOSE'], ['disarmed', { armedFn: () => false }, 'GUARD_SKIPPED_DISARMED'], ['busy', { busyFn: async () => true }, 'GUARD_SKIPPED_BUSY'], ['roster', { rosterFn: () => true }, `GUARD_${SIM1_TRADE_ROSTER.reason.replace(/^GUARD_/, '')}`]]) {
    db = fakeDb({ events: [pendingEv({})] }); await considerEntries(loopDeps(db, over));
    assert.deepEqual(db.log.filter((l) => l.k === 'twin' || l.k === 'insert').map((l) => [l.k, l.reason]), [['twin', want]], why); assert.ok(db.events[0].setup_id, `${why}: the event links the twin`);
  }
  db = fakeDb({ events: [pendingEv({}), pendingEv({ id: 2, check_min: 690, at_time: '11:30', fired_at: '2026-12-15 11:30:00' })], stopOuts: ON.dailyStopOutCap }); await considerEntries(loopDeps(db));
  assert.deepEqual(db.log.filter((l) => l.k === 'twin').map((l) => l.reason), ['GUARD_SKIPPED_DAILY_CAP', 'GUARD_SKIPPED_DAILY_CAP'], 'the stop-out count read from stored rows benches every later entry');
  db = fakeDb({ events: [pendingEv({ age_sec: 61 })] }); await considerEntries(loopDeps(db)); assert.deepEqual(db.log.filter((l) => l.k === 'twin').map((l) => l.reason), ['GUARD_SKIPPED_LATE']);
  db = fakeDb({ events: [pendingEv({ adr20: null, stop_dist: null })] }); await considerEntries(loopDeps(db)); assert.deepEqual(db.log.filter((l) => l.k === 'twin' || l.k === 'insert'), []); assert.equal(db.events[0].link_status, 'BAD_ADR20', 'bad adr20: the state on the event, no entry');
});

await t('reversal sequencing: the held row is marked RULE_EXIT first, the event waits as AWAIT_FLAT (persisted) while the position is open, and the new row is inserted only after the account is flat; never while open', async () => {
  const db = fakeDb({ events: [pendingEv({ act_exit: true, act_dir: -1 })], held: [{ id: 700, setup_type: 'NOISE_BAND_LONG' }], open: true });
  await considerEntries(loopDeps(db));
  assert.deepEqual(db.log.filter((l) => l.k !== 'sweep').map((l) => l.k), ['heldQuery', 'exit', 'await'], 'poll 1: exit marked, then wait'); assert.equal(db.events[0].link_status, 'AWAIT_FLAT'); assert.equal(db.events[0].exit_setup_id, 700);
  await considerEntries(loopDeps(db)); await considerEntries(loopDeps(db)); assert.ok(!db.log.some((l) => l.k === 'insert' || l.k === 'twin'), 'polls 2-3: still open, still within the age limit: nothing inserted');
  db.open = false; await considerEntries(loopDeps(db));
  const ins = db.log.find((l) => l.k === 'insert'); assert.ok(ins && ins.setupType === 'NOISE_BAND_SHORT' && ins.openAtInsert === false, 'inserted only once flat'); assert.ok(db.log.findIndex((l) => l.k === 'exit') < db.log.findIndex((l) => l.k === 'insert'), 'exit before insert');
  assert.equal(db.log.filter((l) => l.k === 'exit').length, 1, 'the exit is not repeated on the later polls'); assert.equal(db.events[0].link_status, 'LINKED');
  // never flat inside the age limit: the entry leg is a SKIPPED_NOT_FLAT twin, the exit still stands
  const late = fakeDb({ events: [pendingEv({ act_exit: true, act_dir: 1, age_sec: 90 })], held: [{ id: 701, setup_type: 'NOISE_BAND_SHORT' }], open: true }); await considerEntries(loopDeps(late)); await considerEntries(loopDeps(late));
  assert.deepEqual(late.log.filter((l) => l.k === 'twin').map((l) => l.reason), ['GUARD_SKIPPED_NOT_FLAT']); assert.ok(!late.log.some((l) => l.k === 'insert'));
  // a close with no reversal: EXITED; a rule exit with nothing held: EXIT_NO_ROW; both with a long-stale event still exit (exits are managed whatever the age)
  const ex = fakeDb({ events: [pendingEv({ act_exit: true, act_dir: null, age_sec: 900 })], held: [{ id: 702, setup_type: 'NOISE_BAND_LONG' }] }); await considerEntries(loopDeps(ex)); assert.equal(ex.events[0].link_status, 'EXITED'); assert.deepEqual(ex.log.filter((l) => l.k === 'exit').map((l) => l.id), [702]);
  const none = fakeDb({ events: [pendingEv({ act_exit: true, act_dir: null })], held: [] }); await considerEntries(loopDeps(none)); assert.equal(none.events[0].link_status, 'EXIT_NO_ROW');
  // rehearsal (nothing held, reverse in the published rule): the exit finds no row and the entry leg goes straight to the ladder (a SKIPPED_DISABLED twin while OFF)
  const reh = fakeDb({ events: [pendingEv({ act_exit: true, act_dir: 1 })], held: [] }); await considerEntries(loopDeps(reh, { cfg: { ...NOISE_BAND_ORDERS, enabled: false } }));   // the rehearsal config (seat OFF); the live config is ON since 2026-12-14 assert.deepEqual(reh.log.filter((l) => l.k === 'twin').map((l) => l.reason), ['GUARD_SKIPPED_DISABLED']);
  // the held-rows query is scoped to today's seat rows with a real fill: the LIKE pattern matches NOISE_BAND_ only (SQL `NOISE\_BAND\_%`)
  const hq = db.log.find((l) => l.k === 'heldQuery').sql; assert.ok(hq.includes("LIKE 'NOISE\\_BAND\\_%'") && hq.includes("a.status = 'ACTIVE'") && hq.includes('filled_quantity') && hq.includes('position_open = TRUE'));
});

await t('ONE NB position at a time for EVERY entry leg: a plain entry (not a reversal) with an exit still in flight waits as AWAIT_FLAT (no insert, no blocking loop), inserts once flat, and is a SKIPPED_NOT_FLAT twin past the age limit; the daily cap is read AFTER the wait', async () => {
  const db = fakeDb({ events: [pendingEv({ act_exit: false, act_dir: 1 })], open: true, stopOuts: 0 });
  await considerEntries(loopDeps(db)); assert.equal(db.events[0].link_status, 'AWAIT_FLAT'); assert.ok(!db.log.some((l) => l.k === 'insert' || l.k === 'twin'));
  db.stopOuts = ON.dailyStopOutCap; db.open = false;   // the old row's stop filled during the wait and became the 2nd stop-out
  await considerEntries(loopDeps(db)); assert.deepEqual(db.log.filter((l) => l.k === 'twin').map((l) => l.reason), ['GUARD_SKIPPED_DAILY_CAP'], 'cap evaluated at insert time, after the wait');
  const late = fakeDb({ events: [pendingEv({ age_sec: 75 })], open: true }); await considerEntries(loopDeps(late)); assert.deepEqual(late.log.filter((l) => l.k === 'twin').map((l) => l.reason), ['GUARD_SKIPPED_NOT_FLAT']);
});

await t('resume after a restart: an AWAIT_FLAT event found by a FRESH module instance waits while open and inside the age limit, inserts when flat, and past the age limit becomes the NOT_FLAT twin; seat state with an exit in flight is "flattening" (reader called with flat)', async () => {
  const FRESH = await import(`${path.join(REPO, 'server/services/noiseBandOrders.js')}?fresh=resume${Date.now()}`);
  assert.notEqual(FRESH.considerEntries, considerEntries, 'a distinct module instance');
  const cfgOn = { ...FRESH.NOISE_BAND_ORDERS, enabled: true };
  const db = fakeDb({ events: [pendingEv({ link_status: 'AWAIT_FLAT', exit_setup_id: 700 })], open: true });
  await FRESH.considerEntries(loopDeps(db, { cfg: cfgOn })); assert.ok(!db.log.some((l) => l.k === 'insert' || l.k === 'twin'));
  db.open = false; await FRESH.considerEntries(loopDeps(db, { cfg: cfgOn })); assert.equal(db.log.filter((l) => l.k === 'insert').length, 1);
  const old = fakeDb({ events: [pendingEv({ link_status: 'AWAIT_FLAT', age_sec: 400 })], open: true }); await FRESH.considerEntries(loopDeps(old, { cfg: cfgOn })); assert.deepEqual(old.log.filter((l) => l.k === 'twin').map((l) => l.reason), ['GUARD_SKIPPED_NOT_FLAT']);
  const mk = (rows) => async () => ({ rows });
  assert.equal((await NB.readSeatState(mk([{ id: 1, status: 'RESOLVED', side: 'BUY' }]))).state, 'flattening'); assert.equal((await NB.readSeatState(mk([{ id: 1, status: 'ACTIVE', side: 'BUY' }]))).state, 'long');
  assert.equal((await NB.readSeatState(mk([{ id: 1, status: 'ACTIVE', side: 'SELL' }]))).state, 'short'); assert.equal((await NB.readSeatState(mk([{ id: 1, status: 'ACTIVE', side: 'BUY' }, { id: 2, status: 'ACTIVE', side: 'BUY' }]))).state, 'ambiguous');
  assert.equal((await NB.readSeatState(mk([{ id: 1, status: 'ACTIVE', side: 'BUY' }, { id: 2, status: 'RESOLVED', side: 'SELL' }]))).state, 'ambiguous'); assert.equal((await NB.readSeatState(mk([]))).state, 'flat');
  const sent = []; await NB.processCheck({ date: '2026-12-15' }, 660, { q: async (sql) => { if (/FROM active_setups a JOIN order_placements o ON o\.setup_id = a\.id AND o\.purpose = 'ENTRY'\s+WHERE a\.setup_type LIKE/.test(sql) && /ORDER BY a\.id/.test(sql) && !/NOT EXISTS/.test(sql)) return { rows: [{ id: 1, status: 'RESOLVED', side: 'BUY' }] }; return { rows: [] }; },
    readerFn: async (root, at, st) => { sent.push(st); return { status: 'OK', transition: null, target_position: 0, adr20: 600 }; }, alarmFn: async () => {}, sweepFn: () => {}, cfg: cfgOn });
  assert.deepEqual(sent, ['flat'], 'an exiting seat reads FLAT');
});

await t('no 200-dollar cap code in this seat (no maxStopUsd / stopUsd in the config, the ladder or the source), and no stat-book / range guard', () => {
  assert.ok(!('maxStopUsd' in NOISE_BAND_ORDERS) && !('stopUsd' in NOISE_BAND_ORDERS));
  const src = fs.readFileSync(path.join(REPO, 'server/services/noiseBandOrders.js'), 'utf8').split('\n').filter((l) => !/^\s*\/\//.test(l)).join('\n');
  for (const k of ['maxStopUsd', 'stopUsd', 'SKIPPED_STOP_CAP']) assert.ok(!src.includes(k), `${k} is not in the seat's code`);
  for (const bad of [{ ...nbLong, stop_dist: 1000 }]) assert.deepEqual(decideEntry(bad, okCtx, ON), { action: 'INSERT' }, 'a stop larger than 200 dollars is intended for this seat');
});

await t('the stop-out count is read from stored rows, never from memory: a FRESH node process with a stubbed query returns the stored number, and the SQL counts the broker FILLED STOP rows of real NB rows today', () => {
  const code = `import { countStopOutsToday, readSeatState } from ${JSON.stringify(path.join(REPO, 'server/services/noiseBandOrders.js'))};
    let sqls = []; const q = async (sql) => { sqls.push(sql.replace(/\\s+/g, ' ')); return { rows: [{ n: 2 }] }; };
    const n = await countStopOutsToday(q); const seat = await readSeatState(async () => ({ rows: [] }));
    console.log(JSON.stringify({ n, seat: seat.state, sql: sqls[0] })); process.exit(0);`;
  const f = path.join(fs.mkdtempSync(path.join(process.env.TMPDIR || '/tmp', 'nbfresh-')), 'run.mjs'); fs.writeFileSync(f, code);
  const out = JSON.parse(execFileSync('node', [f], { cwd: REPO, encoding: 'utf8' }).trim().split('\n').pop());
  assert.equal(out.n, 2); assert.equal(out.seat, 'flat');
  assert.ok(out.sql.includes("o.purpose = 'STOP'") && out.sql.includes("o.status = 'FILLED'") && out.sql.includes("LIKE 'NOISE\\_BAND\\_%'") && out.sql.includes('a.trade_date = CURRENT_DATE') && out.sql.includes("a.origin_status = 'ACTIVE'") && out.sql.includes('COUNT(DISTINCT a.id)'));
  const src = fs.readFileSync(path.join(REPO, 'server/services/noiseBandOrders.js'), 'utf8'); assert.ok(!/stopOutCount|let stopOuts|stopOutsToday\s*=\s*0|\+\+.*stopOut/i.test(src), 'no in-memory counter');
});

await t('wiring predicates: switch-exempt, sim-only exemption, roster seats (trial, since 2026-12-14, row 500, no figure in why), market entry, collar exemption, designed timeout prefix, no mark-to-market off NQ, outside the step-down family and the prop cushion', async () => {
  const withEnv = async (k, v, fn) => { const old = process.env[k]; process.env[k] = v; try { return await fn(); } finally { if (old === undefined) delete process.env[k]; else process.env[k] = old; } };
  for (const k of TYPES) {
    assert.equal(isSim1SwitchExempt(k), true, k); await withEnv('DTC_AUTO_REARM_SAFE', 'false', () => assert.equal(isAmtTellSimExempt(k), false)); await withEnv('DTC_AUTO_REARM_SAFE', 'true', () => assert.equal(isAmtTellSimExempt(k), true));
    assert.equal(isSim1RosterLogOnly(k), false, `${k} is on the roster`); const m = SIM1_TRADE_ROSTER.types.get(k);
    assert.equal(m.trial, true); assert.equal(m.since, '2026-12-14'); assert.equal(m.row, 500); assert.equal(m.name, 'Noise band trend (MNQ)'); assert.ok(!/[+-]?\d+\.\d+|\d+%|\$\s?\d/.test(m.why), 'no figure in why (hr-019)');
    assert.equal(wantsMarketEntry({ setup_type: k }), true); assert.equal(isCollarExempt(k), true); assert.ok(DESIGNED_TIMEOUT_EXIT_PREFIXES.some((p) => k.startsWith(p)));
    assert.ok(!MARKET_MECHANICS_PREFIXES.some((p) => k.startsWith(p)), 'never evaluated by the nightly step-down'); assert.equal(isPropPortfolioSetup(k), false, 'not cushion-sized: always 1 micro');
    assert.equal(markToMarketPnl({ setup_type: k, entry_zone_low: 27500, stop_level: 27344, t1_level: 28500 }, 26000), null);
  }
  assert.notEqual(markToMarketPnl({ setup_type: 'PD_VAH_FADE_SHORT', entry_zone_low: 26100, stop_level: 26200, t1_level: 26000 }, 26050), null, 'other types still mark to market');
  assert.equal(isSim1RosterLogOnly('NOISE_BAND_OTHER'), true, 'an unlisted NB name is log-only');
});

await t('RULE_EXIT is admitted as a real exit: REAL_TRADE_FILTER keeps it (only MARK_TO_MARKET late marks and RECOVERY_MTM are dropped), it is not MARK_TO_MARKET, and the quick-check page has its label', () => {
  const bt = fs.readFileSync(path.join(REPO, 'scripts/backtest_setup_status.mjs'), 'utf8'), m = bt.match(/export const MTM_CLAUSE_V2 = `([^`]*)`/)[1], m1 = bt.match(/export const MTM_CLAUSE_V1 = `([^`]*)`/)[1];
  assert.ok(!m.includes(RULE_EXIT_METHOD) && !m1.includes(RULE_EXIT_METHOD), 'no clause names it, so no clause drops it'); assert.ok(m.includes("resolution_method <> 'MARK_TO_MARKET'") && m1.includes("NOT IN ('MARK_TO_MARKET','RECOVERY_MTM')"));
  assert.notEqual(RULE_EXIT_METHOD, 'MARK_TO_MARKET'); assert.ok(RULE_EXIT_METHOD.length <= 20);
  assert.match(fs.readFileSync(path.join(REPO, 'server/public/quick-check.html'), 'utf8'), /RULE_EXIT: 'Closed by the rule at a half-hour check\./);
  const svc = fs.readFileSync(path.join(REPO, 'server/services/noiseBandOrders.js'), 'utf8'); assert.ok(!/resolution_method = 'MARK_TO_MARKET'/.test(svc), 'the service never writes MARK_TO_MARKET');
});

await t('every new export is a real function / value (cv-095)', () => {
  for (const f of [buildInsert, buildEvent, decideEntry, decisionOf, linkedInsertSql, stopDistanceOf, shouldStartReader, currentCheck, checkMinutes, hhmm, readerArgs, considerEntries, getNoiseBandOrdersStatus, isNoiseBandType,
    NB.syncExits, NB.markRuleExits, NB.closeUnfilledEntries, NB.processCheck, NB.maybeStartReader, NB.readSeatState, NB.countStopOutsToday, NB.nbPositionOpen, NB.guardOcoBracket, NB.startNoiseBandOrders, NB.stopNoiseBandOrders,
    NB.runNoiseBandOrdersOnce, NB.reconcileNoiseBandOrders, NB.requestImmediateSweep]) assert.equal(typeof f, 'function');
  assert.equal(typeof NOISE_BAND_ORDERS, 'object'); assert.equal(T1_PLACEHOLDER_DIST, 1000);
});

console.log(`\nALL NOISE BAND ORDER TESTS PASSED (${n} checks)`);
process.exit(0);
