// Intraday trailing-drawdown PASS RACE for the exit geometries (Hydrogen High item #2, 2026-11-16; docs/PAYOFF_SHAPE_EXITS_PREREG_20261116.md "deferred second stage"). DESCRIPTIVE (0 counted tests), forward rows 2026-06-15..2026-11-13, 1 MNQ.
// Rules as the user stated them (memory reference_prop_account_rules_20261102; an evaluation the user MAY buy later, they have none now): start 0, PASS at +3,000, floor = best END-OF-DAY balance - 2,000, FIXED during the day, any intraday touch (open P&L included) is a BUST, one position at a time.
// Each exit arm is simulated bar by bar (scripts/lib/exitSim.mjs simExitFull: exit bar and worst open P&L), fires are taken first come, one position at a time; attempts are then drawn by resampling whole TRADING DAYS (day-block bootstrap, 20,000 attempts, up to 300 days).
// k is the value frozen in run 2 (0.2184 value fade RTH, 0.5187 Globex-level); NOT re-matched. Recorded streams (PW_POC, IB_HIGH, CAM_S1) use actual_pnl and mae_points as stored. Usage: node scripts/pass_race_exits.mjs
import { query } from '../server/db.js';
import { MTM_CLAUSE } from './backtest_setup_status.mjs';
import { inferDirection } from '../server/config/setupTypes.js';
import { logLook } from './lib/look_ledger.mjs';
import { loadBars, epochMin, lastLe } from './lib/swing10Features.mjs';
import { simExitFull } from './lib/exitSim.mjs';
import { rnd } from './lib/payoffSim.mjs';
const FIRST = '2026-06-15', LAST = '2026-11-13', ATT = 20000, MAXD = 300, TARGET = 3000, TRAIL = 2000, f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a'), pc = (n) => (100 * n).toFixed(1) + '%';
const K = { 'VALUE_FADE': 32 / 146.5, 'GLOBEX_LEVEL': 45 / 86.75 };
console.log('look logged:', await logLook({ family: 'pass_race_exits_20261116', dataWindow: `ACTIVE+SHADOW ${FIRST}..${LAST}; sealed window untouched`, kind: 'FORWARD', tests: 0, label: 'Intraday trailing-drawdown pass race for the exit arms and recorded candidates (descriptive)', script: 'scripts/pass_race_exits.mjs', prereg: 'docs/PAYOFF_SHAPE_EXITS_PREREG_20261116.md (deferred second stage)' }));
const BASIS = `${MTM_CLAUSE} AND ib_window_stale_basis IS NOT TRUE AND stale_entry_price_basis IS NOT TRUE AND late_fill_past_expiry_basis IS NOT TRUE AND bad_bars_basis IS NOT TRUE AND stale_levels_basis IS NOT TRUE`;
const nextDay = (d) => { const t = new Date(d + 'T00:00:00Z'); t.setUTCDate(t.getUTCDate() + 1); return t.toISOString().slice(0, 10); };
const D = await loadBars([FIRST, nextDay(LAST)]);
const volOf = (fireMin) => { const hi = lastLe(D.T, fireMin - 1), lo = lastLe(D.T, fireMin - 61) + 1; if (hi < lo || hi - lo + 1 < 30) return null; let mx = -Infinity, mn = Infinity; for (let j = lo; j <= hi; j++) { if (D.H[j] > mx) mx = D.H[j]; if (D.L[j] < mn) mn = D.L[j]; } return mx - mn; };
const rows = (await query(`SELECT id, setup_type st, COALESCE(bet_class, 'NULL') bc, is_rth, trade_date::text d, to_char(fired_at, 'YYYY-MM-DD HH24:MI') f, to_char(expires_at, 'YYYY-MM-DD HH24:MI') x, entry_zone_low::float e, stop_level::float s, t1_level::float t FROM active_setups WHERE is_cluster_primary AND actual_pnl IS NOT NULL AND origin_status IN ('ACTIVE','SHADOW') AND trade_date >= $1 AND trade_date <= $2 AND entry_zone_low IS NOT NULL AND stop_level IS NOT NULL AND t1_level IS NOT NULL AND expires_at IS NOT NULL AND setup_type NOT LIKE 'VACUUM_EXP%' AND NOT (fired_at::time >= '16:00' AND fired_at::time < '18:00') AND ${BASIS}`, [FIRST, LAST])).rows
  .map((r) => { const dn = inferDirection(r.st); return { ...r, dir: dn === 'SHORT' ? -1 : dn === 'LONG' ? 1 : 0, sd: Math.abs(r.e - r.s), td: Math.abs(r.t - r.e) }; }).filter((r) => r.dir !== 0 && r.sd > 0 && r.sd < 500 && r.td > 0 && r.td < 800);
const dates = [...new Set(D.DATE.filter((d) => d >= FIRST && d <= LAST))].sort(); const universe = [...new Set(rows.map((r) => r.d))].concat([]).length ? dates : dates;
// ---- per-arm trade lists: fires taken first come, one position at a time
function stream(fires, simFn) {   // fires sorted by fire minute; simFn(fire) -> { pnl, idx, mae } or null
  const days = new Map(); let busyUntil = -1;
  for (const r of fires) { const fm = epochMin(r.f); if (fm <= busyUntil) continue; const s = simFn(r, fm); if (!s) continue; busyUntil = D.T[s.idx]; if (!days.has(r.d)) days.set(r.d, []); days.get(r.d).push({ pnl: s.pnl, mae: s.mae }); }
  return days;
}
const sim = (arm, kk) => (r, fm) => { const i0 = lastLe(D.T, fm) + 1, iEnd = lastLe(D.T, epochMin(r.x) - 1) + 1, v = volOf(fm); if (arm === 'C') return simExitFull(D, i0, iEnd, r.e, r.dir, { kind: 'FIXED', stop: r.sd, target: r.td }); if (v == null || !(v > 0)) return null; const R = kk * v;
  return arm === 'V2' ? simExitFull(D, i0, iEnd, r.e, r.dir, { kind: 'FIXED', stop: R, target: 2 * R }) : arm === 'V3' ? simExitFull(D, i0, iEnd, r.e, r.dir, { kind: 'FIXED', stop: R, target: 3 * R }) : simExitFull(D, i0, iEnd, r.e, r.dir, { kind: 'RUNNER', R }); };
