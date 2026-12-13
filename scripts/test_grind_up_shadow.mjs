#!/usr/bin/env node
// Safety net for GRIND_UP_LONG rows and the Sim1 TRIAL order (server/services/grindUpShadow.js; docs/GRIND_UP_SHADOW_SETUP_DESIGN_20261130.md and
// docs/GRIND_UP_SIM1_TRIAL_DESIGN_20261206.md, register row 336). Writes NOTHING that persists: every INSERT runs against the real schema inside a transaction that is
// always rolled back (cv-076). Checks the decision table (every guard fails closed), the one-open-row rule, the retry of a bar that is not stored yet, and that the
// type can only be ordered on a simulated profile.
import assert from 'node:assert/strict';
import { buildInsert, considerEntries, decideEntry, expiresAtOf, isLate, shouldWaitForBar, GRIND_SETUP_TYPE, GRIND_SUPPRESSION, GRIND_UP_SHADOW } from '../server/services/grindUpShadow.js';
import { getClient } from '../server/db.js';
import { computeFireTags } from '../server/services/fireTags.js';
import { isOrderEligible } from '../server/services/sierraChart/orderEligibility.js';
import { isCollarExempt, wantsMarketEntry } from '../server/services/sierraChart/orderSweep.js';
import { isSim1SwitchExempt } from '../server/services/sierraChart/sim1SwitchGate.js';
import { isSim1RosterLogOnly, SIM1_TRADE_ROSTER } from '../server/services/setupEligibility.js';
import { isAmtTellSimExempt, isGrindUpType, DESIGNED_TIMEOUT_EXIT_PREFIXES } from '../server/config/setupTypes.js';

let n = 0;
const t = (name, fn) => Promise.resolve(fn()).then(() => { n++; console.log('  ok ', name); });
const EV = { trade_date: '2026-11-30', fired_at: '2026-11-30 11:05:00', px_t: 21000, u_t: 38.7, swing_wick: 20980.5 };
const CLEAR = { paused: false, sim: true, shortSession: false, armed: true, open: false, busy: false, rosterLogOnly: false };
const FRESH = { ...EV, late_sec: 6, age_sec: 9 };

