// Load the official 2027 CPI / Employment Situation (NFP) / FOMC decision dates into event_calendar (flag event_calendar_2027_dates_20261201).
// Source rows: scripts/stat_model/data/event_calendar_2027.csv (bls.gov schedule pages + federalreserve.gov fomccalendars.htm, fetched 2026-12-01;
// every NFP a Friday, every FOMC decision a Wednesday). The LIVE server/services/eventBlackout.js reads event_calendar, so loading these rows
// RESTORES its 2027 blackouts (the table ends 2026-12-10): run --apply only on the user's go.
// DB_MIGRATION_PROTOCOL: INSERT ... ON CONFLICT DO NOTHING into the existing table, no row updated or deleted, so no backup table is needed.
// Usage: node scripts/load_event_calendar_2027.mjs            (dry run: prints what would be inserted)
//        node scripts/load_event_calendar_2027.mjs --apply    (inserts, then reads the rows back)
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { query } from '../server/db.js';

const here = path.dirname(fileURLToPath(import.meta.url));
const csv = fs.readFileSync(path.join(here, 'stat_model', 'data', 'event_calendar_2027.csv'), 'utf8').trim().split('\n');
const parse = line => { const out = []; let cur = '', q = false; for (const ch of line) { if (ch === '"') q = !q; else if (ch === ',' && !q) { out.push(cur); cur = ''; } else cur += ch; } out.push(cur); return out; };
const rows = csv.slice(1).map(parse).map(([d, t, tm, ref, src]) => [d, t, tm, ref || null, src]);
const apply = process.argv.includes('--apply');
const have = (await query(`SELECT event_date::text d, event_type t FROM event_calendar WHERE event_date >= '2027-01-01'`)).rows;
const key = new Set(have.map(r => `${r.d}|${r.t}`));
const todo = rows.filter(r => !key.has(`${r[0]}|${r[1]}`));
console.log(`${rows.length} rows in the CSV, ${rows.length - todo.length} already in event_calendar, ${todo.length} to insert${apply ? '' : ' (dry run)'}`);
if (apply) {
  let n = 0;
  for (const r of todo) n += (await query(`INSERT INTO event_calendar (event_date, event_type, event_time_et, ref, source) VALUES ($1,$2,$3,$4,$5) ON CONFLICT DO NOTHING`, r)).rowCount;
  const back = (await query(`SELECT event_type, count(*)::int n, min(event_date)::text first, max(event_date)::text last FROM event_calendar WHERE event_date >= '2027-01-01' GROUP BY 1 ORDER BY 1`)).rows;
  console.log(`inserted ${n}; read back:`, JSON.stringify(back));
}
process.exit(0);
