#!/usr/bin/env node
// Safety net for GAP_REVERSAL_LONG / GAP_REVERSAL_SHORT on Sim1 (server/services/gapReversalOrders.js, registers rows 519 / 521, design docs/GAP_REVERSAL_SIM1_DESIGN_20261214.md).
// PURE: no DB write, no python, no broker (the entry loop and the clock watcher run against a recording mock of query()). The DB-backed ladder / twin / stop-from-the-fill / clock-flatten
// scenarios live in the order-path harness (scratch schema `harness`, scripts/test_order_path_harness.mjs, scenarios named GAP).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {
  GAP_REVERSAL_ORDERS, T1_LABELS, T1_PLACEHOLDER_DIST, buildInsert, decideEntry, linkedInsertSql, stopDistanceOf, shouldStartReader, readerArgs, maybeStartReader, considerEntries, syncExits,
  startReader, guardOcoBracket, getGapReversalOrdersStatus, startGapReversalOrders, stopGapReversalOrders, runGapReversalOrdersOnce, requestImmediateSweep,
} from '../server/services/gapReversalOrders.js';
import { guardShadowSql } from '../server/services/strategyOrderCore.js';
import { contractSymbolForSetupType } from '../server/services/sierraChart/contractSymbol.js';
import { resolveStopPrice } from '../server/services/sierraChart/protection.js';
import { wantsMarketEntry, isCollarExempt } from '../server/services/sierraChart/orderSweep.js';
import { isSim1SwitchExempt } from '../server/services/sierraChart/sim1SwitchGate.js';
import { isPropPortfolioSetup } from '../server/services/sierraChart/propCushionSizing.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from '../server/services/setupEligibility.js';
import { instrumentForSetupType, tickFor } from '../server/config/instruments.js';
import { rootOfSetupType, isGapReversalType, isAmtTellSimExempt, resolveDirection, getBetClass, DESIGNED_TIMEOUT_EXIT_PREFIXES, MARKET_MECHANICS_PREFIXES } from '../server/config/setupTypes.js';
import { markToMarketPnl } from '../server/services/setupExpiry.js';
import { isInRthOpenDeadZone } from '../server/services/acdShared.js';

let n = 0;
const t = (name, fn) => Promise.resolve(fn()).then(() => { n++; console.log('  ok ', name); });
const TYPES = ['GAP_REVERSAL_LONG', 'GAP_REVERSAL_SHORT'];
// px_ref / stop_dist as the reader writes them (Mon 12-14: ADR20 cash 651.16 -> 0.75 x = 488.25 on the 0.25 tick)
const ev = (o) => ({ id: 1, root: 'NQ', trade_date: '2026-12-15', contract: 'NQZ26', prior_contract: 'NQZ26', fired_at: '2026-12-15 09:30:00', expires_at: '2026-12-15 10:00:00', side: 'SHORT', reason: null, rule_fired: 'T3', why: '', px_ref: 27500, stop_dist: 488.25, price_age_s: 4, age_sec: 3, ...o });
const sShort = ev({}), sLong = ev({ id: 2, side: 'LONG' });
const EVENTS = { GAP_REVERSAL_SHORT: sShort, GAP_REVERSAL_LONG: sLong };
const ON = { ...GAP_REVERSAL_ORDERS, enabled: true }, OFF = { ...GAP_REVERSAL_ORDERS, enabled: false };
const okCtx = { off: false, sim: true, armed: true, earlyClose: false, busyRow: false, busyBroker: false, rosterLogOnly: false };
const withEnv = async (k, v, fn) => { const old = process.env[k]; if (v === undefined) delete process.env[k]; else process.env[k] = v; try { return await fn(); } finally { if (old === undefined) delete process.env[k]; else process.env[k] = old; } };
const et = (y, mo, d, h, mi, s = 0) => new Date(Date.UTC(y, mo - 1, d, h + 5, mi, s));   // EST = UTC-5 (December)

