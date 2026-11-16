// push-v1: RAW features of the push state per 500-volume-bar close (docs/PUSH_STATE_GATE_DESIGN_20261116.md A2 + A2.1). PURE: no DB, no clock; only bars <= the event bar are read (prefix-invariance is a unit test).
// Standardisation against the prior sessions and the state rule live in pushStateV1Std.mjs. Bars: { st, en (seconds after 18:00 ET of the previous calendar day), o, h, l, c, vol, bid, ask, n, comp, vp: [[px, vol], ...] }.
import fs from 'node:fs';
export const VERSION = 'push-v1';
export const PARAMS = Object.freeze({ WIN_BARS: 24, WIN_SEC: 3600, MIN_BARS: 6, MIN_VA_BARS: 12, MIN_MOVE: 0.25, RANGE_FLOOR: 0.25, RTH0: 55800, RTH1: 79200, OR5_END: 56100 });
export const FEATS = ['D', 'S', 'V', 'R', 'Q', 'P', 'E', 'M', 'F'];
export const AXES = { A: ['D', 'S', 'V'], B: ['R', 'Q', 'P'], C: ['E', 'M', 'F'] };
export const MAGNITUDE = new Set(['Q', 'P']);   // direction-conditional magnitudes; every other feature carries its own sign
export const REQUIRED = ['D', 'S', 'R', 'Q', 'P', 'E', 'F'];   // V and M may be omitted (A2.1); a missing REQUIRED baseline is WARMUP
export function parseSession(barsText, vapText) {
  const bars = barsText.trim().split('\n').map((l) => { const c = l.split('\t'); return { st: +c[1], en: +c[2], o: +c[3], h: +c[4], l: +c[5], c: +c[6], vol: +c[7], bid: +c[8], ask: +c[9], n: +c[10], comp: c[11] === '1', vp: [] }; });
  for (const l of vapText.split('\n')) { if (!l) continue; const c = l.split('\t'); bars[+c[0]].vp.push([+c[1], +c[2]]); }
  return bars;
}
export function kindOf(en) { const mod = Math.floor(((64800 + en) % 86400) / 60); return mod >= 570 && mod < 960 ? 'RTH' : (mod >= 1080 || mod < 570 ? 'GLOBEX' : null); }
export const sessionMinute = (kind, en) => (kind === 'RTH' ? (en - PARAMS.RTH0) / 60 : en / 60);
const tk = (px) => Math.round(px * 4);
const pocOf = (map) => { let best = -1, ps = []; for (const [p, v] of map) { if (v > best) { best = v; ps = [p]; } else if (v === best) ps.push(p); } return ps.length ? ps.reduce((a, b) => a + b, 0) / ps.length : NaN; };
const HIST = new Float64Array(400000);   // value-area histogram on the 0.25 tick grid (prefix profile for V); reset per session
function mkPrefix() {
  const touched = []; let total = 0, lo = Infinity, hi = -Infinity;
  return {
    add(vp) { for (const [px, v] of vp) { const t = tk(px); if (HIST[t] === 0) touched.push(t); HIST[t] += v; total += v; if (t < lo) lo = t; if (t > hi) hi = t; } },
    va() {   // 70 percent value area from the POC, larger neighbour first (the computeProfile rule, single non-empty levels); tied maxima: the tied level nearest the volume-weighted centroid (mirror-symmetric)
      if (!touched.length || total <= 0) return null; let pocV = -1, cen = 0; for (const t of touched) { if (HIST[t] > pocV) pocV = HIST[t]; cen += t * HIST[t]; } cen /= total;
      let pocT = -1, bd = Infinity; for (const t of touched) if (HIST[t] === pocV && Math.abs(t - cen) < bd) { bd = Math.abs(t - cen); pocT = t; }
      let up = pocT, dn = pocT, acc = pocV;
      while (acc < 0.7 * total) { let u = up + 1; while (u <= hi && HIST[u] === 0) u++; let d = dn - 1; while (d >= lo && HIST[d] === 0) d--; const uv = u <= hi ? HIST[u] : -1, dv = d >= lo ? HIST[d] : -1; if (uv < 0 && dv < 0) break; if (uv === dv) { up = u; dn = d; acc += uv + dv; } else if (uv > dv) { up = u; acc += uv; } else { dn = d; acc += dv; } }   // equal neighbours: take both (mirror symmetry; computeProfile takes the upper one)
      return { vah: up / 4, val: dn / 4 };
    },
    reset() { for (const t of touched) HIST[t] = 0; touched.length = 0; },
  };
}
// ctx: { priorDay: {hi, lo} | null, globexHL: {hi, lo} | null (used in RTH), or5: {hi, lo} | null (RTH only), walls: (t0Sec) => {hi: [], lo: []} | null }
// Returns events (one per COMPLETE bar of the requested kind): { en, m, n, valid, reason, dir, raw: Float64Array(9) (NaN = omitted) }
export function rawEvents(bars, kind, ctx = {}) {
  const P = PARAMS, kb = []; for (let i = 0; i < bars.length; i++) if (kindOf(bars[i].en) === kind) kb.push(i);
  const out = [], pfx = mkPrefix(); let pw = 0, pfxN = 0, pfxMax = -Infinity, pfxMin = Infinity;
  try {
    for (let p = 0; p < kb.length; p++) {
      const eb = bars[kb[p]]; if (!eb.comp) continue;
      let s = p; while (s - 1 >= 0 && p - (s - 1) < P.WIN_BARS && bars[kb[s - 1]].comp && eb.en - bars[kb[s - 1]].en <= P.WIN_SEC) s--;
      const n = p - s + 1, ev = { en: eb.en, m: sessionMinute(kind, eb.en), n, valid: false, reason: null, dir: 0, raw: new Float64Array(9).fill(NaN) };
      out.push(ev); if (n < P.MIN_BARS) { ev.reason = 'THIN'; continue; }
      const W = []; for (let k = s; k <= p; k++) W.push(bars[kb[k]]);
      const net = W[n - 1].c - W[0].o; if (Math.abs(net) < P.MIN_MOVE) { ev.reason = 'ZERO_MOVE'; continue; }
      while (pw < s) { const b = bars[kb[pw]]; pfx.add(b.vp); if (b.h > pfxMax) pfxMax = b.h; if (b.l < pfxMin) pfxMin = b.l; pfxN++; pw++; }
      const dir = Math.sign(net); ev.valid = true; ev.dir = dir;
      let mx = -Infinity, mn = Infinity, ups = 0, sa = 0, sb = 0, sv = 0, run = dir > 0 ? -Infinity : Infinity, pb = 0; const wm = new Map();
      for (const b of W) { if (b.h > mx) mx = b.h; if (b.l < mn) mn = b.l; ups += b.c > b.o ? 1 : (b.c === b.o ? 0.5 : 0); sa += b.ask; sb += b.bid; sv += b.vol; for (const [px, v] of b.vp) wm.set(px, (wm.get(px) || 0) + v);
        if (dir > 0) { if (b.c > run) run = b.c; pb = Math.max(pb, run - b.c); } else { if (b.c < run) run = b.c; pb = Math.max(pb, b.c - run); } }
      const range = Math.max(mx - mn, P.RANGE_FLOOR), pocW = pocOf(wm), cl = W[n - 1].c, o0 = W[0].o, t0 = W[0].st, r = ev.raw;
      r[0] = net;   // D
      const lv = new Set(); const addL = (x) => { if (Number.isFinite(x)) lv.add(tk(x)); };
      if (ctx.priorDay) { addL(ctx.priorDay.hi); addL(ctx.priorDay.lo); }
      if (pfxN > 0) { addL(pfxMax); addL(pfxMin); }
      if (kind === 'RTH' && ctx.globexHL) { addL(ctx.globexHL.hi); addL(ctx.globexHL.lo); }
      if (kind === 'RTH' && ctx.or5 && t0 >= P.OR5_END) { addL(ctx.or5.hi); addL(ctx.or5.lo); }
      if (ctx.walls) { const w = ctx.walls(t0); if (w) { for (const x of w.hi) addL(x); for (const x of w.lo) addL(x); } }
      let up = 0, dn = 0; for (const t of lv) { const L = t / 4; if (L > o0 && mx > L) up++; else if (L < o0 && mn < L) dn++; }
      r[1] = up - dn;   // S
      if (pfxN >= P.MIN_VA_BARS) { const va = pfx.va(); if (va) r[2] = cl > va.vah ? (cl - va.vah) / range : (cl < va.val ? (cl - va.val) / range : 0); }   // V
      r[3] = 2 * (ups / n - 0.5);                                            // R
      r[4] = 1 - Math.min(1, pb / Math.abs(net));                            // Q (magnitude, std = dir x midrank)
      r[5] = n / Math.max(W[n - 1].en - W[0].st, 0.01);                      // P speed (magnitude)
      r[6] = sv > 0 ? (sa - sb) / sv : NaN;                                  // E
      if (s >= n) { const pm = new Map(); for (let k = s - n; k < s; k++) for (const [px, v] of bars[kb[k]].vp) pm.set(px, (pm.get(px) || 0) + v); const pp = pocOf(pm); if (Number.isFinite(pp)) r[7] = (pocW - pp) / range; }   // M
      r[8] = (cl - pocW) / range;                                            // F
    }
  } finally { pfx.reset(); }
  return out;
}
export function loadSessionFiles(dir, date) {
  const b = `${dir}/${date}.bars.tsv`, v = `${dir}/${date}.vap.tsv`; if (!fs.existsSync(b) || !fs.existsSync(v)) return null;
  return parseSession(fs.readFileSync(b, 'utf8'), fs.readFileSync(v, 'utf8'));
}
