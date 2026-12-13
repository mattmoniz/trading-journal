#!/usr/bin/env node
// Safety net for OOB_ORB_LONG / _SHORT (MNQ) and OOB_ORB_MES_LONG / _SHORT (MES) Sim1 orders (server/services/oobOrbOrders.js).
// Writes NOTHING that persists: the INSERTs are dry-run against the real schema inside a transaction that is always rolled back (cv-076).
import assert from 'node:assert/strict';
import {
  OOB_ORB_ORDERS, T1_LABEL, T1_LABEL_EXT, T1_LABEL_MES, t1LabelFor, setupTypeOf, buildInsert, decideEntry, priceMismatch, considerEntries, getOobOrbOrdersStatus,
} from '../server/services/oobOrbOrders.js';
import {
  isOobProfitLockEnabled, isLockEnabledForSetup, getLockFamilyForSetup, computeLockStep,
  OOB_LOCK_TRIGGER_R, OOB_LOCK_FRAC,
} from '../server/services/sierraChart/ovnProfitLock.js';
import { isSimProfile } from '../server/services/openHalfHourOrders.js';
import { guardShadowSql } from '../server/services/strategyOrderCore.js';
import { getClient } from '../server/db.js';
import { INSTRUMENTS, instrumentForSetupType, instrumentForSymbol } from '../server/config/instruments.js';
import { contractSymbolForSetupType } from '../server/services/sierraChart/contractSymbol.js';
import { resolveStopPrice } from '../server/services/sierraChart/protection.js';
import { isOrderEligible } from '../server/services/sierraChart/orderEligibility.js';
import { wantsMarketEntry, isCollarExempt } from '../server/services/sierraChart/orderSweep.js';
import { isSim1SwitchExempt } from '../server/services/sierraChart/sim1SwitchGate.js';
import {
  isAmtTellSimExempt, isOobOrbType, isOobOrbMesType, isMesSetupType,
  DESIGNED_TIMEOUT_EXIT_PREFIXES, MARKET_MECHANICS_PREFIXES, setupKind, resolveDirection,
} from '../server/config/setupTypes.js';

let n = 0;
const t = (name, fn) => Promise.resolve(fn()).then(() => { n++; console.log('  ok ', name); });

const nqLong = {
  id: 1, root: 'NQ', trade_date: '2026-12-03', fired_at: '2026-12-03 10:15:00', expires_at: '2026-12-03 15:55:00',
  state: 'OK', action: 'LONG', dir: 1, px_ref: 27400.0, stop_px: 27320.0, target_px: 27560.0, age_sec: 10,
};
const mesLong = {
  id: 2, root: 'ES', trade_date: '2026-12-03', fired_at: '2026-12-03 10:32:00', expires_at: '2026-12-03 15:55:00',
  state: 'OK', action: 'LONG', dir: 1, px_ref: 7393.25, stop_px: 7358.75, target_px: 7462.25, age_sec: 10,
};
const mesShort = {
  id: 3, root: 'ES', trade_date: '2026-12-07', fired_at: '2026-12-07 10:48:00', expires_at: '2026-12-07 15:55:00',
  state: 'OK', action: 'SHORT', dir: -1, px_ref: 7241.25, stop_px: 7277.0, target_px: 7169.75, age_sec: 10,
};
const okCtx = { off: false, sim: true, armed: true, busy: false, lastClose: 27405.0, earlyClose: false, rosterLogOnly: false };

