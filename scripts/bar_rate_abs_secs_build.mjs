// POST HOC follow-up to docs/BAR_RATE_TURN_PREREG_20261116.md (user 2026-11-16: 'Were there times that it did work? Was it a sub 15 second bar? If so how many consecutive?'): events defined by an ABSOLUTE bar duration T in {10, 15, 30} seconds and a run of exactly k consecutive such bars (k = 1..8, the run just reached k),
// versus controls with NO bar at or under 30 seconds in the last 3 bars. EXPLORATORY: ~48 cells, nothing here is promoted. Explore 500V bars only. Usage: node scripts/bar_rate_abs_secs_build.mjs -> scratch/bar_rate_turn/abs_events.csv
import fs from 'node:fs';
import { logLook } from './lib/look_ledger.mjs';
import { kindOf } from './lib/pushStateV1.mjs';
import { isInsideNqRollWeek } from '../server/services/acdShared.js';
console.log('look logged:', await logLook({ family: 'bar_rate_abs_secs_20261116', dataWindow: process.env.BURST_FORWARD_FROM ? 'FORWARD era 500V bars ' + process.env.BURST_FORWARD_FROM + '..2026-11-13 (descriptive listing at the user request; sealed window untouched)' : 'explore 500V bars 2023-03-07..2025-05-16 only', kind: process.env.BURST_FORWARD_FROM ? 'FORWARD' : 'EXPLORE', tests: 0, label: 'Post hoc: absolute fast-bar durations 10 / 15 / 30 s x 1..8 consecutive bars vs controls (exploratory, uncounted)', script: 'scripts/bar_rate_abs_secs_build.mjs', prereg: 'docs/BAR_RATE_TURN_PREREG_20261116.md (post hoc follow-up)' }));
const FWD = process.env.BURST_FORWARD_FROM, DIR = new URL(FWD ? '../scratch/volbars500_forward_20261116/' : '../scratch/volbars500_full_20261028/', import.meta.url).pathname, OUT = new URL('../scratch/bar_rate_turn/', import.meta.url).pathname, OUTFILE = FWD ? 'abs_events_forward.csv' : 'abs_events.csv', C_RTH = 0.2184, C_GLX = 0.5187, SKIP = 20, TS = [10, 15, 30], KMAX = 8;
const dates = fs.readdirSync(DIR).filter((f) => f.endsWith('.bars.tsv')).map((f) => f.slice(0, 10)).sort().filter((d) => (FWD ? d >= FWD && d <= '2026-11-13' : d >= '2023-03-07' && d <= '2025-05-16'));
const readBars = (d) => fs.readFileSync(DIR + d + '.bars.tsv', 'utf8').trim().split('\n').map((l) => { const c = l.split('\t'); return { st: +c[1], en: +c[2], o: +c[3], h: +c[4], l: +c[5], c: +c[6], comp: c[11] === '1' }; });
const bucketOf = (kind, en) => (kind === 'RTH' ? Math.floor((en - 55800) / 600) : Math.floor(en / 1800)), halfCut = dates[Math.floor(dates.length / 2)];
function firstPassage(kb, i, e, s, A) { let mfe = 0, h1 = false, h2 = false, stopped = false, gap = 0, j1 = -1; const stopPx = e - s * A;
  for (let j = i + 1; j < kb.length; j++) { const b = kb[j]; if (s > 0 ? b.l <= stopPx : b.h >= stopPx) { stopped = true; gap = s * ((s > 0 ? Math.min(stopPx, b.o) : Math.max(stopPx, b.o)) - e); break; } const fav = s > 0 ? b.h - e : e - b.l; if (fav > mfe) mfe = fav; if (fav >= A && !h1) { h1 = true; j1 = j; } if (fav >= 2 * A) h2 = true; }
  const to = s * (kb[kb.length - 1].c - e) * 2 - 2; return { p1: h1 ? A * 2 - 2 : (stopped ? gap * 2 - 2 : to), p2: h2 ? 2 * A * 2 - 2 : (stopped ? gap * 2 - 2 : to), R: mfe / A, j1, res: stopped || h1 }; }
