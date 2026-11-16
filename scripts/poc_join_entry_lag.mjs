// How much do POC_ROTATION_JOIN shadow results flatter the setup because the row appears ~100 s after the modeled entry bar (user 2026-11-15 'do it', Hydrogen High review)? Descriptive,
// 0 counted tests, rows since 2026-10-12 only (sealed window untouched). Model entry = entry_zone_low (the signal bar's open at fired_at). Realistic entry = the open of the 1-minute bar in which the
// row was created (created_at), i.e. the first price a market order could see (causal; bars are stamped at their start, cv-118). Stop and exit prices stay as scored, so the adjusted pnl is
// pnl - 2 dollars/point x adverse drift (a market order cannot get a better price than the exit it never controlled). Live ACTIVE rows with a broker fill give the ground-truth slippage.
import { query } from '../server/db.js';
import { logLook } from './lib/look_ledger.mjs';
const lookId = process.argv.includes('--no-look') ? null : await logLook({ family: 'poc_join_entry_lag_20261115', dataWindow: 'POC_ROTATION_JOIN rows 2026-10-12..2026-11-16 (sealed window untouched)', kind: 'EXPLORE', tests: 0, label: 'POC join entry lag: shadow results vs a realistic entry ~100 s later (descriptive)', script: 'scripts/poc_join_entry_lag.mjs', prereg: 'none (descriptive audit of an existing setup, Hydrogen High review 2026-11-15)' });
console.log('look logged:', lookId);
const rows = (await query(`SELECT id, setup_type, origin_status, is_rth, trade_date::text d, fired_at::text f, created_at::text c, entry_zone_low::float em, stop_level::float stop, actual_pnl::float pnl FROM active_setups
  WHERE setup_type ILIKE 'POC_ROTATION_JOIN%' AND is_cluster_primary AND actual_pnl IS NOT NULL AND trade_date >= '2026-10-12' ORDER BY id`)).rows;
const mean = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : NaN), med = (a) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.floor(s.length / 2)] : NaN; }, f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a');
const out = [];
for (const r of rows) {
  const d = r.setup_type.endsWith('_SHORT') ? -1 : 1;
  const bars = (await query(`SELECT to_char(ts, 'YYYY-MM-DD HH24:MI:SS') t, open::float o FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= date_trunc('minute', $1::timestamp) - interval '1 minute' AND ts <= date_trunc('minute', $2::timestamp) + interval '1 minute' ORDER BY ts`, [r.f, r.c])).rows;
  const cm = r.c.slice(0, 16), bar = bars.find((b) => b.t.slice(0, 16) === cm), fb = bars.find((b) => b.t.slice(0, 16) === r.f.slice(0, 16));
  if (!bar || !fb) continue;
  const drift = d * (bar.o - r.em), mdl = d * (fb.o - r.em);   // adverse = positive; mdl checks that entry_zone_low is the signal bar's open (should be ~0)
  out.push({ ...r, d, drift, mdl, adj: r.pnl - 2 * drift, lagS: (new Date(r.c.replace(' ', 'T') + 'Z') - new Date(r.f.replace(' ', 'T') + 'Z')) / 1000, beyondStop: d * (bar.o - r.stop) <= 0 });
}
console.log(`rows ${rows.length}, with bars ${out.length}; model entry vs signal bar open: mean ${f2(mean(out.map((x) => x.mdl)))} (should be about 0)`);
for (const [name, s] of [['SHADOW', out.filter((x) => x.origin_status === 'SHADOW')], ['LIVE (ACTIVE)', out.filter((x) => x.origin_status === 'ACTIVE')]]) {
  const dr = s.map((x) => x.drift);
  console.log(`\n${name}: n=${s.length}  lag median ${f2(med(s.map((x) => x.lagS)))} s  adverse drift pts: mean ${f2(mean(dr))} median ${f2(med(dr))} p90 ${f2([...dr].sort((a, b) => a - b)[Math.floor(dr.length * 0.9)])}  adverse share ${f2(100 * dr.filter((x) => x > 0).length / dr.length)}%  already beyond the stop at that price: ${s.filter((x) => x.beyondStop).length}`);
  const best = [...s].sort((a, b) => b.pnl - a.pnl)[0];
  console.log(`  recorded total ${f2(s.reduce((a, x) => a + x.pnl, 0))}  adjusted total ${f2(s.reduce((a, x) => a + x.adj, 0))}  (cost of the lag ${f2(s.reduce((a, x) => a + 2 * x.drift, 0))});  without best trade ${best.id}: recorded ${f2(s.filter((x) => x !== best).reduce((a, x) => a + x.pnl, 0))} adjusted ${f2(s.filter((x) => x !== best).reduce((a, x) => a + x.adj, 0))}`);
  console.log(`  mean per trade: recorded ${f2(mean(s.map((x) => x.pnl)))} adjusted ${f2(mean(s.map((x) => x.adj)))}`);
}
// ground truth: live rows with a broker entry fill
const fills = (await query(`SELECT a.id, a.setup_type, a.entry_zone_low::float em, o.avg_fill_price::float fill FROM active_setups a JOIN order_placements o ON o.setup_id = a.id AND o.purpose = 'ENTRY' AND o.status = 'FILLED' WHERE a.setup_type ILIKE 'POC_ROTATION_JOIN%' AND a.trade_date >= '2026-10-12' AND a.origin_status = 'ACTIVE'`)).rows;
const sl = fills.map((x) => (x.setup_type.endsWith('_SHORT') ? -1 : 1) * (x.fill - x.em));
console.log(`\nbroker fills vs modeled entry on ${fills.length} live rows: adverse slippage pts mean ${f2(mean(sl))} median ${f2(med(sl))} max ${f2(Math.max(...sl))}`);
process.exit(0);