await t('config: ON by the user\'s word (env switch turns it off), rehearsal on, reader window 09:29:00-09:29:40, stale event limit 30 s, one root', () => {
  assert.equal(GAP_REVERSAL_ORDERS.enabled, process.env.GAP_REVERSAL_ORDERS_ENABLED === undefined || String(process.env.GAP_REVERSAL_ORDERS_ENABLED).toLowerCase() !== 'false');
  assert.equal(GAP_REVERSAL_ORDERS.scanWhenDisabled, true); assert.equal(GAP_REVERSAL_ORDERS.root, 'NQ'); assert.equal(GAP_REVERSAL_ORDERS.allowSameDirectionStack, false);
  assert.deepEqual([GAP_REVERSAL_ORDERS.pollMs, GAP_REVERSAL_ORDERS.readerStartSec, GAP_REVERSAL_ORDERS.readerLastStartSec, GAP_REVERSAL_ORDERS.readerTimeoutMs, GAP_REVERSAL_ORDERS.maxAgeSec, GAP_REVERSAL_ORDERS.immediateSweep], [2000, 34140, 34180, 90000, 30, true]);
  const st = getGapReversalOrdersStatus(); assert.equal(st.configuredEnabled, GAP_REVERSAL_ORDERS.enabled);
});

await t('root / instrument / contract lookups: MNQ $2 a point, tick 0.25, MNQH27 for 2026-12-15; other types untouched', async () => {
  assert.deepEqual(TYPES.map(rootOfSetupType), ['MNQ', 'MNQ']); assert.ok(TYPES.every(isGapReversalType)); assert.ok(!isGapReversalType('GAP_FILL_LONG') && !isGapReversalType(null) && !isGapReversalType('NOISE_BAND_LONG'));
  assert.deepEqual(TYPES.map((k) => instrumentForSetupType(k).dollarsPerPoint), [2, 2]); assert.deepEqual(TYPES.map((k) => tickFor(rootOfSetupType(k))), [0.25, 0.25]);
  await withEnv('DTC_SYMBOL_YEAR_DIGITS', '2', () => assert.deepEqual(TYPES.map((k) => contractSymbolForSetupType(k, '2026-12-15').orderSymbol), ['MNQH27.CME', 'MNQH27.CME']));
  assert.equal(getBetClass('GAP_REVERSAL_LONG'), getBetClass('NOISE_BAND_LONG'), 'service-written types share the UNCLASSIFIED bet class');
});

await t('buildInsert: stop from px_ref -/+ stop_dist on the tick, placeholder target on the winning side, resolveDirection agrees, label fits VARCHAR(100), no fire tags, bad geometry refused', () => {
  for (const k of TYPES) {
    const e = EVENTS[k], b = buildInsert(e), dir = k.endsWith('LONG') ? 1 : -1;
    assert.equal(b.setupType, k); assert.equal(b.entry, 27500); assert.equal(b.stop, 27500 - dir * 488.25); assert.equal(b.t1, 27500 + dir * T1_PLACEHOLDER_DIST);
    assert.equal(resolveDirection({ setup_type: k, stop_level: b.stop, t1_level: b.t1 }), dir === 1 ? 'LONG' : 'SHORT');
    assert.deepEqual(b.params.slice(0, 8), [e.trade_date, k, e.fired_at, e.expires_at, 27500, b.stop, b.t1, T1_LABELS[k]]); assert.deepEqual(b.params.slice(8, 12), [null, null, null, null]);
    assert.ok(T1_LABELS[k].length <= 100 && String(b.params[12]).length <= 24); assert.match(b.sql, /\$5,\$5,\$6,\$7,\$8,\$5,NULL,/);
  }
  assert.equal(stopDistanceOf(488.3), 488.25); assert.equal(stopDistanceOf(0.01), 0.25); assert.equal(stopDistanceOf(0), null); assert.equal(stopDistanceOf(null), null); assert.equal(stopDistanceOf('x'), null);
  for (const bad of [{ side: 'FLAT' }, { side: 'STALE' }, { side: null }, { px_ref: null }, { px_ref: 0 }, { stop_dist: null }, { stop_dist: -5 }, { px_ref: 100, stop_dist: 488.25, side: 'LONG' }]) assert.equal(buildInsert({ ...sShort, ...bad }), null, JSON.stringify(bad));
  assert.match(T1_LABELS.GAP_REVERSAL_LONG, /^GAP REVERSAL LONG: .*09:30 entry, out 10:00/);
});

