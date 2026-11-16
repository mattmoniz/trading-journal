// Unit tests for push-v1 (docs/PUSH_STATE_GATE_DESIGN_20261116.md F6 step 2). Outcome-blind: reads only bar files and 1-minute market bars. Usage: ulimit -v 6000000; node scripts/test_push_state.mjs
import fs from 'node:fs';
import { rawEvents, loadSessionFiles, kindOf } from './lib/pushStateV1.mjs';
import { buildChain } from './lib/pushStateChain.mjs';
import { makeWallStream } from './lib/swing10Walls.mjs';
import { loadBars, features, epochMin, lastLe } from './lib/swing10Features.mjs';
const DIR = new URL('../scratch/volbars500_forward_20261116/', import.meta.url).pathname;
const dates = fs.readdirSync(DIR).filter((f) => f.endsWith('.bars.tsv')).map((f) => f.slice(0, 10)).sort();
let fails = 0; const ok = (c, m) => { console.log((c ? 'PASS ' : 'FAIL ') + m); if (!c) fails++; };
const same = (a, b) => (Number.isNaN(a) && Number.isNaN(b)) || Math.abs(a - b) <= 1e-9 * (1 + Math.abs(a) + Math.abs(b));
// ---- T1: swing10 wall parity with swing10Features.features()
{ const D = await loadBars(['2026-06-15', '2026-09-15']), fires = []; let s = 7;
  const rnd = () => { s = (s * 1664525 + 1013904223) % 4294967296; return s / 4294967296; };
  for (let k = 0; k < 1200; k++) { const i = 200 + Math.floor(rnd() * (D.T.length - 400)), d = D.DATE[i]; if (D.MOD[i] < 575 || D.MOD[i] > 940) continue; const mm = D.MOD[i]; fires.push({ id: k, fired_at: `${d} ${String(Math.floor(mm / 60)).padStart(2, '0')}:${String(mm % 60).padStart(2, '0')}:30`, dir: rnd() < 0.5 ? 1 : -1 }); }
  const out = features(D, fires), st = makeWallStream(D); let cmp = 0, bad = 0;
  for (const f of fires.sort((a, b) => (a.fired_at < b.fired_at ? -1 : 1))) { const o = out.get(f.id); if (!o) continue; const c = lastLe(D.T, epochMin(f.fired_at) - 1); st.advanceTo(c); const px = D.C[c];
    const mine = f.dir > 0 ? Math.min(Infinity, ...st.hi.filter((x) => x > px).map((x) => x - px)) : Math.min(Infinity, ...st.lo.filter((x) => x < px).map((x) => px - x)), theirs = o.wall * o.atr1;
    cmp++; if (!(Number.isFinite(theirs) ? Math.abs(mine - theirs) < 1e-6 : !Number.isFinite(mine))) bad++; }
  ok(cmp >= 100 && bad === 0, `T1 wall stream parity with swing10Features.features(): ${cmp} fires compared, ${bad} differences`); }
// ---- T2: prefix invariance (adding LATER bars never changes an earlier event), no walls
{ let n = 0, bad = 0; for (const d of [dates[5], dates[40], dates[80]]) { const bars = loadSessionFiles(DIR, d);
    for (const kind of ['GLOBEX', 'RTH']) { const full = rawEvents(bars, kind, {}); const idxs = bars.map((b, i) => (kindOf(b.en) === kind ? i : -1)).filter((i) => i >= 0);
      for (let q = 0; q < 40; q++) { const e = Math.floor((q + 0.5) * full.length / 40), cut = idxs[e], part = rawEvents(bars.slice(0, cut + 1), kind, {}), a = full[e], b = part[part.length - 1]; if (!a || !b) continue; n++;
        if (a.valid !== b.valid || a.reason !== b.reason || a.raw.some((x, k) => !same(x, b.raw[k]))) bad++; } } }
  ok(n >= 200 && bad === 0, `T2 prefix invariance: ${n} events re-computed on truncated sessions, ${bad} differences`); }
