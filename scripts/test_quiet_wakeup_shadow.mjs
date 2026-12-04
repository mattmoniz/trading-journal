#!/usr/bin/env node
// Safety net for QUIET_WAKEUP_LONG / _SHORT SHADOW rows (server/services/quietWakeupShadow.js; docs/QUIET_WAKEUP_PREREG_20261204.md section 12). Writes NOTHING that
// persists: the INSERT and the resolver geometry are dry-run against the real schema inside a transaction that is always rolled back (cv-076). Checks that the
// row can never become an order (cv-131) and that a second same-day event still gets its own row.
import assert from 'node:assert/strict';
import { buildInsert, isLate, isAfterExit, priceMismatch, fireTagArgs, setupTypeOf, QUIET_SUPPRESSION } from '../server/services/quietWakeupShadow.js';
import { getClient } from '../server/db.js';
import { computeFireTags } from '../server/services/fireTags.js';
import { isOrderEligible } from '../server/services/sierraChart/orderEligibility.js';
import { wantsMarketEntry } from '../server/services/sierraChart/orderSweep.js';
import { isAmtTellSimExempt, isQuietWakeupType, DESIGNED_TIMEOUT_EXIT_PREFIXES, setupKind, mmFamily } from '../server/config/setupTypes.js';
import { classifySimExitModel } from '../server/lib/simExitModel.js';

let n = 0;
const t = (name, fn) => Promise.resolve(fn()).then(() => { n++; console.log('  ok ', name); });
const short = { trade_date: '2026-12-04', part: 'GLX', fired_at: '2026-12-03 21:38:00', expires_at: '2026-12-03 23:38:00', dir: -1, px_t: 27280, stop_px: 27509.25, target_px: 27050.75 };
const long = { trade_date: '2026-12-04', part: 'RTH', fired_at: '2026-12-04 11:05:00', expires_at: '2026-12-04 13:05:00', dir: 1, px_t: 27000, stop_px: 26771, target_px: 27229 };