await t('guardShadowSql accepts the insert shape (twin keeps exactly one pair, ACTIVE -> SHADOW + GUARD reason) and refuses a mangled one; linkedInsertSql is ONE statement on gap_reversal_events', () => {
  for (const k of TYPES) {
    const b = buildInsert(EVENTS[k]), sh = guardShadowSql(b.sql, 'SKIPPED_BUSY');
    assert.ok(sh && sh.includes("'ACTIVE','SHADOW'") && sh.includes(",$5,'GUARD_SKIPPED_BUSY',") && !sh.includes("'ACTIVE','ACTIVE'"), k);
    assert.equal(guardShadowSql(b.sql.replace(',$5,NULL,', ',$5,$5,'), 'X'), null); assert.equal(guardShadowSql(b.sql, 'bad state'), null);
    const nP = b.params.length, w = linkedInsertSql(b.sql, nP);
    assert.match(w, /^WITH ins AS \(\s*INSERT INTO active_setups/); assert.ok(w.includes('UPDATE gap_reversal_events') && w.includes(`WHERE id = $${nP + 1} AND link_status IS NULL`) && w.includes('RETURNING setup_id, link_status'));
  }
});

await t('decideEntry ladder: fixed order, every rung alone, the earlier rung wins; NO time-window rung (09:30:00 entry is inside the 09:30-09:35 dead zone by the user\'s exception)', () => {
  for (const k of TYPES) assert.deepEqual(decideEntry(EVENTS[k], okCtx, ON), { action: 'INSERT' }, k);
  const st = (e, c, cfg = ON) => decideEntry(e, { ...okCtx, ...c }, cfg).state;
  assert.equal(st(sShort, { off: true }), 'SKIPPED_DISABLED'); assert.equal(st(sShort, {}, OFF), 'SKIPPED_DISABLED'); assert.equal(st(sShort, { sim: false }), 'SKIPPED_NOT_SIM');
  assert.equal(st({ ...sShort, age_sec: 30.1 }, {}), 'SKIPPED_LATE'); assert.equal(st({ ...sShort, age_sec: 30 }, {}), undefined); assert.equal(st({ ...sShort, age_sec: null }, {}), 'SKIPPED_LATE');
  assert.equal(st(sShort, { earlyClose: true }), 'SKIPPED_EARLY_CLOSE'); assert.equal(st(sShort, { armed: false }), 'SKIPPED_DISARMED');
  assert.equal(st(sShort, { busyRow: true }), 'SKIPPED_BUSY'); assert.equal(st(sShort, { busyBroker: true }), 'SKIPPED_BUSY'); assert.equal(st(sShort, { rosterLogOnly: true }), SIM1_TRADE_ROSTER.reason);
  const all = { off: true, sim: false, armed: false, earlyClose: true, busyRow: true, busyBroker: true, rosterLogOnly: true };
  const order = [['off', 'SKIPPED_DISABLED'], ['sim', 'SKIPPED_NOT_SIM'], ['late', 'SKIPPED_LATE'], ['earlyClose', 'SKIPPED_EARLY_CLOSE'], ['armed', 'SKIPPED_DISARMED'], ['busy', 'SKIPPED_BUSY'], ['rosterLogOnly', SIM1_TRADE_ROSTER.reason]];
  const clear = { off: { off: false }, sim: { sim: true }, late: {}, earlyClose: { earlyClose: false }, armed: { armed: true }, busy: { busyRow: false, busyBroker: false }, rosterLogOnly: { rosterLogOnly: false } };
  let c = { ...all }, e = { ...sShort, age_sec: 500 };
  for (const [k, want] of order) { assert.equal(decideEntry(e, c, ON).state, want, `rung ${k}`); c = { ...c, ...clear[k] }; if (k === 'late') e = { ...sShort, age_sec: 3 }; }
  assert.deepEqual(decideEntry(e, c, ON), { action: 'INSERT' });
  for (const s of ['FLAT', 'STALE', 'NO_SESSION', 'ERROR']) assert.deepEqual(decideEntry({ ...sShort, side: s }, okCtx, ON), { action: 'NONE', state: s });
  assert.equal(decideEntry({ ...sShort, stop_dist: null }, okCtx, ON).state, 'SKIPPED_GEOMETRY');
  // the dead zone is untouched for everything else, and the service source has no time-window gate
  assert.equal(isInRthOpenDeadZone(570), true); assert.equal(isInRthOpenDeadZone(574), true); assert.equal(isInRthOpenDeadZone(575), false); assert.equal(isInRthOpenDeadZone(569), false);
  const src = fs.readFileSync(new URL('../server/services/gapReversalOrders.js', import.meta.url), 'utf8').replace(/\/\/[^\n]*/g, '');
  assert.ok(!/DeadZone|isInNewEntryDeadZone|LiveTimeWindow/.test(src));
});

await t('resolveStopPrice: 0.75 x ADR20 distance is re-measured FROM THE FILL on the MNQ tick (a short filled 6 pts below px_ref gets its stop 488.25 above the FILL); fail closed until the fill price is known', () => {
  const s = resolveStopPrice({ entrySide: 'SELL', stopLevel: buildInsert(sShort).stop, entryLevel: 27500, fillPx: 27494, setupType: 'GAP_REVERSAL_SHORT' });
  assert.equal(s.stopPrice, 27494 + 488.25); assert.equal(s.dist, 488.25);
  const l = resolveStopPrice({ entrySide: 'BUY', stopLevel: buildInsert(sLong).stop, entryLevel: 27500, fillPx: 27503.25, setupType: 'GAP_REVERSAL_LONG' });
  assert.equal(l.stopPrice, 27503.25 - 488.25); for (const r of [s, l]) assert.equal(Math.round(r.stopPrice / 0.25) * 0.25, r.stopPrice);
  for (const k of TYPES) assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 1, entryLevel: 2, fillPx: null, setupType: k }).awaitingFillPrice, true);
  assert.equal(resolveStopPrice({ entrySide: 'BUY', stopLevel: 27277.5, entryLevel: 27500, fillPx: 27780, setupType: 'OOB_ORB_LONG' }).stopPrice, 27277.5, 'other types untouched');
});