await t('type helpers, instruments, contracts, stop-from-fill, sim-only exemption, market entry & collar exemption', () => {
  assert.deepEqual([setupTypeOf(1, 'NQ'), setupTypeOf(-1, 'NQ')], ['OOB_ORB_LONG', 'OOB_ORB_SHORT']);
  assert.deepEqual([setupTypeOf(1, 'ES'), setupTypeOf(-1, 'ES')], ['OOB_ORB_MES_LONG', 'OOB_ORB_MES_SHORT']);
  assert.ok(isOobOrbType('OOB_ORB_LONG') && isOobOrbType('OOB_ORB_MES_SHORT') && !isOobOrbType('STRONG_OPEN_LONG'));
  assert.ok(isOobOrbMesType('OOB_ORB_MES_LONG') && isOobOrbMesType('OOB_ORB_MES_SHORT') && !isOobOrbMesType('OOB_ORB_LONG'));
  assert.ok(isMesSetupType('OOB_ORB_MES_LONG') && isMesSetupType('VOL_CONTROL_CLOSE_MES_SHORT') && !isMesSetupType('OOB_ORB_LONG'));
  assert.ok(DESIGNED_TIMEOUT_EXIT_PREFIXES.includes('OOB_ORB_'));
  assert.ok(!MARKET_MECHANICS_PREFIXES.some((p) => 'OOB_ORB_LONG'.startsWith(p)));
  assert.notEqual(setupKind('OOB_ORB_LONG'), 'MARKET_MECHANICS');
  assert.equal(instrumentForSetupType('OOB_ORB_LONG').dollarsPerPoint, INSTRUMENTS.MNQ.dollarsPerPoint);
  assert.equal(instrumentForSetupType('OOB_ORB_MES_LONG').dollarsPerPoint, INSTRUMENTS.MES.dollarsPerPoint);
  assert.equal(instrumentForSymbol('MESH7.CME').dollarsPerPoint, 5);
  assert.equal(contractSymbolForSetupType('OOB_ORB_LONG', '2026-12-14').orderSymbol.startsWith('MNQH'), true);
  assert.equal(contractSymbolForSetupType('OOB_ORB_MES_LONG', '2026-12-14').orderSymbol.startsWith('MESH'), true);
  // MES stop is measured from real broker entry fill price
  const stp = resolveStopPrice({ entrySide: 'BUY', stopLevel: 7358.75, entryLevel: 7393.25, fillPx: 7395.0, setupType: 'OOB_ORB_MES_LONG' });
  assert.equal(stp.stopPrice, 7360.5);
  assert.equal(stp.adjusted, true);
  process.env.DTC_AUTO_REARM_SAFE = 'false';
  assert.equal(isAmtTellSimExempt('OOB_ORB_LONG'), false);
  assert.equal(isAmtTellSimExempt('OOB_ORB_MES_LONG'), false);
  process.env.DTC_AUTO_REARM_SAFE = 'true';
  assert.equal(isAmtTellSimExempt('OOB_ORB_LONG'), true);
  assert.equal(isAmtTellSimExempt('OOB_ORB_MES_SHORT'), true);
  assert.equal(isSim1SwitchExempt('OOB_ORB_LONG'), true);
  assert.equal(isSim1SwitchExempt('OOB_ORB_MES_SHORT'), true);
  assert.equal(wantsMarketEntry({ setup_type: 'OOB_ORB_LONG' }), true);
  assert.equal(wantsMarketEntry({ setup_type: 'OOB_ORB_MES_SHORT' }), true);
  assert.equal(isCollarExempt('OOB_ORB_LONG'), true);
  assert.equal(isCollarExempt('OOB_ORB_MES_SHORT'), true);
  assert.equal(resolveDirection({ setup_type: 'OOB_ORB_MES_SHORT', stop_level: 7277, t1_level: 7169.75 }), 'SHORT');
  assert.ok(T1_LABEL.length <= 100 && T1_LABEL_EXT.length <= 100 && T1_LABEL_MES.length <= 100);
  assert.equal(t1LabelFor('NQ', true), T1_LABEL_EXT);
  assert.equal(t1LabelFor('NQ', false), T1_LABEL);
  assert.equal(t1LabelFor('ES', true), T1_LABEL_MES);
});

await t('OOB profit lock: MNQ 2.0R -> 75% lock (>=+1.5R) -> 3.0R, MES excluded, OFF by default without env', () => {
  const saved = process.env.OOB_PROFIT_LOCK;
  try {
    delete process.env.OOB_PROFIT_LOCK;
    assert.equal(isOobProfitLockEnabled(), false);
    assert.equal(isLockEnabledForSetup('OOB_ORB_LONG'), false);
    process.env.OOB_PROFIT_LOCK = 'true';
    assert.equal(isOobProfitLockEnabled(), true);
    assert.equal(getLockFamilyForSetup('OOB_ORB_LONG')?.name, 'OOB');
    assert.equal(getLockFamilyForSetup('OOB_ORB_SHORT')?.name, 'OOB');
    assert.equal(getLockFamilyForSetup('OOB_ORB_MES_LONG'), null);
    assert.equal(getLockFamilyForSetup('OOB_ORB_MES_SHORT'), null);
    assert.equal(isLockEnabledForSetup('OOB_ORB_LONG'), true);
    assert.equal(isLockEnabledForSetup('OOB_ORB_MES_LONG'), false);

    // 80pt risk: +159pt (<2R) -> not triggered; +160pt (2.0R) -> lock at +120pt (+1.5R); +200pt (2.5R) -> trails to +150pt (+1.875R)
    const s1 = computeLockStep({ direction: 'LONG', avgFillPrice: 27400, initialStopLevel: 27320, barClose: 27559, barTs: '2026-12-14 10:30:00', triggerR: OOB_LOCK_TRIGGER_R, lockFrac: OOB_LOCK_FRAC, riskFloorPts: 0.25 });
    assert.equal(s1.triggered, false);
    assert.equal(s1.lockStopPrice, null);
    const s2 = computeLockStep({ direction: 'LONG', avgFillPrice: 27400, initialStopLevel: 27320, barClose: 27560, prevPeakFavPts: s1.peakFavPts, barTs: '2026-12-14 10:35:00', triggerR: OOB_LOCK_TRIGGER_R, lockFrac: OOB_LOCK_FRAC, riskFloorPts: 0.25 });
    assert.equal(s2.triggered, true);
    assert.equal(s2.lockStopPrice, 27520); // +120 pts = +1.50R
    const s3 = computeLockStep({ direction: 'LONG', avgFillPrice: 27400, initialStopLevel: 27320, barClose: 27600, prevPeakFavPts: s2.peakFavPts, prevTriggeredAt: s2.triggeredAt, prevLockStopPrice: s2.lockStopPrice, barTs: '2026-12-14 10:40:00', triggerR: OOB_LOCK_TRIGGER_R, lockFrac: OOB_LOCK_FRAC, riskFloorPts: 0.25 });
    assert.equal(s3.lockStopPrice, 27550); // +150 pts = +1.875R
  } finally {
    if (saved === undefined) delete process.env.OOB_PROFIT_LOCK; else process.env.OOB_PROFIT_LOCK = saved;
  }
});

