// Descriptive: OR5_MID_FADE_LONG by END-OF-DAY day type (acd_daily_log.day_type, NOT knowable at fire time), profile shape, time of day, tight-wall tag. 0 counted tests; hypothesis generation. Winners included. Sealed window untouched.
// Usage: ulimit -v 6000000; node scripts/or5_mid_long_lens.mjs
import { query } from '../server/db.js';
import { MTM_CLAUSE } from './backtest_setup_status.mjs';
import { logLook } from './lib/look_ledger.mjs';
import { dayBoot, mean } from './lib/payoffSim.mjs';
console.log('look logged:', await logLook({ family: 'or5_mid_long_lens_20261116', dataWindow: 'ACTIVE+SHADOW 2026-06-15+ and BACKFILL <=2025-05-16; sealed window untouched', kind: 'EXPLORE', tests: 0, label: 'OR5_MID_FADE_LONG by day type and time of day (descriptive)', script: 'scripts/or5_mid_long_lens.mjs', prereg: 'none (descriptive)' }));
const BASIS = `${MTM_CLAUSE} AND ib_window_stale_basis IS NOT TRUE AND stale_entry_price_basis IS NOT TRUE AND late_fill_past_expiry_basis IS NOT TRUE AND bad_bars_basis IS NOT TRUE AND stale_levels_basis IS NOT TRUE`;
const f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a'), f0 = (n) => (Number.isFinite(n) ? n.toFixed(0) : 'n/a');
const stat = (a) => { if (!a.length) return 'N 0'; const p = a.map((r) => r.pnl), w = p.filter((x) => x > 0), l = p.filter((x) => x <= 0), aw = mean(w), al = mean(l), ci = a.length >= 8 ? dayBoot(a, (r) => r.pnl) : { lo: NaN, hi: NaN }; return `N ${String(a.length).padStart(3)} (${String(new Set(a.map((r) => r.d)).size).padStart(2)} d) win ${f0(100 * w.length / p.length).padStart(3)}% avgW ${f0(aw).padStart(4)} avgL ${f0(al).padStart(5)} payoff ${f2(Math.abs(aw / al))} mean ${f2(mean(p)).padStart(7)} [${f2(ci.lo)}, ${f2(ci.hi)}] total ${f0(p.reduce((x, y) => x + y, 0))}`; };
const rows = (await query(`SELECT s.id, s.origin_status o, s.trade_date::text d, s.fired_at::text f, s.actual_pnl::float pnl, s.resolution, a.day_type dt, a.profile_shape ps, a.close_position cp, t.tight FROM active_setups s LEFT JOIN acd_daily_log a ON a.trade_date = s.trade_date LEFT JOIN swing10_fade_tags t ON t.setup_id = s.id WHERE s.setup_type = 'OR5_MID_FADE_LONG' AND s.is_cluster_primary AND s.actual_pnl IS NOT NULL AND ${BASIS.replace(/\b(ib_window_stale_basis|stale_entry_price_basis|late_fill_past_expiry_basis|bad_bars_basis|stale_levels_basis)\b/g, 's.$1')} AND NOT (s.fired_at::time >= '16:00' AND s.fired_at::time < '18:00') ORDER BY s.fired_at`)).rows.map((r) => ({ ...r, mins: +r.f.slice(11, 13) * 60 + +r.f.slice(14, 16) }));
const fwd = rows.filter((r) => r.o !== 'BACKFILL' && r.d >= '2026-06-15'), exp = rows.filter((r) => r.o === 'BACKFILL' && r.d <= '2025-05-16');
const tb = (r) => (r.mins < 600 ? '1 09:30-10:00' : r.mins < 630 ? '2 10:00-10:30' : r.mins < 720 ? '3 10:30-12:00' : r.mins < 840 ? '4 12:00-14:00' : '5 14:00-16:00');
const split = (title, set, keyFn) => { console.log(`\n-- ${title}`); for (const k of [...new Set(set.map(keyFn))].sort()) console.log(`   ${String(k).padEnd(16)} ${stat(set.filter((r) => keyFn(r) === k))}`); };
for (const [nm, set] of [['FORWARD (ACTIVE+SHADOW since 2026-06-15)', fwd], ['EXPLORE replay (BACKFILL <= 2025-05-16, synthetic)', exp]]) {
  console.log(`\n==================== ${nm} ====================\nALL: ${stat(set)}`);
  split('by END-OF-DAY day type (acd_daily_log; not known at fire time)', set, (r) => r.dt || 'none');
  split('by profile shape (end of day)', set, (r) => r.ps || 'none');
  split('by time of fire', set, tb);
  split('by day type x early/late (before 12:00 vs after)', set, (r) => `${r.dt || 'none'} ${r.mins < 720 ? 'AM' : 'PM'}`);
  if (set === fwd) split('swing10 tag (from 2026-07-21)', set, (r) => (r.tight == null ? 'untagged' : r.tight ? 'tight wall' : 'wide wall'));
}
// how many forward trading dates of each day type exist at all (base rate) and the per-date P&L
const dd = (await query(`SELECT day_type, count(*)::int n FROM acd_daily_log WHERE trade_date >= '2026-06-15' GROUP BY 1`)).rows; console.log('\nforward-era dates by day type:', JSON.stringify(dd));
process.exit(0);
