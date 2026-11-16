// Dataset of docs/BAR_RATE_TURN_PREREG_20261116.md: 500V bar-rate bursts (FAST = duration at or below the 10th percentile of the previous 60 sessions' same-kind same-10-minute bars), matched controls, and first-passage outcomes for the TURN and CONTINUE sides.
// EXPLORE 500V bars only (2023-03-07..2025-05-16). Usage: ulimit -v 6000000; node scripts/bar_rate_turn_build.mjs  -> scratch/bar_rate_turn/events.csv
import fs from 'node:fs';
import { logLook } from './lib/look_ledger.mjs';
import { kindOf } from './lib/pushStateV1.mjs';
import { isInsideNqRollWeek } from '../server/services/acdShared.js';
console.log('look logged:', await logLook({ family: 'bar_rate_turn_20261116', dataWindow: 'explore 500V bars 2023-03-07..2025-05-16 only; sealed and forward untouched', kind: 'EXPLORE', tests: 4, label: '500V bar-rate bursts as a turning point: dataset build (4 counted cells)', script: 'scripts/bar_rate_turn_build.mjs', prereg: 'docs/BAR_RATE_TURN_PREREG_20261116.md' }));
const DIR = new URL('../scratch/volbars500_full_20261028/', import.meta.url).pathname, OUT = new URL('../scratch/bar_rate_turn/', import.meta.url).pathname;
const C_RTH = 0.2184, C_GLX = 0.5187, SKIP = 20, MAXS = 60, MINS = 20;
const dates = fs.readdirSync(DIR).filter((f) => f.endsWith('.bars.tsv')).map((f) => f.slice(0, 10)).sort().filter((d) => d >= '2023-03-07' && d <= '2025-05-16');
const readBars = (d) => fs.readFileSync(DIR + d + '.bars.tsv', 'utf8').trim().split('\n').map((l) => { const c = l.split('\t'); return { st: +c[1], en: +c[2], o: +c[3], h: +c[4], l: +c[5], c: +c[6], comp: c[11] === '1' }; });
const bucketOf = (kind, en) => (kind === 'RTH' ? Math.floor((en - 55800) / 600) : Math.floor(en / 1800))   // RTH 10-minute buckets, Globex 30-minute buckets (A1: the overnight pool is thin);
const pct = (arr, p) => { const s = Float64Array.from(arr).sort(); return s[Math.floor(p * (s.length - 1))]; };
const hist = { RTH: [], GLOBEX: [] };   // previous sessions: Map(bucket -> dt[])
const rows = ['date,kind,type,bucket,half,b,e,A,V,absNet3V,atLevel,lvlDir,pnl1_turn,pnl1_cont,pnl2_turn,pnl2_cont,R_turn,R_cont']; let prev = [];   // previous files' bars (for PDH / PDL / 5D)
const halfCut = dates[Math.floor(dates.length / 2)];
function firstPassage(kb, i, e, s, A) {   // side s on the bars after index i of this session: stop A first, targets A and 2A, MFE; censored at the session end
  let mfe = 0, h1 = false, h2 = false, stopped = false, gap = 0; const stopPx = e - s * A;
  for (let j = i + 1; j < kb.length; j++) { const b = kb[j]; if (s > 0 ? b.l <= stopPx : b.h >= stopPx) { stopped = true; gap = s * ((s > 0 ? Math.min(stopPx, b.o) : Math.max(stopPx, b.o)) - e); break; } const fav = s > 0 ? b.h - e : e - b.l; if (fav > mfe) mfe = fav; if (fav >= A) h1 = true; if (fav >= 2 * A) h2 = true; }
  const close = kb[kb.length - 1].c, to = s * (close - e) * 2 - 2;
  return { p1: h1 ? A * 2 - 2 : (stopped ? gap * 2 - 2 : to), p2: h2 ? 2 * A * 2 - 2 : (stopped ? gap * 2 - 2 : to), R: mfe / A };
}
for (const d of dates) {
  if (isInsideNqRollWeek(d)) { continue; }
  const bars = readBars(d), PD = prev.length ? { h: Math.max(...prev[prev.length - 1].map((b) => b.h)), l: Math.min(...prev[prev.length - 1].map((b) => b.l)) } : null, D5 = prev.length >= 5 ? { h: Math.max(...prev.slice(-5).flatMap((x) => x.map((b) => b.h))), l: Math.min(...prev.slice(-5).flatMap((x) => x.map((b) => b.l))) } : null;
  const on = bars.filter((b) => kindOf(b.en) === 'GLOBEX'), ON = on.length ? { h: Math.max(...on.map((b) => b.h)), l: Math.min(...on.map((b) => b.l)) } : null;
  for (const kind of ['GLOBEX', 'RTH']) {
    const kb = bars.filter((b) => b.comp && kindOf(b.en) === kind), C = kind === 'RTH' ? C_RTH : C_GLX, H = hist[kind].slice(-MAXS), cut10 = new Map(), cut5 = new Map();
    if (H.length >= MINS) { const buckets = new Set(H.flatMap((m) => [...m.keys()])); for (const bk of buckets) { const pool = H.flatMap((m) => m.get(bk) || []); if (pool.length >= 200) { cut10.set(bk, pct(pool, 0.10)); cut5.set(bk, pct(pool, 0.05)); } } }
    const dt = kb.map((b) => b.en - b.st), fast = kb.map((b, i) => (cut10.has(bucketOf(kind, b.en)) ? dt[i] <= cut10.get(bucketOf(kind, b.en)) : null)), fast5 = kb.map((b, i) => (cut5.has(bucketOf(kind, b.en)) ? dt[i] <= cut5.get(bucketOf(kind, b.en)) : null));
    const last = { F3: -99, F2: -99, F1: -99, F3P5: -99, CTRL: -99 }, f3idx = [], ctrl = []; let sessH = -Infinity, sessL = Infinity;
    for (let i = 0; i < kb.length; i++) {
      if (i >= 3 && i + 1 < kb.length && fast[i] != null && fast[i - 1] != null && fast[i - 2] != null && kb[i].en - kb[i - 3].en <= 3600) {
        const types = [], b0 = Math.sign(kb[i].c - kb[i - 2].o); if (fast[i] && fast[i - 1] && fast[i - 2] && Math.sign(kb[i].c - kb[i].o) === b0) types.push('F3'); if (fast[i] && fast[i - 1] && !fast[i - 2]) types.push('F2'); if (fast[i] && !fast[i - 1]) types.push('F1'); if (fast5[i] && fast5[i - 1] && fast5[i - 2]) types.push('F3P5'); if (fast.slice(i - 2, i + 1).filter(Boolean).length === 0) types.push('CTRL');
        const net3 = kb[i].c - kb[i - 2].o, b = Math.sign(net3);
        if (b !== 0) {
          const w = kb.filter((x) => x.en <= kb[i].en && x.en > kb[i].en - 3600); let mx = -Infinity, mn = Infinity; for (const x of w) { mx = Math.max(mx, x.h); mn = Math.min(mn, x.l); } const V = mx - mn;
          if (w.length >= 5 && V > 0) {
            const A = C * V, e = kb[i].c, lv = []; if (PD) lv.push(PD.h, PD.l); if (D5) lv.push(D5.h, D5.l); if (kind === 'RTH' && ON) lv.push(ON.h, ON.l); if (Number.isFinite(sessH) && i > 3) lv.push(sessH, sessL);
            const near = lv.filter((L) => Math.abs(L - e) <= 0.5 * V).sort((x, y) => Math.abs(x - e) - Math.abs(y - e))[0], atLevel = near !== undefined ? 1 : 0, lvlDir = near === undefined ? 0 : (Math.sign(near - e) === b ? 1 : -1), bk = bucketOf(kind, kb[i].en);   // lvlDir 1 = the burst is moving TOWARD the level, -1 = away from it
            for (const t of types) { if (i - last[t] < SKIP) continue; last[t] = i; if (t === 'F3') f3idx.push(i); const T = firstPassage(kb, i, e, -b, A), K = firstPassage(kb, i, e, b, A);
              { const line = [d, kind, t, bk, d < halfCut ? 1 : 2, b, e.toFixed(2), A.toFixed(2), V.toFixed(2), (Math.abs(net3) / V).toFixed(4), atLevel, lvlDir, T.p1.toFixed(2), K.p1.toFixed(2), T.p2.toFixed(2), K.p2.toFixed(2), T.R.toFixed(3), K.R.toFixed(3)].join(','); if (t === 'CTRL') ctrl.push({ i, line }); else rows.push(line); } }
          } } }
      if (i >= 3) { sessH = Math.max(sessH, kb[i - 3].h); sessL = Math.min(sessL, kb[i - 3].l); }   // running session extremes through the bar BEFORE the 3-bar window (the burst itself is not a level)
    }
    for (const r of ctrl) { if (!f3idx.some((j) => Math.abs(j - r.i) <= 20)) rows.push(r.line); } ctrl.length = 0;
    const m = new Map(); kb.forEach((b, i) => { const bk = bucketOf(kind, b.en); if (!m.has(bk)) m.set(bk, []); m.get(bk).push(dt[i]); }); hist[kind].push(m); if (hist[kind].length > MAXS + 5) hist[kind].shift();
  }
  prev.push(bars); if (prev.length > 6) prev.shift();
}
fs.mkdirSync(OUT, { recursive: true }); fs.writeFileSync(OUT + 'events.csv', rows.join('\n') + '\n');
const cnt = {}; for (const r of rows.slice(1)) { const c = r.split(','); const k = c[1] + ' ' + c[2]; cnt[k] = (cnt[k] || 0) + 1; } console.log('events written', rows.length - 1, JSON.stringify(cnt)); process.exit(0);
