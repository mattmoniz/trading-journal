// Entry drift guard (work plan step 2, blueprint B of docs/STRATEGY_REVIEW_V31_ANSWER_20261111.md; prereg docs/ENTRY_DRIFT_GUARD_PREREG_20261112.md).
// At the moment a MARKET entry of the tell / liquidity pull / turn families is about to be submitted, measure how far the market has run from the
// model price: risk inflation r = d x (last trade + d x 1 tick - planned stop) / planned risk (1.0 = as planned; 3.0 = the stop is now three planned
// risks away). The cut is a ROLLING quantile of r over the previous WINDOW entries (seeded from the explore tell replay at measured live delays,
// prereg A22; live checks append to it), never a typed number (hr-003). The quantile level is the one frozen by the A22 replay.
// MODE: 'LOG_ONLY' (default, and the only mode the user has approved): writes one entry_drift_guard_log row and ALWAYS lets the order go.
// 'ENFORCE' (needs the user's go): beyond the cut, or with no fresh last trade (fail closed), the caller sends no order. The guard never touches
// exits, stops or flattening: it is called from exactly one place, sweepEntries() in orderSweep.js, for market entries only.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { query } from '../db.js';

const HERE = path.dirname(fileURLToPath(import.meta.url));
export const SEED_FILE = path.join(HERE, '..', 'config', 'entryDriftGuardSeed.json');
export const GUARD_PREFIXES = ['AMT_TELL_', 'VACUUM_EXP_', 'STOP_SWEEP_'];   // STOP_SWEEP_ added 2026-11-12 (A30 Sim1 forward test, market entries)   // the tell, the liquidity pull and the turn signal (VACUUM_EXP_TURN_*): the three services on strategyOrderCore.js
export const TICK = 0.25;
const DEFAULT_HEALTH_URL = 'http://127.0.0.1:8906/health';   // the liquidity pull detector reads the .scid tick file live; its health carries the last trade
export function healthUrl() { return process.env.ENTRY_GUARD_PRICE_URL || DEFAULT_HEALTH_URL; }

export const guardApplies = (setupType) => GUARD_PREFIXES.some((p) => String(setupType || '').startsWith(p));
export function guardMode() { return process.env.ENTRY_DRIFT_GUARD_MODE === 'ENFORCE' ? 'ENFORCE' : 'LOG_ONLY'; }

/** Linear-interpolated quantile (numpy's default), q in [0, 1]. */
export function quantile(values, q) {
  const v = [...values].sort((a, b) => a - b); if (!v.length) return null;
  const pos = (v.length - 1) * q, lo = Math.floor(pos), hi = Math.ceil(pos);
  return v[lo] + (v[hi] - v[lo]) * (pos - lo);
}

/** r = d x (ref + d x tick - stop) / |model - stop|; null when the planned risk is not positive or an input is missing. */
export function riskInflation({ direction, refPx, modelPx, stopPx, tick = TICK }) {
  const d = direction === 'LONG' ? 1 : direction === 'SHORT' ? -1 : 0;
  const risk = Math.abs(Number(modelPx) - Number(stopPx));
  if (!d || !Number.isFinite(Number(refPx)) || !Number.isFinite(risk) || risk <= 0) return null;
  return (d * (Number(refPx) + d * tick - Number(stopPx))) / risk;
}

/** Pure decision. history = previous r values, oldest first. Same rule as the A22 replay: skip when r is above the q-quantile of the last `window`; never while fewer exist. */
export function guardDecision({ r, history, q, window }) {
  if (r == null) return { wouldSkip: true, cut: null, histN: history.length, reason: 'DRIFT_NO_PRICE' };
  if (history.length < window) return { wouldSkip: false, cut: null, histN: history.length, reason: 'DRIFT_THIN_HISTORY' };
  const cut = quantile(history.slice(-window), q);
  return r > cut ? { wouldSkip: true, cut, histN: window, reason: 'DRIFT_BEYOND_CUT' } : { wouldSkip: false, cut, histN: window, reason: 'DRIFT_INSIDE' };
}

