// Swing10 tight-wall fade filter by regime: docs/SWING10_REGIME_PREREG_20261115.md (look 347). Sealed window 2025-05-17..2026-06-14 is never read.
// V2 (2026-11-15, after the Hydrogen High review of v1, kept at scratch/swing10_regime_v1_20261115.mjs): trailing volume is 60 MINUTES (time based, not 60 bars); a 15-minute bar is finalised when the next bucket starts
// (a missing last minute no longer drops it); swing lines, ATR state reset inside NQ roll weeks; the 21-bar pivot window counts bars like Sierra (no minute-contiguity test); rows without a regime rank are dropped.
// Usage: ulimit -v 6000000; node scripts/swing10_regime.mjs
import { query } from '../server/db.js';
import { MTM_CLAUSE } from './backtest_setup_status.mjs';
import { isInsideNqRollWeek } from '../server/services/acdShared.js';
const NORM = process.env.SWING_NORM || '1m', LEN = Number(process.env.SWING_LEN || 10), ATR_N = 14, HIST_DAYS = 60, MIN_PRIOR_DAYS = 15, MIN_PRIOR_FIRES = 50;
const PERIODS = [
  { name: 'FORWARD-ERA', bars: ['2026-06-15', '2026-11-15'], fires: ['2026-07-09', '2026-11-14'], origins: `('ACTIVE','SHADOW')` },
  { name: 'EXPLORE-BACKFILL', bars: ['2023-09-01', '2025-05-17'], fires: ['2023-11-16', '2025-05-16'], origins: `('BACKFILL')` },
];
const BASIS = `${MTM_CLAUSE} AND ib_window_stale_basis IS NOT TRUE AND stale_entry_price_basis IS NOT TRUE AND late_fill_past_expiry_basis IS NOT TRUE AND bad_bars_basis IS NOT TRUE AND stale_levels_basis IS NOT TRUE`;
const epochMin = (s) => Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10), +s.slice(11, 13), +s.slice(14, 16)) / 60000;
const med = (a) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.floor(s.length / 2)] : NaN; };
const mean = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : NaN), f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a');
let seed = 4242; const rnd = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; };
async function loadBars([a, b]) {   // month chunks, both bounds on every query (cv-009, hr-028)
  const D = { T: [], O: [], H: [], L: [], C: [], V: [], DATE: [], MOD: [] }; let cur = new Date(a + 'T00:00:00Z'); const end = new Date(b + 'T00:00:00Z');
  while (cur < end) { const nx = new Date(Math.min(end.getTime(), cur.getTime() + 31 * 86400000)), lo = cur.toISOString().slice(0, 10), hi = nx.toISOString().slice(0, 10);
    for (const r of (await query(`SELECT to_char(ts, 'YYYY-MM-DD HH24:MI:SS') t, open::float o, high::float h, low::float l, close::float c, COALESCE(volume, 0)::float v FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= $1::date AND ts < $2::date ORDER BY ts`, [lo, hi])).rows) {
      D.T.push(epochMin(r.t)); D.O.push(r.o); D.H.push(r.h); D.L.push(r.l); D.C.push(r.c); D.V.push(r.v); D.DATE.push(r.t.slice(0, 10)); D.MOD.push(+r.t.slice(11, 13) * 60 + +r.t.slice(14, 16)); }
    cur = nx; }
  return D;
}
const lastLe = (T, x) => { let lo = 0, hi = T.length - 1, ans = -1; while (lo <= hi) { const m = (lo + hi) >> 1; if (T[m] <= x) { ans = m; lo = m + 1; } else hi = m - 1; } return ans; };
// rank of v among the same-clock-minute values of the previous <= HIST_DAYS dates (strictly earlier dates); null when fewer than MIN_PRIOR_DAYS
function rankVs(store, mod, date, v) { const arr = store.get(mod); if (!arr) return null; const prior = []; for (let i = arr.length - 1; i >= 0 && prior.length < HIST_DAYS; i--) if (arr[i].d < date) prior.push(arr[i].v); if (prior.length < MIN_PRIOR_DAYS) return null; return prior.filter((x) => x < v).length / prior.length; }
const terc = (r) => (r == null ? null : r < 1 / 3 ? 'low' : r < 2 / 3 ? 'mid' : 'high');
// ATR(14) over completed time buckets of `size` minutes; a bucket is finalised when the next one starts (a missing last minute cannot drop it).
function mkBucket(size) {
  let b = null, atr = 0, n = 0, prev = null;
  return { feed(D, i) { const bk = Math.floor(D.MOD[i] / size);
      if (b && (b.date !== D.DATE[i] || b.bk !== bk)) { const tr = prev == null ? b.h - b.l : Math.max(b.h - b.l, Math.abs(b.h - prev), Math.abs(b.l - prev)); atr = n < ATR_N ? (atr * n + tr) / (n + 1) : (atr * (ATR_N - 1) + tr) / ATR_N; n++; prev = b.c; b = null; }
      if (!b) b = { date: D.DATE[i], bk, h: D.H[i], l: D.L[i], c: D.C[i] }; else { b.h = Math.max(b.h, D.H[i]); b.l = Math.min(b.l, D.L[i]); b.c = D.C[i]; } },
    reset() { b = null; prev = null; }, get atr() { return atr; }, get n() { return n; } };
}
// One streaming pass over the bars: swing10 active sets, 1-min ATR, 15-min ATR, trailing-60 volume. Features for each fire are read at its last completed bar c = last bar with ts <= floor(fired) - 1 minute (cv-118).
function features(D, fires) {
  const byC = new Map(); for (const f of fires) { const c = lastLe(D.T, epochMin(f.fired_at) - 1); if (c < 60) continue; if (!byC.has(c)) byC.set(c, []); byC.get(c).push(f); }
  const hi = [], lo = [];   // active unbroken swing prices
  let atr1 = 0, prevC = null, vSum = 0, vj = 0; const k10 = mkBucket(10), k15 = mkBucket(15); const rollCache = new Map(), inRoll = (d) => { if (!rollCache.has(d)) rollCache.set(d, isInsideNqRollWeek(d)); return rollCache.get(d); }; const atrStore = new Map(), volStore = new Map(), out = new Map();
  for (let i = 0; i < D.T.length; i++) {
    const h = D.H[i], l = D.L[i], c = D.C[i];
    if (inRoll(D.DATE[i])) { hi.length = 0; lo.length = 0; prevC = null; k10.reset(); k15.reset(); }   // roll week: contract-roll gaps would sweep or strand lines and spike the ATRs
    for (let k = hi.length - 1; k >= 0; k--) if (h >= hi[k]) hi.splice(k, 1);   // touched or crossed: the line ends
    for (let k = lo.length - 1; k >= 0; k--) if (l <= lo[k]) lo.splice(k, 1);
    const p = i - LEN;   // pivot candidate confirmed only now (bar p+LEN just closed)
    if (p >= LEN && !inRoll(D.DATE[p - LEN])) {   // 21-bar window counted in bars, as Sierra does
      let isH = true, isL = true; for (let j = 1; j <= LEN && (isH || isL); j++) { if (!(D.H[p] > D.H[p - j] && D.H[p] > D.H[p + j])) isH = false; if (!(D.L[p] < D.L[p - j] && D.L[p] < D.L[p + j])) isL = false; }
      if (isH && D.H[p] > h) hi.push(D.H[p]); if (isL && D.L[p] < l) lo.push(D.L[p]);   // a swing already re-crossed by the bars after it is not active
    }
    const tr = prevC == null ? h - l : Math.max(h - l, Math.abs(h - prevC), Math.abs(l - prevC)); atr1 = i < ATR_N ? (atr1 * i + tr) / (i + 1) : (atr1 * (ATR_N - 1) + tr) / ATR_N; prevC = c;
    k10.feed(D, i); k15.feed(D, i);
    vSum += D.V[i]; while (D.T[vj] < D.T[i] - 59) { vSum -= D.V[vj]; vj++; }   // trailing 60 MINUTES by timestamp
    const fs = byC.get(i);
    if (fs && k15.n > ATR_N && k10.n > ATR_N && i >= 60 && !inRoll(D.DATE[i])) for (const f of fs) {
      const px = c, long = f.dir > 0, wallPts = long ? Math.min(Infinity, ...hi.filter((x) => x > px).map((x) => x - px)) : Math.min(Infinity, ...lo.filter((x) => x < px).map((x) => px - x));
      const norm = NORM === '10m' ? k10.atr : NORM === '15m' ? k15.atr : atr1;
      out.set(f.id, { wall: norm > 0 ? wallPts / norm : NaN, rA: rankVs(atrStore, D.MOD[i], D.DATE[i], k15.atr), rV: rankVs(volStore, D.MOD[i], D.DATE[i], vSum) });
    }
    if (!atrStore.has(D.MOD[i])) atrStore.set(D.MOD[i], []); atrStore.get(D.MOD[i]).push({ d: D.DATE[i], v: k15.atr });   // the last COMPLETED 15-min ATR as of this clock minute, for the same-minute history
    if (!volStore.has(D.MOD[i])) volStore.set(D.MOD[i], []); volStore.get(D.MOD[i]).push({ d: D.DATE[i], v: vSum });
  }
  return out;
}
async function loadFires(per) {
  const rows = (await query(`SELECT id, setup_type, origin_status, trade_date::text d, fired_at::text fired_at, is_rth, actual_pnl::float pnl FROM active_setups WHERE setup_type ~ '_FADE_' AND bet_class IN ('VALUE_FADE','GLOBEX_LEVEL') AND is_cluster_primary
    AND actual_pnl IS NOT NULL AND origin_status IN ${per.origins} AND trade_date BETWEEN $1::date AND $2::date AND ${BASIS} AND NOT (fired_at::time >= '16:00' AND fired_at::time < '18:00') ORDER BY fired_at, id`, per.fires)).rows;
  return rows.filter((r) => !isInsideNqRollWeek(r.d)).map((r) => ({ ...r, dir: /_LONG/.test(r.setup_type) ? 1 : /_SHORT/.test(r.setup_type) ? -1 : 0, session: r.is_rth ? 'RTH' : 'GLOBEX' })).filter((r) => r.dir !== 0);
}
function stat(a) { return { n: a.length, days: new Set(a.map((x) => x.d)).size, mean: mean(a.map((x) => x.pnl)), win: a.length ? 100 * a.filter((x) => x.pnl > 0).length / a.length : NaN }; }
function spread(rows) {   // tight minus wide; day-block CI from the shared helper, two-sided bootstrap p from our own loop
  const tight = rows.filter((r) => r.tight), wide = rows.filter((r) => !r.tight), ev = rows.map((r) => ({ date: r.d, pnl: r.pnl, group: r.tight ? 'T' : 'W' }));
  const d = mean(tight.map((r) => r.pnl)) - mean(wide.map((r) => r.pnl));
  if (tight.length < 5 || wide.length < 5) return { tight: stat(tight), wide: stat(wide), d, lo: NaN, hi: NaN, p: NaN };
  // CI and p from ONE day-blocked bootstrap (v2 used the shared helper for the CI and a separate loop for p, and they could disagree; Hydrogen High review 2)
  const byDay = new Map(); for (const e of ev) { if (!byDay.has(e.date)) byDay.set(e.date, []); byDay.get(e.date).push(e); } const Dd = [...byDay.values()]; const xs = [];
  for (let i = 0; i < 4000; i++) { const smp = []; for (let k = 0; k < Dd.length; k++) smp.push(...Dd[Math.floor(rnd() * Dd.length)]); const t = smp.filter((e) => e.group === 'T'), w = smp.filter((e) => e.group === 'W'); if (!t.length || !w.length) continue; xs.push(mean(t.map((e) => e.pnl)) - mean(w.map((e) => e.pnl))); }
  xs.sort((x, y) => x - y); const ci = { lo: xs[Math.floor(xs.length * 0.025)], hi: xs[Math.floor(xs.length * 0.975)] }, le = xs.filter((x) => x <= 0).length, ge = xs.filter((x) => x >= 0).length, ok = xs.length;
  const dayPnl = new Map(); for (const r of tight) dayPnl.set(r.d, (dayPnl.get(r.d) || 0) + r.pnl); const dp = [...dayPnl.values()].sort((x, y) => y - x), posDays = dp.filter((x) => x > 0).reduce((q, x) => q + x, 0);   // top-5 DAYS share of the tight arm's positive total
  const tp = tight.map((r) => r.pnl).sort((a, b) => b - a), pos = tp.filter((x) => x > 0).reduce((a, x) => a + x, 0);
  return { tight: stat(tight), wide: stat(wide), d, lo: ci.lo, hi: ci.hi, p: Math.min(1, 2 * Math.min(le, ge) / Math.max(ok, 1)), top5: pos > 0 ? tp.slice(0, 5).filter((x) => x > 0).reduce((a, x) => a + x, 0) / pos : NaN, top5d: posDays > 0 ? dp.slice(0, 5).filter((x) => x > 0).reduce((q, x) => q + x, 0) / posDays : NaN };
}
const results = {};
for (const per of PERIODS) {
  const fires = await loadFires(per); console.log(`\n=== ${per.name}: ${fires.length} fade fires (bars ${per.bars[0]}..${per.bars[1]})`);
  const D = await loadBars(per.bars), feat = features(D, fires); console.log(`bars ${D.T.length}; fires with features ${feat.size}`);
  const rows = []; for (const f of fires) { const x = feat.get(f.id); if (x && (Number.isFinite(x.wall) || x.wall === Infinity) && x.rA != null && (f.session === 'RTH' || x.rV != null)) rows.push({ ...f, ...x }); }
  // rolling tight/wide cutoff: median wall of the same session's fires in the previous 60 calendar days (past only, >= MIN_PRIOR_FIRES)
  const kept = []; for (const r of rows) { const dMs = Date.parse(r.d + 'T00:00:00Z'), pool = rows.filter((q) => q.session === r.session && q.fired_at < r.fired_at && Date.parse(q.d + 'T00:00:00Z') >= dMs - HIST_DAYS * 86400000 && q.d < r.d).map((q) => (q.wall === Infinity ? 1e9 : q.wall));
    if (pool.length < MIN_PRIOR_FIRES) continue; kept.push({ ...r, tight: Number.isFinite(r.wall) && r.wall < med(pool) }); }
  console.log(`rows with a rolling cutoff and regime ranks available: ${kept.length}`);
  const cells = {};
  for (const sess of ['RTH', 'GLOBEX']) {
    const S = kept.filter((r) => r.session === sess); console.log(`\n${sess}: N=${S.length}  ALL regimes: tight-minus-wide ${JSON.stringify((({ tight, wide, d, lo, hi }) => ({ tN: tight.n, tMean: +f2(tight.mean), wN: wide.n, wMean: +f2(wide.mean), d: +f2(d), ci: [f2(lo), f2(hi)] }))(spread(S)))}`);
    for (const [label, key] of sess === 'RTH' ? [['ATR15', 'rA']] : [['ATR15', 'rA'], ['ACTIVITY', 'rV']]) for (const t of ['low', 'mid', 'high']) {
      const sub = S.filter((r) => terc(r[key]) === t), sp = spread(sub); cells[`${sess}|${label}|${t}`] = sp;
      console.log(`  ${label} ${t.padEnd(4)}: N=${String(sub.length).padStart(4)}  tight ${String(sp.tight.n).padStart(3)} (${f2(sp.tight.mean)})  wide ${String(sp.wide.n).padStart(3)} (${f2(sp.wide.mean)})  spread ${f2(sp.d)}  CI [${f2(sp.lo)}, ${f2(sp.hi)}]  p ${f2(sp.p)}  days ${sp.tight.days}/${sp.wide.days}`);
    }
  }
  // ROBUSTNESS (descriptive, added after the Hydrogen review; not counted tests): RTH only
  const R = kept.filter((r) => r.session === 'RTH'), gm = new Map(); for (const r of R) { const k = r.setup_type; if (!gm.has(k)) gm.set(k, []); gm.get(k).push(r.pnl); }
  const dem = R.map((r) => ({ ...r, pnl: r.pnl - mean(gm.get(r.setup_type)) }));   // pnl minus the setup type's own mean: removes setup mix
  const dayEq = (rows) => { const by = new Map(); for (const r of rows) { if (!by.has(r.d)) by.set(r.d, { t: [], w: [] }); by.get(r.d)[r.tight ? 't' : 'w'].push(r.pnl); } const ds = [...by.values()].filter((x) => x.t.length && x.w.length).map((x) => mean(x.t) - mean(x.w)); return { d: mean(ds), days: ds.length }; };
  const inter = (rows) => { const hi = rows.filter((r) => terc(r.rA) === 'high'), lo = rows.filter((r) => terc(r.rA) === 'low'); const sp = (a) => mean(a.filter((r) => r.tight).map((r) => r.pnl)) - mean(a.filter((r) => !r.tight).map((r) => r.pnl));
    const days = [...new Set(rows.map((r) => r.d))], by = new Map(days.map((d) => [d, rows.filter((r) => r.d === d)])); const o = [];
    for (let i = 0; i < 1500; i++) { const smp = []; for (let k = 0; k < days.length; k++) smp.push(...by.get(days[Math.floor(rnd() * days.length)])); const h2 = smp.filter((r) => terc(r.rA) === 'high'), l2 = smp.filter((r) => terc(r.rA) === 'low'); const v = sp(h2) - sp(l2); if (Number.isFinite(v)) o.push(v); }
    o.sort((a, b) => a - b); return { d: sp(hi) - sp(lo), lo: o[Math.floor(o.length * 0.025)], hi: o[Math.floor(o.length * 0.975)] }; };
  const sp1 = (rows) => { const x = spread(rows); return `${f2(x.d)} CI [${f2(x.lo)}, ${f2(x.hi)}] (N ${x.tight.n}/${x.wide.n})`; };
  console.log(`\nROBUSTNESS RTH ${per.name} (descriptive):`);
  console.log(`  demeaned within setup type: ${sp1(dem)}`);
  const de = dayEq(R); console.log(`  day-equal-weighted spread: ${f2(de.d)} over ${de.days} days with both groups`);
  const ix = inter(R); console.log(`  interaction (spread in HIGH ATR15 minus spread in LOW): ${f2(ix.d)} CI [${f2(ix.lo)}, ${f2(ix.hi)}]`);
  for (const o of [...new Set(R.map((r) => r.origin_status))]) console.log(`  origin ${o}: ${sp1(R.filter((r) => r.origin_status === o))}`);
  console.log(`  from 2026-08-01 only: ${sp1(R.filter((r) => r.d >= '2026-08-01'))}`);
  for (const [nm, a, b] of [['open 09:30-11:00', 570, 660], ['midday 11:00-14:00', 660, 840], ['close 14:00-16:00', 840, 960]]) console.log(`  ${nm}: ${sp1(R.filter((r) => { const m = +r.fired_at.slice(11, 13) * 60 + +r.fired_at.slice(14, 16); return m >= a && m < b; }))}`);
  results[per.name] = cells;
}
console.log('\n=== COUNTED TESTS (high tercile; Holm 0.10 over 3) ===');
const T3 = ['RTH|ATR15|high', 'GLOBEX|ATR15|high', 'GLOBEX|ACTIVITY|high'], fw = results['FORWARD-ERA'], ex = results['EXPLORE-BACKFILL'];
const ps = T3.map((k) => ({ k, p: fw[k]?.p })).filter((x) => Number.isFinite(x.p)).sort((a, b) => a.p - b.p), holm = new Map(); ps.forEach((x, i) => holm.set(x.k, 0.1 / (3 - i)));
for (const k of T3) { const a = fw[k], b = ex[k]; const pass = a && b && a.tight.n >= 20 && a.wide.n >= 20 && a.d > 0 && a.lo > 0 && a.p < (holm.get(k) ?? 0) && b.d > 0 && a.top5d < 0.5;   // the prereg's top-5 condition, now by DAYS (v1 and the first v2 run omitted it; the trade version was near-vacuous)
  console.log(`${k}: forward spread ${f2(a?.d)} CI [${f2(a?.lo)}, ${f2(a?.hi)}] p ${(a?.p ?? NaN).toFixed(4)} (Holm step ${(holm.get(k) ?? NaN).toFixed(4)}), top-5 trade share ${f2(a?.top5)}, top-5 DAY share ${f2(a?.top5d)}, N ${a?.tight.n}/${a?.wide.n}; explore spread ${f2(b?.d)} (N ${b?.tight.n}/${b?.wide.n})  => ${pass ? 'PASS' : 'NOT SHOWN'}`); }
process.exit(0);