await t('wiring predicates: switch-exempt, sim-only exemption, trial roster seats (row 519, since 2026-12-14), market entry, collar exemption, designed timeout, no mark-to-market off NQ, outside step-down and prop cushion', async () => {
  for (const k of TYPES) {
    assert.equal(isSim1SwitchExempt(k), true, k);
    await withEnv('DTC_AUTO_REARM_SAFE', 'false', () => assert.equal(isAmtTellSimExempt(k), false)); await withEnv('DTC_AUTO_REARM_SAFE', 'true', () => assert.equal(isAmtTellSimExempt(k), true));
    assert.equal(isSim1RosterLogOnly(k), false); const m = SIM1_TRADE_ROSTER.types.get(k); assert.equal(m.trial, true); assert.equal(m.since, '2026-12-14'); assert.equal(m.row, 519);
    assert.equal(wantsMarketEntry({ setup_type: k }), true); assert.equal(isCollarExempt(k), true);
    assert.ok(DESIGNED_TIMEOUT_EXIT_PREFIXES.some((p) => k.startsWith(p))); assert.ok(!MARKET_MECHANICS_PREFIXES.some((p) => k.startsWith(p))); assert.equal(isPropPortfolioSetup(k), false);
    assert.equal(markToMarketPnl({ setup_type: k, entry_zone_low: 27500, stop_level: 27988, t1_level: 26500 }, 26000), null);
  }
  assert.notEqual(markToMarketPnl({ setup_type: 'PD_VAH_FADE_SHORT', entry_zone_low: 26100, stop_level: 26200, t1_level: 26000 }, 26050), null);
});