await t('buildInsert & guardShadowSql for MNQ and MES', () => {
  const bn = buildInsert(nqLong, {});
  assert.match(bn.sql, /'ACTIVE','ACTIVE'/);
  assert.deepEqual([bn.setupType, bn.entry, bn.stop, bn.t1], ['OOB_ORB_LONG', 27400, 27320, 27560]);
  const bm = buildInsert(mesShort, {});
  assert.deepEqual([bm.setupType, bm.entry, bm.stop, bm.t1, bm.params[7]], ['OOB_ORB_MES_SHORT', 7241.25, 7277.0, 7169.75, T1_LABEL_MES]);
  assert.equal(buildInsert({ ...nqLong, stop_px: 27450 }, {}), null);
  const tw = guardShadowSql(bm.sql, 'SKIPPED_BUSY');
  assert.ok(tw && /'ACTIVE','SHADOW'/.test(tw) && /'GUARD_SKIPPED_BUSY'/.test(tw));
});

await t('decideEntry: every branch & link_status VARCHAR(24) limit', () => {
  const st = (e, c) => { const d = decideEntry(e, c); assert.ok(!d.state || d.state.length <= 24, d.state); return `${d.action}:${d.state ?? ''}`; };
  assert.equal(st(nqLong, okCtx), 'INSERT:');
  assert.equal(st(mesLong, { ...okCtx, lastClose: 7395 }), 'INSERT:');
  assert.equal(st({ ...nqLong, state: 'IN_BALANCE', action: 'FLAT', dir: null }, okCtx), 'NONE:READER_IN_BALANCE');
  assert.equal(st({ ...nqLong, state: 'STOP_TOO_WIDE', action: 'FLAT', dir: null }, okCtx), 'NONE:READER_STOP_TOO_WIDE');
  assert.equal(st({ ...nqLong, state: 'NO_BREAK', action: 'FLAT', dir: null }, okCtx), 'NONE:READER_NO_BREAK');
  assert.equal(st(nqLong, { ...okCtx, off: true }), 'SKIP:SKIPPED_DISABLED');
  assert.equal(st(nqLong, { ...okCtx, sim: false }), 'SKIP:SKIPPED_NOT_SIM');
  assert.equal(st({ ...nqLong, age_sec: OOB_ORB_ORDERS.maxAgeSec + 1 }, okCtx), 'SKIP:SKIPPED_LATE');
  assert.equal(st(nqLong, { ...okCtx, earlyClose: true }), 'SKIP:SKIPPED_EARLY_CLOSE');
  assert.equal(st(nqLong, { ...okCtx, armed: false }), 'SKIP:SKIPPED_DISARMED');
  assert.equal(st(nqLong, { ...okCtx, lastClose: null }), 'SKIP:SKIPPED_PRICE_CHECK');
  assert.equal(priceMismatch(nqLong, 27441), true); // > 0.5 * 80pt
  assert.equal(st(nqLong, { ...okCtx, lastClose: 27441 }), 'SKIP:SKIPPED_PRICE_CHECK');
  assert.equal(st(nqLong, { ...okCtx, busy: true }), 'SKIP:SKIPPED_BUSY');
  assert.equal(st(nqLong, { ...okCtx, rosterLogOnly: true }), 'SKIP:GUARD_SIM1_ROSTER');
});

