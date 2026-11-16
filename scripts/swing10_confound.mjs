// Swing10 confound test: docs/SWING10_REGIME_PREREG_20261115.md Amendment A3 (look 350). Is the opening-hour tight-wall effect a proxy for being inside the prior-day / overnight range,
// level proximity or clock time? FORWARD-ERA RTH fade fires; sealed window 2025-05-17..2026-06-14 never read. Usage: ulimit -v 6000000; node scripts/swing10_confound.mjs
import { query } from '../server/db.js';
import { PERIODS, HIST_DAYS, MIN_PRIOR_FIRES, med, mean, f2, rnd, loadBars, features, loadFires } from './lib/swing10Features.mjs';
const per = PERIODS[0], LEVELS = ['PD_HIGH', 'PD_LOW', 'PD_VAH', 'PD_VAL', 'PW_HIGH', 'PW_LOW', 'ONH', 'ONL'], MIN_ARM = 5;
const minOf = (t) => +t.slice(11, 13) * 60 + +t.slice(14, 16);
const fires = (await loadFires(per)).filter((r) => r.session === 'RTH');
const D = await loadBars(per.bars), feat = features(D, fires);
const lv = new Map(); for (const r of (await query(`SELECT trade_date::text d, level_name n, price::float p FROM level_prices WHERE trade_date BETWEEN $1::date AND $2::date AND level_name = ANY($3)`, [per.fires[0], per.fires[1], LEVELS])).rows) { if (!lv.has(r.d)) lv.set(r.d, {}); lv.get(r.d)[r.n] = r.p; }
let rows = []; for (const f of fires) { const x = feat.get(f.id); if (x && (Number.isFinite(x.wall) || x.wall === Infinity) && x.rA != null) rows.push({ ...f, ...x }); }
// rolling tight cutoff (same as the regime script): median wall of the previous 60 calendar days' RTH fires, past only
const cut = (r, key) => { const dMs = Date.parse(r.d + 'T00:00:00Z'), pool = rows.filter((q) => q.fired_at < r.fired_at && q.d < r.d && Date.parse(q.d + 'T00:00:00Z') >= dMs - HIST_DAYS * 86400000).map((q) => (q[key] === Infinity ? 1e9 : q[key])); return pool.length >= MIN_PRIOR_FIRES ? med(pool) : null; };
const kept = []; for (const r of rows) { const c = cut(r, 'wall'), cb = cut(r, 'wallB'); if (c == null || cb == null) continue; const L = lv.get(r.d) || {}, px = r.px, long = r.dir > 0;
  const ahead = LEVELS.map((n) => L[n]).filter((v) => Number.isFinite(v) && (long ? v > px : v < px)).map((v) => Math.abs(v - px)), lvd = ahead.length && r.atr1 > 0 ? Math.min(...ahead) / r.atr1 : null;
  kept.push({ ...r, tight: Number.isFinite(r.wall) && r.wall < c, tightB: Number.isFinite(r.wallB) && r.wallB < cb, lvd, inPd: L.PD_LOW != null && L.PD_HIGH != null ? (px >= L.PD_LOW && px <= L.PD_HIGH ? 1 : 0) : null, inOn: L.ONL != null && L.ONH != null ? (px >= L.ONL && px <= L.ONH ? 1 : 0) : null, m: minOf(r.fired_at) }); }
// level-distance terciles from the past-only rolling distribution of the same stat
for (const r of kept) { const dMs = Date.parse(r.d + 'T00:00:00Z'), pool = kept.filter((q) => q.lvd != null && q.d < r.d && Date.parse(q.d + 'T00:00:00Z') >= dMs - HIST_DAYS * 86400000).map((q) => q.lvd).sort((a, b) => a - b);
  r.lvT = r.lvd == null || pool.length < MIN_PRIOR_FIRES ? 'na' : r.lvd < pool[Math.floor(pool.length / 3)] ? 'near' : r.lvd < pool[Math.floor(2 * pool.length / 3)] ? 'mid' : 'far'; }
