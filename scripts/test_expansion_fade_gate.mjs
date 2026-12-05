#!/usr/bin/env node
// Tests for the L1 live Sim1 gate (server/services/expansionFadeGate.js) and its wiring into
// sim1SwitchGate.evaluateSwitchDecision. No DB, no network (regime answers are stubbed).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {
  evaluateExpansionFadeGate, isExpansionFadeEligible, fetchRegime, _resetExpansionFadeGateForTests, EXPANSION_FADE_SUPPRESSION_REASON,
} from '../server/services/expansionFadeGate.js';
import {
  __resetSim1SwitchForTest, __setSim1SwitchConfigForTest, evaluateSwitchDecision, expectedSwitchSessionDate,
} from '../server/services/sierraChart/sim1SwitchGate.js';

import { SIM1_FADE_LOG_ONLY as _FADE_GATE } from '../server/services/setupEligibility.js';
import { SIM1_TRADE_ROSTER as _TRADE_ROSTER } from '../server/services/setupEligibility.js';
// 2026-12-05: this suite tests the switch / regime mechanics with level-fade rows as fixtures. The Sim1 fade log-only gate (register row 316) would refuse them all,
// so it is switched off here; it has its own suite (scripts/test_fade_log_only_gate.mjs). Passing with it off also shows the kill switch restores the old behaviour.
_FADE_GATE.enabled = false;
// 2026-12-05 Sim1 trade roster (register row 319): this suite tests the mechanics UNDER the roster, so it runs with the roster off; scripts/test_sim1_trade_roster.mjs tests the roster.
_TRADE_ROSTER.enabled = false;
let passed = 0;
async function check(name, fn) { await fn(); passed++; console.log(`ok  ${name}`); }
const saved = { gate: process.env.SIM1_EXPANSION_FADE_GATE, prof: process.env.DTC_AUTO_REARM_SAFE };
const fade = { id: 1, setup_type: 'PD_VAH_FADE_SHORT', is_rth: true, fired_at: '2026-11-30 10:45:12', price_at_detection: '21000', entry_zone_low: '21000', entry_zone_high: '21000', t1_level: '20970', stop_level: '21020' };
const glxFade = { ...fade, id: 2, setup_type: 'PD_VAL_FADE_LONG_OVERNIGHT', is_rth: false, fired_at: '2026-11-30 02:10:00', stop_level: '20980', t1_level: '21030' };
const cont = { ...fade, id: 3, setup_type: 'RTH_FLUSH_LONG' };
const tell = { ...fade, id: 4, setup_type: 'AMT_TELL_SHORT' };
const placeholder = { ...fade, id: 5, t1_level: '23000' };
const EXP = { ok: true, fresh: true, regime: 'EXPANSION', sub: 'EXPANSION_DN', consec_above: 0, consec_below: 22 };
const BAL = { ok: true, fresh: true, regime: 'BALANCE', sub: 'IN_PDVA_BALANCE', consec_above: 0, consec_below: 0 };

