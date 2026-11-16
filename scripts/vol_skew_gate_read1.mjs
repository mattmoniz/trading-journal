// Read 1 of docs/VOL_SKEW_GATE_PREREG_20261116.md: skip LONG fades when the RTH session so far is a downside-dominated range expansion (DOWN_VOL_EXP). Forward era only, one read, 2 counted cells, Holm 0.10.
// State at a fire in minute k uses 1-minute bars 0..k-1 of the session (start-stamped, strictly before the fire's minute); ranks are midranks against the previous <= 60 sessions at the same k (>= 20 needed). Winners included. Sealed window untouched.
// Usage: ulimit -v 6000000; node scripts/vol_skew_gate_read1.mjs   (do NOT cap virtual memory for scripts that use fetch; this one does not)
import { query } from '../server/db.js';
import { MTM_CLAUSE } from './backtest_setup_status.mjs';
import { inferDirection } from '../server/config/setupTypes.js';
import { isInsideNqRollWeek } from '../server/services/acdShared.js';
import { logLook } from './lib/look_ledger.mjs';
import { loadBars } from './lib/swing10Features.mjs';
import { midrank } from './lib/pushStateV1Std.mjs';
import { analyseGate } from './lib/gateStats.mjs';
import { dayBoot, mean } from './lib/payoffSim.mjs';
const FIRST = '2026-06-15', LAST = '2026-11-13', RE_CUT = 0.80, DS_UP = 2 / 3, DS_LO = 1 / 3, MIN_PRIOR = 20, MAX_PRIOR = 60, K_MIN = 30, f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a'), f0 = (n) => (Number.isFinite(n) ? n.toFixed(0) : 'n/a');
console.log('look logged:', await logLook({ family: 'vol_skew_gate_read1_20261116', dataWindow: `ACTIVE+SHADOW ${FIRST}..${LAST}; sealed window untouched`, kind: 'FORWARD', tests: 2, label: 'DOWN_VOL_EXP skip of LONG fades (value fade RTH; all directed long RTH fades)', script: 'scripts/vol_skew_gate_read1.mjs', prereg: 'docs/VOL_SKEW_GATE_PREREG_20261116.md' }));
// ---- per-session prefix arrays over the 1-minute RTH bars
const D = await loadBars([FIRST, '2026-11-14']), byDate = new Map();
for (let i = 0; i < D.T.length; i++) { if (D.MOD[i] < 570 || D.MOD[i] > 959) continue; const d = D.DATE[i]; if (d > LAST) continue; if (!byDate.has(d)) byDate.set(d, []); byDate.get(d)[D.MOD[i] - 570] = { o: D.O[i], h: D.H[i], l: D.L[i], c: D.C[i] }; }
const sessions = []; for (const d of [...byDate.keys()].sort()) { const b = byDate.get(d); if (b.filter(Boolean).length < 200 || isInsideNqRollWeek(d)) continue;
  const RE = new Float64Array(391).fill(NaN), DS = new Float64Array(391).fill(NaN); let hi = -Infinity, lo = Infinity, sq = 0, sd = 0, prevC = null, first = true;
  for (let k = 0; k <= 390; k++) { if (k > 0) { const x = b[k - 1]; if (x) { if (x.h > hi) hi = x.h; if (x.l < lo) lo = x.l; const r = Math.log(x.c / (first ? x.o : prevC)) * 100; first = false; prevC = x.c; sq += r * r; if (r < 0) sd += r * r; } } if (hi > -Infinity && k > 0) { RE[k] = hi - lo; DS[k] = sq > 0 ? sd / sq : NaN; } }
  sessions.push({ d, RE, DS }); }
console.log(`RTH sessions with bars ${sessions.length} (${sessions[0].d}..${sessions[sessions.length - 1].d}), roll weeks excluded`);
const sIdx = new Map(sessions.map((s, i) => [s.d, i]));
function stateAt(d, k) {   // -> { rel: 'DOWN'|'UP'|'NONE'|'NOSTATE', rer, dsr }
  const j = sIdx.get(d); if (j == null || k < K_MIN || k > 390) return { rel: 'NOSTATE' };
  const pri = sessions.slice(Math.max(0, j - MAX_PRIOR), j), re = [], ds = []; for (const s of pri) { if (Number.isFinite(s.RE[k])) re.push(s.RE[k]); if (Number.isFinite(s.DS[k])) ds.push(s.DS[k]); }
  const cur = sessions[j]; if (re.length < MIN_PRIOR || ds.length < MIN_PRIOR || !Number.isFinite(cur.RE[k]) || !Number.isFinite(cur.DS[k])) return { rel: 'NOSTATE' };
  const rer = midrank(cur.RE[k], re), dsr = midrank(cur.DS[k], ds); return { rel: rer > RE_CUT && dsr >= DS_UP ? 'DOWN' : (rer > RE_CUT && dsr <= DS_LO ? 'UP' : 'NONE'), rer, dsr }; }