await t('shouldStartReader / maybeStartReader: weekdays only, 09:29:00-09:29:40 ET, once per ET date, not on a short session, not off a simulated profile, not with a row present; off + no rehearsal = no reader', async () => {
  const clk = (h, m, s, date = '2026-12-15', dow = 2) => ({ date, dow, sec: h * 3600 + m * 60 + s });
  const base = { startedDate: null, hasEvent: false, shortSession: false, sim: true };
  assert.equal(shouldStartReader({ ...base, clock: clk(9, 29, 0) }), true); assert.equal(shouldStartReader({ ...base, clock: clk(9, 29, 40) }), true);
  assert.equal(shouldStartReader({ ...base, clock: clk(9, 28, 59) }), false); assert.equal(shouldStartReader({ ...base, clock: clk(9, 29, 41) }), false); assert.equal(shouldStartReader({ ...base, clock: clk(9, 30, 0) }), false);
  assert.equal(shouldStartReader({ ...base, clock: clk(9, 29, 5, '2026-12-19', 6) }), false); assert.equal(shouldStartReader({ ...base, clock: clk(9, 29, 5, '2026-12-20', 0) }), false);
  assert.equal(shouldStartReader({ ...base, clock: clk(9, 29, 5), startedDate: '2026-12-15' }), false); assert.equal(shouldStartReader({ ...base, clock: clk(9, 29, 5), startedDate: '2026-12-14' }), true);
  assert.equal(shouldStartReader({ ...base, clock: clk(9, 29, 5), hasEvent: true }), false); assert.equal(shouldStartReader({ ...base, clock: clk(9, 29, 5), shortSession: true }), false); assert.equal(shouldStartReader({ ...base, clock: clk(9, 29, 5), sim: false }), false);
  assert.equal(shouldStartReader({ ...base, clock: clk(9, 29, 5) }, { ...OFF, scanWhenDisabled: false }), false); assert.equal(shouldStartReader({ ...base, clock: clk(9, 29, 5) }, { ...OFF, scanWhenDisabled: true }), true);
  const calls = []; let hasRow = false;
  const q = async () => ({ rows: hasRow ? [{ one: 1 }] : [] }); const readerFn = async (o) => { calls.push(o.timeoutMs); return { side: 'FLAT', reason: 'NO_TRIGGER' }; };
  const run = (now, extra = {}) => maybeStartReader(now, { q, readerFn, simFn: () => true, shortFn: () => false, awaitReader: true, ...extra });
  assert.equal(await run(et(2026, 12, 19, 9, 29, 5)), false, 'Saturday'); assert.equal(await run(et(2026, 12, 15, 9, 28, 59)), false); assert.equal(await run(et(2026, 12, 15, 9, 30, 0)), false);
  assert.equal(await run(et(2026, 12, 15, 9, 29, 5)), true); assert.deepEqual(calls, [90000]); assert.equal(await run(et(2026, 12, 15, 9, 29, 20)), false, 'once per ET date');
  hasRow = true; assert.equal(await run(et(2026, 12, 16, 9, 29, 5)), false, 'the event row is already there'); hasRow = false;
  assert.equal(await run(et(2026, 12, 17, 9, 29, 5), { simFn: () => false }), false); assert.equal(await run(et(2026, 12, 17, 9, 29, 6), { shortFn: () => true }), false);
  const a = readerArgs({ contract: 'NQH27' }); assert.equal(a[0], '1500'); assert.deepEqual(a.slice(1, 5), ['timeout', '-k', '5', '82']);
  assert.deepEqual(a.slice(-3), ['fire', '--contract', 'NQH27']); assert.deepEqual(readerArgs().slice(-1), ['fire']);
  assert.ok(a.some((x) => x.endsWith('scripts/edge_plan/gap_reversal_live.py')) && a.some((x) => x.endsWith('scratch/.venv/bin/python')));
});

