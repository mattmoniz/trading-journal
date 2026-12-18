// Register row 663: label each weekday from FWD_START to today with the LIVE down-week reading (breakRunOrders.priorWeekDownFor, the same function the
// break-and-run seat gates on; hr-022), merged into scratch/edge_plan/with_move_down_week/week_flags.json. Reads bars only, never outcomes. Nightly, before the paper log.
import fs from 'node:fs';
import path from 'node:path';
import { priorWeekDownFor } from '../../server/services/breakRunOrders.js';
import { query } from '../../server/db.js';
const FWD_START = '2026-12-18';
const OUT = path.join(path.dirname(new URL(import.meta.url).pathname), '..', '..', 'scratch', 'edge_plan', 'with_move_down_week', 'week_flags.json');
const today = (await query(`SELECT CURRENT_DATE::text AS d`)).rows[0].d;   // cv-073: the trading date from SQL
const cur = fs.existsSync(OUT) ? JSON.parse(fs.readFileSync(OUT, 'utf8')) : {};
let added = 0;
for (let t = new Date(`${FWD_START}T12:00:00Z`); t.toISOString().slice(0, 10) <= today; t = new Date(t.getTime() + 86400000)) {
  const d = t.toISOString().slice(0, 10), dow = t.getUTCDay();
  if (dow === 0 || dow === 6 || (cur[d] && cur[d].down != null)) continue;
  const wk = await priorWeekDownFor(d);
  if (wk && wk.down != null) { cur[d] = { down: wk.down ? 1 : 0, week: wk.week ?? null, net: wk.net ?? null }; added++; }
}
fs.mkdirSync(path.dirname(OUT), { recursive: true }); const tmp = `${OUT}.${process.pid}.tmp`; fs.writeFileSync(tmp, JSON.stringify(cur, null, 1)); fs.renameSync(tmp, OUT);
console.log(`week flags: ${Object.keys(cur).length} dates (${added} new) through ${today}`); process.exit(0);
