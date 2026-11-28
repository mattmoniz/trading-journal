// L1 live Sim1 gate (2026-11-27, user: "I want one to reflect all the best updated version of the model in live"):
// refuse the Sim1 order for a level fade (bet_class VALUE_FADE / GLOBEX_LEVEL, sim_exit_model STOP_TARGET_EXPIRY)
// while the causal va_ib regime at the fire is EXPANSION (price held >= 15 completed 1-min closes outside the prior RTH
// value area; after 10:30 also beyond the IB in that direction). Prereg docs/SETUP_CAPTURE_AND_BIG_DAY_PREREG_20261127.md
// Amendment 4 L1; design docs/L1_EXPANSION_FADE_GATE_DESIGN_20261127.md; trade-prevention family (hr-073).
// ONE implementation of the regime (hr-022): the Python research function setup_capture_landing.compute_causal_va_ib,
// served by scripts/regime_live/regime_sidecar.py (port REGIME_SIDECAR_PORT). FAIL-OPEN: no answer / stale bars -> the trade
// goes ahead (this gate is an improvement, not a safety stop) and one alarm per hour is logged.
import { getBetClass } from '../config/setupTypes.js';
import { classifySimExitModel } from '../lib/simExitModel.js';

export const EXPANSION_FADE_SUPPRESSION_REASON = 'GUARD_EXPANSION_FADE';
export const L1_BET_CLASSES = new Set(['VALUE_FADE', 'GLOBEX_LEVEL']);
export const REGIME_SIDECAR_PORT = Number(process.env.REGIME_SIDECAR_PORT || 8907);
const REGIME_TIMEOUT_MS = 2500;

export function isExpansionFadeGateEnabled() {
  return process.env.SIM1_EXPANSION_FADE_GATE === 'true';
}

export function isExpansionFadeEligible(row) {
  if (!row || !row.setup_type) return false;
  // GLOBEX only (2026-11-27, Opus 3-day review E4 verified look 622): L1's gain is a Globex effect (Globex-only +$1,160,
  // both halves +; RTH-only +$86, H1 -306.50). The full both-session L1 stays a forward-tracked lead (prereg Amendments 4-5).
  if (row.is_rth !== false) return false;
  return L1_BET_CLASSES.has(getBetClass(row.setup_type)) && classifySimExitModel(row) === 'STOP_TARGET_EXPIRY';
}

const BREAKER_MS = 30 * 1000;   // Opus review should-fix: after a failure, fail open at once for 30 s instead of waiting on a dead sidecar per fade
let breakerUntilMs = 0;
const cache = new Map();   // key `${session}|${fired_at minute}` -> regime answer (a minute's regime never changes once its bars are complete)
let lastAlarmMs = 0;

function sessionOf(row) {
  return row.is_rth === false ? 'GLOBEX' : 'RTH';
}

export async function fetchRegime(row, { fetchFn = globalThis.fetch, port = REGIME_SIDECAR_PORT, timeoutMs = REGIME_TIMEOUT_MS } = {}) {
  const firedMin = String(row.fired_at || '').slice(0, 16);
  const session = sessionOf(row);
  const key = `${session}|${firedMin}`;
  if (cache.has(key)) return cache.get(key);
  if (Date.now() < breakerUntilMs) return { ok: false, error: 'circuit open (recent sidecar failure)' };
  const url = `http://127.0.0.1:${port}/regime?fired_at=${encodeURIComponent(String(row.fired_at))}&session=${session}`;
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetchFn(url, { signal: ctrl.signal });
    if (!res.ok) { breakerUntilMs = Date.now() + BREAKER_MS; return { ok: false, error: `HTTP ${res.status}` }; }
    const body = await res.json();
    if (!body || !body.ok) return { ok: false, error: body?.error || 'bad body' };
    if (body.fresh === true) {
      cache.set(key, body);
      if (cache.size > 500) cache.delete(cache.keys().next().value);
    }
    return body;
  } catch (err) {
    breakerUntilMs = Date.now() + BREAKER_MS;
    return { ok: false, error: err.name === 'AbortError' ? 'timeout' : err.message };
  } finally {
    clearTimeout(t);
  }
}

/** Returns { blocked, reason, regime, detail }. Never throws; fail-open. */
export async function evaluateExpansionFadeGate(row, { fetchRegimeFn = fetchRegime, nowMs = Date.now(), logFn = console.error } = {}) {
  if (!isExpansionFadeGateEnabled()) return { blocked: false, reason: null, regime: null, detail: 'disabled' };
  if (!isExpansionFadeEligible(row)) return { blocked: false, reason: null, regime: null, detail: 'not a level fade' };
  const r = await fetchRegimeFn(row);
  if (!r || !r.ok || r.fresh !== true) {
    if (nowMs - lastAlarmMs > 3600 * 1000) {
      lastAlarmMs = nowMs;
      logFn(`[expansionFadeGate] FAIL-OPEN for setup_id=${row.id} (${row.setup_type}): regime unavailable (${r?.error || (r && r.fresh !== true ? 'stale bars' : 'no answer')}); trade allowed`);
    }
    return { blocked: false, reason: null, regime: null, detail: `fail-open: ${r?.error || 'stale'}` };
  }
  if (r.regime === 'EXPANSION') {
    return { blocked: true, reason: EXPANSION_FADE_SUPPRESSION_REASON, regime: r.regime,
      detail: `va_ib ${r.sub} (closes outside prior value above ${r.consec_above} / below ${r.consec_below})` };
  }
  return { blocked: false, reason: null, regime: r.regime, detail: `va_ib ${r.sub}` };
}

export function _resetExpansionFadeGateForTests() { cache.clear(); lastAlarmMs = 0; breakerUntilMs = 0; }