try {
  await check('eligibility = GLOBEX VALUE_FADE / GLOBEX_LEVEL with STOP_TARGET_EXPIRY only (shared classifier; RTH out of scope, review E4)', () => {
    assert.equal(isExpansionFadeEligible(fade), false, 'RTH fades are out of the live scope');
    assert.equal(isExpansionFadeEligible({ ...fade, is_rth: false }), true);
    assert.equal(isExpansionFadeEligible(glxFade), true);
    assert.equal(isExpansionFadeEligible(cont), false);
    assert.equal(isExpansionFadeEligible(tell), false);
    assert.equal(isExpansionFadeEligible(placeholder), false);
  });

  await check('flag OFF: never blocks and never asks the sidecar', async () => {
    delete process.env.SIM1_EXPANSION_FADE_GATE;
    let called = 0;
    const r = await evaluateExpansionFadeGate(fade, { fetchRegimeFn: async () => { called++; return EXP; } });
    assert.equal(r.blocked, false); assert.equal(called, 0);
  });

  process.env.SIM1_EXPANSION_FADE_GATE = 'true';
  await check('flag ON: fade in EXPANSION blocked with GUARD_EXPANSION_FADE; BALANCE allowed; non-fades never asked', async () => {
    assert.equal((await evaluateExpansionFadeGate(glxFade, { fetchRegimeFn: async () => EXP })).reason, EXPANSION_FADE_SUPPRESSION_REASON);
    assert.equal((await evaluateExpansionFadeGate(fade, { fetchRegimeFn: async () => EXP })).blocked, false, 'RTH fade never blocked');
    assert.equal((await evaluateExpansionFadeGate(glxFade, { fetchRegimeFn: async () => EXP })).blocked, true);
    assert.equal((await evaluateExpansionFadeGate(glxFade, { fetchRegimeFn: async () => BAL })).blocked, false);
    let called = 0;
    assert.equal((await evaluateExpansionFadeGate(cont, { fetchRegimeFn: async () => { called++; return EXP; } })).blocked, false);
    assert.equal(called, 0);
  });

  await check('fail-OPEN on error / stale bars / garbage, one alarm per hour', async () => {
    _resetExpansionFadeGateForTests();
    const logs = [];
    const logFn = (m) => logs.push(m);
    for (const ans of [{ ok: false, error: 'timeout' }, { ...EXP, fresh: false }, null]) {
      const r = await evaluateExpansionFadeGate(glxFade, { fetchRegimeFn: async () => ans, logFn, nowMs: 1e12 });
      assert.equal(r.blocked, false);
    }
    assert.equal(logs.length, 1);
  });

  await check('fetchRegime: caches only FRESH answers, times out to an error (never throws)', async () => {
    _resetExpansionFadeGateForTests();
    let n = 0;
    const okFetch = async () => { n++; return { ok: true, json: async () => EXP }; };
    await fetchRegime(fade, { fetchFn: okFetch }); await fetchRegime(fade, { fetchFn: okFetch });
    assert.equal(n, 1);
    const staleFetch = async () => { n++; return { ok: true, json: async () => ({ ...EXP, fresh: false }) }; };
    await fetchRegime({ ...fade, fired_at: '2026-11-30 10:46:00' }, { fetchFn: staleFetch }); await fetchRegime({ ...fade, fired_at: '2026-11-30 10:46:00' }, { fetchFn: staleFetch });
    assert.equal(n, 3);
    const hang = (url, { signal }) => new Promise((_, rej) => signal.addEventListener('abort', () => { const e = new Error('aborted'); e.name = 'AbortError'; rej(e); }));
    const r = await fetchRegime({ ...fade, fired_at: '2026-11-30 10:47:00' }, { fetchFn: hang, timeoutMs: 50 });
    assert.equal(r.ok, false); assert.equal(r.error, 'timeout');
    let calls = 0;
    const r2 = await fetchRegime({ ...fade, fired_at: '2026-11-30 10:48:00' }, { fetchFn: async () => { calls++; return { ok: true, json: async () => EXP }; } });
    assert.equal(r2.ok, false); assert.equal(calls, 0, 'circuit breaker: no sidecar call for 30 s after a failure');
  });

  await check('evaluateSwitchDecision: an ON unit fade in EXPANSION -> GUARD_EXPANSION_FADE; BALANCE -> ON; gate runs after bench/off-day', async () => {
    process.env.DTC_AUTO_REARM_SAFE = 'true';
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'l1-gate-'));
    const now = new Date('2026-11-30T07:10:00Z');   // Mon 02:10 ET (Globex)
    const sd = expectedSwitchSessionDate(now);
    const dPath = path.join(tmp, 'd.jsonl'), tPath = path.join(tmp, 't.json'), ePath = path.join(tmp, 'e.jsonl');
    fs.writeFileSync(dPath, `${JSON.stringify({ session_date: sd, unit: 'LEVEL|VALUE_FADE|LONG|GLX', state: 'ON' })}\n${JSON.stringify({ session_date: sd, unit: 'LEVEL|VALUE_FADE|SHORT|GLX', state: 'BENCHED' })}\n`);
    fs.writeFileSync(tPath, JSON.stringify({ targetSession: sd, pools: { 'LEVEL|VALUE_FADE|GLX': { ro_p50_mfe_r: 0.4, ro_p33_dt_sec: 300, big_loss_usd: 110 } } }));
    __resetSim1SwitchForTest();
    __setSim1SwitchConfigForTest({ decisionsPath: dPath, thresholdsPath: tPath, serverErrorsPath: ePath });
    const closed = new Map([[`${sd}|false`, []]]);
    const exp = await evaluateSwitchDecision(glxFade, { now, closedTradesByUnitSession: closed, expansionFadeGateFn: (row) => evaluateExpansionFadeGate(row, { fetchRegimeFn: async () => EXP }) });
    assert.equal(exp.allow, false); assert.equal(exp.suppressionReason, 'GUARD_EXPANSION_FADE'); assert.equal(exp.decision, 'EXPANSION_FADE');
    const bal = await evaluateSwitchDecision(glxFade, { now, closedTradesByUnitSession: closed, expansionFadeGateFn: (row) => evaluateExpansionFadeGate(row, { fetchRegimeFn: async () => BAL }) });
    assert.equal(bal.allow, true); assert.equal(bal.decision, 'ON');
    let asked = 0;
    const bench = await evaluateSwitchDecision({ ...glxFade, setup_type: 'PD_VAH_FADE_SHORT_OVERNIGHT', stop_level: '21020', t1_level: '20970' }, { now, closedTradesByUnitSession: closed, expansionFadeGateFn: async () => { asked++; return { blocked: true, reason: 'GUARD_EXPANSION_FADE', detail: 'x' }; } });
    assert.equal(bench.suppressionReason, 'GUARD_SWITCH_BENCH'); assert.equal(asked, 0, 'a benched unit keeps its own reason (gate order, hr-073)');
    delete process.env.SIM1_EXPANSION_FADE_GATE;
    const off = await evaluateSwitchDecision(glxFade, { now, closedTradesByUnitSession: closed });
    assert.equal(off.allow, true, 'flag OFF: default real gate is a no-op');
    fs.rmSync(tmp, { recursive: true, force: true });
  });
  console.log(`\nALL EXPANSION FADE GATE TESTS PASSED (${passed} checks)`);
} finally {
  if (saved.gate === undefined) delete process.env.SIM1_EXPANSION_FADE_GATE; else process.env.SIM1_EXPANSION_FADE_GATE = saved.gate;
  if (saved.prof === undefined) delete process.env.DTC_AUTO_REARM_SAFE; else process.env.DTC_AUTO_REARM_SAFE = saved.prof;
}