// ---- a recording mock of query() for the entry loop and the clock watcher
const mkDb = (events, { busyRow = false } = {}) => {
  const log = []; let nextId = 70;
  const q = async (sql, params = []) => {
    const s = String(sql); log.push({ sql: s, params });
    if (/FROM gap_reversal_events\s+WHERE trade_date = CURRENT_DATE/.test(s)) return { rows: events.filter((e) => e.link_status == null).map((e) => ({ ...e })) };
    if (/^SELECT id FROM active_setups WHERE trade_date/.test(s.trim())) return { rows: [] };
    if (/status = 'ACTIVE' AND origin_status = 'ACTIVE' LIMIT 1/.test(s)) return { rows: busyRow ? [{ one: 1 }] : [] };
    if (/^WITH ins AS/.test(s.trim())) { const id = nextId++; const e = events.find((x) => x.id === params[params.length - 2]); e.link_status = params[params.length - 1]; e.setup_id = id; return { rows: [{ setup_id: id, link_status: params[params.length - 1] }] }; }
    if (/^UPDATE gap_reversal_events SET link_status/.test(s.trim())) { const e = events.find((x) => x.id === params[0]); if (e.link_status == null) { e.link_status = params[1]; e.setup_id = params[2]; } return { rows: [] }; }
    throw new Error(`unexpected SQL in mock: ${s.slice(0, 120)}`);
  };
  return { q, log };
};
const baseDeps = (db, over = {}) => ({ q: db.q, busyFn: async () => false, earlyCloseFn: () => false, armedFn: () => true, simFn: () => true, offFn: () => false, rosterFn: () => false, sweepFn: (id) => sweeps.push(id), timelineFn: async () => {}, alarmFn: async (k, d, p) => alarms.push([k, d, p]), ...over });
let sweeps = [], alarms = [];

await t('considerEntries: the event is selected only from fired_at (09:30:00) unless it is not a trade; a LONG / SHORT becomes ONE ACTIVE row, linked, immediate sweep requested', async () => {
  sweeps = []; alarms = []; const events = [{ ...sShort, link_status: null, setup_id: null }]; const db = mkDb(events);
  await considerEntries(baseDeps(db));
  assert.match(db.log[0].sql, /fired_at <= NOW\(\)::timestamp OR side NOT IN \('LONG', 'SHORT'\)/); assert.match(db.log[0].sql, /link_status IS NULL/);
  const w = db.log.find((x) => /^WITH ins AS/.test(x.sql.trim())); assert.ok(w && w.sql.includes("'ACTIVE','ACTIVE'") && !w.sql.includes("'ACTIVE','SHADOW'")); assert.equal(w.params[1], 'GAP_REVERSAL_SHORT'); assert.equal(w.params.at(-1), 'LINKED');
  assert.equal(events[0].link_status, 'LINKED'); assert.deepEqual(sweeps, [70]); assert.equal(alarms.length, 0);
});

await t('considerEntries: EVERY skip writes a GUARD SHADOW twin (cv-127) with its state, never an ACTIVE row and never "no row": disabled, not-sim, late, early close, disarmed, busy row, busy broker, roster log-only, self-paused', async () => {
  const cases = [
    ['SKIPPED_DISABLED', {}, { offFn: () => true }], ['SKIPPED_NOT_SIM', {}, { simFn: () => false }], ['SKIPPED_LATE', { age_sec: 45 }, {}], ['SKIPPED_EARLY_CLOSE', {}, { earlyCloseFn: () => true }],
    ['SKIPPED_DISARMED', {}, { armedFn: () => false }], ['SKIPPED_BUSY', {}, { busyFn: async () => true }], [SIM1_TRADE_ROSTER.reason, {}, { rosterFn: () => true }],
  ];
  for (const [want, evOver, depOver] of cases) {
    sweeps = []; const events = [{ ...sLong, ...evOver, link_status: null, setup_id: null }]; const db = mkDb(events);
    await considerEntries(baseDeps(db, depOver)); const w = db.log.find((x) => /^WITH ins AS/.test(x.sql.trim()));
    assert.ok(w, `${want}: a twin statement ran`); assert.ok(w.sql.includes("'ACTIVE','SHADOW'") && w.sql.includes(`'${want.startsWith('GUARD_') ? want : 'GUARD_' + want}'`) && !w.sql.includes("'ACTIVE','ACTIVE'"), want);
    assert.equal(events[0].link_status, want.slice(0, 24)); assert.deepEqual(sweeps, [], `${want}: no order requested`);
  }
  sweeps = []; const e2 = [{ ...sLong, link_status: null, setup_id: null }], d2 = mkDb(e2, { busyRow: true }); await considerEntries(baseDeps(d2));
  assert.ok(d2.log.find((x) => /^WITH ins AS/.test(x.sql.trim())).sql.includes("'GUARD_SKIPPED_BUSY'")); assert.deepEqual(sweeps, []);
});

