#!/usr/bin/env node
// Tests for LEVEL_FADE_ROWS_OFF (setupEligibility.js, user 2026-12-17: 'turn off the level fade trades from firing in shadow. I just want to track the levels alone and use them as
// reference for setups when applicable'). Predicate truth table, the kill switch, the fire-once gated_candidates log, the shadowPersister filter (run with an intercepted DB: no real
// read or write), and a source check that every active_setups insert site able to carry a `_FADE` type is gated. No real DB access, no network.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { LEVEL_FADE_ROWS_OFF, SIM_FORWARD_TEST, isLevelFadeRowOff } from '../server/services/setupEligibility.js';
import { setQueryInterceptor } from '../server/db.js';
import { logGatedCandidateOnce } from '../server/services/acdCandidateBuilder.js';
import { persistShadowCandidates } from '../server/services/shadowPersister.js';

let passed = 0;
async function check(name, fn) { await fn(); passed++; console.log(`ok  ${name}`); }
const seen = [];
setQueryInterceptor(async (text, params) => { seen.push({ sql: String(text).replace(/\s+/g, ' ').trim(), params }); return { rows: [], rowCount: 0 }; });
const inserts = () => seen.filter((q) => /^INSERT INTO active_setups/i.test(q.sql));
const gated = (gate) => seen.filter((q) => /^INSERT INTO gated_candidates/i.test(q.sql) && q.params?.[2] === gate);

