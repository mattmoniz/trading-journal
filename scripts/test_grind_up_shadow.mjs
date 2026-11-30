#!/usr/bin/env node
// Safety net for GRIND_UP_LONG SHADOW rows (server/services/grindUpShadow.js; docs/GRIND_UP_SHADOW_SETUP_DESIGN_20261130.md). Writes NOTHING that persists:
// the INSERT is dry-run against the real schema inside a transaction that is always rolled back (cv-076). Checks that the row can never become an order.
import assert from 'node:assert/strict';
import { buildInsert, expiresAtOf, isLate, GRIND_SETUP_TYPE, GRIND_SUPPRESSION, GRIND_UP_SHADOW } from '../server/services/grindUpShadow.js';
import { getClient } from '../server/db.js';
import { computeFireTags } from '../server/services/fireTags.js';
import { isOrderEligible } from '../server/services/sierraChart/orderEligibility.js';
import { wantsMarketEntry } from '../server/services/sierraChart/orderSweep.js';
import { isAmtTellSimExempt, isGrindUpType, DESIGNED_TIMEOUT_EXIT_PREFIXES } from '../server/config/setupTypes.js';

let n = 0;
const t = (name, fn) => Promise.resolve(fn()).then(() => { n++; console.log('  ok ', name); });

await t('type helpers', () => {
  assert.equal(GRIND_SETUP_TYPE, 'GRIND_UP_LONG');
  assert.ok(isGrindUpType(GRIND_SETUP_TYPE));
  assert.ok(!isGrindUpType('VACUUM_EXP_LONG'));
  assert.ok(DESIGNED_TIMEOUT_EXIT_PREFIXES.includes('GRIND_UP_'));
  process.env.DTC_AUTO_REARM_SAFE = 'true';
  assert.equal(isAmtTellSimExempt(GRIND_SETUP_TYPE), false, 'never sim-exempt');
});
await t('expiresAt: 15:55, 13:10 on an early close', () => {
  assert.equal(expiresAtOf({ trade_date: '2026-11-30' }), '2026-11-30 15:55:00');
  assert.equal(expiresAtOf({ trade_date: '2026-11-27' }), '2026-11-27 13:10:00');
});
await t('buildInsert: SHADOW / SHADOW, GUARD_ suppression, catastrophic 4 U stop on the tick grid, no target', () => {
  const b = buildInsert({ trade_date: '2026-11-30', fired_at: '2026-11-30 11:05:00', px_t: 21000, u_t: 38.7, swing_wick: 20980.5 }, {});
  assert.match(b.sql, /'SHADOW','SHADOW'/);
  assert.equal(b.params[8], GRIND_SUPPRESSION);
  assert.ok(GRIND_SUPPRESSION.startsWith('GUARD_'), 'the switch gate promotion query skips GUARD_% rows');
  assert.equal(GRIND_UP_SHADOW.catStopU, 4);
  assert.equal(b.stop, 20845);                      // 21000 - 4 x 38.7 = 20845.2 -> floored to the tick grid
  assert.equal(b.entry, 21000);
  assert.equal(b.t1, 26000);
  assert.equal(b.params[3], '2026-11-30 15:55:00');
});
await t('buildInsert refuses a row with no price or no volatility unit', () => {
  assert.equal(buildInsert({ trade_date: '2026-11-30', fired_at: '2026-11-30 11:05:00', px_t: 21000, u_t: 0, swing_wick: 20990 }, {}), null);
  assert.equal(buildInsert({ trade_date: '2026-11-30', fired_at: '2026-11-30 11:05:00', px_t: null, u_t: 30, swing_wick: 20990 }, {}), null);
});
await t('isLate: fresh passes, late detection / late arrival / unknown timing are skipped', () => {
  assert.equal(isLate({ late_sec: 6, age_sec: 8 }), false);
  assert.equal(isLate({ late_sec: 400, age_sec: 8 }), true);
  assert.equal(isLate({ late_sec: 6, age_sec: 3600 }), true);
  assert.equal(isLate({ late_sec: null, age_sec: 8 }), true);
});
await t('isOrderEligible refuses GRIND_UP_ first (whatever the kill switch / roster state)', async () => {
  const r = await isOrderEligible(GRIND_SETUP_TYPE, null);
  assert.equal(r.eligible, false);
  assert.match(r.reason, /SHADOW-only research/);
});
await t('wantsMarketEntry: true, so fire_sim simulates the research entry (the close at T) as a market fill (cv-126); the order path never sees the row', () => {
  assert.equal(wantsMarketEntry({ setup_type: GRIND_SETUP_TYPE }), true);
});
await t('INSERT dry-run against the real schema (rolled back)', async () => {
  const c = await getClient();
  try {
    await c.query('BEGIN');
    const tags = await computeFireTags('2026-11-27', 'RTH', 11 * 60 + 5);
    const b = buildInsert({ trade_date: '2026-11-27', fired_at: '2026-11-27 11:05:00', px_t: 21000, u_t: 38.7, swing_wick: 20980.5 }, tags);
    const r = await c.query(b.sql, b.params);
    assert.equal(r.rows.length, 1);
    const row = (await c.query('SELECT setup_type, status, origin_status, suppression_reason, stop_level::float AS s, entry_zone_low::float AS e, expires_at::text AS x FROM active_setups WHERE id = $1', [r.rows[0].id])).rows[0];
    assert.deepEqual([row.setup_type, row.status, row.origin_status, row.suppression_reason, row.s, row.e, row.x],
      ['GRIND_UP_LONG', 'SHADOW', 'SHADOW', 'GUARD_SHADOW_ONLY', 20845, 21000, '2026-11-27 13:10:00']);
    // a SECOND event the same day must also get its row (the partial unique index on (trade_date, setup_type, status) exempts GUARD_% SHADOW rows; design review must-fix 1)
    const b2 = buildInsert({ trade_date: '2026-11-27', fired_at: '2026-11-27 12:31:00', px_t: 21040, u_t: 36.1, swing_wick: 21020 }, tags);
    const r2 = await c.query(b2.sql, b2.params);
    assert.equal(r2.rows.length, 1, 'second same-day GRIND row was dropped by ON CONFLICT');
    const ev = await c.query(`INSERT INTO grind_live_events (trade_date, t_sec, fired_at, px_t, swing_wick, decision_hash, detected_at) VALUES ('2026-11-27', 61500, '2026-11-27 11:05:00', 21000, 20980.5, 'test', NOW()) RETURNING id`);
    assert.equal(ev.rows.length, 1);
  } finally {
    await c.query('ROLLBACK');
    c.release();
  }
});
console.log(`test_grind_up_shadow: ${n} passed`);
process.exit(0);
