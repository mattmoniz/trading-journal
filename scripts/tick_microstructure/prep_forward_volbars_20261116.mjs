// Outcome-blind prep for the forward-era 500V extraction (docs/PUSH_STATE_GATE_DESIGN_20261116.md F6): RTH dates 2026-06-15..2026-11-13 (market bars only; the sealed window 2025-05-17..2026-06-14 is NOT touched),
// the DB RTH high/low per date (price check for extract_volbars_20261028.py via VB_HILO; the DB volume is not trusted, hr-070) and the contract map entries missing from scratch/contract_by_date_20261020.json (2026-10-20 on = NQZ26 until the December roll).
// Output: scratch/db_rth_hilo_forward_20261116.json {date: [high, low]}, scratch/forward_volbar_dates_20261116.txt (one date per line); adds the missing dates to the contract map (a copy is kept next to it as *.bak_20261116).
// Usage: node scripts/tick_microstructure/prep_forward_volbars_20261116.mjs
import fs from 'fs';
import { query } from '../../server/db.js';
const FIRST = '2026-06-15', LAST = '2026-11-13';
const r = await query(`SELECT ts::date::text AS d, MAX(high)::float AS h, MIN(low)::float AS l, count(*)::int n FROM price_bars_primary WHERE symbol='NQ' AND ts >= $1::timestamp AND ts < ($2::date + 1)::timestamp AND ts::time >= '09:30' AND ts::time < '16:00' GROUP BY 1 HAVING count(*) >= 200 ORDER BY 1`, [FIRST, LAST]);
const hilo = {}, dates = []; for (const x of r.rows) { hilo[x.d] = [x.h, x.l]; dates.push(x.d); }
const dir = new URL('../../scratch/', import.meta.url).pathname;
fs.writeFileSync(dir + 'db_rth_hilo_forward_20261116.json', JSON.stringify(hilo));
fs.writeFileSync(dir + 'forward_volbar_dates_20261116.txt', dates.join('\n') + '\n');
const calPath = dir + 'contract_by_date_20261020.json', cal = JSON.parse(fs.readFileSync(calPath, 'utf8')); let added = 0;
if (!fs.existsSync(calPath + '.bak_20261116')) fs.copyFileSync(calPath, calPath + '.bak_20261116');
for (const d of dates) if (!cal[d]) { cal[d] = d >= '2026-10-20' ? 'NQZ26' : (d >= '2026-06-15' ? 'NQU26' : 'NQM26'); added++; }
fs.writeFileSync(calPath, JSON.stringify(cal));
console.log(`${dates.length} RTH dates ${dates[0]}..${dates[dates.length - 1]}; contract-map entries added ${added}; first/last hilo ${JSON.stringify(hilo[dates[0]])} ${JSON.stringify(hilo[dates[dates.length - 1]])}`);
process.exit(0);
