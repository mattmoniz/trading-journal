// Move outlook (server/services/moveOutlook.js) for the phone page's top bar (user 2026-12-02: show "whatever we're using to determine the impending moves, so the T5
// metric ... and whatever other metrics the model shows as important", not a flat daily VIX number). Replaces the RVWAP / 24H / WK VWAP
// chips. Display only: no gate, order or sizing reads it.
//
// Two readings, each produced by the code that already computes it (hr-022):
//   t5    the live T5A Move-Size Forecast (next 120 minutes' high-low, register rows 233 / 240): scripts/stat_model/t5a_live.py writes
//         scratch/stat_model/v3/live/NQ_t5a_live.json at every CUSUM decision point; this file only reads it and marks it STALE when old.
//   odte  getDayOutlook() (odteOrbOrders.js): prior-close VIX1D / VIX percentile over 60 days, register row 163 CONFIRMED range-only; it
//         arms the 0DTE breakout setup.
// Cached 30 s with an in-flight promise (cv-044 / cv-097); every part fails soft with a reason.
import fs from 'fs/promises';
import path from 'path';
import { fileURLToPath } from 'url';
import { getDayOutlook } from './odteOrbOrders.js';

const TTL_MS = 30 * 1000;
const T5_STALE_MS = 5 * 60 * 1000;               // the scorer rewrites the file every minute; 5 missed minutes = STALE
const T5_PATH = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..', 'scratch', 'stat_model', 'v3', 'live', 'NQ_t5a_live.json');
let _cache = null;
let _cacheAt = 0;
let _inflight = null;

async function t5Live(now) {
  let raw;
  try {
    raw = await fs.readFile(T5_PATH, 'utf8');
  } catch (e) {
    return { state: 'NOT_RUNNING', reason: 'live T5A scorer has not written a forecast yet' };
  }
  const d = JSON.parse(raw);
  const age = now - Date.parse(d.generatedAt);
  if (!Number.isFinite(age) || age > T5_STALE_MS) return { ...d, state: 'STALE', reason: `last written ${d.generatedAt}` };
  return d;
}

function safe(p, label) {
  return p.catch((e) => ({ state: 'ERROR', reason: `${label}: ${e.message}` }));
}

export async function getMoveOutlook(now = Date.now()) {
  if (_cache && now - _cacheAt < TTL_MS) return _cache;
  if (_inflight) return _inflight;
  const p = (async () => {
    const [t5, odte] = await Promise.all([safe(t5Live(now), 't5'), safe(getDayOutlook(), 'odte')]);
    const out = { generatedAt: new Date(now).toISOString(), t5, odte };
    _cache = out;
    _cacheAt = now;
    return out;
  })();
  _inflight = p;
  p.finally(() => { if (_inflight === p) _inflight = null; });
  return p;
}

// For the pulse route: never slower than `timeoutMs`, never throws.
export async function getMoveOutlookSafe(timeoutMs = 2500) {
  try {
    return await Promise.race([getMoveOutlook(), new Promise((resolve) => setTimeout(() => resolve(null), timeoutMs))]);
  } catch (e) {
    return null;
  }
}
