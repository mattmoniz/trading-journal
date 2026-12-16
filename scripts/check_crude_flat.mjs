#!/usr/bin/env node
// Wednesday 10:26 ET flat check for the crude API seat (design docs/CRUDE_API_SIM1_DESIGN_20261214.md 9.12). It runs OUTSIDE the server process (user crontab; the proposal is at the bottom), so it still
// fires when the server is down, hung or mid-restart: the GTC stop rests at the broker all night, but the 10:25:00 clock flatten is the server's, and nothing else would notice a position left open.
// READ-ONLY on the DB: it never places, cancels or edits an order. It alarms (scratch/server_errors.jsonl, amt_tell_alarms CRUDE_NOT_FLAT, the phone alert when HA_ALERT_WEBHOOK_URL is set) if, at or after
// 10:26 ET on a weekday and before the evening session, an MCL position is still open in order_placements OR a crude active_setups row is still ACTIVE past its expires_at.
// Usage: node scripts/check_crude_flat.mjs [--now 'YYYY-MM-DD HH:MM:SS' (ET wall time; replay, nothing is written)] [--dry]
// Crontab INSTALLED 2026-12-14 18:24 ET at 27 10 * * 3 (was proposed 26): /usr/bin/node /home/mmoniz/trading-journal/scripts/check_crude_flat.mjs >> /home/mmoniz/trading-journal/scratch/crude_flat_check.log 2>&1
//   plus a second look at 10:41 so a flatten that was merely late is told apart from one that never came: 41 10 * * 3 (same command). The DB clock is America/New_York.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
export const CHECK_FROM_SEC = 10 * 3600 + 26 * 60;   // 10:26:00 ET: one minute after the 10:25:00 clock exit
export const CHECK_TO_SEC = 17 * 3600 + 45 * 60;     // after this the evening session's own checks apply; a position opened at 18:05 Tuesday is not "left open"

/** Pure: should this instant be checked at all? now = { dow (0 Sunday), sec (seconds after ET midnight) }. Weekdays only, 10:26:00 to 17:45:00. */
export function inCheckWindow(now) {
  return now.dow >= 1 && now.dow <= 5 && now.sec >= CHECK_FROM_SEC && now.sec <= CHECK_TO_SEC;
}

/** Pure: the problems from the two read-only queries. openMcl = rows of open MCL entries { id, setup_id, symbol, filled_quantity }, activeCrude = rows of ACTIVE crude rows past expires_at { id, setup_type, expires_at }. */
export function crudeFlatProblems({ openMcl = [], activeCrude = [] }) {
  const out = [];
  for (const r of openMcl) out.push({ kind: 'MCL_POSITION_OPEN', detail: `order_placements ${r.id} (setup ${r.setup_id}) ${r.symbol} still open, filled ${r.filled_quantity ?? '?'}` });
  for (const r of activeCrude) out.push({ kind: 'CRUDE_ROW_ACTIVE', detail: `active_setups ${r.id} ${r.setup_type} still ACTIVE past its expires_at ${r.expires_at}` });
  return out;
}

export const OPEN_MCL_SQL = `SELECT id, setup_id, symbol, filled_quantity FROM order_placements WHERE position_open = TRUE AND symbol LIKE 'MCL%' ORDER BY id`;
export const ACTIVE_CRUDE_SQL = `SELECT id, setup_type, expires_at::text AS expires_at FROM active_setups WHERE setup_type LIKE 'CRUDE\\_API\\_%' AND status = 'ACTIVE' AND origin_status = 'ACTIVE' AND expires_at <= NOW()::timestamp ORDER BY id`;

function etClockOf(date) {
  const s = date.toLocaleString('sv-SE', { timeZone: 'America/New_York' });
  const [h, m, x] = s.slice(11, 19).split(':').map(Number);
  return { date: s.slice(0, 10), sec: h * 3600 + m * 60 + x, dow: new Date(`${s.slice(0, 10)}T12:00:00Z`).getUTCDay() };
}

function logAlert(message) {
  const line = JSON.stringify({ ts: new Date().toISOString(), type: 'SERVER_ERROR', message, detail: null }) + '\n';
  try { fs.appendFileSync(path.join(__dirname, '../scratch/server_errors.jsonl'), line); } catch { /* best-effort, as the other cron checks */ }
}

export async function run({ now = new Date(), queryFn = null, write = true, alertFn = null, logFn = null } = {}) {
  const clock = etClockOf(now);
  if (!inCheckWindow(clock)) return { checked: false, why: `outside the check window (dow ${clock.dow}, ${Math.floor(clock.sec / 3600)}:${String(Math.floor((clock.sec % 3600) / 60)).padStart(2, '0')} ET)`, problems: [] };
  const q = queryFn || (await import('../server/db.js')).query;
  const openMcl = (await q(OPEN_MCL_SQL)).rows, activeCrude = (await q(ACTIVE_CRUDE_SQL)).rows;
  const problems = crudeFlatProblems({ openMcl, activeCrude });
  if (problems.length && write) {
    const msg = `CRUDE NOT FLAT after 10:26 ET: ${problems.map((p) => p.detail).join('; ')}. The 10:25:00 clock flatten did not complete; flatten the MCL in Sierra and check the server.`;
    (logFn || logAlert)(msg);
    await q(`INSERT INTO amt_tell_alarms (at, kind, detail) VALUES (NOW()::timestamp, 'CRUDE_NOT_FLAT', $1)`, [JSON.stringify({ date: clock.date, problems })]).catch(() => {});
    try { await (alertFn || (await import('../server/services/alertNotifier.js')).sendAlert)('Crude NOT flat', msg); } catch { /* the log line above is the record */ }
  }
  return { checked: true, problems };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const a = process.argv.slice(2), at = a.indexOf('--now');
  const now = at >= 0 ? new Date(new Date(`${a[at + 1].replace(' ', 'T')}Z`).getTime() + (() => { const probe = new Date(`${a[at + 1].replace(' ', 'T')}Z`); const et = etClockOf(probe); return (probe.getUTCHours() * 3600 + probe.getUTCMinutes() * 60 + probe.getUTCSeconds() - et.sec) * 1000; })()) : new Date();
  const res = await run({ now, write: at < 0 && !a.includes('--dry') });
  console.log(JSON.stringify(res));
  process.exit(res.problems.length ? 2 : 0);
}