await t('type helpers: sim-only exemption, switch-exempt, on the roster as a trial', () => {
  assert.equal(GRIND_SETUP_TYPE, 'GRIND_UP_LONG');
  assert.ok(isGrindUpType(GRIND_SETUP_TYPE));
  assert.ok(!isGrindUpType('VACUUM_EXP_LONG'));
  assert.ok(DESIGNED_TIMEOUT_EXIT_PREFIXES.includes('GRIND_UP_'));
  process.env.DTC_AUTO_REARM_SAFE = 'false'; assert.equal(isAmtTellSimExempt(GRIND_SETUP_TYPE), false, 'no exemption off a simulated profile');
  process.env.DTC_AUTO_REARM_SAFE = 'true'; assert.equal(isAmtTellSimExempt(GRIND_SETUP_TYPE), true);
  assert.equal(isSim1SwitchExempt(GRIND_SETUP_TYPE), true);
  assert.equal(SIM1_TRADE_ROSTER.types.get(GRIND_SETUP_TYPE)?.trial, true, 'the seat is marked a trial');
  assert.equal(isSim1RosterLogOnly(GRIND_SETUP_TYPE), false);
  assert.equal(GRIND_UP_SHADOW.orders, false, 'the trial switch: off again since 2026-12-12 19:18 (the user\'s prop-mirror go, docs/SIM1_PROP_MIRROR_DESIGN_20261212.md; on 15:28-19:18 that day); true + a flat restart turns the orders on');
  assert.equal(decideEntry({ age_sec: 5 }, { paused: false, sim: true, shortSession: false, armed: true, open: false, busy: false, rosterLogOnly: false }, { ...GRIND_UP_SHADOW, orders: false }).reason, 'GUARD_SHADOW_ONLY', 'with the switch off, an all-clear event is logged, not ordered');
});
await t('the entry loop with the switch off (rolled back): a fresh all-clear event gets the SHADOW log row with GUARD_SHADOW_ONLY, no order row, no sweep', async () => {
  GRIND_UP_SHADOW.orders = false;   // the off position (live 12-06 to 12-12); set back to true below
  const c = await getClient();
  try {
    await c.query('BEGIN');
    const clock = (await c.query(`SELECT to_char(NOW()::timestamp, 'HH24:MI') AS hm`)).rows[0];
    if (clock.hm < '00:05' || clock.hm >= '15:50') { console.log(`       (orders-off loop test skipped at ${clock.hm} ET: events made "now" would fall across midnight or after the 15:55 exit)`); return; }
    const id = (await c.query(`INSERT INTO grind_live_events (trade_date, t_sec, fired_at, px_t, swing_wick, u_t, decision_hash, detected_at)
      VALUES (CURRENT_DATE, 90011, date_trunc('second', NOW()::timestamp) - interval '10 seconds', 21000, 20980, 40, 'test', date_trunc('second', NOW()::timestamp) - interval '4 seconds') RETURNING id`)).rows[0].id;
    let sweeps = 0;
    const deps = { q: (sql, params) => c.query(sql, params), barCloseFn: async () => 21000, busyFn: async () => false, shortFn: () => false, armedFn: () => true, simFn: () => true, pausedFn: () => false,
      fireTagsFn: async () => ({}), sweepFn: () => { sweeps++; }, timelineFn: async () => {} };
    await considerEntries(deps);
    const r = (await c.query(`SELECT e.link_status, a.status, a.origin_status, a.suppression_reason FROM grind_live_events e LEFT JOIN active_setups a ON a.id = e.setup_id WHERE e.id = $1`, [id])).rows[0];
    assert.deepEqual([r.link_status, r.status, r.origin_status, r.suppression_reason], ['LINKED', 'SHADOW', 'SHADOW', 'GUARD_SHADOW_ONLY'], 'every guard clear, yet the event is only logged');
    assert.equal(sweeps, 0, 'no order row, so no entry sweep');
  } finally {
    await c.query('ROLLBACK');
    c.release();
  }
});
GRIND_UP_SHADOW.orders = true;   // every check below exercises the trial's order path, which stays in the code
await t('expiresAt: 15:55, 13:10 on an early close', () => {
  assert.equal(expiresAtOf({ trade_date: '2026-11-30' }), '2026-11-30 15:55:00');
  assert.equal(expiresAtOf({ trade_date: '2026-11-27' }), '2026-11-27 13:10:00');
});
await t('buildInsert (log row): SHADOW / SHADOW, GUARD_ reason, catastrophic 4 U stop on the tick grid, no target', () => {
  const b = buildInsert(EV, {});
  assert.match(b.sql, /'SHADOW','SHADOW'/);
  assert.equal(b.params[8], GRIND_SUPPRESSION);
  assert.ok(GRIND_SUPPRESSION.startsWith('GUARD_'), 'the switch gate promotion query skips GUARD_% rows');
  assert.equal(GRIND_UP_SHADOW.catStopU, 4);
  assert.equal(b.stop, 20845);                      // 21000 - 4 x 38.7 = 20845.2 -> floored to the tick grid
  assert.equal(b.entry, 21000);
  assert.equal(b.t1, 26000);
  assert.equal(b.params[3], '2026-11-30 15:55:00');
  assert.equal(buildInsert(EV, {}, GRIND_UP_SHADOW, { reason: 'GUARD_SKIPPED_BUSY' }).params[8], 'GUARD_SKIPPED_BUSY');
  assert.equal(buildInsert(EV, {}, GRIND_UP_SHADOW, { reason: 'SKIPPED_BUSY' }), null, 'a log row without a GUARD_ reason would take the one open slot');
  assert.equal(buildInsert(EV, {}, GRIND_UP_SHADOW, { reason: null }), null);
});
await t('buildInsert (order row): ACTIVE / ACTIVE, no suppression reason, same prices', () => {
  const b = buildInsert(EV, {}, GRIND_UP_SHADOW, { active: true });
  assert.match(b.sql, /'ACTIVE','ACTIVE'/); assert.doesNotMatch(b.sql, /'SHADOW','SHADOW'/);
  assert.equal(b.params[8], null);
  assert.deepEqual([b.entry, b.stop, b.t1, b.params[3], b.active], [21000, 20845, 26000, '2026-11-30 15:55:00', true]);
});
await t('buildInsert refuses a row with no price or no volatility unit', () => {
  assert.equal(buildInsert({ ...EV, u_t: 0 }, {}), null);
  assert.equal(buildInsert({ ...EV, px_t: null }, {}), null);
  assert.equal(buildInsert({ ...EV, px_t: null }, {}, GRIND_UP_SHADOW, { active: true }), null);
});
await t('isLate: fresh passes, late detection / late arrival / unknown timing are skipped', () => {
  assert.equal(isLate({ late_sec: 6, age_sec: 8 }), false);
  assert.equal(isLate({ late_sec: 400, age_sec: 8 }), true);
  assert.equal(isLate({ late_sec: 6, age_sec: 3600 }), true);
  assert.equal(isLate({ late_sec: null, age_sec: 8 }), true);
});
await t('shouldWaitForBar: a missing bar is retried only while the event is young', () => {
  assert.equal(shouldWaitForBar({ age_sec: 9 }, null), true);
  assert.equal(shouldWaitForBar({ age_sec: GRIND_UP_SHADOW.barWaitSec + 1 }, null), false, 'out of time: the price check skips it');
  assert.equal(shouldWaitForBar({ age_sec: 9 }, 21000), false, 'the bar is there: check it now');
  assert.equal(shouldWaitForBar({ age_sec: null }, null), false);
  assert.ok(GRIND_UP_SHADOW.barWaitSec < 60, 'shorter than the health check that flags an event unlinked for 60 s');
  assert.ok(GRIND_UP_SHADOW.barWaitSec <= GRIND_UP_SHADOW.orderMaxAgeSec && GRIND_UP_SHADOW.orderMaxAgeSec <= GRIND_UP_SHADOW.maxAgeSec);
});
await t('decideEntry: all clear orders; each guard logs with its own reason, in order; the roster is last', () => {
  assert.deepEqual(decideEntry(FRESH, CLEAR), { action: 'ORDER' });
  const r = (ctx, e = FRESH, cfg = GRIND_UP_SHADOW) => decideEntry(e, { ...CLEAR, ...ctx }, cfg).reason;
  assert.equal(r({}, FRESH, { ...GRIND_UP_SHADOW, orders: false }), 'GUARD_SHADOW_ONLY', 'trial switched off: the row of before the trial');
  assert.equal(r({ paused: true }), 'GUARD_SKIPPED_PAUSED');
  assert.equal(r({ sim: false }), 'GUARD_SKIPPED_NOT_SIM');
  assert.equal(r({}, { ...FRESH, age_sec: 61 }), 'GUARD_SKIPPED_LATE');
  assert.equal(r({}, { ...FRESH, late_sec: 61 }), 'GUARD_SKIPPED_LATE');
  assert.equal(r({}, { ...FRESH, age_sec: null }), 'GUARD_SKIPPED_LATE');
  assert.equal(r({ shortSession: true }), 'GUARD_SKIPPED_SHORT_SESSION');
  assert.equal(r({ armed: false }), 'GUARD_SKIPPED_DISARMED');
  assert.equal(r({ open: true }), 'GUARD_SKIPPED_OPEN');
  assert.equal(r({ busy: true }), 'GUARD_SKIPPED_BUSY');
  assert.equal(r({ rosterLogOnly: true }), SIM1_TRADE_ROSTER.reason);
  assert.equal(r({ sim: false, busy: true, rosterLogOnly: true }), 'GUARD_SKIPPED_NOT_SIM', 'not-sim wins over every later guard');
  assert.equal(r({ busy: true, rosterLogOnly: true }), 'GUARD_SKIPPED_BUSY', 'a held event keeps its guard reason: the roster is last');
});
await t('decideEntry fails closed: any missing or unknown context value logs and sends nothing', () => {
  assert.equal(decideEntry(FRESH, {}).action, 'LOG');
  assert.equal(decideEntry(FRESH, undefined).action, 'LOG');
  for (const k of Object.keys(CLEAR)) {
    const ctx = { ...CLEAR }; delete ctx[k];
    assert.equal(decideEntry(FRESH, ctx).action, 'LOG', `missing ${k}`);
    assert.equal(decideEntry(FRESH, { ...CLEAR, [k]: null }).action, 'LOG', `null ${k}`);
  }
  for (const reason of ['GUARD_SKIPPED_PAUSED', 'GUARD_SKIPPED_NOT_SIM', 'GUARD_SKIPPED_LATE', 'GUARD_SKIPPED_SHORT_SESSION', 'GUARD_SKIPPED_DISARMED', 'GUARD_SKIPPED_OPEN', 'GUARD_SKIPPED_BUSY', SIM1_TRADE_ROSTER.reason])
    assert.ok(buildInsert(EV, {}, GRIND_UP_SHADOW, { reason }), `${reason} is a valid log-row reason`);
});
await t('isOrderEligible: refused first off a simulated profile; on one it gets past the trial and roster checks (eligible, or held only by an account-level gate)', async () => {
  process.env.DTC_AUTO_REARM_SAFE = 'false';
  const off = await isOrderEligible(GRIND_SETUP_TYPE, null);
  assert.equal(off.eligible, false); assert.match(off.reason, /Sim1-only trial/);
  process.env.DTC_AUTO_REARM_SAFE = 'true';
  const on = await isOrderEligible(GRIND_SETUP_TYPE, null);                                    // reads the real switch state: eligible when Sim1 is armed, "kill switch not armed" otherwise
  console.log(`       on a simulated profile now: ${on.eligible ? 'eligible' : `held: ${on.reason}`}`);
  if (!on.eligible) { assert.doesNotMatch(on.reason, /Sim1-only trial|not on the Sim1 trade roster|SHADOW-only|LIVE_ROSTER|SUPPRESS|STEPDOWN|MARKET_MECHANICS|CAPITAL_EXPOSURE/i); assert.match(on.reason, /kill switch not armed/); }
});
await t('order shape: a market entry, with the collar (not collar-exempt)', () => {
  assert.equal(wantsMarketEntry({ setup_type: GRIND_SETUP_TYPE }), true);
  assert.equal(isCollarExempt(GRIND_SETUP_TYPE), false);
});
await t('INSERT dry-run against the real schema (rolled back): log rows stack, ONE open order row a day', async () => {
  const c = await getClient();
  try {
    await c.query('BEGIN');
    const tags = await computeFireTags('2026-11-27', 'RTH', 11 * 60 + 5);
    const ev = (o) => ({ ...EV, trade_date: '2026-11-27', ...o });
    const b = buildInsert(ev({ fired_at: '2026-11-27 11:05:00' }), tags);
    const r = await c.query(b.sql, b.params);
    assert.equal(r.rows.length, 1);
    const row = (await c.query('SELECT setup_type, status, origin_status, suppression_reason, stop_level::float AS s, entry_zone_low::float AS e, expires_at::text AS x FROM active_setups WHERE id = $1', [r.rows[0].id])).rows[0];
    assert.deepEqual([row.setup_type, row.status, row.origin_status, row.suppression_reason, row.s, row.e, row.x],
      ['GRIND_UP_LONG', 'SHADOW', 'SHADOW', 'GUARD_SHADOW_ONLY', 20845, 21000, '2026-11-27 13:10:00']);
    // a SECOND event the same day must also get its row (the partial unique index on (trade_date, setup_type, status) exempts GUARD_% SHADOW rows; design review must-fix 1)
    const b2 = buildInsert(ev({ fired_at: '2026-11-27 12:31:00', px_t: 21040, u_t: 36.1 }), tags, GRIND_UP_SHADOW, { reason: 'GUARD_SKIPPED_BUSY' });
    assert.equal((await c.query(b2.sql, b2.params)).rows.length, 1, 'second same-day log row was dropped by ON CONFLICT');
    const a1 = buildInsert(ev({ fired_at: '2026-11-27 12:40:00' }), tags, GRIND_UP_SHADOW, { active: true });
    const ra = await c.query(a1.sql, a1.params);
    assert.equal(ra.rows.length, 1, 'the first order row of the day');
    const arow = (await c.query('SELECT status, origin_status, suppression_reason FROM active_setups WHERE id = $1', [ra.rows[0].id])).rows[0];
    assert.deepEqual([arow.status, arow.origin_status, arow.suppression_reason], ['ACTIVE', 'ACTIVE', null]);
    const a2 = buildInsert(ev({ fired_at: '2026-11-27 12:50:00' }), tags, GRIND_UP_SHADOW, { active: true });
    assert.equal((await c.query(a2.sql, a2.params)).rows.length, 0, 'a second open order row the same day must be refused by the unique index');
    const b3 = buildInsert(ev({ fired_at: '2026-11-27 12:50:00' }), tags, GRIND_UP_SHADOW, { reason: 'GUARD_SKIPPED_OPEN' });
    assert.equal((await c.query(b3.sql, b3.params)).rows.length, 1, 'its log row still goes in while the order row is open');
    const e1 = await c.query(`INSERT INTO grind_live_events (trade_date, t_sec, fired_at, px_t, swing_wick, decision_hash, detected_at) VALUES ('2026-11-27', 61500, '2026-11-27 11:05:00', 21000, 20980.5, 'test', NOW()) RETURNING id`);
    assert.equal(e1.rows.length, 1);
  } finally {
    await c.query('ROLLBACK');
    c.release();
  }
});
await t('the whole entry loop (rolled back): late-for-an-order logs, the first fresh event orders, the next logs OPEN, a missing bar waits then resolves', async () => {
  const c = await getClient();
  try {
    await c.query('BEGIN');
    const clock = (await c.query(`SELECT CURRENT_DATE::text AS d, to_char(NOW()::timestamp, 'HH24:MI') AS hm`)).rows[0];
    if (clock.hm < '00:05' || clock.hm >= '15:50') { console.log(`       (loop test skipped at ${clock.hm} ET: events made "now" would fall across midnight or after the 15:55 exit)`); return; }
    const mk = async (ageSec, tSec, px) => (await c.query(`INSERT INTO grind_live_events (trade_date, t_sec, fired_at, px_t, swing_wick, u_t, decision_hash, detected_at)
      VALUES (CURRENT_DATE, $2::int, date_trunc('second', NOW()::timestamp) - make_interval(secs => $1::int), $3::numeric, $3::numeric - 20, 40, 'test', date_trunc('second', NOW()::timestamp) - make_interval(secs => $1::int) + interval '6 seconds') RETURNING id`, [ageSec, tSec, px])).rows[0].id;
    const idD = await mk(100, 90001, 21000), idA = await mk(12, 90002, 21010), idB = await mk(10, 90003, 21020), idC = await mk(8, 90004, 21030);
    let sweeps = 0, barForC = null;
    const deps = { q: (sql, params) => c.query(sql, params), barCloseFn: async (firedAt) => { const px = (await c.query(`SELECT px_t::float AS p, id FROM grind_live_events WHERE fired_at = $1::timestamp AND decision_hash = 'test'`, [firedAt])).rows[0]; return px.id === idC ? barForC : px.p; },
      busyFn: async () => false, shortFn: () => false, armedFn: () => true, simFn: () => true, pausedFn: () => false, fireTagsFn: async () => ({}), sweepFn: () => { sweeps++; }, timelineFn: async () => {} };
    await considerEntries(deps);
    const st = async () => Object.fromEntries((await c.query(`SELECT e.id, e.link_status, a.status, a.origin_status, a.suppression_reason FROM grind_live_events e LEFT JOIN active_setups a ON a.id = e.setup_id WHERE e.decision_hash = 'test' AND e.trade_date = CURRENT_DATE`)).rows.map((r) => [r.id, r]));
    let s = await st();
    assert.deepEqual([s[idD].link_status, s[idD].status, s[idD].origin_status, s[idD].suppression_reason], ['LINKED', 'SHADOW', 'SHADOW', 'GUARD_SKIPPED_LATE'], 'on time for a row, too old for an order');
    assert.deepEqual([s[idA].link_status, s[idA].status, s[idA].origin_status, s[idA].suppression_reason], ['LINKED', 'ACTIVE', 'ACTIVE', null], 'the first fresh event is the order');
    assert.deepEqual([s[idB].link_status, s[idB].status, s[idB].origin_status, s[idB].suppression_reason], ['LINKED', 'SHADOW', 'SHADOW', 'GUARD_SKIPPED_OPEN'], 'one open grind-up position at a time');
    assert.deepEqual([s[idC].link_status, s[idC].status], [null, null], 'its bar is not stored yet: left for the next poll, not skipped');
    assert.equal(sweeps, 1, 'one immediate sweep, for the one order row');
    barForC = 21030;
    await considerEntries(deps);
    s = await st();
    assert.deepEqual([s[idC].link_status, s[idC].status, s[idC].suppression_reason], ['LINKED', 'SHADOW', 'GUARD_SKIPPED_OPEN'], 'the retried event gets its row once the bar is there');
    assert.equal(sweeps, 1);
    await considerEntries(deps);                                                                // a third pass changes nothing (every event is linked)
    assert.equal((await c.query(`SELECT count(*)::int AS n FROM active_setups WHERE trade_date = CURRENT_DATE AND setup_type = 'GRIND_UP_LONG' AND fired_at >= NOW()::timestamp - interval '5 minutes'`)).rows[0].n, 4);
  } finally {
    await c.query('ROLLBACK');
    c.release();
  }
});
console.log(`test_grind_up_shadow: ${n} passed`);
process.exit(0);
