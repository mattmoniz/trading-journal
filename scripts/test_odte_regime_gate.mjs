#!/usr/bin/env node
// Tests for the ODTE regime gate (server/services/odteRegimeGate.js) and its wiring into odteOrbOrders.decideEntry. No DB, no network.
import assert from 'node:assert/strict';
import { evaluateOdteRegimeGate, _resetOdteRegimeGateForTests, ODTE_REGIME_SUPPRESSION_REASON } from '../server/services/odteRegimeGate.js';
import { decideEntry } from '../server/services/odteOrbOrders.js';

let passed = 0;
async function check(name, fn) { await fn(); passed++; console.log(`ok  ${name}`); }
const saved = process.env.ODTE_EXPANSION_ONLY_GATE;
const sig = { setupType: 'ODTE_ORB_LONG', firedAt: '2026-11-30 10:46:00', direction: 1, signalClose: 21000, stop: 20950 };
const EXP = { ok: true, fresh: true, regime: 'EXPANSION', sub: 'EXPANSION_UP', consec_above: 36, consec_below: 0 };
const BAL = { ok: true, fresh: true, regime: 'BALANCE', sub: 'IN_PDVA_BALANCE', consec_above: 0, consec_below: 0 };
const ctxLive = { dayFlag: true, ageSec: 5, capState: { ok: true, capExceeded: false }, simProfile: true, stepdownDemoted: false, busyOpposite: false, eventBlackout: false, armed: true, disabled: false };

try {
  await check('flag OFF: never blocks, never asks the sidecar', async () => {
    delete process.env.ODTE_EXPANSION_ONLY_GATE;
    let n = 0;
    const r = await evaluateOdteRegimeGate(sig, { fetchRegimeFn: async () => { n++; return BAL; } });
    assert.equal(r.blocked, false); assert.equal(n, 0);
  });
  process.env.ODTE_EXPANSION_ONLY_GATE = 'true';
  await check('BALANCE blocks with GUARD_ODTE_BALANCE; asks RTH at the signal close (firedAt)', async () => {
    let asked = null;
    const r = await evaluateOdteRegimeGate(sig, { fetchRegimeFn: async (row) => { asked = row; return BAL; } });
    assert.equal(r.blocked, true); assert.equal(r.reason, ODTE_REGIME_SUPPRESSION_REASON);
    assert.equal(asked.fired_at, sig.firedAt); assert.equal(asked.is_rth, true);
  });
  await check('EXPANSION (either direction) allows', async () => {
    assert.equal((await evaluateOdteRegimeGate(sig, { fetchRegimeFn: async () => EXP })).blocked, false);
    assert.equal((await evaluateOdteRegimeGate({ ...sig, setupType: 'ODTE_ORB_SHORT', direction: -1 }, { fetchRegimeFn: async () => EXP })).blocked, false);
  });
  await check('fail-open: error / stale / throw allow the order and alarm at most once an hour', async () => {
    _resetOdteRegimeGateForTests();
    const logs = [];
    const logFn = (m) => logs.push(m);
    assert.equal((await evaluateOdteRegimeGate(sig, { fetchRegimeFn: async () => ({ ok: false, error: 'timeout' }), logFn, nowMs: 1e12 })).blocked, false);
    assert.equal((await evaluateOdteRegimeGate(sig, { fetchRegimeFn: async () => ({ ...BAL, fresh: false }), logFn, nowMs: 1e12 + 1000 })).blocked, false);
    assert.equal((await evaluateOdteRegimeGate(sig, { fetchRegimeFn: async () => { throw new Error('boom'); }, logFn, nowMs: 1e12 + 2000 })).blocked, false);
    assert.equal(logs.length, 1);
  });
  await check('decideEntry: regimeBlocked -> SHADOW GUARD_ODTE_BALANCE; otherwise ACTIVE; every other skip reason keeps precedence', () => {
    assert.deepEqual(decideEntry(sig, { ...ctxLive, regimeBlocked: true }), { action: 'SHADOW', suppressionReason: 'GUARD_ODTE_BALANCE' });
    assert.equal(decideEntry(sig, { ...ctxLive, regimeBlocked: false }).action, 'ACTIVE');
    assert.equal(decideEntry(sig, ctxLive).action, 'ACTIVE');
    assert.equal(decideEntry(sig, { ...ctxLive, dayFlag: false, regimeBlocked: true }).suppressionReason, 'NON_FLAGGED_DAY');
    assert.equal(decideEntry(sig, { ...ctxLive, ageSec: 9999, regimeBlocked: true }).suppressionReason, 'SKIPPED_STALE');
    assert.equal(decideEntry(sig, { ...ctxLive, capState: { pendingPnl: true }, regimeBlocked: true }).action, 'WAIT');
    // Opus review M1: every other skip reason wins over the regime gate (it is the last check before ACTIVE)
    assert.equal(decideEntry(sig, { ...ctxLive, capState: { ok: true, capExceeded: true }, regimeBlocked: true }).suppressionReason, 'SKIPPED_CAP');
    assert.equal(decideEntry(sig, { ...ctxLive, armed: false, regimeBlocked: true }).suppressionReason, 'SKIPPED_DISARMED');
    assert.equal(decideEntry(sig, { ...ctxLive, stepdownDemoted: true, regimeBlocked: true }).suppressionReason, 'SIM1_STEPDOWN');
    assert.equal(decideEntry(sig, { ...ctxLive, busyOpposite: true, regimeBlocked: true }).suppressionReason, 'OPPOSITE_POSITION_OPEN');
    assert.equal(decideEntry(sig, { ...ctxLive, disabled: true, regimeBlocked: true }).suppressionReason, 'SKIPPED_DISABLED');
  });
  console.log(`\n${passed} passed`);
} finally {
  if (saved === undefined) delete process.env.ODTE_EXPANSION_ONLY_GATE; else process.env.ODTE_EXPANSION_ONLY_GATE = saved;
}
process.exit(0);