try {
  await check('predicate: every _FADE type (RTH, Globex, overnight, trail, gap variants, VWAP / zone-edge fades, forward-test fades) is off', () => {
    for (const t of ['PD_VAH_FADE_SHORT', 'PD_VAL_FADE_LONG', 'PD_POC_FADE_LONG_TRAIL', 'CAM_S2_FADE_LONG_TRAIL', 'FLOOR_R1_FADE_SHORT_TRAIL', 'PD_VAL_FADE_LONG_OVERNIGHT',
      'MONTHLY_VWAP_FADE_SHORT_OVERNIGHT', 'FLOOR_R1_FADE_SHORT_OVERNIGHT', 'WPP_FADE_SHORT_GAP_UP', 'OR5_LOW_FADE_LONG_GAP_DOWN', 'GLOBEX_VWAP_FADE_LONG', 'GLOBEX_VWAP_FADE_SHORT',
      'RTH_VWAP_FADE_SHORT', 'OR5_MID_FADE_SHORT', '2D_POC_FADE_SHORT', '10D_IB_MID_FADE_SHORT_OVERNIGHT', 'IB_MID_SCALP_FADE_LONG', 'ZONE_EDGE_FADE']) assert.equal(isLevelFadeRowOff(t), true, t);
    // The 7 forward-test fades left SIM_FORWARD_TEST the same day (2026-12-17, user 'remove them from the test'); they and any fade still listed there are off too.
    for (const t of ['IB_HIGH_FADE_SHORT', 'FLOOR_PIVOT_FADE_SHORT_OVERNIGHT', 'PD_SESSION_MID_FADE_SHORT_OVERNIGHT', 'CAM_S1_FADE_LONG', 'PD_LOW_FADE_SHORT', 'FLOOR_R3_FADE_SHORT']) assert.equal(isLevelFadeRowOff(t), true, t);
    for (const t of [...SIM_FORWARD_TEST.keys()].filter((x) => x.includes('_FADE'))) assert.equal(isLevelFadeRowOff(t), true, `forward-test fade ${t} has no exemption`);
  });

  await check('predicate: non-fade types and junk stay on (MAGNET, STOP_SWEEP, VALUE_AREA_RESPONSIVE, flows, tells, IB, roster seats)', () => {
    for (const t of ['GLOBEX_VWAP_MAGNET_LONG', 'VWAP_MAGNET_SHORT', 'STOP_SWEEP_LONG', 'STOP_SWEEP_SHORT', 'VALUE_AREA_RESPONSIVE_LONG', 'FAILED_SWEEP_REVERSAL_SHORT', 'C_PAIRED_SHORT',
      'IB_BEARISH', 'IB_BULLISH', 'IB_LOW_PNR_SHORT', 'STACK_VOL_BREAK_LIVE_LONG', 'MOMENTUM_60m_60m_TREND_LONG', 'AMT_TELL_SHORT', 'STRONG_OPEN_LONG', 'BREAK_RUN_ON_LONG',
      'GLOBEX_FLUSH_REVERSAL_LONG', 'POC_ROTATION_JOIN_LONG', 'VACUUM_EXP_LONG', 'MAJOR_PIVOT_DEFENDED_BREAK_SHORT', 'FADE', 'FADE_LONG', 'pd_vah_fade_short', '', null, undefined, 42, {}])
      assert.equal(isLevelFadeRowOff(t), false, String(t));
  });

  await check('kill switch: enabled:false turns every fade back on; only enabled === true counts as on', () => {
    assert.deepEqual({ ...LEVEL_FADE_ROWS_OFF }, { enabled: true, addedDate: '2026-12-17', reason: 'LEVEL_FADE_ROWS_OFF' });
    LEVEL_FADE_ROWS_OFF.enabled = false;
    for (const t of ['PD_VAH_FADE_SHORT', 'PD_POC_FADE_LONG_TRAIL', 'MONTHLY_VWAP_FADE_SHORT_OVERNIGHT', 'ZONE_EDGE_FADE']) assert.equal(isLevelFadeRowOff(t), false, t);
    LEVEL_FADE_ROWS_OFF.enabled = 'true'; assert.equal(isLevelFadeRowOff('PD_VAH_FADE_SHORT'), false, 'a truthy non-boolean is not on');
    LEVEL_FADE_ROWS_OFF.enabled = true; assert.equal(isLevelFadeRowOff('PD_VAH_FADE_SHORT'), true);
  });

  await check('logGatedCandidateOnce writes one gated_candidates row per (trade_date, setup_type, gate), no matter how many polls', async () => {
    seen.length = 0;
    for (let i = 0; i < 5; i++) await logGatedCandidateOnce({ tradeDate: '2026-12-17', setupType: 'PD_VAH_FADE_SHORT', gateName: 'LEVEL_FADE_ROWS_OFF', gateReason: 'x', entry: 1 });
    await logGatedCandidateOnce({ tradeDate: '2026-12-17', setupType: 'PD_VAL_FADE_LONG', gateName: 'LEVEL_FADE_ROWS_OFF', gateReason: 'x', entry: 1 });
    await logGatedCandidateOnce({ tradeDate: '2026-12-18', setupType: 'PD_VAH_FADE_SHORT', gateName: 'LEVEL_FADE_ROWS_OFF', gateReason: 'x', entry: 1 });
    assert.equal(gated('LEVEL_FADE_ROWS_OFF').length, 3);
    assert.equal(LEVEL_FADE_ROWS_OFF.reason.length <= 60, true, 'fits gated_candidates.gate_name VARCHAR(60) (cv-071)');
  });

  const ctxFor = (shadowCandidates) => ({
    todayET: '2026-12-17', firedAtTs: '2026-12-17 10:30:00', firedEtMin: 630, etMin: 630, liveStats: null, active: null, shadowCandidates,
    computeExpiry: () => '2026-12-17 16:00:00', STOP_SWEEP_PAUSED: new Set(),
  });
  const fadeCand = { type: 'GLOBEX_VWAP_FADE_SHORT', direction: 'SHORT', entry: 21000, stop: 21030, target: 20960 };
  const zoneCand = { type: 'ZONE_EDGE_FADE', direction: 'LONG', entry: 21000, stop: 20970, target: 21040 };
  const magnetCand = { type: 'VWAP_MAGNET_LONG', direction: 'LONG', entry: 21000, stop: 20970, target: 21040 };

  await check('shadowPersister: fade candidates write no active_setups row; the non-fade candidate still inserts', async () => {
    seen.length = 0;
    await persistShadowCandidates(ctxFor([fadeCand, null, zoneCand, magnetCand]), { forceShadow: true });
    const ins = inserts();
    assert.equal(ins.length, 1, `one insert, got ${ins.map((q) => q.params?.[1]).join(',')}`);
    assert.equal(ins[0].params[1], 'VWAP_MAGNET_LONG');
    assert.equal(gated('LEVEL_FADE_ROWS_OFF').filter((q) => q.params[1] === 'GLOBEX_VWAP_FADE_SHORT' || q.params[1] === 'ZONE_EDGE_FADE').length, 2, 'each fade logged once');
    seen.length = 0;
    await persistShadowCandidates(ctxFor([fadeCand, zoneCand]), { forceShadow: true });
    assert.equal(inserts().length, 0);
    assert.equal(gated('LEVEL_FADE_ROWS_OFF').length, 0, 'second poll: no second log row');
  });

  await check('shadowPersister: kill switch off -> the fade candidates insert again', async () => {
    LEVEL_FADE_ROWS_OFF.enabled = false;
    try {
      seen.length = 0;
      await persistShadowCandidates(ctxFor([fadeCand, zoneCand, magnetCand]), { forceShadow: true });
      assert.deepEqual(inserts().map((q) => q.params[1]).sort(), ['GLOBEX_VWAP_FADE_SHORT', 'VWAP_MAGNET_LONG', 'ZONE_EDGE_FADE']);
    } finally { LEVEL_FADE_ROWS_OFF.enabled = true; }
  });

  await check('source: every acd.js active_setups insert site that can carry a _FADE type is gated (5 gates + the 2 imports)', () => {
    const src = fs.readFileSync(new URL('../server/routes/acd.js', import.meta.url), 'utf8');
    assert.equal((src.match(/INSERT INTO active_setups/g) || []).length, 6, 'insert-site count changed: re-audit LEVEL_FADE_ROWS_OFF coverage (the 6th, STACK_VOL_BREAK_LIVE, carries no _FADE type)');
    for (const needle of [
      'if (isLevelFadeRowOff(c.type)) {',                                                   // detectGlobexSetup
      '&& !inRthOpenDeadZone && !isLevelFadeRowOff(candType)) {',                            // RTH cluster-sibling credit
      'else if (!isLevelFadeRowOff(type)) {',                                                // RTH suppressed near-level audit
      'if (isLevelFadeRowOff(bt.type)) {',                                                   // early-touch backfill
      'if (isLevelFadeRowOff(active.type)) {',                                               // RTH main active slot
    ]) assert.equal(src.split(needle).length - 1, 1, `missing or duplicated gate: ${needle}`);
    const sp = fs.readFileSync(new URL('../server/services/shadowPersister.js', import.meta.url), 'utf8');
    assert.ok(sp.includes('ctx.shadowCandidates.filter(') && sp.includes('isLevelFadeRowOff(s.type)'), 'shadowPersister filter');
  });

  console.log(`\n${passed} passed`);
  process.exit(0);
} catch (e) {
  console.error(`FAIL after ${passed} passed:`, e);
  process.exit(1);
}