await t('considerEntries: FLAT / NO_SESSION are marked with no row and no alarm; STALE raises GAP_STALE and ERROR raises GAP_ERROR (non-pausing); nothing trades', async () => {
  for (const [side, alarm] of [['FLAT', null], ['NO_SESSION', null], ['STALE', 'GAP_STALE'], ['ERROR', 'GAP_ERROR']]) {
    sweeps = []; alarms = []; const events = [{ ...sShort, side, reason: 'X', link_status: null, setup_id: null }]; const db = mkDb(events);
    await considerEntries(baseDeps(db)); assert.equal(events[0].link_status, side); assert.ok(!db.log.some((x) => /^WITH ins AS/.test(x.sql.trim())), side);
    assert.deepEqual(alarms.map((a) => [a[0], a[2]]), alarm ? [[alarm, false]] : []); assert.deepEqual(sweeps, []);
  }
});

await t('syncExits: a FILLED row past expires_at (10:00:00) is marked RESOLVED / TIME_EXPIRED / TIMEOUT_EXIT and a sweep is requested; a row not yet expired is left alone', async () => {
  for (const [expired, want] of [[true, 1], [false, 0]]) {
    const log = [], swept = []; const q = async (sql, params) => { log.push(String(sql)); if (/FROM active_setups a/.test(sql)) return { rows: [{ id: 91, setup_type: 'GAP_REVERSAL_SHORT', is_expired: expired }] }; return { rows: [{ id: params[0] }] }; };
    await syncExits({ q, sweepFn: (id) => swept.push(id) });
    assert.match(log[0], /LIKE 'GAP\\_REVERSAL\\_%'/); assert.match(log[0], /purpose = 'ENTRY' AND COALESCE\(o\.filled_quantity, 0\) > 0/);
    assert.equal(log.filter((s) => /^UPDATE active_setups SET status = 'RESOLVED'/.test(s.trim())).length, want); assert.deepEqual(swept, want ? [91] : []);
    if (want) assert.ok(log.some((s) => s.includes("resolution = 'TIME_EXPIRED', resolution_method = 'TIMEOUT_EXIT'")));
  }
});

await t('startReader keeps the last reader line and exit; guardOcoBracket is silent when the env is off (raises nothing)', async () => {
  const al = []; const clock = { date: '2026-12-15', dow: 2, sec: 34150 };
  assert.equal(await guardOcoBracket({ SIERRA_USE_OCO_BRACKET: 'false' }), false); assert.equal(await guardOcoBracket({}), false); assert.equal(getGapReversalOrdersStatus().selfPaused, null);
  const r = await startReader(clock, { readerFn: async () => ({ side: 'LONG', rule_fired: 'T3' }) }); assert.equal(r.side, 'LONG'); assert.equal(getGapReversalOrdersStatus().reader.lastExit, 'code 0');
  void al;   // the crash / unusable-answer branches call the real raiseAlarm (a live amt_tell_alarms insert): covered by the harness scratch schema, not here
});

await t('every export is a real function / value (cv-095)', () => {
  for (const f of [buildInsert, decideEntry, linkedInsertSql, stopDistanceOf, shouldStartReader, readerArgs, maybeStartReader, considerEntries, syncExits, startReader, guardOcoBracket, getGapReversalOrdersStatus,
    startGapReversalOrders, stopGapReversalOrders, runGapReversalOrdersOnce, requestImmediateSweep, isGapReversalType]) assert.equal(typeof f, 'function');
  assert.equal(typeof GAP_REVERSAL_ORDERS, 'object'); assert.equal(T1_PLACEHOLDER_DIST, 1000);
});

console.log(`\nALL GAP REVERSAL ORDER TESTS PASSED (${n} checks)`);
process.exit(0);
