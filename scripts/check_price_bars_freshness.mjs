/**
 * Background freshness check for the live NQ price-bar feed, run every 10 minutes via cron.
 *
 * Built 2026-10-11 after a real incident: SIERRA_DATA_PATH's configured export file stopped
 * updating for 4 days (2026-10-07 to 2026-10-11) with zero alerting -- the dashboard's own
 * live-flags banner (GET /api/setups/live-flags, extended the same day to carry a
 * priceBarsStale field) only helps someone actually looking at quick-check.html. This script
 * is the second layer: it logs to scratch/server_errors.jsonl using the exact same schema
 * server/index.js's own recordError() writes, so a stale feed shows up in the standing
 * self-check routine (CLAUDE.md's "Self check" procedure already tails this file) and in
 * anything else already watching it, with no one needing to have the dashboard open.
 *
 * Deliberately does NOT try to fix the underlying cause -- the 2026-10-11 incident's root
 * cause lived on the Windows/Sierra Chart side (a chart that stopped exporting), which no
 * amount of re-running ingestion code here can repair. This script's only job is making sure
 * a recurrence gets noticed within ~10-20 minutes instead of days.
 *
 * Run: node scripts/check_price_bars_freshness.mjs
 * Cron: every 10 minutes (see crontab -l)
 */
import { query } from '../server/db.js';
import pool from '../server/db.js';
import { getMarketStatus } from '../server/services/marketCalendar.js';
import {
  evaluatePriceBarsFreshness,
  fetchRollingStaleThreshold,
  getEtClockParts,
} from '../server/services/feedFreshness.js';
import fs from 'fs';
import path from 'path';
import { fileURLToPath, pathToFileURL } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

function logAlert(message) {
  const filePath = path.join(__dirname, '../scratch/server_errors.jsonl');
  const line = JSON.stringify({ ts: new Date().toISOString(), type: 'SERVER_ERROR', message, detail: null }) + '\n';
  try {
    fs.appendFileSync(filePath, line);
  } catch (_) { /* best-effort, matches recordError()'s own silent-catch convention */ }
}

async function resolveCalendarStatus(dateStr, queryFn) {
  const staticStatus = getMarketStatus(dateStr);
  if (staticStatus) return staticStatus;
  try {
    const { rows } = await queryFn(
      `SELECT event_type FROM event_calendar WHERE event_date = $1::date AND event_type IN ('EARLY_CLOSE', 'HOLIDAY_SHORT') LIMIT 1`,
      [dateStr]
    );
    const ev = rows[0]?.event_type;
    if (ev === 'EARLY_CLOSE' || ev === 'HOLIDAY_SHORT') {
      return { type: 'EARLY_CLOSE', name: ev, rthCloseEtMin: 780 };
    }
  } catch (_) { /* best-effort fallback to static calendar */ }
  return null;
}

export async function checkFreshness({
  queryFn = query,
  nowMs = Date.now(),
  logAlertFn = logAlert,
  marketStatus,
} = {}) {
  const r = await queryFn(`SELECT MAX(ts)::text AS last_bar FROM price_bars_primary WHERE symbol='NQ'`);
  const lastBar = r.rows[0]?.last_bar;
  if (!lastBar) return { skipped: true, reason: 'NO_BARS' };

  const { dateStr } = getEtClockParts(nowMs);
  const resolvedStatus = marketStatus !== undefined ? marketStatus : await resolveCalendarStatus(dateStr, queryFn);
  const thresholdMinutes = await fetchRollingStaleThreshold(queryFn);
  const result = evaluatePriceBarsFreshness({
    lastBarTs: lastBar,
    nowMs,
    marketStatus: resolvedStatus,
    thresholdMinutes,
  });

  if (result.stale) {
    console.error(`PRICE_BARS_STALE: last NQ bar ${result.staleMinutes}min old (${lastBar}, threshold=${result.thresholdMinutes}min)`);
    logAlertFn(`Price bar feed stale: last NQ bar is ${result.staleMinutes} minutes old (${lastBar}, threshold ${result.thresholdMinutes}m) during active Globex hours. Check SIERRA_DATA_PATH's configured export file and whether Sierra Chart is still writing to it.`);
  }
  return { ...result, lastBar };
}

async function run() {
  try {
    await checkFreshness();
  } finally {
    await pool.end();
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  run().catch(e => {
    console.error('[check_price_bars_freshness] ERROR:', e.message);
    process.exit(1);
  });
}
