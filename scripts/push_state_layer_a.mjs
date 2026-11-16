// push-v1 LAYER A (docs/PUSH_STATE_GATE_DESIGN_20261116.md A2 F4, A3): does a STRONG push continue? Raw 500V bars only, no setups, no setup outcomes. One counted horizon: the signed return over the NEXT 12 complete bars of the same session kind,
// measured from the closing bar of the state, in the direction of the state (STRONG) or of the window's net move (NONE events, the clock-matched control). State onsets are thinned to one per 12 bars. Hour-stratified difference STRONG minus NONE,
// day-blocked (session) bootstrap, 20,000 resamples. Four counted tests (explore / forward x RTH / Globex), Holm 0.10 over them, one-sided (continuation > control). Layer A explains the mechanism; it can never veto Layer B (A1-1).
// Usage: ulimit -v 6000000; node scripts/push_state_layer_a.mjs   (needs scratch/push_state_v1/{explore,forward}.events.tsv)
import fs from 'node:fs';
import { logLook } from './lib/look_ledger.mjs';
import { loadSessionFiles, kindOf } from './lib/pushStateV1.mjs';
import { rnd } from './lib/payoffSim.mjs';
const ROOT = new URL('..', import.meta.url).pathname, H = 12, BOOT = 20000, f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a');
console.log('look logged:', await logLook({ family: 'push_state_layer_a_20261116', dataWindow: 'explore 2023-03-07..2025-05-16 and forward 2026-06-15..2026-11-13 500V bars; sealed window untouched; no setup outcome read', kind: 'EXPLORE', tests: 4, label: 'push-v1 Layer A: continuation after a STRONG push versus the clock-matched control, 12 bars', script: 'scripts/push_state_layer_a.mjs', prereg: 'docs/PUSH_STATE_GATE_DESIGN_20261116.md A2 F4 + A3' }));
const hourOf = (kind, en) => Math.floor(((64800 + en) % 86400) / 3600);
function run(chain) {
  const dir = ROOT + (chain === 'forward' ? 'scratch/volbars500_forward_20261116/' : 'scratch/volbars500_full_20261028/');
  const lines = fs.readFileSync(ROOT + `scratch/push_state_v1/${chain}.events.tsv`, 'utf8').trim().split('\n'), ix = Object.fromEntries(lines[0].split('\t').map((h, i) => [h, i]));
  const byDate = new Map(); for (const l of lines.slice(1)) { const c = l.split('\t'); if (c[ix.reason] === 'WARMUP') continue; const k = c[ix.d]; if (!byDate.has(k)) byDate.set(k, []); byDate.get(k).push({ kind: c[ix.kind], en: +c[ix.en], state: c[ix.state], net: +c[ix.D] }); }
  const out = { RTH: [], GLOBEX: [] };   // per session: { key, strata: Map(hour -> [sumS, nS, sumN, nN]), strongRet: [..] }
  for (const [d, evs] of [...byDate.entries()].sort()) {
    const bars = loadSessionFiles(dir, d); if (!bars) continue;
    for (const kind of ['GLOBEX', 'RTH']) {
      const kb = []; for (let i = 0; i < bars.length; i++) if (kindOf(bars[i].en) === kind && bars[i].comp) kb.push(i); const pos = new Map(kb.map((i, p) => [Number(bars[i].en.toFixed(1)), p]));   // the events file stores en with one decimal
      const ses = { key: d + kind, strata: new Map(), strong: [] }; let lastS = -1e9, lastN = -1e9;
      for (const e of evs.filter((x) => x.kind === kind).sort((a, b) => a.en - b.en)) {
        const p = pos.get(e.en); if (p == null || p + H >= kb.length) continue;
        const dirn = e.state === 'UP_STRONG' ? 1 : e.state === 'DOWN_STRONG' ? -1 : Math.sign(e.net); if (!dirn) continue;
        const ret = dirn * (bars[kb[p + H]].c - bars[kb[p]].c), strong = e.state !== 'NONE'; if (p - (strong ? lastS : lastN) < H) continue; if (strong) lastS = p; else lastN = p;
        const h = hourOf(kind, e.en); if (!ses.strata.has(h)) ses.strata.set(h, [0, 0, 0, 0]); const a = ses.strata.get(h); if (strong) { a[0] += ret; a[1]++; ses.strong.push(ret * 1); } else { a[2] += ret; a[3]++; } }
      if (ses.strata.size) out[kind].push(ses); } }
  return out;
}
const stat = (sessions, idxs) => { const agg = new Map(); for (const i of idxs) for (const [h, a] of sessions[i].strata) { if (!agg.has(h)) agg.set(h, [0, 0, 0, 0]); const g = agg.get(h); for (let k = 0; k < 4; k++) g[k] += a[k]; }
  let num = 0, wsum = 0, ms = 0, ns = 0, mn = 0, nn = 0; for (const [, g] of agg) { ms += g[0]; ns += g[1]; mn += g[2]; nn += g[3]; if (g[1] > 0 && g[3] > 0) { num += g[1] * (g[0] / g[1] - g[2] / g[3]); wsum += g[1]; } } return { diff: wsum ? num / wsum : NaN, mS: ns ? ms / ns : NaN, mN: nn ? mn / nn : NaN, nS: ns, nN: nn }; };