/** Fresh = the detector is LIVE and its last trade is at or after the signal's fire time (a price seen after the signal); anything else fails closed. */
export function priceFreshness(health, firedAt) {
  if (!health || health.state !== 'LIVE' || typeof health.lastPrice !== 'number' || !Number.isFinite(health.lastPrice) || !(health.lastPrice > 0) || !/^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}/.test(String(health.lastTick || ''))) return { ok: false, why: 'detector health unreadable, not LIVE, or no last trade yet' };   // null -> Number(null) = 0 and 'None' must not pass
  if (String(health.lastTick).replace('T', ' ') < String(firedAt).replace('T', ' ').slice(0, 23)) return { ok: false, why: `last trade ${health.lastTick} is older than the signal ${firedAt}` };
  return { ok: true, why: null };
}

let seedCache = null;
export function loadSeed() {
  if (!seedCache) seedCache = JSON.parse(fs.readFileSync(SEED_FILE, 'utf8'));
  return seedCache;   // { q, window, r: [...] , source }
}

export async function fetchLastTrade(url = healthUrl()) {
  try {
    const ctl = new AbortController(); const t = setTimeout(() => ctl.abort(), 1500);
    const res = await fetch(url, { signal: ctl.signal, cache: 'no-store' }); clearTimeout(t);
    return res.ok ? await res.json() : null;
  } catch { return null; }
}

/**
 * Evaluate the guard for one market entry and write its log row. Never throws (a guard failure in LOG_ONLY must not stop an order; in ENFORCE it fails closed).
 * Returns { action: 'PLACE' | 'SKIP', reason, r, cut, mode }.
 */
export async function evaluateEntryDriftGuard(row, direction, { queryFn = query, fetchFn = fetchLastTrade, mode = guardMode(), seed = null } = {}) {
  let health;   // undefined until fetched (the collar then fetches itself); returned so the J131 market-entry collar reuses this read instead of fetching :8906/health again (J133)
  try {
    const S = seed || loadSeed();
    const hist = (await queryFn(`SELECT r FROM entry_drift_guard_log WHERE r IS NOT NULL ORDER BY checked_at DESC, id DESC LIMIT $1`, [S.window])).rows.map((x) => Number(x.r)).reverse();
    const history = [...S.r, ...hist].slice(-S.window);
    health = await fetchFn();
    const fresh = priceFreshness(health, row.fired_at);
    const r = fresh.ok ? riskInflation({ direction, refPx: health.lastPrice, modelPx: row.entry_zone_low, stopPx: row.stop_level }) : null;
    const dec = guardDecision({ r, history, q: S.q, window: S.window });
    const reason = fresh.ok ? dec.reason : 'DRIFT_STALE_PRICE';
    await queryFn(`INSERT INTO entry_drift_guard_log (setup_id, setup_type, mode, ref_px, ref_tick_at, model_px, stop_px, r, cut, q, hist_n, would_skip, stale, reason, note)
                   VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15)`,
      [row.id, row.setup_type, mode, fresh.ok ? Number(health.lastPrice) : null, health?.lastTick ?? null, Number(row.entry_zone_low), Number(row.stop_level), r, dec.cut, S.q, dec.histN, dec.wouldSkip, !fresh.ok, reason, fresh.why]);
    const skip = mode === 'ENFORCE' && dec.wouldSkip;
    return { action: skip ? 'SKIP' : 'PLACE', reason, r, cut: dec.cut, mode, health };
  } catch (err) {
    console.error('[entryDriftGuard] evaluation failed:', err.message);
    return { action: mode === 'ENFORCE' ? 'SKIP' : 'PLACE', reason: `DRIFT_GUARD_ERROR ${err.message}`.slice(0, 200), r: null, cut: null, mode, health };
  }
}
