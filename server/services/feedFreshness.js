// One definition of "how old is the NQ price feed" for the entry gate (orderSweep.js), the boot self-test and the
// live-flags banner (routes/setups.js). Before 2026-11-02 there were three unrelated numbers for the same quantity:
// the shared helper's 15 minutes (priceRetrieval.js, no closure guard), the banner's 10 (with a closure guard) and
// nothing at all on the order path (DeepSeek G0 review, docs/G0_ENTRY_GATE_AND_BOOT_SELFTEST_DESIGN_20261102.md s5).
import { query } from '../db.js';
import { etNaiveTimestampToMs } from './acdShared.js';
import { etDateOf } from '../lib/dateMath.js';
import { getMarketStatus } from './marketCalendar.js';

// Plumbing parameters, not trading thresholds (same exception as FRESHNESS_MINUTES in priceRetrieval.js): BLOCK equals the
// helper's tolerance so an order is never refused on data the detector that created the setup was happy with; WARN is the
// earlier banner threshold. Static on purpose, a recorded deviation from hr-003 (an infrastructure alarm, not a cutoff).
export const FEED_BLOCK_MINUTES = 15;
export const FEED_WARN_MINUTES = 10;

// Pure: age in minutes from a naive-ET bar timestamp string (null/NaN when unparseable). Always goes through
// etNaiveTimestampToMs; a plain Date.parse would read every fresh bar as 4-5 hours old.
export function feedAgeMinutes(lastBarTs, nowMs = Date.now()) {
  if (typeof lastBarTs !== 'string') return null;
  const ms = etNaiveTimestampToMs(lastBarTs);
  if (!Number.isFinite(ms)) return null;
  return (nowMs - ms) / 60000;
}

// Pure decision. Fails closed on an unknown age; a bar stamped in the future (clock skew) counts as fresh only within a
// small tolerance so a wildly wrong clock cannot pass silently.
export function entryFeedDecision(ageMinutes, blockMinutes = FEED_BLOCK_MINUTES) {
  if (!Number.isFinite(ageMinutes)) return { ok: false, ageMinutes: null, reason: 'FEED_STALE: latest NQ bar age unknown (no bar or unparseable timestamp), failing closed' };
  if (ageMinutes < -2) return { ok: false, ageMinutes, reason: `FEED_STALE: latest NQ bar is ${(-ageMinutes).toFixed(1)} min in the future (clock or timestamp problem), failing closed` };
  if (ageMinutes > blockMinutes) return { ok: false, ageMinutes, reason: `FEED_STALE: latest NQ bar is ${ageMinutes.toFixed(1)} min old (limit ${blockMinutes}), market entry blocked` };
  return { ok: true, ageMinutes, reason: null };
}

// Reads the freshest NQ bar (bounded, same shape as priceRetrieval.getLatestBars) and decides. Never throws.
export async function entryFeedGate({ queryFn = query, nowMs = Date.now() } = {}) {
  try {
    const { rows } = await queryFn(`SELECT ts::text AS ts FROM price_bars_primary WHERE symbol='NQ' AND ts >= CURRENT_DATE - 5 ORDER BY ts DESC LIMIT 1`);
    return entryFeedDecision(rows.length ? feedAgeMinutes(rows[0].ts, nowMs) : null);
  } catch (err) {
    return { ok: false, ageMinutes: null, reason: `FEED_STALE: freshness query failed (${err.message}), failing closed` };
  }
}

const WEEKDAY_MAP = { Sun: 0, Mon: 1, Tue: 2, Wed: 3, Thu: 4, Fri: 5, Sat: 6 };
const ET_CLOCK_FMT = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/New_York',
  weekday: 'short',
  hour: 'numeric',
  minute: 'numeric',
  hourCycle: 'h23',
});

/**
 * Extracts NY wall-clock date string (YYYY-MM-DD), day-of-week (0=Sun..6=Sat),
 * and minutes since midnight ET, independent of the host process timezone.
 */
export function getEtClockParts(nowMs = Date.now()) {
  const d = new Date(nowMs);
  const parts = ET_CLOCK_FMT.formatToParts(d);
  const day = WEEKDAY_MAP[parts.find((p) => p.type === 'weekday').value];
  const hour = Number(parts.find((p) => p.type === 'hour').value);
  const minute = Number(parts.find((p) => p.type === 'minute').value);
  return { dateStr: etDateOf(d), day, etMin: hour * 60 + minute };
}