// ---- T3: mirror symmetry of the whole chain (walls off): every price reflected, bid / ask swapped
{ const sub = dates.slice(0, 75), A = buildChain({ dir: DIR, dates: sub }), B = buildChain({ dir: DIR, dates: sub, mirror: true }); let n = 0, bad = 0, strong = 0; const flip = { UP_STRONG: 'DOWN_STRONG', DOWN_STRONG: 'UP_STRONG', NONE: 'NONE' };
  for (const kind of ['GLOBEX', 'RTH']) for (let j = 0; j < A[kind].length; j++) for (let i = 0; i < A[kind][j].ev.length; i++) { const a = A[kind][j].ev[i], b = B[kind][j].ev[i]; n++;
    let g = a.valid === b.valid && a.reason === b.reason && a.state === flip[b.state] && same(a.dir, -b.dir);
    if (g && a.valid) { for (const k of [0, 1, 2, 3, 6, 7, 8]) if (!same(a.raw[k], -b.raw[k])) g = false; for (const k of [4, 5]) if (!same(a.raw[k], b.raw[k])) g = false; if (Number.isFinite(a.score) && !same(a.score, -b.score)) g = false; if (a.state !== 'NONE') strong++; }
    if (!g) bad++; }
  ok(n > 10000 && bad === 0 && strong > 0, `T3 mirror symmetry: ${n} events compared, ${bad} differences, ${strong} STRONG states mirrored`); }
// ---- T4/T5/T6: constructed sessions
{ const mk = (k, step, gapSec, o0 = 20000) => { const bars = []; let c = o0, t = 0; for (let i = 0; i < k; i++) { const o = c; c = o + step; bars.push({ st: t, en: t + gapSec, o, h: Math.max(o, c) + 0.25, l: Math.min(o, c) - 0.25, c, vol: 500, bid: 200, ask: 300, n: 100, comp: true, vp: [[o, 250], [c, 250]] }); t += gapSec; } return bars; };
  const shift = (bars, s) => bars.map((b) => ({ ...b, st: b.st + s, en: b.en + s }));   // place the constructed session in RTH: 09:30 ET = 55800 s after 18:00
  const up = rawEvents(shift(mk(30, 2, 30), 55800), 'RTH', {}), last = up[up.length - 1];
  ok(last.valid && last.dir === 1 && last.raw[0] > 0 && last.raw[3] === 1 && last.raw[4] === 1 && last.raw[6] > 0 && last.raw[5] > 0, `T4 clean up-trend: D ${last.raw[0]} R ${last.raw[3]} Q ${last.raw[4]} E ${last.raw[6].toFixed(3)} P ${last.raw[5].toFixed(4)}`);
  const dn = rawEvents(shift(mk(30, -2, 30), 55800), 'RTH', {}), ld = dn[dn.length - 1]; ok(ld.dir === -1 && ld.raw[0] < 0 && ld.raw[3] === -1 && ld.raw[4] === 1, `T4b clean down-trend signs: D ${ld.raw[0]} R ${ld.raw[3]} Q ${ld.raw[4]}`);
  const slow = rawEvents(shift(mk(30, 2, 900), 55800), 'RTH', {}), ls = slow[slow.length - 1]; ok(!ls.valid && ls.reason === 'THIN', `T5 clock cap: 15-minute bars leave only ${ls.n} bars inside 60 minutes -> ${ls.reason}`);
  const flat = rawEvents(shift(mk(30, 0, 30), 55800), 'RTH', {}), lf = flat[flat.length - 1]; ok(!lf.valid && lf.reason === 'ZERO_MOVE', `T6 flat window -> ${lf.reason}`);
  const early = rawEvents(shift(mk(4, 2, 30), 55800), 'RTH', {}), le = early[early.length - 1]; ok(!le.valid && le.reason === 'THIN', `T7 fewer than 6 bars -> ${le.reason}`); }
console.log(fails ? `\n${fails} TEST(S) FAILED` : '\nall push-v1 tests passed'); process.exit(fails ? 1 : 0);
