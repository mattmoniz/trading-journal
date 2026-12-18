#!/usr/bin/env node
// Tests for the Sim1 fade log-only gate (setupEligibility.SIM1_FADE_LOG_ONLY, register row 316) and its wiring into
// sim1SwitchGate (isPromotableShadowRow, passesSwitchHardSafetyGates, evaluateSwitchDecision). No DB, no network.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { SIM1_FADE_LOG_ONLY, SIM_FORWARD_TEST, isSim1FadeLogOnly } from '../server/services/setupEligibility.js';
import { SIM1_TRADE_ROSTER as _TRADE_ROSTER } from '../server/services/setupEligibility.js';
import {
  __resetSim1SwitchForTest, __setSim1SwitchConfigForTest, evaluateSwitchDecision, expectedSwitchSessionDate, isPromotableShadowRow, isSim1SwitchExempt, passesSwitchHardSafetyGates,
} from '../server/services/sierraChart/sim1SwitchGate.js';

// 2026-12-05 Sim1 trade roster (register row 319): this suite tests the mechanics UNDER the roster, so it runs with the roster off; scripts/test_sim1_trade_roster.mjs tests the roster.
_TRADE_ROSTER.enabled = false;
let passed = 0;
async function check(name, fn) { await fn(); passed++; console.log(`ok  ${name}`); }
const saved = { prof: process.env.DTC_AUTO_REARM_SAFE, enabled: SIM1_FADE_LOG_ONLY.enabled };
const fade = { id: 1, setup_type: 'PD_VAL_FADE_LONG_OVERNIGHT', is_rth: false, is_cluster_primary: true, status: 'SHADOW', fired_at: '2026-11-30 02:10:00', price_at_detection: '21000', entry_zone_low: '21000', entry_zone_high: '21000', t1_level: '21030', stop_level: '20980', suppression_reason: 'LIVE_ROSTER_UNAVAILABLE' };
const noL1 = async () => ({ blocked: false, reason: null, detail: 'test: gate off' });

