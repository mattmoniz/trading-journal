// POC_ROTATION_JOIN target + session test: docs/POC_JOIN_TARGET_SESSION_PREREG_20261115.md (look 346). Replays the REAL detector via scripts/lib/pocJoinLoader.mjs.
// Usage: ulimit -v 6000000; node scripts/poc_join_target_session.mjs [explore|forward]   (default explore; forward is descriptive and cannot rescue a failed explore)
import { loadBars, buildEvents, ub, mean, sum, dayCI, f } from './lib/pocJoinLoader.mjs';
const PERIODS = { explore: ['2023-03-06', '2025-05-16'], forward: ['2026-06-15', '2026-11-14'] };
const period = process.argv[2] || 'explore', [FROM, TO] = PERIODS[period], STOP = 20, BARS = 60, PRIOR_DAYS = 60, MIN_PRIOR = 60, Q_MAIN = 0.75;
const pct = (a, q) => { const s = [...a].sort((x, y) => x - y); return s[Math.min(s.length - 1, Math.floor(q * s.length))]; };
// one trade: dir +1 long / -1 short; tgt null = no target. Stop first if both touch; a stop beyond the market fills at the bar open (cv-030); target fills at exactly tgt.
function sim(D, entry, dir, fi, last, tgt) {
  const { O, H, L, C } = D, stopPx = entry - dir * STOP, tgtPx = tgt == null ? null : entry + dir * tgt; let mfe = 0;
  for (let k = fi; k <= last; k++) {
    if (dir > 0 ? L[k] <= stopPx : H[k] >= stopPx) { const fill = dir > 0 ? Math.min(stopPx, O[k]) : Math.max(stopPx, O[k]); return { pts: dir * (fill - entry), mfe, stop: true }; }
    mfe = Math.max(mfe, dir > 0 ? H[k] - entry : entry - L[k]);
    if (tgtPx != null && (dir > 0 ? H[k] >= tgtPx : L[k] <= tgtPx)) return { pts: tgt, mfe, stop: false };
  }
  return { pts: dir * (C[last] - entry), mfe, stop: false };
}
const usd = (pts) => pts * 2 - 2, isRth = (ts) => { const m = +ts.slice(11, 13) * 60 + +ts.slice(14, 16); return m >= 570 && m < 960; };
const D = await loadBars(FROM, TO), events = await buildEvents(D, FROM, TO, { R: 65, rMode: 'fixed', withVolume: true });
console.log(`${period} ${FROM}..${TO}: ${events.length} events from the real detector`);
const base = [];   // A0 trades with their MFE, in time order (the trailing T(d) pool)
for (const e of events) { const fi = ub(D.T, e.ep), last = Math.min(fi + BARS - 1, D.T.length - 1); if (last - fi + 1 < BARS || D.T[last] - e.ep > BARS + 5) continue;   // contiguous full window only
  const dir = e.long ? 1 : -1, a0 = sim(D, e.entry, dir, fi, last, null); base.push({ e, d: e.d, fi, last, dir, mfe: a0.mfe, ts: D.TS[e.ei], a0 }); }