/**
 * Pure schedule check for whether live NQ price bars are expected right now.
 * Accounts for weekends, the daily CME 17:00-18:00 ET maintenance break,
 * market holidays, early-close sessions (13:15 ET CME equity-index close),
 * and the post-18:00 ET Globex reopen grace window.
 */
export function isPriceFeedExpectedOpen(nowMs = Date.now(), { marketStatus, reopenGraceMinutes = FEED_WARN_MINUTES } = {}) {
  const { dateStr, day, etMin } = getEtClockParts(nowMs);
  const status = marketStatus !== undefined ? marketStatus : getMarketStatus(dateStr);

  if (day === 6 || (day === 0 && etMin < 18 * 60) || (day === 5 && etMin >= 17 * 60)) {
    return { open: false, reason: 'WEEKEND', dateStr, day, etMin };
  }
  if (etMin >= 17 * 60 && etMin < 18 * 60) {
    return { open: false, reason: 'DAILY_MAINTENANCE_BREAK', dateStr, day, etMin };
  }
  if (status?.type === 'HOLIDAY') {
    return { open: false, reason: 'HOLIDAY', dateStr, day, etMin };
  }
  if (status?.type === 'EARLY_CLOSE') {
    const closeEtMin = (status.rthCloseEtMin ?? 780) + 15; // CME equity index futures close at 13:15 ET
    if (etMin >= closeEtMin && (day === 5 || etMin < 18 * 60)) {
      return { open: false, reason: 'EARLY_CLOSE', dateStr, day, etMin };
    }
  }
  if (etMin >= 18 * 60 && etMin < 18 * 60 + reopenGraceMinutes) {
    return { open: false, reason: 'REOPEN_GRACE', dateStr, day, etMin };
  }
  return { open: true, reason: null, dateStr, day, etMin };
}

/**
 * Rolling staleness threshold (hr-003): derives mean + sigma * std from recent
 * active-session inter-bar gaps, floored at FEED_WARN_MINUTES so normal 1-min
 * bars never false-alert on minor ingestion jitter.
 */
export function computeRollingStaleThreshold({ meanGap, stdGap, n, floorMinutes = FEED_WARN_MINUTES, sigma = 3 } = {}) {
  if (Number.isFinite(n) && n >= 20 && Number.isFinite(meanGap) && Number.isFinite(stdGap)) {
    return Math.max(floorMinutes, Math.ceil(meanGap + sigma * stdGap));
  }
  return floorMinutes;
}

/**
 * Queries recent active-session inter-bar gaps (excluding maintenance/weekend
 * breaks >= 30 min) to compute the rolling staleness threshold. Fails safe to
 * FEED_WARN_MINUTES on error.
 */
export async function fetchRollingStaleThreshold(queryFn = query, floorMinutes = FEED_WARN_MINUTES) {
  try {
    const { rows } = await queryFn(`
      WITH b AS (
        SELECT EXTRACT(EPOCH FROM (ts - LAG(ts) OVER (ORDER BY ts))) / 60.0 AS gap_min
        FROM price_bars_primary
        WHERE symbol = 'NQ' AND ts >= NOW() - INTERVAL '28 days'
      )
      SELECT COUNT(*)::int AS n, AVG(gap_min)::float8 AS mean_gap, STDDEV_SAMP(gap_min)::float8 AS std_gap
      FROM b
      WHERE gap_min IS NOT NULL AND gap_min > 0 AND gap_min < 30
    `);
    const row = rows[0];
    return computeRollingStaleThreshold({
      meanGap: row?.mean_gap,
      stdGap: row?.std_gap,
      n: row?.n,
      floorMinutes,
    });
  } catch (_) {
    return floorMinutes;
  }
}

/**
 * Pure end-to-end freshness decision for monitoring/banner consumers.
 */
export function evaluatePriceBarsFreshness({
  lastBarTs,
  nowMs = Date.now(),
  marketStatus,
  thresholdMinutes = FEED_WARN_MINUTES,
  reopenGraceMinutes = thresholdMinutes,
} = {}) {
  const age = feedAgeMinutes(lastBarTs, nowMs);
  const staleMinutes = age != null ? Math.round(age) : null;
  const schedule = isPriceFeedExpectedOpen(nowMs, { marketStatus, reopenGraceMinutes });
  const stale = Boolean(schedule.open && staleMinutes != null && staleMinutes > thresholdMinutes);
  return { stale, staleMinutes, thresholdMinutes, ...schedule };
}