const rows = ['date,kind,type,T,k,bucket,half,b,e,A,V,absNet3V,atLevel,lvlDir,pnl1_turn,pnl1_cont,pnl2_turn,pnl2_cont,R_turn,R_cont,en,dt1,dt2,dt3,dtPrev,rngLast,nextRetrace,nextDt,turnSecs,turnBars,freshHit,freshRes']; let prev = [];
for (const d of dates) {
  if (isInsideNqRollWeek(d)) continue;
  const bars = readBars(d), PD = prev.length ? { h: Math.max(...prev[prev.length - 1].map((b) => b.h)), l: Math.min(...prev[prev.length - 1].map((b) => b.l)) } : null, D5 = prev.length >= 5 ? { h: Math.max(...prev.slice(-5).flatMap((x) => x.map((b) => b.h))), l: Math.min(...prev.slice(-5).flatMap((x) => x.map((b) => b.l))) } : null;
  const on = bars.filter((b) => kindOf(b.en) === 'GLOBEX'), ON = on.length ? { h: Math.max(...on.map((b) => b.h)), l: Math.min(...on.map((b) => b.l)) } : null;
  for (const kind of ['GLOBEX', 'RTH']) {
    const kb = bars.filter((b) => b.comp && kindOf(b.en) === kind), C = kind === 'RTH' ? C_RTH : C_GLX, dt = kb.map((b) => b.en - b.st), last = {}, evIdx = [], ctrl = [], rl = { 10: 0, 15: 0, 30: 0 }; let sessH = -Infinity, sessL = Infinity; const pend = [];
    for (let i = 0; i < kb.length; i++) {
      for (const T of TS) rl[T] = dt[i] <= T ? rl[T] + 1 : 0;
      if (i >= 3 && i + 1 < kb.length && kb[i].en - kb[i - 3].en <= 3600) {
        const w = kb.filter((x) => x.en <= kb[i].en && x.en > kb[i].en - 3600); let mx = -Infinity, mn = Infinity; for (const x of w) { mx = Math.max(mx, x.h); mn = Math.min(mn, x.l); } const V = mx - mn, net3 = kb[i].c - kb[i - 2].o;
        const todo = []; for (const T of TS) if (rl[T] >= 1 && rl[T] <= KMAX) todo.push(['EV', T, rl[T]]); if (dt[i] > 30 && dt[i - 1] > 30 && dt[i - 2] > 30) todo.push(['CTRL', 0, 0]);
        if (w.length >= 5 && V > 0 && net3 !== 0 && todo.length) {
          const A = C * V, e = kb[i].c, lv = []; if (PD) lv.push(PD.h, PD.l); if (D5) lv.push(D5.h, D5.l); if (kind === 'RTH' && ON) lv.push(ON.h, ON.l); if (Number.isFinite(sessH) && i > 3) lv.push(sessH, sessL);
          for (const [t, T, k] of todo) { const key = t + T + '_' + k; if (i - (last[key] ?? -99) < SKIP) continue; last[key] = i; const net = t === 'EV' ? kb[i].c - kb[i - k + 1 < 0 ? 0 : i - k + 1].o : net3, b = Math.sign(net); if (b === 0) continue;
            const near = lv.filter((L) => Math.abs(L - e) <= 0.5 * V).sort((x, y) => Math.abs(x - e) - Math.abs(y - e))[0], atLevel = near !== undefined ? 1 : 0, lvlDir = near === undefined ? 0 : (Math.sign(near - e) === b ? 1 : -1), Tn = firstPassage(kb, i, e, -b, A), Kn = firstPassage(kb, i, e, b, A);
            const line = [d, kind, t, T, k, bucketOf(kind, kb[i].en), d < halfCut ? 1 : 2, b, e.toFixed(2), A.toFixed(2), V.toFixed(2), (Math.abs(net3) / V).toFixed(4), atLevel, lvlDir, Tn.p1.toFixed(2), Kn.p1.toFixed(2), Tn.p2.toFixed(2), Kn.p2.toFixed(2), Tn.R.toFixed(3), Kn.R.toFixed(3), kb[i].en.toFixed(1), dt[i - 2].toFixed(1), dt[i - 1].toFixed(1), dt[i].toFixed(1), dt[i - 3].toFixed(1), (kb[i].h - kb[i].l).toFixed(2), (i + 1 < kb.length ? (b * (kb[i].c - kb[i + 1].c) / Math.max(kb[i].h - kb[i].l, 0.25)).toFixed(3) : ''), (i + 1 < kb.length ? dt[i + 1].toFixed(1) : ''), (Tn.j1 >= 0 ? (kb[Tn.j1].en - kb[i].en).toFixed(1) : ''), (Tn.j1 >= 0 ? Tn.j1 - i : ''), ...(i + 2 < kb.length ? (() => { const F = firstPassage(kb, i + 1, kb[i + 1].c, -b, A); return [F.j1 >= 0 ? 1 : 0, F.res ? 1 : 0]; })() : ['', ''])].join(',');
            if (t === 'CTRL') ctrl.push({ i, line }); else { rows.push(line); if (T === 15 && k >= 3) evIdx.push(i); } }
        } }
      if (i >= 3) { sessH = Math.max(sessH, kb[i - 3].h); sessL = Math.min(sessL, kb[i - 3].l); }
    }
    for (const r of ctrl) if (!evIdx.some((j) => Math.abs(j - r.i) <= 20)) rows.push(r.line);
  }
  prev.push(bars); if (prev.length > 6) prev.shift();
}
fs.writeFileSync(OUT + OUTFILE, rows.join('\n') + '\n'); console.log('rows written', rows.length - 1); process.exit(0);
