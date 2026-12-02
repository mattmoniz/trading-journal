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
//   dayRanges  what WIDE / NORMAL / CALM have meant in POINTS (user 2026-12-02: "not sure what a normal day is ... not a ton of
//         synthesis"): every past day in daily_rth_stats is put in its bucket by the SAME computeDayFlag on its prior close, its RTH
//         range divided by its own prior-20-day average RTH range; today's expectation = the bucket's median ratio x today's 20-day
//         average (rolling, nothing hand-typed: hr-003 / hr-019). Descriptive display of the row-163 effect (already confirmed, looks
//         521 / 525); one zero-test ledger row records it (ref day_outlook_range_display_20261202). Cached per trading date.
// GARCH (the VOL chip) is deliberately NOT here: tested, it does not reliably predict the next day's move (volatilityRegime.js header).
// Cached 30 s with an in-flight promise (cv-044 / cv-097); every part fails soft with a reason.
import fs from 'fs/promises';
import path from 'path';
import { fileURLToPath } from 'url';
import { query } from '../db.js';
import { etToday } from '../lib/dateMath.js';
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
  // A file for an earlier trading day is never current, however fresh its write time (a --replay once wrote 11-27 into this file, 2026-12-02).
  if (d.trade_date && d.trade_date < etToday()) return { ...d, state: 'STALE', reason: `forecast is for ${d.trade_date}` };
  return d;
}

async function odteNext() {
  const today = etToday();   // cv-073 / cv-116: ET trading date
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

const ADR_N = 20;
let _rangesCache = { date: null, val: null };
const q = (a, p) => { const v = [...a].sort((x, y) => x - y); if (!v.length) return null; const i = (v.length - 1) * p, lo = Math.floor(i), hi = Math.ceil(i); return v[lo] + (v[hi] - v[lo]) * (i - lo); };
const bucketOf = (pct) => (pct >= ODTE_ORB_ORDERS.topThirdQuantile ? 'WIDE_RANGE' : (pct < 1 / 3 ? 'CALM' : 'NORMAL'));   // same cut as getDayOutlook

async function dayRanges() {
  const today = etToday();   // cv-116
  if (_rangesCache.date === today && _rangesCache.val) return _rangesCache.val;
  const [rr, iv, on] = await Promise.all([
    query(`SELECT trade_date::text AS d, rth_range::float AS r FROM daily_rth_stats WHERE trade_date < $1 AND rth_range > 0 AND n_bars >= 380 ORDER BY trade_date`, [today]),   // full sessions only (half days distort both the ratio and the 20-day average)
    query(`SELECT trade_date::text AS trade_date, MAX(CASE WHEN symbol = 'VIX1D' THEN close::float END) AS vix1d, MAX(CASE WHEN symbol = 'VIX' THEN close::float END) AS vix
           FROM iv_daily_history WHERE symbol IN ('VIX1D', 'VIX') AND trade_date < $1 GROUP BY trade_date
           HAVING MAX(CASE WHEN symbol = 'VIX1D' THEN close::float END) > 0 AND MAX(CASE WHEN symbol = 'VIX' THEN close::float END) > 0 ORDER BY trade_date`, [today]),
    // Globex night before RTH day d = ONH - ONL of d (level_prices; verified 2026-12-02 equal to the 18:00 -> 09:29 bar high / low on 3 dates).
    // It follows the same prior close as RTH day d, so it takes day d's label; tonight's Globex takes the next-session (odteNext) label.
    query(`SELECT h.trade_date::text AS d, (h.price - l.price)::float AS r FROM level_prices h
           JOIN level_prices l ON l.trade_date = h.trade_date AND l.level_name = 'ONL'
           JOIN daily_rth_stats s ON s.trade_date = h.trade_date AND s.n_bars >= 380
           WHERE h.level_name = 'ONH' AND h.trade_date < $1 AND h.price > l.price ORDER BY h.trade_date`, [today]),
  ]);
  const IV = iv.rows, ivDates = IV.map((x) => x.trade_date);
  const flagCache = new Map();
  const bucketForDay = (d) => {                                   // the prior close known before day d -> the same computeDayFlag bucket
    if (flagCache.has(d)) return flagCache.get(d);
    let k = ivDates.length - 1; while (k >= 0 && ivDates[k] >= d) k--;
    const b = k < ODTE_ORB_ORDERS.lookbackIvDays ? null : (() => { const f = computeDayFlag(IV.slice(0, k + 1), ivDates[k], ODTE_ORB_ORDERS); return f.ok ? bucketOf(f.pct) : null; })();
    flagCache.set(d, b);
    return b;
  };
  const summarize = (R) => {
    const ratios = { WIDE_RANGE: [], NORMAL: [], CALM: [] };
    for (let i = ADR_N; i < R.length; i++) {
      const adr = R.slice(i - ADR_N, i).reduce((a, x) => a + x.r, 0) / ADR_N, b = bucketForDay(R[i].d);
      if (b) ratios[b].push(R[i].r / adr);
    }
    const avgNow = R.length >= ADR_N ? R.slice(-ADR_N).reduce((a, x) => a + x.r, 0) / ADR_N : null;
    const buckets = Object.fromEntries(Object.entries(ratios).map(([b, v]) => [b, {
      n: v.length, median: q(v, 0.5), p25: q(v, 0.25), p75: q(v, 0.75),
      medianPts: avgNow != null && v.length ? q(v, 0.5) * avgNow : null, p25Pts: avgNow != null && v.length ? q(v, 0.25) * avgNow : null,
      p75Pts: avgNow != null && v.length ? q(v, 0.75) * avgNow : null }]));
    return { avgNow, since: R.length ? R[0].d : null, days: Object.values(ratios).reduce((a, v) => a + v.length, 0), buckets };
  };
  const rth = summarize(rr.rows), gbx = summarize(on.rows);
  const val = { state: rth.avgNow ? 'OK' : 'NO_DATA', adr20Rth: rth.avgNow, since: rth.since, days: rth.days, buckets: rth.buckets,
    globex: { state: gbx.avgNow ? 'OK' : 'NO_DATA', avg20: gbx.avgNow, since: gbx.since, days: gbx.days, buckets: gbx.buckets } };
  _rangesCache = { date: today, val };
  return val;
}

function safe(p, label) {
  return p.catch((e) => ({ state: 'ERROR', reason: `${label}: ${e.message}` }));
}

export async function getMoveOutlook(now = Date.now()) {
  if (_cache && now - _cacheAt < TTL_MS) return _cache;
  if (_inflight) return _inflight;
  const p = (async () => {
    const [t5, odte, next, ranges] = await Promise.all([safe(t5Live(now), 't5'), safe(getDayOutlook(), 'odte'), safe(odteNext(), 'odteNext'), safe(dayRanges(), 'dayRanges')]);
    const out = { generatedAt: new Date(now).toISOString(), t5, odte, odteNext: next, dayRanges: ranges };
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
