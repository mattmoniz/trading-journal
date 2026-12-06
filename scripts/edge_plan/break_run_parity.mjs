#!/usr/bin/env node
// Parity, no outcome read (docs/BREAK_RUN_SIM1_DESIGN_20261205.md section 9): the live detector (breakRunOrders.detectBreaks) on the app's stored one-minute bars against the
// research trades of row 325 (saved from the stitched Sierra history) for 2024-06-03..2025-05-16. Compared per session and range: the break bar, the edge, the range, the
// entry reference, the distance, the stop distance. The two bar sources are not the same files, so differences are listed with their reason, not hidden.
import fs from 'node:fs';
import { detectBreaks, sessionBars, isShortSession, BREAK_RUN_ORDERS } from '../../server/services/breakRunOrders.js';
import { query } from '../../server/db.js';

const R = JSON.parse(fs.readFileSync('scratch/edge_plan/stacked_score/parity_research_trades.json', 'utf8')), key = (d, k) => `${d}|${k}`;
const want = new Map(R.map((r) => [key(r.trade_date, r.cell === 'ON_BO' ? 'ON' : 'IB'), r]));
const days = (await query(`SELECT DISTINCT ts::date::text AS d FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= '2024-06-03 09:30' AND ts < '2025-05-17' AND ts::time >= '09:30' AND ts::time < '16:00' ORDER BY 1`)).rows.map((r) => r.d);
const tally = {}, diffs = [], add = (k) => { tally[k] = (tally[k] || 0) + 1; };
for (const d of days) {
  const bars = await sessionBars(d), res = detectBreaks(bars, { tradeDate: d, nowEt: `${d} 16:30:00`, shortSession: isShortSession(d) }, BREAK_RUN_ORDERS);
  for (const kind of ['ON', 'IB']) {
    const j = res[kind], r = want.get(key(d, kind));
    if (j?.state === 'OK' && r) {
      const same = j.breakTs === r.break_ts && j.edge === r.edge && j.H === r.H && j.L === r.L && j.pxRef === r.entry && Math.abs(j.dist - r.dist) < 1e-9 && Math.abs(Math.abs(j.pxRef - j.stop) - r.risk) < 1e-9;
      add(same ? 'both, identical' : 'both, differ'); if (!same) diffs.push({ d, kind, live: [j.breakTs, j.edge, j.H, j.L, j.pxRef, j.dist], research: [r.break_ts, r.edge, r.H, r.L, r.entry, r.dist] });
    } else if (j?.state === 'OK') { add('live only'); diffs.push({ d, kind, live: [j.breakTs, j.edge, j.H, j.L], research: null }); }
    else if (r) { add(`research only (live says ${j?.state ?? 'nothing'})`); diffs.push({ d, kind, live: j?.state ?? null, research: [r.break_ts, r.edge, r.H, r.L] }); }
    else add(`neither (${j?.state ?? 'nothing'})`);
  }
}
console.log('sessions', days.length, JSON.stringify(tally, null, 1)); console.log('first differences:', JSON.stringify(diffs.slice(0, 12)));
fs.writeFileSync('scratch/edge_plan/stacked_score/parity_result.json', JSON.stringify({ sessions: days.length, tally, diffs }, null, 1)); process.exit(0);