function capDays(days, n) { if (!n) return days; const o = new Map(); for (const [d, ts] of days) { const kept = []; let losers = 0; for (const t of ts) { kept.push(t); if (t.pnl < 0 && ++losers >= n) break; } o.set(d, kept); } return o; }
function race(days) {
  let pass = 0, bust = 0, und = 0; const dd = []; let trades = 0, sum = 0; for (const ts of days.values()) for (const t of ts) { trades++; sum += t.pnl; }
  for (let a = 0; a < ATT; a++) { let bal = 0, best = 0, floor = -TRAIL, res = null, n = 0;
    while (!res && n < MAXD) { n++; const ts = days.get(dates[Math.floor(rnd() * dates.length)]) || [];
      for (const t of ts) { if (bal + t.mae < floor || bal + t.pnl < floor) { res = 'B'; break; } bal += t.pnl; if (bal >= TARGET) { res = 'P'; break; } }
      if (!res) { best = Math.max(best, bal); floor = best - TRAIL; } }
    if (res === 'P') { pass++; dd.push(n); } else if (res === 'B') { bust++; dd.push(n); } else und++; }
  dd.sort((x, y) => x - y); return { trades, ev: trades ? sum / trades : NaN, pass: pass / ATT, bust: bust / ATT, und: und / ATT, med: dd.length ? dd[Math.floor(dd.length / 2)] : NaN };
}
const byTime = (a) => [...a].sort((x, y) => (x.f < y.f ? -1 : x.f > y.f ? 1 : x.id - y.id));
const cells = { 'VALUE_FADE RTH': byTime(rows.filter((r) => r.bc === 'VALUE_FADE' && r.is_rth)), 'GLOBEX_LEVEL Globex': byTime(rows.filter((r) => r.bc === 'GLOBEX_LEVEL' && !r.is_rth)) };
cells['BOTH (one position at a time)'] = byTime([...cells['VALUE_FADE RTH'], ...cells['GLOBEX_LEVEL Globex']]);
console.log(`days in the universe ${dates.length}; PASS +${TARGET} before the floor (best end-of-day balance - ${TRAIL}) is touched intraday, 1 MNQ, one position at a time\n`);
const print = (nm, r) => console.log(`   ${nm.padEnd(26)} trades ${String(r.trades).padStart(5)}  EV/trade ${f2(r.ev).padStart(7)}  P(pass) ${pc(r.pass).padStart(6)}  P(bust) ${pc(r.bust).padStart(6)}  undecided in ${MAXD} days ${pc(r.und).padStart(6)}  median days to resolve ${r.med}`);
for (const [name, fires] of Object.entries(cells)) { console.log(`=== ${name} (${fires.length} fires) ===`);
  for (const arm of ['C', 'V2', 'V3', 'VR']) { const mixed = name.startsWith('BOTH'); const days = mixed ? (() => { const m = new Map(); let busyUntil = -1; for (const r of fires) { const fm = epochMin(r.f); if (fm <= busyUntil) continue; const s = sim(arm, K[r.bc])(r, fm); if (!s) continue; busyUntil = D.T[s.idx]; if (!m.has(r.d)) m.set(r.d, []); m.get(r.d).push({ pnl: s.pnl, mae: s.mae }); } return m; })() : stream(fires, sim(arm, K[fires[0].bc]));
    print(arm, race(days)); if (arm === 'C' || arm === 'V2') for (const cap of [1, 2, 3]) print(`${arm} + day stop after ${cap} loser${cap > 1 ? 's' : ''}`, race(capDays(days, cap))); } }
// ---- recorded candidate streams (actual_pnl and mae_points as stored)
console.log('\n=== recorded candidate streams (forward real rows, recorded exits, SHADOW rows included) ===');
for (const st of ['PW_POC_FADE_SHORT_OVERNIGHT', 'IB_HIGH_FADE_SHORT', 'CAM_S1_FADE_LONG']) {
  const rr = (await query(`SELECT id, trade_date::text d, to_char(fired_at, 'YYYY-MM-DD HH24:MI') f, to_char(COALESCE(resolved_at, expires_at), 'YYYY-MM-DD HH24:MI') x, actual_pnl::float pnl, COALESCE(mae_points, 0)::float mae FROM active_setups WHERE setup_type = $1 AND is_cluster_primary AND actual_pnl IS NOT NULL AND origin_status IN ('ACTIVE','SHADOW') AND trade_date >= $2 AND trade_date <= $3 AND ${BASIS} ORDER BY fired_at, id`, [st, FIRST, LAST])).rows;
  const days = new Map(); let busy = '0'; let n = 0; for (const r of rr) { if (r.f <= busy) continue; busy = r.x; n++; if (!days.has(r.d)) days.set(r.d, []); days.get(r.d).push({ pnl: r.pnl, mae: -Math.abs(r.mae) * 2 }); }
  print(`${st} (N ${rr.length}, ${new Set(rr.map((r) => r.d)).size} days)`, race(days)); }
process.exit(0);
