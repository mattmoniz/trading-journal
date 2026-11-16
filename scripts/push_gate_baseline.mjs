// BASELINE of the EXISTING live shadow tags as binary-skip gates (docs/PUSH_STATE_GATE_DESIGN_20261116.md A1 item 9): how many dollars per trade would each tag have added as a skip on the forward real rows? Winners are never excluded.
// GVBT = -mean(pnl of blocked); dEV_port = -sum(blocked pnl) / N_all; top-decile winners removed; day-blocked CI. Read-only, sealed window untouched. Usage: ulimit -v 6000000; node scripts/push_gate_baseline.mjs
import { query } from '../server/db.js';
import { MTM_CLAUSE } from './backtest_setup_status.mjs';
import { logLook } from './lib/look_ledger.mjs';
import { dayBoot, mean } from './lib/payoffSim.mjs';
console.log('look logged:', await logLook({ family: 'push_gate_baseline_20261116', dataWindow: 'ACTIVE+SHADOW 2026-06-15+ (each tag from its own start date); sealed window untouched', kind: 'EXPLORE', tests: 0, label: 'Baseline: existing shadow tags scored as binary skips (descriptive)', script: 'scripts/push_gate_baseline.mjs', prereg: 'docs/PUSH_STATE_GATE_DESIGN_20261116.md A1 item 9' }));
const BASIS = `${MTM_CLAUSE} AND ib_window_stale_basis IS NOT TRUE AND stale_entry_price_basis IS NOT TRUE AND late_fill_past_expiry_basis IS NOT TRUE AND bad_bars_basis IS NOT TRUE AND stale_levels_basis IS NOT TRUE`;
const f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a'), f0 = (n) => (Number.isFinite(n) ? n.toFixed(0) : 'n/a');
const rows = (await query(`SELECT id, trade_date::text d, is_rth, origin_status o, actual_pnl::float pnl, rotation_65pt_gate_shadow rot, direction_gate_shadow dg, momentum_against_fade_shadow mom, touch_orderflow_pressure_shadow tof, entry_orderflow_shadow eof FROM active_setups WHERE is_cluster_primary AND actual_pnl IS NOT NULL AND origin_status IN ('ACTIVE','SHADOW') AND trade_date >= '2026-06-15' AND NOT (fired_at::time >= '16:00' AND fired_at::time < '18:00') AND ${BASIS}`)).rows;
const FLAGS = [
  ['rotation_65pt (agree === false)', 'rot', (r) => r.rot.agree === false],
  ['direction_gate (wouldBeBlocked)', 'dg', (r) => r.dg.wouldBeBlocked === true],
  ['momentum_against_fade (against)', 'mom', (r) => r.mom.against === true],
  ['touch_orderflow (wouldSkip)', 'tof', (r) => r.tof.wouldSkip === true],
  ['touch_orderflow (wouldHalfSize)', 'tof', (r) => r.tof.wouldHalfSize === true],
  ['entry_orderflow (wouldBeFlagged)', 'eof', (r) => r.eof.wouldBeFlagged === true],
];
const sorted = rows.map((r) => r.pnl).sort((a, b) => b - a), top = sorted[Math.floor(sorted.length * 0.1)];
console.log(`forward real rows ${rows.length}, ${new Set(rows.map((r) => r.d)).size} dates; top-decile winner cutoff ${f0(top)} dollars (all rows)`);
for (const sess of ['ALL', 'RTH', 'Globex']) {
  console.log(`\n=== ${sess} ===`);
  for (const [nm, col, fn] of FLAGS) {
    const pop = rows.filter((r) => r[col] && (sess === 'ALL' || (sess === 'RTH') === r.is_rth));
    if (pop.length < 10) { console.log(`   ${nm.padEnd(34)} tagged rows ${pop.length}: too few`); continue; }
    const blk = pop.filter(fn), win = blk.filter((r) => r.pnl > 0), los = blk.filter((r) => r.pnl <= 0), topAll = pop.filter((r) => r.pnl >= top);
    const ci = blk.length >= 8 ? dayBoot(pop, (r) => (fn(r) ? -r.pnl : 0)) : { lo: NaN, hi: NaN };
    console.log(`   ${nm.padEnd(34)} tagged ${String(pop.length).padStart(5)} (${new Set(pop.map((r) => r.d)).size} d, from ${pop.map((r) => r.d).sort()[0]}) blocked ${String(blk.length).padStart(4)} (${f0(100 * blk.length / pop.length)}%)  base mean ${f2(mean(pop.map((r) => r.pnl)))}  blocked mean ${f2(mean(blk.map((r) => r.pnl)))}  GVBT ${f2(-mean(blk.map((r) => r.pnl)))}  dEV_port ${f2(-blk.reduce((s, r) => s + r.pnl, 0) / pop.length)} [${f2(ci.lo)}, ${f2(ci.hi)}]  removed: ${win.length} winners $${f0(win.reduce((s, r) => s + r.pnl, 0))} / ${los.length} losers $${f0(los.reduce((s, r) => s + r.pnl, 0))}; top-decile winners removed ${topAll.filter(fn).length} of ${topAll.length}`);
  }
}
console.log('\n=== OVERLAP among the blocking flags (rows where all five tags exist), ALL sessions ===');
const set = rows.filter((r) => r.rot && r.dg && r.mom && r.tof && r.eof), any = set.filter((r) => FLAGS.slice(0, 4).some(([, , fn]) => fn(r)));
console.log(`   rows with all tags ${set.length}; blocked by at least one of rotation / direction_gate / momentum / touch_orderflow-skip: ${any.length} (${f0(100 * any.length / Math.max(set.length, 1))}%), mean ${f2(mean(any.map((r) => r.pnl)))} vs the rest ${f2(mean(set.filter((r) => !any.includes(r)).map((r) => r.pnl)))}`);
process.exit(0);