await t('type helpers: prefix, never sim-exempt, designed timeout, its own market-mechanics unit, STOP_TARGET_EXPIRY in fire_sim', () => {
  assert.equal(setupTypeOf(-1), 'QUIET_WAKEUP_SHORT');
  assert.equal(setupTypeOf(1), 'QUIET_WAKEUP_LONG');
  assert.ok(isQuietWakeupType('QUIET_WAKEUP_SHORT') && !isQuietWakeupType('GRIND_UP_LONG'));
  assert.ok(DESIGNED_TIMEOUT_EXIT_PREFIXES.includes('QUIET_WAKEUP_'));
  process.env.DTC_AUTO_REARM_SAFE = 'true';
  assert.equal(isAmtTellSimExempt('QUIET_WAKEUP_LONG'), false, 'never sim-exempt');
  assert.equal(setupKind('QUIET_WAKEUP_LONG'), 'MARKET_MECHANICS');
  assert.equal(mmFamily('QUIET_WAKEUP_SHORT'), 'QUIET_WAKEUP');
  assert.equal(classifySimExitModel({ setup_type: 'QUIET_WAKEUP_LONG', price_at_detection: 27000, entry_zone_low: 27000, entry_zone_high: 27000, t1_level: 27229 }), 'STOP_TARGET_EXPIRY');
});
await t('buildInsert: SHADOW / SHADOW, GUARD_ suppression, real stop and target, expiry from the event', () => {
  const b = buildInsert(short, {});
  assert.match(b.sql, /'SHADOW','SHADOW'/);
  assert.equal(b.params[8], QUIET_SUPPRESSION);
  assert.ok(QUIET_SUPPRESSION.startsWith('GUARD_'));
  assert.deepEqual([b.setupType, b.entry, b.stop, b.t1, b.params[3]], ['QUIET_WAKEUP_SHORT', 27280, 27509.25, 27050.75, '2026-12-03 23:38:00']);
});
await t('buildInsert refuses wrong-side geometry and missing prices', () => {
  assert.equal(buildInsert({ ...short, stop_px: 27000 }, {}), null);
  assert.equal(buildInsert({ ...long, target_px: 26900 }, {}), null);
  assert.equal(buildInsert({ ...long, px_t: null }, {}), null);
});
await t('isLate / isAfterExit / priceMismatch', () => {
  assert.equal(isLate({ late_sec: 6, age_sec: 8 }), false);
  assert.equal(isLate({ late_sec: 400, age_sec: 8 }), true);
  assert.equal(isLate({ late_sec: null, age_sec: 8 }), true);
  assert.equal(isAfterExit(short), false);
  assert.equal(isAfterExit({ ...short, expires_at: '2026-12-03 21:38:00' }), true);
  assert.equal(priceMismatch(short, 27282), false);
  assert.equal(priceMismatch(short, 27330), true);           // 50 pts off a 229-pt barrier: more than 10 percent
  assert.equal(priceMismatch(short, null), true);
});
await t('fireTagArgs: RTH minute of day; Globex minutes since 18:00', () => {
  assert.deepEqual(fireTagArgs(long), ['RTH', 11 * 60 + 5]);
  assert.deepEqual(fireTagArgs(short), ['GLOBEX', 3 * 60 + 38]);
  assert.deepEqual(fireTagArgs({ ...short, fired_at: '2026-12-04 03:10:00' }), ['GLOBEX', 6 * 60 + 3 * 60 + 10]);
});
await t('isOrderEligible refuses QUIET_WAKEUP_ first (whatever the kill switch / roster state)', async () => {
  for (const st of ['QUIET_WAKEUP_LONG', 'QUIET_WAKEUP_SHORT']) {
    const r = await isOrderEligible(st, null);
    assert.equal(r.eligible, false);
    assert.match(r.reason, /SHADOW-only forward log/);
  }
});
await t('wantsMarketEntry: true (fire_sim enters at the next bar open, as the research ride; cv-126)', () => {
  assert.equal(wantsMarketEntry({ setup_type: 'QUIET_WAKEUP_SHORT' }), true);
});
await t('INSERT dry-run against the real schema (rolled back), incl. a second same-day row and an event row', async () => {
  const c = await getClient();
  try {
    await c.query('BEGIN');
    const tags = await computeFireTags('2026-12-03', ...fireTagArgs(long));
    const b = buildInsert({ ...long, trade_date: '2026-12-03', fired_at: '2026-12-03 11:05:00', expires_at: '2026-12-03 13:05:00' }, tags);
    const r = await c.query(b.sql, b.params);
    assert.equal(r.rows.length, 1);
    const row = (await c.query('SELECT setup_type, status, origin_status, suppression_reason, stop_level::float AS s, t1_level::float AS t, entry_zone_low::float AS e, expires_at::text AS x FROM active_setups WHERE id = $1', [r.rows[0].id])).rows[0];
    assert.deepEqual([row.setup_type, row.status, row.origin_status, row.suppression_reason, row.s, row.t, row.e, row.x],
      ['QUIET_WAKEUP_LONG', 'SHADOW', 'SHADOW', 'GUARD_SHADOW_ONLY', 26771, 27229, 27000, '2026-12-03 13:05:00']);
    const b2 = buildInsert({ ...long, trade_date: '2026-12-03', fired_at: '2026-12-03 14:31:00', expires_at: '2026-12-03 16:31:00' }, tags);
    assert.equal((await c.query(b2.sql, b2.params)).rows.length, 1, 'second same-day row was dropped by ON CONFLICT');
    const ev = await c.query(`INSERT INTO quiet_wakeup_events (trade_date, part, fired_at, dir, px_t, origin, decision_hash, detected_at) VALUES ('2026-12-03', 'RTH', '2026-12-03 11:05:00', 1, 27000, 'QUIET', 'test', NOW()) RETURNING id`);
    assert.equal(ev.rows.length, 1);
  } finally {
    await c.query('ROLLBACK');
    c.release();
  }
});
console.log(`test_quiet_wakeup_shadow: ${n} passed`);
process.exit(0);
