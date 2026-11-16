// Dealer 'options wall' kill test on the 100-point FUTURES grid: docs/DEALER_WALL_GRID_PREREG_20261116.md (look 354). EXPLORE only (2023-01-03..2025-05-16); the sealed window is never read.
// Usage: ulimit -v 6000000; node scripts/dealer_wall_grid.mjs [forward]   (forward = the frozen-definition replication on 2026-06-15 onward, prereg A1)
import { query } from '../server/db.js';
import { isInsideNqRollWeek } from '../server/services/acdShared.js';
const FWD = process.argv[2] === 'forward', FROM = FWD ? '2026-06-15' : '2023-01-03', TO = FWD ? '2026-11-17' : '2025-05-17', SPACING = 100, PHASES = { grid: [0], placebo: [37, 63] }, TOL_F = 0.20, REARM_F = 0.60, H = 15, BREACH_BARS = 5, S_DAYS = 20, HIST = 60, MIN_PRIOR = 15, BOOT = 3000;
const LEVELS_RTH = ['PD_HIGH', 'PD_LOW', 'PD_VAH', 'PD_VAL', 'PW_HIGH', 'PW_LOW', 'ONH', 'ONL'], LEVELS_GBX = ['PD_HIGH', 'PD_LOW', 'PD_VAH', 'PD_VAL', 'PW_HIGH', 'PW_LOW'];
const epochMin = (s) => Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10), +s.slice(11, 13), +s.slice(14, 16)) / 60000;
const mean = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : NaN), med = (a) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.floor(s.length / 2)] : NaN; }, f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a');
let seed = 7777; const rnd = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; };
const nextDay = (d) => new Date(Date.parse(d + 'T00:00:00Z') + 86400000).toISOString().slice(0, 10);
// ---- bars (month chunks, both bounds, cv-009 / hr-028)
const B = { T: [], O: [], H: [], L: [], C: [], V: [], A: [], Bd: [], D: [], M: [], K: [], S: [] };
for (let cur = new Date(FROM + 'T00:00:00Z'); cur < new Date(TO + 'T00:00:00Z');) {
  const nx = new Date(Math.min(Date.parse(TO + 'T00:00:00Z'), cur.getTime() + 31 * 86400000)), lo = cur.toISOString().slice(0, 10), hi = nx.toISOString().slice(0, 10);
  for (const r of (await query(`SELECT to_char(ts, 'YYYY-MM-DD HH24:MI:SS') t, open::float o, high::float h, low::float l, close::float c, COALESCE(volume, 0)::float v, COALESCE(ask_volume, 0)::float a, COALESCE(bid_volume, 0)::float b FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= $1::date AND ts < $2::date ORDER BY ts`, [lo, hi])).rows) {
    const m = +r.t.slice(11, 13) * 60 + +r.t.slice(14, 16), d = r.t.slice(0, 10), sess = m >= 570 && m < 960 ? 'RTH' : (m >= 1080 || m < 570 ? 'GBX' : null);
    B.T.push(epochMin(r.t)); B.O.push(r.o); B.H.push(r.h); B.L.push(r.l); B.C.push(r.c); B.V.push(r.v); B.A.push(r.a); B.Bd.push(r.b); B.D.push(d); B.M.push(m); B.K.push(m >= 1080 ? nextDay(d) : d); B.S.push(sess); }
  cur = nx; }