try {
  await check('predicate: every _FADE type outside the forward test, nothing else; enabled:false turns it off', () => {
    for (const t of ['PD_VAH_FADE_SHORT', 'PD_VAL_FADE_LONG_OVERNIGHT', 'CAM_S2_FADE_LONG_TRAIL', 'MONTHLY_VWAP_FADE_SHORT_OVERNIGHT', 'GLOBEX_VWAP_FADE_LONG', 'OR5_MID_FADE_SHORT']) assert.equal(isSim1FadeLogOnly(t), true, t);
    for (const t of ['STOP_SWEEP_LONG', 'OPEN_DRIVE_LONG', 'VWAP_MAGNET_LONG', 'AMT_TELL_SHORT', 'STRONG_OPEN_LONG', 'RTH_FLUSH_LONG', '', null, undefined]) assert.equal(isSim1FadeLogOnly(t), false, String(t));
    for (const t of SIM_FORWARD_TEST.keys()) assert.equal(isSim1FadeLogOnly(t), false, `forward-test type ${t} keeps its own rules`);
    // 2026-12-17 (user: level fades off entirely): no _FADE stream is left in the forward test, so every fade is log-only on Sim1
    assert.ok(![...SIM_FORWARD_TEST.keys()].some((t) => t.includes('_FADE')), 'no level fade left in the forward test (2026-12-17)');
    for (const t of ['IB_HIGH_FADE_SHORT', 'FLOOR_R1_FADE_SHORT_OVERNIGHT', 'PD_LOW_FADE_SHORT', 'CAM_S1_FADE_LONG', 'FLOOR_R3_FADE_SHORT']) assert.equal(isSim1FadeLogOnly(t), true, `${t} is log-only since it left the test`);
    SIM1_FADE_LOG_ONLY.enabled = false; assert.equal(isSim1FadeLogOnly('PD_VAH_FADE_SHORT'), false); SIM1_FADE_LOG_ONLY.enabled = true;
  });

  await check('a fade SHADOW row is never promotable; a non-fade row with the same fields is; forward-test fades stay switch-exempt', () => {
    assert.equal(isPromotableShadowRow(fade), false);
    assert.equal(isPromotableShadowRow({ ...fade, setup_type: 'RTH_FLUSH_LONG' }), true);
    SIM1_FADE_LOG_ONLY.enabled = false; assert.equal(isPromotableShadowRow(fade), true, 'kill switch restores the old behaviour'); SIM1_FADE_LOG_ONLY.enabled = true;
    assert.equal(isSim1SwitchExempt('GLOBEX_VWAP_FADE_SHORT'), false, 'it left the forward test on 2026-12-06 (its read: BACK TO SHADOW): a fade like any other');
    assert.equal(isSim1SwitchExempt('IB_HIGH_FADE_SHORT'), false, 'left the forward test 2026-12-17 (user: level fades off): a fade like any other');
    assert.equal(isSim1SwitchExempt('STOP_SWEEP_LONG'), true, 'a type still in the forward-test map stays switch-exempt');
  });

  await check('hard safety gates refuse a fade with the gate reason', async () => {
    const r = await passesSwitchHardSafetyGates(fade, { now: new Date('2026-11-30T07:10:00Z'), refreshStepdown: false });
    assert.equal(r.passed, false); assert.equal(r.reason, 'GUARD_FADE_LOG_ONLY');
  });

  await check('evaluateSwitchDecision: an ON fade -> FADE_LOG_ONLY; a benched fade keeps the bench reason (lowest precedence, as in the replay); an L1-blocked fade keeps L1', async () => {
    process.env.DTC_AUTO_REARM_SAFE = 'true';
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'fade-gate-'));
    const now = new Date('2026-11-30T07:10:00Z');   // Mon 02:10 ET (Globex)
    const sd = expectedSwitchSessionDate(now);
    const dPath = path.join(tmp, 'd.jsonl'), tPath = path.join(tmp, 't.json'), ePath = path.join(tmp, 'e.jsonl');
    fs.writeFileSync(dPath, `${JSON.stringify({ session_date: sd, unit: 'LEVEL|VALUE_FADE|LONG|GLX', state: 'ON' })}\n${JSON.stringify({ session_date: sd, unit: 'LEVEL|VALUE_FADE|SHORT|GLX', state: 'BENCHED' })}\n`);
    fs.writeFileSync(tPath, JSON.stringify({ targetSession: sd, pools: { 'LEVEL|VALUE_FADE|GLX': { ro_p50_mfe_r: 0.4, ro_p33_dt_sec: 300, big_loss_usd: 110 } } }));
    __resetSim1SwitchForTest();
    __setSim1SwitchConfigForTest({ decisionsPath: dPath, thresholdsPath: tPath, serverErrorsPath: ePath });
    const closed = new Map([[`${sd}|false`, []]]);
    const on = await evaluateSwitchDecision(fade, { now, closedTradesByUnitSession: closed, expansionFadeGateFn: noL1 });
    assert.equal(on.allow, false); assert.equal(on.decision, 'FADE_LOG_ONLY'); assert.equal(on.suppressionReason, 'GUARD_FADE_LOG_ONLY'); assert.equal(on.unit, 'LEVEL|VALUE_FADE|LONG|GLX');
    const bench = await evaluateSwitchDecision({ ...fade, setup_type: 'PD_VAH_FADE_SHORT_OVERNIGHT', stop_level: '21020', t1_level: '20970' }, { now, closedTradesByUnitSession: closed, expansionFadeGateFn: noL1 });
    assert.equal(bench.suppressionReason, 'GUARD_SWITCH_BENCH');
    const l1 = await evaluateSwitchDecision(fade, { now, closedTradesByUnitSession: closed, expansionFadeGateFn: async () => ({ blocked: true, reason: 'GUARD_EXPANSION_FADE', detail: 'test' }) });
    assert.equal(l1.suppressionReason, 'GUARD_EXPANSION_FADE');
    SIM1_FADE_LOG_ONLY.enabled = false;
    const off = await evaluateSwitchDecision(fade, { now, closedTradesByUnitSession: closed, expansionFadeGateFn: noL1 });
    assert.equal(off.allow, true, 'kill switch: the fade trades again'); assert.equal(off.decision, 'ON');
    SIM1_FADE_LOG_ONLY.enabled = true;
    fs.rmSync(tmp, { recursive: true, force: true });
  });
  console.log(`\nALL FADE LOG-ONLY GATE TESTS PASSED (${passed} checks)`);
} finally {
  SIM1_FADE_LOG_ONLY.enabled = saved.enabled;
  if (saved.prof === undefined) delete process.env.DTC_AUTO_REARM_SAFE; else process.env.DTC_AUTO_REARM_SAFE = saved.prof;
}
process.exit(0);
