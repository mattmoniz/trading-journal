// User question 2026-11-24: "if I take our trades that bleed money and give them a 20 pt target, would that improve a backtest sim balance over the year? turn losers into winners?"
// Descriptive check (one EXPLORE-style look on forward real rows; not a pre-registered test). Real ACTIVE+SHADOW primaries 2026-06-15..2026-11-23, basis exclusions as REAL_TRADE_FILTER,
// blind SIM_FORWARD_TEST streams excluded. Same simulator for every arm (scripts/lib/exitSim.mjs, used by the payoff-shape prereg): C = recorded stop / target / clock (control),
// T20 = same stop, 20-point target, same clock; T20S20 = 20-point target AND 20-point stop. $2/pt, $2 round trip, 1 MNQ.
import { query } from '../server/db.js';
import { MTM_CLAUSE } from './backtest_setup_status.mjs';
import { inferDirection } from '../server/config/setupTypes.js';
import { SIM_FORWARD_TEST } from '../server/services/setupEligibility.js';
import { logLook } from './lib/look_ledger.mjs';
import { loadBars, epochMin, lastLe } from './lib/swing10Features.mjs';
import { simExitFull } from './lib/exitSim.mjs';
const FIRST = '2026-06-15', LAST = '2026-11-23', f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a'), mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
console.log('look', await logLook({ family: 'target20_losing_setups_20261124', dataWindow: `ACTIVE+SHADOW ${FIRST}..${LAST}`, kind: 'FORWARD', tests: 0, label: 'descriptive: 20-pt target on losing setups vs recorded geometry (user question)', script: 'scripts/target20_losing_setups_20261124.mjs', ref: 'target20_losing_setups_20261124' }));
const BASIS = `${MTM_CLAUSE} AND ib_window_stale_basis IS NOT TRUE AND stale_entry_price_basis IS NOT TRUE AND late_fill_past_expiry_basis IS NOT TRUE AND bad_bars_basis IS NOT TRUE AND stale_levels_basis IS NOT TRUE`;
const blind = [...SIM_FORWARD_TEST.keys()];
const rows = (await query(`SELECT id, setup_type st, trade_date::text d, to_char(fired_at,'YYYY-MM-DD HH24:MI') f, to_char(expires_at,'YYYY-MM-DD HH24:MI') x, entry_zone_low::float e, stop_level::float s, t1_level::float t, actual_pnl::float pnl
  FROM active_setups WHERE is_cluster_primary AND origin_status IN ('ACTIVE','SHADOW') AND actual_pnl IS NOT NULL AND trade_date BETWEEN $1 AND $2 AND entry_zone_low IS NOT NULL AND stop_level IS NOT NULL AND t1_level IS NOT NULL AND expires_at IS NOT NULL
  AND NOT (setup_type = ANY($3::text[])) AND ${BASIS}`, [FIRST, LAST, blind])).rows
  .map((r) => { const dn = inferDirection(r.st); return { ...r, dir: dn === 'SHORT' ? -1 : dn === 'LONG' ? 1 : 0, sd: Math.abs(r.e - r.s), td: Math.abs(r.t - r.e) }; })
  .filter((r) => r.dir !== 0 && r.sd > 0 && r.sd < 500 && r.td > 0 && r.td < 800);
const D = await loadBars([FIRST, '2026-11-25']);
const sims = [];
for (const r of rows) { const i0 = lastLe(D.T, epochMin(r.f)) + 1, iEnd = lastLe(D.T, epochMin(r.x) - 1) + 1; if (!(iEnd > i0)) continue;
  const C = simExitFull(D, i0, iEnd, r.e, r.dir, { kind: 'FIXED', stop: r.sd, target: r.td }), T = simExitFull(D, i0, iEnd, r.e, r.dir, { kind: 'FIXED', stop: r.sd, target: 20 }), TS = simExitFull(D, i0, iEnd, r.e, r.dir, { kind: 'FIXED', stop: 20, target: 20 });
  if (C && T && TS) sims.push({ ...r, C: C.pnl, T20: T.pnl, T20S20: TS.pnl }); }
const agree = sims.filter((r) => Math.sign(r.C) === Math.sign(r.pnl)).length / sims.length;
console.log(`simulated ${sims.length} of ${rows.length} rows; control sign agreement with recorded ${(100 * agree).toFixed(0)}%; median recorded stop ${f2([...sims.map((r) => r.sd)].sort((a, b) => a - b)[Math.floor(sims.length / 2)])} pts, target ${f2([...sims.map((r) => r.td)].sort((a, b) => a - b)[Math.floor(sims.length / 2)])} pts`);
const by = new Map(); for (const r of sims) { if (!by.has(r.st)) by.set(r.st, []); by.get(r.st).push(r); }
const losing = [...by.entries()].filter(([, v]) => v.length >= 10 && v.reduce((x, y) => x + y.C, 0) < 0).map(([k]) => k);
const pool = sims.filter((r) => losing.includes(r.st));
const stat = (arr, k) => { const p = arr.map((r) => r[k]); const byD = new Map(); for (const r of arr) byD.set(r.d, (byD.get(r.d) || 0) + r[k]); let cum = 0, pk = 0, dd = 0; for (const [, v] of [...byD.entries()].sort()) { cum += v; pk = Math.max(pk, cum); dd = Math.min(dd, cum - pk); } return { n: p.length, sum: p.reduce((a, b) => a + b, 0), mean: mean(p), win: p.filter((x) => x > 0).length / p.length, dd }; };
for (const [lab, arr] of [['LOSING setups (sim control < 0, N>=10)', pool], ['ALL setups', sims]]) {
  console.log(`\n=== ${lab}: ${arr.length} trades, ${new Set(arr.map((r) => r.d)).size} days, ${new Set(arr.map((r) => r.st)).size} setup types`);
  for (const k of ['C', 'T20', 'T20S20']) { const s = stat(arr, k); console.log(`  ${k.padEnd(7)} balance ${s.sum.toFixed(0).padStart(8)}  per trade ${f2(s.mean).padStart(7)}  win ${(100 * s.win).toFixed(0)}%  worst drawdown ${s.dd.toFixed(0)}`); }
}
let flipT = 0, flipTS = 0; for (const st of losing) { const v = by.get(st); if (v.reduce((a, b) => a + b.T20, 0) > 0) flipT++; if (v.reduce((a, b) => a + b.T20S20, 0) > 0) flipTS++; }
console.log(`\nlosing setup types: ${losing.length}; turned positive with T20: ${flipT}; with T20S20: ${flipTS}`);
// day-block bootstrap of T20 minus C on the losing pool
const days = [...new Set(pool.map((r) => r.d))], S = new Map(); for (const r of pool) { const g = S.get(r.d) || { s: 0, n: 0 }; g.s += r.T20 - r.C; g.n++; S.set(r.d, g); }
const bs = []; for (let b = 0; b < 5000; b++) { let s = 0, n = 0; for (let i = 0; i < days.length; i++) { const g = S.get(days[Math.floor(Math.random() * days.length)]); s += g.s; n += g.n; } bs.push(s / n); } bs.sort((a, b) => a - b);
console.log(`T20 minus C per trade on losing pool: ${f2(mean(pool.map((r) => r.T20 - r.C)))}  95% day-block CI [${f2(bs[125])}, ${f2(bs[4875])}]`);
process.exit(0);
