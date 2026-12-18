#!/usr/bin/env node
// Safety net for Sim1 Prop-Mirror lineup:
//   - OOB_ORB (MNQ/MES <= $200)
//   - VOL_CONTROL_CLOSE (MNQ <= $200 only; MES orders skipped)
//   - STRONG_OPEN (MNQ <= $200 only)
//   - BREAK_RUN / BREAK_RETEST paused (enabled=false)
//   - Cushion sizing: 1 -> 2 micros at +$1,200 realized equity, drop back to 1 below +$900 (Sim1 only, fail-closed to 1).
import assert from 'node:assert/strict';
import {
  PROP_CUSHION_SIZING, isPropPortfolioSetup, classifyVolRegime, computeCushionState, resolveEntryQuantity,
} from '../server/services/sierraChart/propCushionSizing.js';
import { STRONG_OPEN_ORDERS, decideEntry as decideSO } from '../server/services/openHalfHourOrders.js';
import { VOL_CONTROL_CLOSE_ORDERS, decideEntry as decideVC } from '../server/services/volControlCloseOrders.js';
import { BREAK_RUN_ORDERS } from '../server/services/breakRunOrders.js';
import { getClient } from '../server/db.js';

let n = 0;
const t = (name, fn) => Promise.resolve(fn()).then(() => { n++; console.log('  ok ', name); });

await t('prop-mirror service configs: $200 caps, MNQ-only VOL_CONTROL orders, BREAK_RUN down weeks only + one position', () => {
  assert.equal(STRONG_OPEN_ORDERS.enabled, true);
  assert.equal(STRONG_OPEN_ORDERS.maxStopUsd, null); // uncapped on Sim1 2026-12-14 (user)
  assert.equal(VOL_CONTROL_CLOSE_ORDERS.enabled, true);
  assert.equal(VOL_CONTROL_CLOSE_ORDERS.maxStopUsd, null);   // uncapped 2026-12-14 (user)
  assert.deepEqual(VOL_CONTROL_CLOSE_ORDERS.orderRoots, ['NQ', 'ES']);   // MES back on 2026-12-14 (user)
  assert.deepEqual(VOL_CONTROL_CLOSE_ORDERS.roots, ['NQ', 'ES']);
  assert.deepEqual([BREAK_RUN_ORDERS.enabled, BREAK_RUN_ORDERS.downWeekOnly, BREAK_RUN_ORDERS.allowSameDirectionStack], [true, true, false]);   // back ON 2026-12-17 (user): down weeks only, one MNQ position
});

await t('STRONG_OPEN decideEntry: uncapped (2026-12-14) - a wide stop enters; the cap check still works when a cap is set', () => {
  const ctx = { off: false, sim: true, armed: true, busy: false, lastClose: 27000, earlyClose: false };
  const okEv = { state: 'OK', action: 'LONG', dir: 1, trade_date: '2026-12-14', fired_at: '2026-12-14 09:59:00', expires_at: '2026-12-14 11:59:00', px_ref: 27000, stop_px: 26900, target_px: 27100, late_sec: 4, age_sec: 5 };
  assert.equal(decideSO(okEv, ctx).action, 'INSERT');
  const wideEv = { ...okEv, stop_px: 26783, target_px: 27217 }; // 217 pt = $434 > $200
  assert.equal(decideSO(wideEv, ctx).action, 'INSERT');
  const d = decideSO(wideEv, ctx, { ...STRONG_OPEN_ORDERS, maxStopUsd: 200 });
  assert.deepEqual(d, { action: 'SKIP', state: 'SKIPPED_STOP_CAP' });
});