const dates = [...new Set(base.map((b) => b.d))].sort();
function arms(q) {
  const out = [];
  for (const b of base) {
    const j = dates.indexOf(b.d), prior = new Set(dates.slice(Math.max(0, j - PRIOR_DAYS), j)), pool = base.filter((x) => prior.has(x.d)).map((x) => x.mfe);
    if (j < 1 || pool.length < MIN_PRIOR) continue; const T = pct(pool, q), e = b.e;
    const t = sim(D, e.entry, b.dir, b.fi, b.last, T), f0 = sim(D, e.entry, -b.dir, b.fi, b.last, null), ft = sim(D, e.entry, -b.dir, b.fi, b.last, T);
    out.push({ d: b.d, rth: isRth(b.ts), T, a0: usd(b.a0.pts), t: usd(t.pts), f0: usd(f0.pts), ft: usd(ft.pts), tHit: !t.stop && t.pts === T });
  }
  return out;
}
const top5 = (a) => { const s = [...a].sort((x, y) => y - x); return sum(s.slice(0, 5)); };
function report(name, rows) {
  const t = rows.map((r) => r.t), a = rows.map((r) => r.a0), n = rows.length;
  const dTA = rows.map((r) => ({ d: r.d, v: r.t - r.a0 })), dTF = rows.map((r) => ({ d: r.d, v: r.t - r.ft }));
  const ciTA = dayCI(dTA, (r) => r.v), ciTF = dayCI(dTF, (r) => r.v), tot = sum(t), share = tot > 0 ? top5(t) / tot : NaN, med = (x) => [...x].sort((p, q) => p - q)[Math.floor(x.length / 2)];
  console.log(`\n${name}: N=${n} days=${new Set(rows.map((r) => r.d)).size}  median T ${f(mean(rows.map((r) => r.T)), 1)} pts  target hit ${(100 * rows.filter((r) => r.tHit).length / n).toFixed(0)}%`);
  console.log(`  A0   mean ${f(mean(a), 2)}  median ${f(med(a), 1)}  win ${(100 * a.filter((x) => x > 0).length / n).toFixed(0)}%  | T mean ${f(mean(t), 2)}  median ${f(med(t), 1)}  win ${(100 * t.filter((x) => x > 0).length / n).toFixed(0)}%`);
  console.log(`  F0   mean ${f(mean(rows.map((r) => r.f0)), 2)} | FT mean ${f(mean(rows.map((r) => r.ft)), 2)}`);
  console.log(`  T - A0 ${f(mean(dTA.map((x) => x.v)), 2)}  CI [${f(ciTA[0], 2)}, ${f(ciTA[1], 2)}]   T - FT ${f(mean(dTF.map((x) => x.v)), 2)}  CI [${f(ciTF[0], 2)}, ${f(ciTF[1], 2)}]   top-5 share of total ${(100 * share).toFixed(0)}%  mean without top 5 ${f((tot - top5(t)) / (n - 5), 2)}`);
  const h = Math.floor(n / 2); console.log(`  halves T-A0: first ${f(mean(dTA.slice(0, h).map((x) => x.v)), 2)} second ${f(mean(dTA.slice(h).map((x) => x.v)), 2)}`);
  return { n, meanT: mean(t), lo1: ciTA[0], lo2: ciTF[0], share, tot };
}
const rowsMain = arms(Q_MAIN);
console.log(`A0 sanity (all ${base.length} replayed events): mean ${f(mean(base.map((b) => usd(b.a0.pts))), 2)} dollars/trade, win ${(100 * base.filter((b) => usd(b.a0.pts) > 0).length / base.length).toFixed(0)}%   [documented for this rule: win 29-34%, EV a few dollars]`);
const res = {}; for (const [nm, sel] of [['ALL', () => true], ['RTH', (r) => r.rth], ['GLOBEX', (r) => !r.rth]]) res[nm] = report(`q=75 ${nm}`, rowsMain.filter(sel));
for (const q of [0.5, 0.85]) { const r = arms(q); console.log(`\nsensitivity q=${q * 100} (printed only, never selected): T-A0 RTH ${f(mean(r.filter((x) => x.rth).map((x) => x.t - x.a0)), 2)}, Globex ${f(mean(r.filter((x) => !x.rth).map((x) => x.t - x.a0)), 2)}`); }
const pass = (r) => r.n >= 100 && r.meanT > 0 && r.lo1 > 0 && r.lo2 > 0 && r.share < 0.5;
console.log(`\nVERDICT (${period}): RTH ${pass(res.RTH) ? 'PASS' : 'FAIL'} (N ${res.RTH.n}), GLOBEX ${pass(res.GLOBEX) ? 'PASS' : 'FAIL'} (N ${res.GLOBEX.n}); both must pass: ${pass(res.RTH) && pass(res.GLOBEX) ? 'PASS' : 'NOT SHOWN / FAIL'}`);
process.exit(0);