// ---- fires
const BASIS = `${MTM_CLAUSE} AND ib_window_stale_basis IS NOT TRUE AND stale_entry_price_basis IS NOT TRUE AND late_fill_past_expiry_basis IS NOT TRUE AND bad_bars_basis IS NOT TRUE AND stale_levels_basis IS NOT TRUE`;
const fires = (await query(`SELECT id, setup_type st, COALESCE(bet_class, 'NULL') bc, trade_date::text d, to_char(fired_at, 'YYYY-MM-DD HH24:MI:SS') f, actual_pnl::float pnl FROM active_setups WHERE is_cluster_primary AND actual_pnl IS NOT NULL AND is_rth AND origin_status IN ('ACTIVE','SHADOW') AND trade_date >= $1 AND trade_date <= $2 AND NOT (fired_at::time >= '16:00' AND fired_at::time < '18:00') AND ${BASIS}`, [FIRST, LAST])).rows;
for (const r of fires) { const dn = inferDirection(r.st); r.dir = dn === 'SHORT' ? -1 : dn === 'LONG' ? 1 : 0; r.hr = +r.f.slice(11, 13); const k = +r.f.slice(11, 13) * 60 + +r.f.slice(14, 16) - 570; Object.assign(r, stateAt(r.d, k)); }
const valid = fires.filter((r) => r.rel !== 'NOSTATE'); console.log(`RTH fires ${fires.length}; with a state ${valid.length} (first state date ${valid.map((r) => r.d).sort()[0]}); DOWN ${valid.filter((r) => r.rel === 'DOWN').length}, UP ${valid.filter((r) => r.rel === 'UP').length}, NONE ${valid.filter((r) => r.rel === 'NONE').length}`);
const cells = [['VALUE_FADE LONG RTH (counted)', (r) => r.bc === 'VALUE_FADE' && r.dir > 0], ['all directed LONG RTH fades (counted)', (r) => ['VALUE_FADE', 'GLOBEX_LEVEL'].includes(r.bc) && r.dir > 0]], res = [];
for (const [name, fn] of cells) { const rows = valid.filter(fn); if (rows.length < 30) { console.log(`${name}: ${rows.length} usable fires, skipped`); continue; }
  const rs = rows.filter((r) => r.rel === 'DOWN' || r.rel === 'UP').map((r) => r.rer).sort((a, b) => a - b), c1 = rs[Math.floor(rs.length / 3)], c2 = rs[Math.floor(2 * rs.length / 3)];
  res.push({ name, ...analyseGate(rows, { flag: (r) => r.rel === 'DOWN', arm2: (r) => r.rel === 'UP', strata: (r) => (r.rel === 'DOWN' || r.rel === 'UP' ? `${r.rer < c1 ? 0 : r.rer < c2 ? 1 : 2}|${r.hr}` : null) }) }); }
const ord = [...res].sort((a, b) => a.p1 - b.p1); let run = 0; ord.forEach((r, k) => { run = Math.max(run, Math.min(1, r.p1 * (ord.length - k))); r.holm = run; });
console.log(`\nREAD 1 ${FIRST}..${LAST}. Dollars per trade, 1 MNQ, net. dEV_port > 0 = skipping LONG fades flagged DOWN_VOL_EXP would have ADDED dollars per trade across all the cell's fires.`);
for (const r of res) { const pass = r.holm < 0.10 && r.lo10 > 0 && r.gv > 0 && r.plo10 > 0 && r.minWithout > 0;
  console.log(`\n${r.name}: usable fires ${r.N} on ${r.nDays} dates; flagged DOWN ${r.nA} (${(100 * r.nA / r.N).toFixed(1)}%), UP-mirror ${r.nW}\n   base mean ${f2(r.base)} | mean pnl flagged ${f2(r.mA)} (GVBT ${f2(r.gv)}) | mean pnl UP-mirror ${f2(r.mW)}\n   dEV_port ${f2(r.dEV)}  SE ${f2(r.se)}  one-sided 10th pct ${f2(r.lo10)} (90% CI ${f2(r.lo05)}..${f2(r.hi95)})  clustered t ${f2(r.t)}  wild-cluster p ${r.p1.toFixed(4)}  Holm ${r.holm.toFixed(3)}\n   removed by the skip: winners $${f0(r.wRem)} / losers $${f0(r.lRem)}; top-decile winners removed ${r.topRem} of ${r.topN}\n   placebo (RE tercile x hour) mean pnl UP minus DOWN ${f2(r.pobs)}, one-sided 10th pct ${f2(r.plo10)}\n   without the most influential date (${r.worstDate}) dEV_port ${f2(r.minWithout)} | first half ${f2(r.h1)}, second half ${f2(r.h2)} (diagnostic)\n   MDE (80% power, one-sided 0.10) about ${f2(r.mde)} dollars per trade\n   VERDICT: ${pass ? 'PASS (carries to Read 2)' : 'NOT SHOWN (conditions failed: ' + [r.holm >= 0.10 && 'Holm', !(r.lo10 > 0) && 'CI', !(r.gv > 0) && 'GVBT', !(r.plo10 > 0) && 'placebo', !(r.minWithout > 0) && 'influence'].filter(Boolean).join(', ') + ')'}`); }
console.log('\n=== reported, uncounted: mean pnl by state and direction (fires with a state) ===');
for (const [nm, fn] of [['LONG value+level fades', (r) => ['VALUE_FADE', 'GLOBEX_LEVEL'].includes(r.bc) && r.dir > 0], ['SHORT value+level fades', (r) => ['VALUE_FADE', 'GLOBEX_LEVEL'].includes(r.bc) && r.dir < 0]]) for (const st of ['DOWN', 'UP', 'NONE']) { const a = valid.filter((r) => fn(r) && r.rel === st); if (!a.length) { console.log(`   ${nm} ${st}: none`); continue; } const ci = a.length >= 8 ? dayBoot(a, (r) => r.pnl) : { lo: NaN, hi: NaN }; console.log(`   ${nm.padEnd(24)} ${st.padEnd(5)} N ${String(a.length).padStart(4)} (${new Set(a.map((r) => r.d)).size} d) mean ${f2(mean(a.map((r) => r.pnl)))} [${f2(ci.lo)}, ${f2(ci.hi)}]`); }
process.exit(0);