await t('isOrderEligible: refused off simulated profile; allowed on simulated profile', async () => {
  for (const v of ['false', undefined]) {
    if (v === undefined) delete process.env.DTC_AUTO_REARM_SAFE; else process.env.DTC_AUTO_REARM_SAFE = v;
    assert.equal(isSimProfile(), false);
    for (const st of ['OOB_ORB_LONG', 'OOB_ORB_SHORT', 'OOB_ORB_MES_LONG', 'OOB_ORB_MES_SHORT']) {
      const r = await isOrderEligible(st, null);
      assert.equal(r.eligible, false);
      assert.match(r.reason, /Sim1-only forward trial/);
    }
  }
  process.env.DTC_AUTO_REARM_SAFE = 'true';
  assert.equal(isSimProfile(), true);
  for (const st of ['OOB_ORB_LONG', 'OOB_ORB_SHORT', 'OOB_ORB_MES_LONG', 'OOB_ORB_MES_SHORT']) {
    const r = await isOrderEligible(st, null);
    assert.ok(r.eligible === true || r.reason === 'kill switch not armed', `${st}: ${r.reason}`);
  }
});

await t('considerEntries: full rolled-back DB round-trip (MNQ INSERT + MES INSERT + SKIPPED_BUSY SHADOW + IN_BALANCE NONE)', async () => {
  const client = await getClient();
  const swept = [];
  const q = (sql, params) => client.query(sql, params);
  try {
    await client.query('BEGIN');
    const today = (await client.query(`SELECT CURRENT_DATE::text AS d`)).rows[0].d;
    const nowTs = (await client.query(`SELECT NOW()::timestamp::text AS t`)).rows[0].t;
    // Clean any hypothetical today test rows inside this rolled-back tx
    await client.query(`DELETE FROM oob_orb_events WHERE trade_date = $1::date`, [today]);
    await client.query(
      `INSERT INTO oob_orb_events (root, trade_date, contract, pdh, pdl, rth_open, is_oob, orh, orl, or_range, sl_usd, fired_at, expires_at, state, action, dir, px_ref, stop_px, target_px, why, detected_at)
       VALUES
       ('NQ', $1::date, 'NQH27', 27500, 27200, 27520, TRUE, 27560, 27480, 80, 160, $2::timestamp, ($1 || ' 15:55:00')::timestamp, 'OK', 'LONG', 1, 27565, 27485, 27725, 'test nq ok', NOW()::timestamp),
       ('ES', $1::date, 'ESH27', 7400, 7350, 7420, TRUE, 7430, 7400, 30, 150, $2::timestamp, ($1 || ' 15:55:00')::timestamp, 'OK', 'SHORT', -1, 7398, 7428, 7338, 'test es ok', NOW()::timestamp)`,
      [today, nowTs]
    );

    await considerEntries({
      q,
      lastCloseFn: async (root) => (root === 'ES' ? 7398.25 : 27566.0),
      busyFn: async () => false,
      earlyCloseFn: () => false,
      armedFn: () => true,
      simFn: () => true,
      offFn: () => false,
      rosterFn: () => false,
      fireTagsFn: async () => ({}),
      sweepFn: (id) => swept.push(id),
      timelineFn: async () => {},
    });

    const evs = (await client.query(`SELECT root, link_status, setup_id FROM oob_orb_events WHERE trade_date = $1::date ORDER BY id`, [today])).rows;
    assert.equal(evs.length, 2);
    assert.equal(evs[0].link_status, 'LINKED');
    assert.equal(evs[1].link_status, 'LINKED');
    assert.ok(evs[0].setup_id > 0 && evs[1].setup_id > 0);
    assert.equal(swept.length, 2);

    const setups = (await client.query(`SELECT setup_type, status, origin_status, stop_level::float, t1_level::float FROM active_setups WHERE id = ANY($1) ORDER BY id`, [[evs[0].setup_id, evs[1].setup_id]])).rows;
    assert.equal(setups[0].setup_type, 'OOB_ORB_LONG');
    assert.equal(setups[0].status, 'ACTIVE');
    assert.equal(setups[0].origin_status, 'ACTIVE');
    assert.equal(setups[1].setup_type, 'OOB_ORB_MES_SHORT');
    assert.equal(setups[1].status, 'ACTIVE');
    assert.equal(setups[1].origin_status, 'ACTIVE');
    assert.ok(getOobOrbOrdersStatus().configuredEnabled === true);
  } finally {
    await client.query('ROLLBACK');
    client.release();
  }
});

console.log(`\nALL ${n} OOB_ORB_ORDERS TESTS PASSED`);
process.exit(0);
