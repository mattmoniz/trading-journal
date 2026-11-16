// Day 1 dataset of docs/NEXT_TARGET_DAY1_PREREG_20261116.md: one row per decision point and side with causal features and first-passage labels. EXPLORE raw 1-minute bars only (2023-03-07..2025-05-16); nothing else is read.
// Usage: ulimit -v 6000000; node scripts/next_target_build.mjs   -> scratch/next_target_day1/explore_points.csv
import fs from 'node:fs';
import { logLook } from './lib/look_ledger.mjs';
import { loadBars, epochMin, lastLe } from './lib/swing10Features.mjs';
import { makeWallStream } from './lib/swing10Walls.mjs';
import { isInsideNqRollWeek } from '../server/services/acdShared.js';
console.log('look logged:', await logLook({ family: 'next_target_day1_20261116', dataWindow: 'explore raw 1-minute NQ bars 2023-03-07..2025-05-16 only; sealed and forward untouched', kind: 'EXPLORE', tests: 2, label: 'Next-target Day 1: extent and direction from 4H + levels + volatility (dataset build)', script: 'scripts/next_target_build.mjs', prereg: 'docs/NEXT_TARGET_DAY1_PREREG_20261116.md' }));
const FIRST = '2023-03-07', LAST = '2025-05-16', C_RTH = 32 / 146.5, C_GLX = 45 / 86.75, MULTS = [0.5, 1, 1.5, 2, 3, 4], CAP = 6;
const D = await loadBars(['2023-02-01', '2025-05-17']), N = D.T.length, st = makeWallStream(D);
const nextDay = (d) => { const t = new Date(d + 'T00:00:00Z'); t.setUTCDate(t.getUTCDate() + 1); return t.toISOString().slice(0, 10); };
const cme = new Array(N), kind = new Array(N); for (let i = 0; i < N; i++) { const m = D.MOD[i]; kind[i] = m >= 570 && m < 960 ? 'RTH' : (m >= 1080 || m < 570 ? 'GLOBEX' : 'GAP'); cme[i] = m >= 1080 ? nextDay(D.DATE[i]) : D.DATE[i]; }
// per CME date high / low and the ON (overnight, Globex part) range
const dayHL = new Map(), onHL = new Map(); for (let i = 0; i < N; i++) { const c = cme[i], g = dayHL.get(c) || { h: -Infinity, l: Infinity }; g.h = Math.max(g.h, D.H[i]); g.l = Math.min(g.l, D.L[i]); dayHL.set(c, g); if (kind[i] === 'GLOBEX') { const o = onHL.get(c) || { h: -Infinity, l: Infinity }; o.h = Math.max(o.h, D.H[i]); o.l = Math.min(o.l, D.L[i]); onHL.set(c, o); } }
const cmeDates = [...dayHL.keys()].sort(), cmeIdx = new Map(cmeDates.map((d, i) => [d, i]));
// 4-hour bars anchored at 18:00 ET (bucket = floor(minutes since 18:00 / 240) within the CME date)
const b4 = [], b4of = new Int32Array(N); { let cur = null; for (let i = 0; i < N; i++) { const rel = (D.MOD[i] - 1080 + 1440) % 1440, key = cme[i] + '|' + Math.floor(rel / 240); if (!cur || cur.key !== key) { cur = { key, i0: i, o: D.O[i], h: D.H[i], l: D.L[i], c: D.C[i] }; b4.push(cur); } else { cur.h = Math.max(cur.h, D.H[i]); cur.l = Math.min(cur.l, D.L[i]); cur.c = D.C[i]; } b4of[i] = b4.length - 1; } }
const slots = []; for (let k = 0; k < 11; k++) slots.push({ kind: 'RTH', mod: 575 + 30 * k }); for (let m = 1140; m < 1440; m += 30) slots.push({ kind: 'GLOBEX', mod: m }); for (let m = 0; m <= 450; m += 30) slots.push({ kind: 'GLOBEX', mod: m });
const hhmm = (m) => String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0');
const out = ['date,kind,slot,d,e,A,V,logV,sessMin,slope4h,pos24,devRatio,d4hAhead,lvAhead,lvBehind,nLv2V,MFE,R,stopped,censored,tMFE,' + MULTS.map((m) => 'pnl' + m).join(',')]; let rows = 0, skipped = 0;
const points = []; for (const date of cmeDates) { if (date < FIRST || date > LAST || isInsideNqRollWeek(date)) continue; for (const s of slots) { const calDate = s.kind === 'RTH' || s.mod < 1080 ? date : (() => { const t = new Date(date + 'T00:00:00Z'); t.setUTCDate(t.getUTCDate() - 1); return t.toISOString().slice(0, 10); })(); points.push({ cmeDate: date, kind: s.kind, mod: s.mod, dm: epochMin(`${calDate} ${hhmm(s.mod)}`), calDate }); } }
points.sort((a, b) => a.dm - b.dm);
for (const p of points) {
  const ib = lastLe(D.T, p.dm - 1), i0 = ib + 1; if (ib < 70 || i0 >= N || D.T[i0] - p.dm > 5) { skipped++; continue; }
  if (kind[ib] === 'GAP' || kind[i0] !== p.kind || cme[i0] !== p.cmeDate) { skipped++; continue; }
  const lo = lastLe(D.T, p.dm - 61) + 1; if (ib - lo + 1 < 30) { skipped++; continue; }
  let mx = -Infinity, mn = Infinity; for (let j = lo; j <= ib; j++) { if (D.H[j] > mx) mx = D.H[j]; if (D.L[j] < mn) mn = D.L[j]; } const V = mx - mn; if (!(V > 0)) { skipped++; continue; }
  const A = (p.kind === 'RTH' ? C_RTH : C_GLX) * V, e = D.O[i0];
  const walls = st.advanceTo(ib), idx = cmeIdx.get(p.cmeDate), pd = dayHL.get(cmeDates[idx - 1]), d5 = cmeDates.slice(Math.max(0, idx - 5), idx).map((x) => dayHL.get(x)); if (!pd || d5.length < 5) { skipped++; continue; }
  let sh = -Infinity, sl = Infinity; for (let j = ib; j >= 0 && cme[j] === p.cmeDate && kind[j] === p.kind; j--) { if (D.H[j] > sh) sh = D.H[j]; if (D.L[j] < sl) sl = D.L[j]; }
  const lv = [pd.h, pd.l, Math.max(...d5.map((x) => x.h)), Math.min(...d5.map((x) => x.l)), sh, sl, ...walls.hi, ...walls.lo]; if (p.kind === 'RTH' && onHL.get(p.cmeDate)) lv.push(onHL.get(p.cmeDate).h, onHL.get(p.cmeDate).l);
  // 4H features: completed buckets before the one containing bar ib, plus the developing bucket
  const bi = b4of[ib]; if (bi < 14) { skipped++; continue; } const comp = b4.slice(bi - 12, bi), last6 = b4.slice(bi - 6, bi), dev = { h: -Infinity, l: Infinity }; for (let j = b4[bi].i0; j <= ib; j++) { dev.h = Math.max(dev.h, D.H[j]); dev.l = Math.min(dev.l, D.L[j]); }
  const mr = last6.reduce((x, b) => x + (b.h - b.l), 0) / 6, rs = last6.map((b) => b.h - b.l).sort((x, y) => x - y), medR = (rs[2] + rs[3]) / 2, hi24 = Math.max(dev.h, ...last6.map((b) => b.h)), lo24 = Math.min(dev.l, ...last6.map((b) => b.l)), hi12 = Math.max(dev.h, ...comp.map((b) => b.h)), lo12 = Math.min(dev.l, ...comp.map((b) => b.l));
  if (!(mr > 0) || !(medR > 0) || !(hi24 > lo24)) { skipped++; continue; }
  const slopeRaw = (b4[bi - 1].c - b4[bi - 7].c) / mr, posRaw = 2 * (e - lo24) / (hi24 - lo24) - 1, devRatio = (dev.h - dev.l) / medR, sessMin = p.kind === 'RTH' ? p.mod - 570 : (p.mod >= 1080 ? p.mod - 1080 : p.mod + 360);
  for (const d of [1, -1]) {
    let ahead = Infinity, behind = Infinity, n2 = 0; for (const L of lv) { const g = d * (L - e); if (g > 0) { ahead = Math.min(ahead, g); if (g <= 2 * V) n2++; } else if (g < 0) behind = Math.min(behind, -g); }
    const d4 = (d > 0 ? hi12 - e : e - lo12) / V;
    // first-passage label: favourable excursion before the stop A, censored at the session end; pnl of fixed targets m x A (stop first, gap fills, $2 round trip)
    let mfe = 0, tM = 0, stopped = false, endIdx = i0, stopPx = e - d * A, gapLoss = 0; const hitAt = new Array(MULTS.length).fill(-1);
    for (let i = i0; i < N && cme[i] === p.cmeDate && kind[i] === p.kind; i++) { endIdx = i; const o = D.O[i], h = D.H[i], l = D.L[i];
      if (d > 0 ? l <= stopPx : h >= stopPx) { stopped = true; gapLoss = d * (Math.min(stopPx, o) * (d > 0 ? 1 : 0) + Math.max(stopPx, o) * (d > 0 ? 0 : 1) - e); break; }
      const fav = d > 0 ? h - e : e - l; if (fav > mfe) { mfe = fav; tM = i - i0 + 1; } MULTS.forEach((m, k) => { if (hitAt[k] < 0 && fav >= m * A) hitAt[k] = i; }); }
    const lastClose = D.C[endIdx], pnl = MULTS.map((m, k) => (hitAt[k] >= 0 ? m * A * 2 - 2 : (stopped ? gapLoss * 2 - 2 : d * (lastClose - e) * 2 - 2)));
    out.push([p.cmeDate, p.kind, p.mod, d, e.toFixed(2), A.toFixed(2), V.toFixed(2), Math.log(V).toFixed(4), sessMin, (d * slopeRaw).toFixed(4), (d * posRaw).toFixed(4), devRatio.toFixed(4), Math.min(d4, 12).toFixed(3), Math.min(ahead / V, CAP).toFixed(3), Math.min(behind / V, CAP).toFixed(3), n2, mfe.toFixed(2), (mfe / A).toFixed(4), stopped ? 1 : 0, stopped ? 0 : 1, tM, ...pnl.map((x) => x.toFixed(2))].join(',')); rows++; }
}
fs.mkdirSync(new URL('../scratch/next_target_day1/', import.meta.url).pathname, { recursive: true });
fs.writeFileSync(new URL('../scratch/next_target_day1/explore_points.csv', import.meta.url).pathname, out.join('\n') + '\n');
console.log(`decision points ${points.length}, skipped ${skipped}, rows (point x side) ${rows}`); process.exit(0);
