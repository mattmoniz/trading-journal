// Move outlook (server/services/moveOutlook.js) for the phone page's top bar (user 2026-12-02: show "whatever we're using to determine the impending moves, so the T5
// metric ... and whatever other metrics the model shows as important", not a flat daily VIX number). Replaces the RVWAP / 24H / WK VWAP
// chips. Display only: no gate, order or sizing reads it.
//
// Two readings, each produced by the code that already computes it (hr-022):
//   t5    the live T5A Move-Size Forecast (next 120 minutes' high-low, register rows 233 / 240): scripts/stat_model/t5a_live.py writes
//         scratch/stat_model/v3/live/NQ_t5a_live.json at every CUSUM decision point; this file only reads it and marks it STALE when old.
//   odte  getDayOutlook() (odteOrbOrders.js): prior-close VIX1D / VIX percentile over 60 days, register row 163 CONFIRMED range-only; it
//         arms the 0DTE breakout setup.
//   odteNext the SAME computeDayFlag on TODAY's close = the outlook for the next session; present once the nightly CBOE ingest
//         (scripts/msm/nightly.sh, ~17:15 ET) has today's VIX1D / VIX close, else state PENDING.
// GARCH (the VOL chip) is deliberately NOT here: tested, it does not reliably predict the next day's move (volatilityRegime.js header).
// Cached 30 s with an in-flight promise (cv-044 / cv-097); every part fails soft with a reason.
import fs from 'fs/promises';
import path from 'path';
import { fileURLToPath } from 'url';
import { query } from '../db.js';
import { getDayOutlook, computeDayFlag, ODTE_ORB_ORDERS } from './odteOrbOrders.js';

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

async function odteNext() {
  const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York' }).format(new Date());   // cv-073: ET trading date
  const iv = await query(
    `SELECT trade_date::text AS trade_date,
            MAX(CASE WHEN symbol = 'VIX1D' THEN close::float END) AS vix1d,
            MAX(CASE WHEN symbol = 'VIX' THEN close::float END) AS vix
     FROM iv_daily_history WHERE symbol IN ('VIX1D', 'VIX') AND trade_date <= $1
     GROUP BY trade_date
     HAVING MAX(CASE WHEN symbol = 'VIX1D' THEN close::float END) > 0 AND MAX(CASE WHEN symbol = 'VIX' THEN close::float END) > 0
     ORDER BY trade_date DESC LIMIT $2`, [today, ODTE_ORB_ORDERS.lookbackIvDays + 1]);
  const f = computeDayFlag(iv.rows, today, ODTE_ORB_ORDERS);
  if (!f.ok) return { state: 'PENDING', basedOnClose: today, reason: "today's VIX1D / VIX close is not ingested yet (nightly, ~17:15 ET)" };
  const label = f.pct >= ODTE_ORB_ORDERS.topThirdQuantile ? 'WIDE_RANGE' : (f.pct < 1 / 3 ? 'CALM' : 'NORMAL');   // same cut as getDayOutlook
  return { state: 'OK', basedOnClose: today, label, pct: f.pct, ratio: f.ratio };
}

function safe(p, label) {
  return p.catch((e) => ({ state: 'ERROR', reason: `${label}: ${e.message}` }));
}

export async function getMoveOutlook(now = Date.now()) {
  if (_cache && now - _cacheAt < TTL_MS) return _cache;
  if (_inflight) return _inflight;
  const p = (async () => {
    const [t5, odte, next] = await Promise.all([safe(t5Live(now), 't5'), safe(getDayOutlook(), 'odte'), safe(odteNext(), 'odteNext')]);
    const out = { generatedAt: new Date(now).toISOString(), t5, odte, odteNext: next };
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