console.log(`bars ${B.T.length}`);
// ---- S per session: median 15-minute high-low range over the previous S_DAYS sessions of the same type
const bucket = new Map();   // key `${sess}|${trade date}` -> array of 15-min ranges
{ let cur = null; for (let i = 0; i < B.T.length; i++) { if (!B.S[i]) continue; const k = `${B.S[i]}|${B.K[i]}`, bk = `${k}|${Math.floor(B.M[i] / 15)}`; if (!cur || cur.bk !== bk) { cur = { bk, k, h: B.H[i], l: B.L[i] }; if (!bucket.has(k)) bucket.set(k, []); bucket.get(k).push(cur); } else { cur.h = Math.max(cur.h, B.H[i]); cur.l = Math.min(cur.l, B.L[i]); } } }
const sessDays = (s) => [...bucket.keys()].filter((k) => k.startsWith(s + '|')).map((k) => k.slice(s.length + 1)).sort();
const SCALE = new Map(); for (const s of ['RTH', 'GBX']) { const ds = sessDays(s); ds.forEach((d, j) => { if (j < S_DAYS) return; const pool = []; for (const p of ds.slice(j - S_DAYS, j)) for (const b of bucket.get(`${s}|${p}`)) pool.push(b.h - b.l); SCALE.set(`${s}|${d}`, med(pool)); }); }
// ---- rolling same-clock-minute ranks (previous <= HIST trade dates, strictly earlier)
const store = new Map();   // `${sess}|${mod}|vpp` / deff -> [{k, v}]
const rankOf = (key, k, v) => { const arr = store.get(key); if (!arr) return null; const prior = []; for (let i = arr.length - 1; i >= 0 && prior.length < HIST; i--) if (arr[i].k < k) prior.push(arr[i].v); return prior.length < MIN_PRIOR ? null : prior.filter((x) => x < v).length / prior.length; };
// ---- level_prices (static levels known before the session)
const lv = new Map(); for (const r of (await query(`SELECT trade_date::text d, level_name n, price::float p FROM level_prices WHERE trade_date BETWEEN $1::date AND $2::date AND level_name = ANY($3)`, [FROM, TO, LEVELS_RTH])).rows) { if (!lv.has(r.d)) lv.set(r.d, {}); lv.get(r.d)[r.n] = r.p; }
const rollCache = new Map(), inRoll = (d) => { if (!rollCache.has(d)) rollCache.set(d, isInsideNqRollWeek(d)); return rollCache.get(d); };
// fill the rank store with every bar's features in time order; rankOf only ever reads STRICTLY EARLIER trade dates (k < key), so this cannot leak
for (let i = 0; i < B.T.length; i++) { const sess = B.S[i]; if (!sess) continue; const rg = Math.max(B.H[i] - B.L[i], 0.25); for (const [nm, v] of [['vpp', B.V[i] / rg], ['deff', Math.abs(B.A[i] - B.Bd[i]) / rg]]) { const kk = `${sess}|${B.M[i]}|${nm}`; if (!store.has(kk)) store.set(kk, []); store.get(kk).push({ k: B.K[i], v }); } }
// ---- episodes
const eps = [];   // {grp, sess, d (trade key), out, abs, breachOut, nearLevel, roll}
for (const [grp, phases] of Object.entries(PHASES)) for (const phi of phases) {
  const armed = new Map(), disarmed = new Map();   // line k -> true
  for (let i = 1; i + H < B.T.length; i++) {
    const sess = B.S[i]; if (!sess) continue; const key = B.K[i], S = SCALE.get(`${sess}|${key}`); if (!S) continue; const tol = TOL_F * S, rearm = REARM_F * S;
    // re-arm lines that price has left
    for (const k of [...disarmed.keys()]) if (Math.abs(B.C[i] - (phi + k * SPACING)) > rearm) disarmed.delete(k);
    const kLo = Math.ceil((B.L[i] - tol - phi) / SPACING), kHi = Math.floor((B.H[i] + tol - phi) / SPACING);
    for (let k = kLo; k <= kHi; k++) {
      if (disarmed.has(k)) continue; disarmed.set(k, true);
      const L = phi + k * SPACING, side = Math.sign(B.C[i - 1] - L); if (side === 0 || B.T[i + H] - B.T[i] > H + 3 || inRoll(B.D[i])) continue;
      const lvl = lv.get(key) || {}, names = sess === 'RTH' ? LEVELS_RTH : LEVELS_GBX, near = names.some((n) => Number.isFinite(lvl[n]) && Math.abs(lvl[n] - L) <= tol);
      const vpp = B.V[i] / Math.max(B.H[i] - B.L[i], 0.25), deff = Math.abs(B.A[i] - B.Bd[i]) / Math.max(B.H[i] - B.L[i], 0.25), rv = rankOf(`${sess}|${B.M[i]}|vpp`, key, vpp), rd = rankOf(`${sess}|${B.M[i]}|deff`, key, deff);
      let breachOut = null; for (let j = 1; j <= BREACH_BARS && i + j + H < B.T.length; j++) { if (side * (B.C[i + j] - L) < -tol) { if (B.T[i + j + H] - B.T[i + j] <= H + 3) breachOut = -side * (B.C[i + j + H] - B.C[i + j]) / S; break; } }   // far-side close beyond tol: continuation in the breach direction
      eps.push({ grp, sess, d: key, ph: phi, exact: B.L[i] <= L && B.H[i] >= L, out: side * (B.C[i + H] - B.C[i]) / S, absb: rv != null && rd != null && rv > 2 / 3 && rd > 2 / 3, breachOut, near, S, roll: false, i }); }
  }
}
// ---- analysis: grid minus placebo, day-blocked bootstrap of whole trade-date keys
console.log(`episodes ${eps.length} (grid ${eps.filter((e) => e.grp === 'grid').length}, placebo ${eps.filter((e) => e.grp === 'placebo').length}); excluded near a level_prices level in the primary: ${eps.filter((e) => e.near).length}`);
function diff(rows, valFn) { const g = rows.filter((r) => r.grp === 'grid').map(valFn).filter(Number.isFinite), p = rows.filter((r) => r.grp === 'placebo').map(valFn).filter(Number.isFinite); return { d: mean(g) - mean(p), ng: g.length, np: p.length }; }
function boot(rows, valFn) {
  const by = new Map(); for (const r of rows) { if (!by.has(r.d)) by.set(r.d, []); by.get(r.d).push(r); } const days = [...by.values()], xs = [];
  for (let i = 0; i < BOOT; i++) { const s = []; for (let k = 0; k < days.length; k++) s.push(...days[Math.floor(rnd() * days.length)]); const x = diff(s, valFn).d; if (Number.isFinite(x)) xs.push(x); }
  xs.sort((a, b) => a - b); const le = xs.filter((x) => x <= 0).length, ge = xs.filter((x) => x >= 0).length;
  return { lo: xs[Math.floor(xs.length * 0.025)], hi: xs[Math.floor(xs.length * 0.975)], p: Math.min(1, 2 * (Math.min(le, ge) + 1) / (xs.length + 1)), days: days.length };
}
// influence of each trade-date key on the grid-minus-placebo effect (leave-one-day-out): used to drop the most influential days and report the effect that is RETAINED (v1's top-5 'share' was wrong)
function influence(rows, valFn) { const full = diff(rows, valFn).d, days = [...new Set(rows.map((r) => r.d))], by = new Map(); for (const r of rows) { if (!by.has(r.d)) by.set(r.d, []); by.get(r.d).push(r); }
  const infl = days.map((d) => [d, full - diff(rows.filter((r) => r.d !== d), valFn).d]); return { full, infl: infl.sort((p, q) => (Math.sign(full) * q[1]) - (Math.sign(full) * p[1])) }; }