const results = [];
for (const chain of ['explore', 'forward']) { const o = run(chain);
  for (const kind of ['RTH', 'GLOBEX']) { const ss = o[kind], all = ss.map((_, i) => i), obs = stat(ss, all); const xs = [];
    for (let b = 0; b < BOOT; b++) { const idx = []; for (let k = 0; k < ss.length; k++) idx.push(Math.floor(rnd() * ss.length)); const s = stat(ss, idx); if (Number.isFinite(s.diff)) xs.push(s.diff); }
    xs.sort((a, b) => a - b); const p1 = (xs.filter((x) => x <= 0).length + 1) / (xs.length + 1), half = Math.floor(ss.length / 2), h1 = stat(ss, all.slice(0, half)), h2 = stat(ss, all.slice(half));
    const sr = []; for (const s of ss) for (const r of s.strong) sr.push(r); let rs = 0; const rsv = []; for (let rep = 0; rep < 5; rep++) { rs = 0; for (const r of sr) rs += (rnd() < 0.5 ? 1 : -1) * r; rsv.push(rs / sr.length); }
    results.push({ chain, kind, obs, lo10: xs[Math.floor(xs.length * 0.10)], lo05: xs[Math.floor(xs.length * 0.05)], hi95: xs[Math.floor(xs.length * 0.95)], se: Math.sqrt(xs.reduce((a, b) => a + (b - obs.diff) ** 2, 0) / xs.length), p1, h1: h1.diff, h2: h2.diff, nSess: ss.length, rsv }); } }
const ord = results.map((r, i) => ({ i, p: r.p1 })).sort((a, b) => a.p - b.p); let run2 = 0; ord.forEach((x, k) => { run2 = Math.max(run2, Math.min(1, x.p * (ord.length - k))); results[x.i].holm = run2; });
console.log(`\nLAYER A, next ${H} complete bars, signed in the push direction (points; 1 point = $2 for 1 MNQ). diff = STRONG minus clock-matched NONE (hour-stratified), one-sided: continuation > control\n`);
for (const r of results) console.log(`${r.chain.padEnd(8)} ${r.kind.padEnd(6)} STRONG mean ${f2(r.obs.mS)} pts (N ${r.obs.nS}) vs NONE mean ${f2(r.obs.mN)} (N ${r.obs.nN}) over ${r.nSess} sessions: diff ${f2(r.obs.diff)} [10th pct ${f2(r.lo10)}, 90% CI ${f2(r.lo05)}..${f2(r.hi95)}] SE ${f2(r.se)} p1 ${r.p1.toFixed(4)} Holm ${r.holm.toFixed(3)} | first half ${f2(r.h1)}, second half ${f2(r.h2)} | random-sign placebo means ${r.rsv.map(f2).join(' ')}`);
console.log('\nreading: diff > 0 = pushes CONTINUE more than the matched control (a gate against fades has a mechanism); diff < 0 = pushes REVERT (fades into a push are favoured); diff near 0 = no mechanism at this horizon. Layer A never vetoes Layer B.');
process.exit(0);
