// Focused, DESCRIPTIVE review of named setup types (0 counted tests; hypothesis generation). Winners are never excluded. Sealed window untouched. Usage: ulimit -v 6000000; node scripts/setup_review.mjs OR5_MID_FADE_LONG OR5_MID_FADE_SHORT
import fs from 'node:fs';
import { query } from '../server/db.js';
import { MTM_CLAUSE } from './backtest_setup_status.mjs';
import { logLook } from './lib/look_ledger.mjs';
import { dayBoot, mean } from './lib/payoffSim.mjs';
const names = process.argv.slice(2); if (!names.length) { console.error('give setup types'); process.exit(1); }
console.log('look logged:', await logLook({ family: `setup_review_${names.join('_').slice(0, 40)}_20261116`, dataWindow: 'ACTIVE+SHADOW 2026-06-15+ and BACKFILL <=2025-05-16; sealed window untouched', kind: 'EXPLORE', tests: 0, label: `Focused review of ${names.join(', ')} (descriptive)`, script: 'scripts/setup_review.mjs', prereg: 'none (descriptive)' }));
const BASIS = `${MTM_CLAUSE} AND ib_window_stale_basis IS NOT TRUE AND stale_entry_price_basis IS NOT TRUE AND late_fill_past_expiry_basis IS NOT TRUE AND bad_bars_basis IS NOT TRUE AND stale_levels_basis IS NOT TRUE`;
const f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a'), f0 = (n) => (Number.isFinite(n) ? n.toFixed(0) : 'n/a');
let per = []; try { per = JSON.parse(fs.readFileSync(new URL('../scratch/setup_screen_persetup_20261116.json', import.meta.url).pathname, 'utf8')); } catch { per = []; }
const stat = (a) => { const p = a.map((r) => r.pnl), w = p.filter((x) => x > 0), l = p.filter((x) => x <= 0), aw = mean(w), al = mean(l), ci = a.length >= 5 ? dayBoot(a, (r) => r.pnl) : { lo: NaN, hi: NaN }; return `N ${a.length} (${new Set(a.map((r) => r.d)).size} nights)  win ${f0(100 * w.length / Math.max(p.length, 1))}%  avgW ${f0(aw)} avgL ${f0(al)} payoff ${f2(Math.abs(aw / al))}  mean ${f2(mean(p))} [${f2(ci.lo)}, ${f2(ci.hi)}]  total ${f0(p.reduce((x, y) => x + y, 0))}`; };
for (const st of names) {
  console.log(`\n==================== ${st} ====================`);
  const rows = (await query(`SELECT id, origin_status o, trade_date::text d, fired_at::text f, actual_pnl::float pnl, resolution, round(abs(entry_zone_low - stop_level)::numeric, 1)::float sd, round(abs(t1_level - entry_zone_low)::numeric, 1)::float td, mfe_points::float mfe FROM active_setups WHERE setup_type = $1 AND is_cluster_primary AND actual_pnl IS NOT NULL AND ${BASIS} AND NOT (fired_at::time >= '16:00' AND fired_at::time < '18:00') ORDER BY fired_at`, [st])).rows;
  const fwd = rows.filter((r) => r.o !== 'BACKFILL' && r.d >= '2026-06-15'), exp = rows.filter((r) => r.o === 'BACKFILL' && r.d <= '2025-05-16');
  console.log(`FORWARD (ACTIVE+SHADOW since 2026-06-15): ${fwd.length ? stat(fwd) : 'no rows'}`); console.log(`EXPLORE replay (BACKFILL <= 2025-05-16): ${exp.length ? stat(exp) : 'no rows'}`);
  const sc = per.find((x) => x.st === st); if (sc) console.log(`SCREEN (placebo): flipped-direction mean ${f2(sc.flipMean)}, paired ${f2(sc.pairedMean)} CI [${f2(sc.pairedLo)}, ${f2(sc.pairedHi)}], one-sided p ${sc.p1 == null ? 'n/a' : sc.p1.toFixed(4)}, in the Holm family: ${sc.inFamily}`);
  console.log(`typical geometry: stop ${f0(mean(fwd.map((r) => r.sd)))} pts, target ${f0(mean(fwd.map((r) => r.td)))} pts; exits: ${[...new Set(fwd.map((r) => r.resolution))].map((k) => `${k} ${fwd.filter((r) => r.resolution === k).length}`).join(', ')}`);
  for (const o of ['ACTIVE', 'SHADOW']) { const a = fwd.filter((r) => r.o === o); if (a.length) console.log(`  ${o.padEnd(7)}: ${stat(a)}`); }
  console.log('BY MONTH (forward):'); for (const m of [...new Set(fwd.map((r) => r.d.slice(0, 7)))].sort()) console.log(`  ${m}: ${stat(fwd.filter((r) => r.d.startsWith(m)))}`);
  console.log('BY HOUR OF FIRE (ET):'); for (const h of [...new Set(fwd.map((r) => r.f.slice(11, 13)))].sort()) console.log(`  ${h}:00: ${stat(fwd.filter((r) => r.f.slice(11, 13) === h))}`);
  const tags = (await query(`SELECT t.setup_id, t.tight, t.open_window FROM swing10_fade_tags t WHERE t.setup_id = ANY($1)`, [fwd.map((r) => r.id)])).rows, tm = new Map(tags.map((t) => [t.setup_id, t]));
  if (tags.length) { const tg = fwd.filter((r) => tm.get(r.id)?.tight), wd = fwd.filter((r) => tm.has(r.id) && !tm.get(r.id).tight); console.log(`SWING10 tag (from 2026-07-21): tight wall ${stat(tg)} | wide wall ${stat(wd)}`); const op = fwd.filter((r) => tm.get(r.id)?.open_window); if (op.length) console.log(`  opening hour only: ${stat(op)}`); }
  const best = [...fwd].sort((a, b) => b.pnl - a.pnl).slice(0, 5); console.log(`top 5 winners: ${best.map((r) => `${r.d} ${r.f.slice(11, 16)} +${f0(r.pnl)} (${r.resolution})`).join('; ')}`);
  const worst = [...fwd].sort((a, b) => a.pnl - b.pnl).slice(0, 3); console.log(`worst 3 losers: ${worst.map((r) => `${r.d} ${r.f.slice(11, 16)} ${f0(r.pnl)}`).join('; ')}`);
}
process.exit(0);