const retained = (rows, valFn, k) => { const { full, infl } = influence(rows, valFn), drop = new Set(infl.slice(0, k).map((c) => c[0])); return { r: full ? diff(rows.filter((r) => !drop.has(r.d)), valFn).d / full : NaN, dropped: drop }; };
const TESTS = [
  ['T1 RTH mean outcome', (e) => e.sess === 'RTH' && !e.near, (e) => e.out], ['T2 RTH absorbing contacts', (e) => e.sess === 'RTH' && !e.near && e.absb, (e) => e.out],
  ['T3 RTH breach continuation', (e) => e.sess === 'RTH' && !e.near && e.breachOut != null, (e) => e.breachOut], ['T4 Globex mean outcome', (e) => e.sess === 'GBX' && !e.near, (e) => e.out]];
const res = [];
for (const [name, sel, val] of TESTS) {
  const rows = eps.filter(sel), x = diff(rows, val), b = boot(rows, val), S = med(rows.map((r) => r.S)), dates = [...new Set(rows.map((r) => r.d))].sort(), half = dates[Math.floor(dates.length / 2)];
  const h1 = diff(rows.filter((r) => r.d < half), val).d, h2 = diff(rows.filter((r) => r.d >= half), val).d, r5 = retained(rows, val, 5), r10 = retained(rows, val, 10), d10 = x.d * r10.r;
  const top5 = 1 - r5.r;   // share of the effect that sits in the 5 most influential days
  console.log(`\n${name}: grid ${x.ng} vs placebo ${x.np} contacts, ${b.days} days, median S ${f2(S)} pts`);
  console.log(`  grid minus placebo ${f2(x.d)} S (= ${f2(x.d * S)} pts)  day-block CI [${f2(b.lo)}, ${f2(b.hi)}] S  p ${b.p.toFixed(4)}   halves ${f2(h1)} / ${f2(h2)}   without the 10 most influential dates ${f2(d10)}   effect retained without the 5 most influential days ${f2(r5.r)}   CI half-width ${f2((b.hi - b.lo) / 2)} S`);
  res.push({ name, x, b, h1, h2, d10, top5, S });
}
const ord = res.map((r, i) => ({ i, p: r.b.p })).sort((a, b) => a.p - b.p), holm = new Map(); let run = 0; ord.forEach((o, k) => { run = Math.max(run, Math.min(1, o.p * (4 - k))); holm.set(o.i, run); });   // step-down with monotonicity
console.log('\n=== VERDICT (Holm over 4) ===');
res.forEach((r, i) => { const hp = holm.get(i), pass = hp < 0.05 && r.b.lo > 0 === (r.x.d > 0) && (r.b.lo > 0 || r.b.hi < 0) && Math.sign(r.h1) === Math.sign(r.h2) && Math.sign(r.d10) === Math.sign(r.x.d) && r.top5 <= 0.5 && Math.abs(r.x.d * r.S) >= 1.5, nullInformative = r.b.lo <= 0 && r.b.hi >= 0 && (r.b.hi - r.b.lo) / 2 <= 0.05;
  console.log(`${r.name}: Holm p ${hp.toFixed(4)}  => ${pass ? 'PASS' : nullInformative ? 'INFORMATIVE NULL' : 'NOT SHOWN (uninformative or failed a condition)'}`); });
// UNCOUNTED sensitivity (Hydrogen High check, added after seeing the results): contacts whose bar really crosses the line (zero tolerance), because tol = 0.20 S widens in volatile periods
console.log('\nUNCOUNTED sensitivity: exact line-crossing contacts only (the bar range contains the line)');
for (const [name, sel, val] of TESTS.filter((t) => ['T1', 'T2', 'T4'].some((k) => t[0].startsWith(k)))) { const rows = eps.filter((e) => sel(e) && e.exact), x = diff(rows, val), b = boot(rows, val), S = med(rows.map((r) => r.S)); console.log(`  ${name}: grid ${x.ng} vs placebo ${x.np}, grid minus placebo ${f2(x.d)} S (= ${f2(x.d * S)} pts) CI [${f2(b.lo)}, ${f2(b.hi)}] S`); }
// diagnostic (uncounted): effect size in roll-adjacent weeks is not testable here (roll weeks are excluded); printed for completeness
console.log('\n(uncounted diagnostic: the roll-week vs other-weeks split is not possible because roll weeks are excluded from the primary by the prereg)');
process.exit(0);
