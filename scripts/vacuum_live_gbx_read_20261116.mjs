// The pre-set Sim1 read of the liquidity pull Globex track at 30 taken events (STRATEGY_REVIEW_V31_ANSWER_20261111 'keeps its pre-set read at 30 taken trades'; board item 'Liquidity pull on Sim1'). Points are net of the 2-point cost already (net_stop25, net_nostop);
// dollars = points x 2 for 1 MNQ. Winners included. Day-block (trade_date) bootstrap CI. Usage: ulimit -v 6000000; node scripts/vacuum_live_gbx_read_20261116.mjs
import { query } from '../server/db.js';
import { logLook } from './lib/look_ledger.mjs';
import { dayBoot, mean } from './lib/payoffSim.mjs';
console.log('look logged:', await logLook({ family: 'vacuum_gbx_read30_20261116', dataWindow: 'vacuum_live_events taken, 2026-11-09..2026-11-16 (forward, Sim1)', kind: 'FORWARD', tests: 1, label: 'Pre-set Sim1 read of the liquidity pull Globex track at 30 taken (and RTH for comparison)', script: 'scripts/vacuum_live_gbx_read_20261116.mjs', prereg: 'STRATEGY_REVIEW_V31_ANSWER_20261111: Sim1 vacuum run keeps its pre-set read at 30 taken trades' }));
const f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a');
const rows = (await query(`SELECT track, trade_date::text d, fired_at::text f, direction, net_stop25::float s25, net_nostop::float ns, fwd30::float fwd, late_min::float late, order_state FROM vacuum_live_events WHERE taken AND outcome_at IS NOT NULL AND net_stop25 IS NOT NULL ORDER BY fired_at`)).rows;
const show = (nm, a, key) => { if (!a.length) { console.log(`   ${nm}: none`); return; } const p = a.map((r) => r[key]), w = p.filter((x) => x > 0), l = p.filter((x) => x <= 0), ci = a.length >= 8 ? dayBoot(a.map((r) => ({ ...r, d: r.d, pnl: r[key] })), (r) => r.pnl) : { lo: NaN, hi: NaN };
  console.log(`   ${nm.padEnd(34)} N ${String(a.length).padStart(3)} (${new Set(a.map((r) => r.d)).size} nights) win ${(100 * w.length / p.length).toFixed(0)}% avgW ${f2(mean(w))} avgL ${f2(mean(l))} mean ${f2(mean(p))} pts = $${f2(2 * mean(p))}/trade, 95% CI pts [${f2(ci.lo)}, ${f2(ci.hi)}], sum $${f2(2 * p.reduce((a, b) => a + b, 0))}`); };
for (const track of ['GBX', 'RTH']) { const t = rows.filter((r) => r.track === track), first = t.slice(0, 30), gated = t.filter((r) => r.f >= '2026-11-12 21:17:00');
  console.log(`\n=== ${track} taken with an outcome: ${t.length} (first read due at 30) ===`);
  for (const [k, lab] of [['s25', 'net_stop25 (25-pt stop)'], ['ns', 'net_nostop'], ['fwd', 'fwd30 (30-bar forward move)']]) { console.log(`${lab}:`); show('all taken', t, k); show('first 30 taken', first, k); show('since both gates (11-12 21:17)', gated, k); show('before the gates', t.filter((r) => r.f < '2026-11-12 21:17:00'), k); }
  console.log('by direction (net_stop25):'); for (const dr of [1, -1]) show(dr > 0 ? 'long' : 'short', t.filter((r) => r.direction === dr), 's25');
  console.log(`late_min median ${f2([...t.map((r) => r.late)].sort((a, b) => a - b)[Math.floor(t.length / 2)])}`); }
process.exit(0);