await t('VOL_CONTROL_CLOSE decideEntry: uncapped + MES on (2026-12-14); the cap and MES-off branches still work when configured', () => {
  const ctx = { off: false, sim: true, armed: true, busy: false, lastClose: 27000, earlyClose: false, rosterLogOnly: false };
  const okNq = { root: 'NQ', state: 'OK', action: 'LONG', dir: 1, adr20: 660, late_sec: 2, age_sec: 5 }; // 0.15 * 660 * $2 = $198 <= $200
  assert.equal(decideVC(okNq, ctx).action, 'INSERT');
  const wideNq = { ...okNq, adr20: 880 }; // 0.15 * 880 * $2 = $264 > $200
  assert.equal(decideVC(wideNq, ctx).action, 'INSERT');
  const capped = { ...VOL_CONTROL_CLOSE_ORDERS, maxStopUsd: 200, orderRoots: ['NQ'] };
  assert.deepEqual(decideVC(wideNq, ctx, capped), { action: 'SKIP', state: 'SKIPPED_STOP_CAP' });
  const mesEv = { ...okNq, root: 'ES', adr20: 150 };
  assert.deepEqual(decideVC(mesEv, { ...ctx, lastClose: 7200 }, capped), { action: 'SKIP', state: 'SKIPPED_MES_OFF' });
});

await t('isPropPortfolioSetup: strictly OOB_ORB_*, STRONG_OPEN_*, VOL_CONTROL_CLOSE_LONG/SHORT', () => {
  for (const s of ['OOB_ORB_LONG', 'OOB_ORB_SHORT', 'OOB_ORB_MES_LONG', 'OOB_ORB_MES_SHORT', 'STRONG_OPEN_LONG', 'STRONG_OPEN_SHORT', 'VOL_CONTROL_CLOSE_LONG', 'VOL_CONTROL_CLOSE_SHORT']) {
    assert.equal(isPropPortfolioSetup(s), true, s);
  }
  for (const s of ['VOL_CONTROL_CLOSE_MES_LONG', 'BREAK_RUN_ON_LONG', 'GRIND_UP_LONG', 'IB_HIGH_FADE_SHORT', null, '']) {
    assert.equal(isPropPortfolioSetup(s), false, String(s));
  }
});

await t('computeCushionState: exact 1 -> 2 @ +$1200 and drop < +$900 hysteresis', () => {
  assert.deepEqual(computeCushionState([]), { qty: 1, equityUsd: 0, trades: 0, scaledUp: false });
  assert.equal(computeCushionState([600, 599]).qty, 1);           // +1199 -> still 1
  assert.equal(computeCushionState([600, 600]).qty, 2);           // +1200 -> 2!
  assert.equal(computeCushionState([1200, -300]).qty, 2);         // +900 -> stays 2 (hysteresis)
  assert.equal(computeCushionState([1200, -301]).qty, 1);         // +899 -> drops to 1
  assert.equal(computeCushionState([1200, -301, 300]).qty, 1);    // +1199 -> stays 1 until +1200 again
  assert.equal(computeCushionState([1200, -301, 301]).qty, 2);    // +1200 -> back to 2!
});

await t('classifyVolRegime & High-Vol cap: caps qty=1 when ADR20>=2.0% or VX1>=22 or vol unknown', async () => {
  assert.equal(classifyVolRegime({ adr20Pct: 1.45, vx1: 16.5 }).highVol, false);
  assert.equal(classifyVolRegime({ adr20Pct: 1.45, vx1: 16.5 }).regime, 'NORMAL');
  assert.equal(classifyVolRegime({ adr20Pct: 2.0, vx1: 15.0 }).highVol, true);
  assert.equal(classifyVolRegime({ adr20Pct: 1.5, vx1: 22.0 }).highVol, true);
  assert.equal(classifyVolRegime({ adr20Pct: null, vx1: null }).known, false);
  assert.equal(classifyVolRegime({ adr20Pct: null, vx1: null }).regime, 'UNKNOWN');

  // Even at +$1,500 equity (scaledUp), High-Vol or unknown vol must cap qty at 1
  const fakeEqQ = async () => ({ rows: [{ pnl: 1500 }] });
  const rHighAdr = await resolveEntryQuantity('OOB_ORB_LONG', {
    q: fakeEqQ, simFn: () => true, volFn: async () => classifyVolRegime({ adr20Pct: 2.35, vx1: null }),
  });
  assert.equal(rHighAdr.qty, 1);
  assert.match(rHighAdr.reason, /^high_vol_cap_1_/);

  const rHighVx = await resolveEntryQuantity('STRONG_OPEN_LONG', {
    q: fakeEqQ, simFn: () => true, volFn: async () => classifyVolRegime({ adr20Pct: 1.4, vx1: 24.1 }),
  });
  assert.equal(rHighVx.qty, 1);
  assert.match(rHighVx.reason, /VX1=24\.10>=22/);

  const rUnknown = await resolveEntryQuantity('VOL_CONTROL_CLOSE_LONG', {
    q: fakeEqQ, simFn: () => true, volFn: async () => classifyVolRegime({ adr20Pct: null, vx1: null }),
  });
  assert.equal(rUnknown.qty, 1);
  assert.match(rUnknown.reason, /^vol_unknown_cap_1_/);

  const rNormal = await resolveEntryQuantity('OOB_ORB_LONG', {
    q: fakeEqQ, simFn: () => true, volFn: async () => classifyVolRegime({ adr20Pct: 1.45, vx1: 16.0 }),
  });
  assert.equal(rNormal.qty, 2);
});