const stm = new Map(); for (const r of kept) { if (!stm.has(r.setup_type)) stm.set(r.setup_type, []); stm.get(r.setup_type).push(r.pnl); } for (const r of kept) r.pnlD = r.pnl - mean(stm.get(r.setup_type));
// A4 covariates (past-only rolling terciles): pre-fire 15-minute move size in 1m ATR (opening-drive impulse); the 15-minute ATR tercile comes from the rank `rA`
for (const r of kept) r.imp = r.px15 != null && r.atr1 > 0 ? Math.abs(r.px - r.px15) / r.atr1 : null;
for (const r of kept) { const dMs = Date.parse(r.d + 'T00:00:00Z'), pool = kept.filter((q) => q.imp != null && q.d < r.d && Date.parse(q.d + 'T00:00:00Z') >= dMs - HIST_DAYS * 86400000).map((q) => q.imp).sort((a, b) => a - b);
  r.impT = r.imp == null || pool.length < MIN_PRIOR_FIRES ? 'na' : r.imp < pool[Math.floor(pool.length / 3)] ? 'low' : r.imp < pool[Math.floor(2 * pool.length / 3)] ? 'mid' : 'high'; r.aT = r.rA == null ? 'na' : r.rA < 1 / 3 ? 'low' : r.rA < 2 / 3 ? 'mid' : 'high'; }
