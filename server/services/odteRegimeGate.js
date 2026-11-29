// ODTE_ORB only in EXPANSION (2026-11-29, user go: "Yes, 0DTE only in expansion, but it keeps getting evaluated and monitored
// like every other set-up"). Sealed confirmation PASS (look 628, register row 211, docs/ODTE_EXPANSION_ONLY_PREREG_20261129.md):
// EXPANSION +65.03/trade (N 40) vs BALANCE -41.43 (N 48). A BALANCE signal is refused the Sim1 order and written as a SHADOW row
// (suppression_reason GUARD_ODTE_BALANCE), so its outcome keeps being scored like every other setup (cv-125, cv-127).
// ONE regime implementation (hr-022): the same sidecar + client as the L1 gate (expansionFadeGate.fetchRegime, RTH session,
// bars ts < floor(fired_at) = through the breakout bar, exactly the research's regime at floor(decision)). FAIL-OPEN like L1:
// no answer / stale bars -> the order goes ahead (same as before the gate) and one alarm per hour is logged.
// Behind ODTE_EXPANSION_ONLY_GATE=true (default off). Trade-prevention family: docs/TRADE_PREVENTION_REGISTER.md (hr-073).
import { fetchRegime } from './expansionFadeGate.js';

export const ODTE_REGIME_SUPPRESSION_REASON = 'GUARD_ODTE_BALANCE';
let lastAlarmMs = 0;

export function isOdteRegimeGateEnabled() {
  return process.env.ODTE_EXPANSION_ONLY_GATE === 'true';
}

/** signal = findNextBreakoutSignal() output. Returns { blocked, reason, regime, detail }. Never throws; fail-open. */
export async function evaluateOdteRegimeGate(signal, { fetchRegimeFn = fetchRegime, nowMs = Date.now(), logFn = console.error } = {}) {
  if (!isOdteRegimeGateEnabled()) return { blocked: false, reason: null, regime: null, detail: 'disabled' };
  if (!signal || !signal.firedAt) return { blocked: false, reason: null, regime: null, detail: 'no signal' };
  let r;
  try { r = await fetchRegimeFn({ id: null, fired_at: signal.firedAt, is_rth: true }); } catch (e) { r = { ok: false, error: e.message }; }
  if (!r || !r.ok || r.fresh !== true) {
    if (nowMs - lastAlarmMs > 3600 * 1000) {
      lastAlarmMs = nowMs;
      logFn(`[odteRegimeGate] FAIL-OPEN for ${signal.setupType} at ${signal.firedAt}: regime unavailable (${r?.error || (r && r.fresh !== true ? 'stale bars' : 'no answer')}); order allowed`);
    }
    return { blocked: false, failOpen: true, reason: null, regime: null, detail: `fail-open: ${r?.error || 'stale'}` };
  }
  const detail = `va_ib ${r.sub} (closes outside prior value above ${r.consec_above} / below ${r.consec_below})`;
  if (r.regime === 'BALANCE') return { blocked: true, reason: ODTE_REGIME_SUPPRESSION_REASON, regime: r.regime, detail };
  return { blocked: false, reason: null, regime: r.regime, detail };   // EXPANSION (MISSING never reaches here: ok=false)
}

export function _resetOdteRegimeGateForTests() { lastAlarmMs = 0; }