await t('resolveEntryQuantity: fail-closed off Sim1, on non-prop setup, on DB error, and DB round-trip', async () => {
  const offSim = await resolveEntryQuantity('OOB_ORB_LONG', { simFn: () => false });
  assert.equal(offSim.qty, 1);
  const nonProp = await resolveEntryQuantity('BREAK_RUN_ON_LONG', { simFn: () => true });
  assert.equal(nonProp.qty, 1);
  const errFallback = await resolveEntryQuantity('OOB_ORB_LONG', { simFn: () => true, q: async () => { throw new Error('boom'); } });
  assert.equal(errFallback.qty, 1);

  const client = await getClient();
  const q = (sql, params) => client.query(sql, params);
  const normalVol = async () => classifyVolRegime({ adr20Pct: 1.5, vx1: 16.0 });
  const highVol = async () => classifyVolRegime({ adr20Pct: 2.35, vx1: null });
  try {
    await client.query('BEGIN');
    // Insert 2 synthetic resolved prop trades on 2026-12-15 totaling +$1,250 -> qty=2 in NORMAL vol, qty=1 in HIGH_VOL
    await client.query(`
      INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, price_at_detection, resolution, broker_pnl, resolved_at)
      VALUES
        ('2026-12-15', 'OOB_ORB_LONG', '2026-12-15 10:15:00', '2026-12-15 15:55:00', 'RESOLVED', 'ACTIVE', 27000, 27000, 26920, 27160, 27000, 'TARGET_HIT', 700, '2026-12-15 11:30:00'),
        ('2026-12-15', 'VOL_CONTROL_CLOSE_LONG', '2026-12-15 15:50:00', '2026-12-15 16:00:00', 'RESOLVED', 'ACTIVE', 27100, 27100, 27020, 27500, 27100, 'TIME_EXPIRED', 550, '2026-12-15 15:59:00')
    `);
    const r2 = await resolveEntryQuantity('OOB_ORB_MES_SHORT', { q, simFn: () => true, volFn: normalVol });
    assert.equal(r2.qty, 2);
    assert.equal(r2.equityUsd, 1250);
    const r2Hv = await resolveEntryQuantity('OOB_ORB_MES_SHORT', { q, simFn: () => true, volFn: highVol });
    assert.equal(r2Hv.qty, 1);
    assert.equal(r2Hv.volRegime, 'HIGH_VOL');
    // Add a -$400 loss (equity = +$850 < +$900) -> drops back to qty=1 even in NORMAL vol
    await client.query(`
      INSERT INTO active_setups (trade_date, setup_type, fired_at, expires_at, status, origin_status, entry_zone_low, entry_zone_high, stop_level, t1_level, price_at_detection, resolution, broker_pnl, resolved_at)
      VALUES
        ('2026-12-16', 'STRONG_OPEN_SHORT', '2026-12-16 09:59:00', '2026-12-16 11:59:00', 'RESOLVED', 'ACTIVE', 27100, 27100, 27200, 27000, 27100, 'STOP_HIT', -400, '2026-12-16 10:45:00')
    `);
    const r1 = await resolveEntryQuantity('STRONG_OPEN_LONG', { q, simFn: () => true, volFn: normalVol });
    assert.equal(r1.qty, 1);
    assert.equal(r1.equityUsd, 850);
  } finally {
    await client.query('ROLLBACK');
    client.release();
  }
});

console.log(`\nALL ${n} PROP CUSHION SIZING TESTS PASSED (since ${PROP_CUSHION_SIZING.sinceDate})`);
process.exit(0);