let VAL = 'pnl';   // value column: 'pnl' (A3) or 'pnlD' = pnl minus the setup type's own mean (A4)
const pnlMean = (a) => (a.length ? a.reduce((s, x) => s + x[VAL], 0) / a.length : NaN);
function strat(rows, labelKey, strataFn) {   // stratified tight-minus-wide spread: weight nT*nW/(nT+nW), strata need >= MIN_ARM of each arm
  const by = new Map(); for (const r of rows) { const k = strataFn(r); if (!by.has(k)) by.set(k, { t: [], w: [] }); by.get(k)[r[labelKey] ? 't' : 'w'].push(r); }
  let num = 0, den = 0, used = 0, strataN = 0; for (const g of by.values()) { if (g.t.length < MIN_ARM || g.w.length < MIN_ARM) continue; const w = g.t.length * g.w.length / (g.t.length + g.w.length); num += w * (pnlMean(g.t) - pnlMean(g.w)); den += w; used += g.t.length + g.w.length; strataN++; }
  return { d: den ? num / den : NaN, used, strataN };
}
const strataKey = (r) => `${r.inPd}|${r.inOn}|${r.lvT}|${Math.floor((r.m - 570) / 30)}`;
const strataKey2 = (r) => `${strataKey(r)}|${r.aT}|${r.impT}`;   // A4: plus the 15-minute ATR tercile and the pre-fire impulse tercile
function dayBoot(rows, labelKey, strataFn, iters = 3000) {
  const byDay = new Map(); for (const r of rows) { if (!byDay.has(r.d)) byDay.set(r.d, []); byDay.get(r.d).push(r); } const days = [...byDay.values()], xs = [];
  for (let i = 0; i < iters; i++) { const s = []; for (let k = 0; k < days.length; k++) s.push(...days[Math.floor(rnd() * days.length)]); const v = strat(s, labelKey, strataFn).d; if (Number.isFinite(v)) xs.push(v); }
  xs.sort((a, b) => a - b); const le = xs.filter((x) => x <= 0).length, ge = xs.filter((x) => x >= 0).length; return { lo: xs[Math.floor(xs.length * 0.025)], hi: xs[Math.floor(xs.length * 0.975)], p: Math.min(1, 2 * Math.min(le, ge) / Math.max(xs.length, 1)) };
}
function perm(rows, labelKey, strataFn, real, iters = 5000) {   // shuffle the label within the same 15-minute clock bucket across days; share of permuted spreads >= real
  const g = new Map(); rows.forEach((r, i) => { const k = Math.floor(r.m / 15); if (!g.has(k)) g.set(k, []); g.get(k).push(i); }); const lab = rows.map((r) => r[labelKey]); let ge = 0, ok = 0;
  for (let it = 0; it < iters; it++) { const sh = lab.slice(); for (const idx of g.values()) { const v = idx.map((i) => lab[i]); for (let i = v.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [v[i], v[j]] = [v[j], v[i]]; } idx.forEach((i, n) => { sh[i] = v[n]; }); }
    const sr = rows.map((r, i) => ({ ...r, _p: sh[i] })), x = strat(sr, '_p', strataFn).d; if (Number.isFinite(x)) { ok++; if (x >= real) ge++; } }
  return (ge + 1) / (ok + 1);   // +1 smoothing
}
const report = (name, sub) => {
  const raw = pnlMean(sub.filter((r) => r.tight)) - pnlMean(sub.filter((r) => !r.tight)), s = strat(sub, 'tight', strataKey), ci = dayBoot(sub, 'tight', strataKey), p = perm(sub, 'tight', strataKey, s.d, 5000), sb = strat(sub, 'tightB', strataKey);
  const dayPnl = new Map(); for (const r of sub.filter((x) => x.tight)) dayPnl.set(r.d, (dayPnl.get(r.d) || 0) + r.pnl); const dp = [...dayPnl.values()].sort((a, b) => b - a), pos = dp.filter((x) => x > 0).reduce((a, x) => a + x, 0), top5 = pos > 0 ? dp.slice(0, 5).filter((x) => x > 0).reduce((a, x) => a + x, 0) / pos : NaN;
  console.log(`\n${name}: N=${sub.length} (tight ${sub.filter((r) => r.tight).length}, wide ${sub.filter((r) => !r.tight).length}, days ${new Set(sub.map((r) => r.d)).size})`);
  console.log(`  raw spread ${f2(raw)}   STRATIFIED spread ${f2(s.d)} CI [${f2(ci.lo)}, ${f2(ci.hi)}] (${s.strataN} strata, ${s.used} fires used)   clock-permutation p ${p.toFixed(4)} (5000 shuffles)   day-block p ${ci.p.toFixed(4)}   top-5 DAY share of tight positive ${f2(top5)}`);
  console.log(`  placebo (wall BEHIND the trade) stratified spread ${f2(sb.d)}`);
  const ip = [1, 0].map((v) => sub.filter((r) => r.inPd === v)), il = ['near', 'mid', 'far'].map((v) => sub.filter((r) => r.lvT === v));
  const sp = (a) => (a.filter((r) => r.tight).length >= 5 && a.filter((r) => !r.tight).length >= 5 ? f2(pnlMean(a.filter((r) => r.tight)) - pnlMean(a.filter((r) => !r.tight))) : 'n/a');
  console.log(`  descriptive spread by inside prior-day range: inside ${sp(ip[0])} (N ${ip[0].length}), outside ${sp(ip[1])} (N ${ip[1].length}); by level distance near ${sp(il[0])} (N ${il[0].length}), mid ${sp(il[1])} (N ${il[1].length}), far ${sp(il[2])} (N ${il[2].length})`);
  console.log(`  tight share by inside-range: inside ${f2(100 * ip[0].filter((r) => r.tight).length / Math.max(ip[0].length, 1))}% outside ${f2(100 * ip[1].filter((r) => r.tight).length / Math.max(ip[1].length, 1))}%; near ${f2(100 * il[0].filter((r) => r.tight).length / Math.max(il[0].length, 1))}% far ${f2(100 * il[2].filter((r) => r.tight).length / Math.max(il[2].length, 1))}%`);
  return { s, ci, p, top5 };
};
console.log(`FORWARD-ERA RTH fade fires with all controls: ${kept.length}`);
const open = report('PRIMARY 09:30-11:00', kept.filter((r) => r.m >= 570 && r.m < 660));
report('descriptive: all RTH', kept);
report('descriptive: midday+close 11:00-16:00', kept.filter((r) => r.m >= 660 && r.m < 960));
// A4: the same opening-hour test with pnl demeaned within setup type AND strata extended by 15-minute ATR tercile and pre-fire impulse tercile
VAL = 'pnlD'; const sub4 = kept.filter((r) => r.m >= 570 && r.m < 660);
const s4 = strat(sub4, 'tight', strataKey2), ci4 = dayBoot(sub4, 'tight', strataKey2), sb4 = strat(sub4, 'tightB', strataKey2), p4 = perm(sub4, 'tight', strataKey2, s4.d, 5000); VAL = 'pnl';
console.log(`\nA4 (setup-type demeaned + ATR15 and impulse strata), 09:30-11:00: spread ${f2(s4.d)} CI [${f2(ci4.lo)}, ${f2(ci4.hi)}] (${s4.strataN} strata, ${s4.used} of ${sub4.length} fires used)  clock-permutation p ${p4.toFixed(4)}  day-block p ${ci4.p.toFixed(4)}  behind-wall placebo ${f2(sb4.d)}`);
const pass = open.s.d > 0 && open.ci.lo > 0 && open.p < 0.05 && open.top5 <= 0.5;
console.log(`\nA4 criterion (ends the idea if the spread falls under 5 dollars or its CI spans 0): ${s4.d >= 5 && ci4.lo > 0 ? 'SURVIVES' : 'DROP'}`);
console.log(`\nVERDICT (A3): stratified ${f2(open.s.d)} CI [${f2(open.ci.lo)}, ${f2(open.ci.hi)}], permutation p ${open.p.toFixed(4)}, top-5 day share ${f2(open.top5)} => ${pass ? 'PASS' : (open.ci.lo <= 0 || open.p >= 0.05 ? 'DROP (within noise: spread CI spans 0 or permutation p >= 0.05)' : 'NOT SHOWN (day concentration above 50 percent)')}`);
process.exit(0);
