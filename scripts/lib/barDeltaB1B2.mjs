// B1 / B2 bar-delta models, causal signal detection ONLY (no outcome logic beyond the forward-return lookup helper).
// Prereg: docs/BAR_DELTA_B1_B2_PREREG_20261124.md (family bar_delta_b1b2_20261124). Every constant below is copied from that prereg; none was tuned.
// Bars are stamped at their START (cv-118): a signal at bar index t is known at the close of t and enters at open[t+1].
import { query } from '../../server/db.js';
import { INSTRUMENTS } from '../../server/config/instruments.js';
import { shiftDays } from '../../server/lib/dateMath.js';
import { crossesStitch, touchesBadDate } from './nqRollStitch.mjs';

const MNQ = INSTRUMENTS.MNQ;
const SLIPPAGE_PTS = 1.0; // assumed ($2); the $2 commission comes from instruments.js (hr-005)
export const P = {
  DPP: MNQ.dollarsPerPoint,
  COST_PTS: MNQ.commissionPerRoundTrip / MNQ.dollarsPerPoint + SLIPPAGE_PTS, // 2.0
  COST_PTS_SENS: 3.0,
  H_PRIMARY: { B1: 10, B2: 15 },
  HORIZONS: [1, 3, 5, 10, 15, 20],
  MIN_T: 55, PRIOR_SESS: 20, MIN_PRIOR_SESS: 15, TOD_HALF: 2, MAD_SCALE: 1.4826,
  ARM: { RTH: { first: 4, last: 359, len: 390 }, GLX: { first: 29, last: 869, len: 930 } }, // signal-bar START idx (RTH 09:34..15:29, GLX 18:29..08:29, close 09:35..15:30 / 18:30..08:30)
  B1: { compress: 0.85, eff: 0.65, trLo: 1.0, trHi: 2.0, zvMin: 0.5, zdelta: 1.5, dpct: 0.15, zvol: 1.0, brk: 20 },
  B2: { zvExt: 1.5, zdelta: 1.5, zvol: 1.0, closePosLong: 0.55, closePosShort: 0.45, ext: 20 },
};

const addMin = (ts, n) => new Date(Date.parse(ts.replace(' ', 'T') + 'Z') + n * 60000).toISOString().slice(0, 19).replace('T', ' ');
const median = (a) => { const s = [...a].sort((x, y) => x - y), n = s.length; return n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2; };
export { median };

// ---------- loading (chunked, both ts bounds: cv-009, hr-028) ----------
export async function loadBars(fromDate, toDate) {
  const out = [];
  for (let cur = fromDate; cur < toDate;) {
    const nx = shiftDays(cur, 31) < toDate ? shiftDays(cur, 31) : toDate;
    const r = await query(`SELECT ts::text AS t, open::float AS o, high::float AS h, low::float AS l, close::float AS c, volume::float AS v,
        bid_volume::float AS bv, ask_volume::float AS av, contract FROM price_bars_primary
        WHERE symbol='NQ' AND ts >= $1::timestamp AND ts < $2::timestamp ORDER BY ts`, [cur, nx]);
    for (const x of r.rows) out.push(x);
    cur = nx;
  }
  return out;
}

// ---------- sessions: RTH 09:30 anchor, Globex 18:00 anchor, minute-of-session index ----------
export function buildSessions(bars) {
  const map = new Map();
  for (const b of bars) {
    const date = b.t.slice(0, 10), m = +b.t.slice(11, 13) * 60 + +b.t.slice(14, 16);
    let arm, key, idx;
    if (m >= 570 && m < 960) { arm = 'RTH'; key = date; idx = m - 570; }
    else if (m >= 1080) { arm = 'GLX'; key = date; idx = m - 1080; }
    else if (m < 570) { arm = 'GLX'; key = shiftDays(date, -1); idx = m + 360; }
    else continue; // 16:00-18:00 ET: no session
    const k = arm + '|' + key;
    let s = map.get(k);
    if (!s) {
      const L = P.ARM[arm].len, f = () => new Float64Array(L).fill(NaN);
      s = { arm, key, L, o: f(), h: f(), l: f(), c: f(), v: f(), d: f(), ts: new Array(L).fill(null), contract: new Array(L).fill(null) };
      map.set(k, s);
    }
    if (idx >= s.L) continue;
    s.o[idx] = b.o; s.h[idx] = b.h; s.l[idx] = b.l; s.c[idx] = b.c; s.v[idx] = b.v; s.d[idx] = b.av - b.bv; s.ts[idx] = b.t; s.contract[idx] = b.contract;
  }
  const out = { RTH: [], GLX: [] };
  for (const s of map.values()) out[s.arm].push(s);
  for (const a of ['RTH', 'GLX']) { out[a].sort((x, y) => (x.key < y.key ? -1 : 1)); out[a].forEach(prepare); }
  return out;
}

// per-session derived series: TR, ATR14 (EMA, SMA-seeded at the 14th valid bar, resets each session), VWAP and volume-weighted SD of TP
function prepare(s) {
  const L = s.L;
  s.tr = new Float64Array(L).fill(NaN); s.atr = new Float64Array(L).fill(NaN); s.vwap = new Float64Array(L).fill(NaN); s.sdv = new Float64Array(L).fill(NaN);
  let nValid = 0, seedSum = 0, atr = NaN, sv = 0, spv = 0, spv2 = 0, prevC = NaN;
  for (let i = 0; i < L; i++) {
    if (!Number.isFinite(s.c[i])) { s.atr[i] = atr; continue; }
    const hl = s.h[i] - s.l[i];
    s.tr[i] = Number.isFinite(prevC) ? Math.max(hl, Math.abs(s.h[i] - prevC), Math.abs(s.l[i] - prevC)) : hl;
    prevC = s.c[i];
    nValid++;
    if (nValid <= 14) { seedSum += s.tr[i]; if (nValid === 14) atr = seedSum / 14; }
    else atr = (2 / 15) * s.tr[i] + (1 - 2 / 15) * atr;
    s.atr[i] = atr;
    const tp = (s.h[i] + s.l[i] + s.c[i]) / 3, v = Math.max(s.v[i], 0);
    sv += v; spv += tp * v; spv2 += tp * tp * v;
    if (sv > 0) { const vw = spv / sv; s.vwap[i] = vw; s.sdv[i] = Math.sqrt(Math.max(spv2 / sv - vw * vw, 0)); }
  }
  s.totalVol = s.v.reduce((a, x) => a + (Number.isFinite(x) ? x : 0), 0);
}

// ---------- same-time-of-day baselines over the previous 20 SAME-ARM sessions (strictly earlier; never the current session) ----------
function priorSessions(S, si) { return S.slice(Math.max(0, si - P.PRIOR_SESS), si); }
function ztod(S, si, field, idx, x) {
  const vals = []; let sessWith = 0;
  for (const p of priorSessions(S, si)) {
    let any = false;
    for (let j = idx - P.TOD_HALF; j <= idx + P.TOD_HALF; j++) { if (j >= 0 && j < p.L && Number.isFinite(p[field][j])) { vals.push(p[field][j]); any = true; } }
    if (any) sessWith++;
  }
  if (sessWith < P.MIN_PRIOR_SESS) return { z: null, why: 'warmup' };
  const med = median(vals), mad = median(vals.map((v) => Math.abs(v - med)));
  if (!(mad > 0)) return { z: null, why: 'mad0' };
  return { z: (x - med) / (P.MAD_SCALE * mad) };
}
function sdFloor(S, si, idx) {
  const vals = priorSessions(S, si).map((p) => p.sdv[idx]).filter(Number.isFinite);
  return vals.length >= P.MIN_PRIOR_SESS ? median(vals) : null;
}
function zvwap(S, si, s, idx) {
  const fl = sdFloor(S, si, idx);
  if (fl == null || !Number.isFinite(s.sdv[idx]) || !Number.isFinite(s.vwap[idx])) return null;
  const sd = Math.max(s.sdv[idx], fl);
  return sd > 0 ? (s.c[idx] - s.vwap[idx]) / sd : null;
}
const finiteRange = (a, lo, hi) => { for (let i = lo; i <= hi; i++) if (!Number.isFinite(a[i])) return false; return true; };
const meanRange = (a, lo, hi) => { let t = 0; for (let i = lo; i <= hi; i++) t += a[i]; return t / (hi - lo + 1); };
const maxRange = (a, lo, hi) => { let m = -Infinity; for (let i = lo; i <= hi; i++) if (a[i] > m) m = a[i]; return m; };
const minRange = (a, lo, hi) => { let m = Infinity; for (let i = lo; i <= hi; i++) if (a[i] < m) m = a[i]; return m; };

// ---------- signals ----------
// B1 at bar t for one side (+1 long / -1 short). Cheap price tests first; baselines (which need 20 prior sessions) only for survivors.
function b1Side(S, si, s, t, side, cnt) {
  const q = P.B1;
  if (!finiteRange(s.tr, t - 50, t) || !finiteRange(s.h, t - q.brk, t - 1) || !finiteRange(s.l, t - q.brk, t - 1)) { cnt.missing++; return false; }
  if (!Number.isFinite(s.atr[t - 1]) || !Number.isFinite(s.c[t]) || !(s.v[t] > 0)) { cnt.missing++; return false; }
  if (!(meanRange(s.tr, t - 5, t - 1) <= q.compress * meanRange(s.tr, t - 50, t - 1))) return false;
  const brk = side > 0 ? s.c[t] > maxRange(s.h, t - q.brk, t - 1) : s.c[t] < minRange(s.l, t - q.brk, t - 1);
  if (!brk) return false;
  const eff = Math.abs(s.c[t] - s.o[t]) / Math.max(s.tr[t], 0.25);
  if (eff < q.eff || s.tr[t] < q.trLo * s.atr[t - 1] || s.tr[t] > q.trHi * s.atr[t - 1]) return false;
  if (side * (s.d[t] / Math.max(s.v[t], 1)) < q.dpct) return false;
  const zv = zvwap(S, si, s, t);
  if (zv == null) { cnt.warmup++; return false; }
  if (side * zv < q.zvMin) return false;
  const zd = ztod(S, si, 'd', t, s.d[t]); if (zd.z == null) { cnt[zd.why]++; return false; }
  if (side * zd.z < q.zdelta) return false;
  const zl = ztod(S, si, 'v', t, s.v[t]); if (zl.z == null) { cnt[zl.why]++; return false; }
  return zl.z >= q.zvol;
}
// B2: trap bar t-1, confirmation flip bar t.
function b2Side(S, si, s, t, side, cnt) {
  const q = P.B2, p = t - 1;
  if (!finiteRange(s.h, t - q.ext - 1, t) || !finiteRange(s.l, t - q.ext - 1, t) || !Number.isFinite(s.c[t]) || !Number.isFinite(s.c[p]) || !(s.v[p] > 0)) { cnt.missing++; return false; }
  const sweep = side > 0 ? s.l[p] <= minRange(s.l, t - q.ext - 1, t - 2) : s.h[p] >= maxRange(s.h, t - q.ext - 1, t - 2);
  if (!sweep) return false;
  const closePos = (s.c[p] - s.l[p]) / Math.max(s.h[p] - s.l[p], 0.25);
  if (side > 0 ? closePos < q.closePosLong : closePos > q.closePosShort) return false;
  const flip = side > 0 ? (s.c[t] > s.o[t] && s.c[t] > s.c[p] && s.l[t] >= s.l[p] && s.d[t] > 0) : (s.c[t] < s.o[t] && s.c[t] < s.c[p] && s.h[t] <= s.h[p] && s.d[t] < 0);
  if (!flip) return false;
  const zv = zvwap(S, si, s, p);
  if (zv == null) { cnt.warmup++; return false; }
  if (side * zv > -q.zvExt) return false; // long: zv <= -1.5 ; short: zv >= +1.5
  const zd = ztod(S, si, 'd', p, s.d[p]); if (zd.z == null) { cnt[zd.why]++; return false; }
  if (side > 0 ? zd.z > -q.zdelta : zd.z < q.zdelta) return false; // long: heavy selling (z <= -1.5); short: heavy buying (z >= +1.5)
  const zl = ztod(S, si, 'v', p, s.v[p]); if (zl.z == null) { cnt[zl.why]++; return false; }
  return zl.z >= q.zvol;
}

// All signals of one model in one arm, chronological, one position at a time (a signal blocks the next t < t+H; the same de-overlap serves the directional and any bracket test).
export function detectSignals(sessions, model, arm, stitchData, { fromDate = '0000-00-00', toDate = '9999-99-99' } = {}) {
  const S = sessions[arm], H = P.H_PRIMARY[model], W = P.ARM[arm], out = [];
  const cnt = { warmup: 0, mad0: 0, missing: 0, roll: 0, noExit: 0, signals: 0 };
  for (let si = 0; si < S.length; si++) {
    const s = S[si];
    if (s.key < fromDate || s.key >= toDate) continue;
    let blockedUntil = -1;
    for (let t = Math.max(P.MIN_T, W.first); t <= W.last; t++) {
      if (t < blockedUntil || !Number.isFinite(s.o[t])) continue;
      const side = [1, -1].find((sd) => (model === 'B1' ? b1Side(S, si, s, t, sd, cnt) : b2Side(S, si, s, t, sd, cnt)));
      if (!side) continue;
      if (!Number.isFinite(s.o[t + 1]) || !Number.isFinite(s.c[t + H]) || !Number.isFinite(s.atr[t])) { cnt.noExit++; continue; }
      const t0 = addMin(s.ts[t], -60), t1 = addMin(s.ts[t], H + 1);
      if (crossesStitch(stitchData, t0, t1) || touchesBadDate(stitchData, t0, t1)) { cnt.roll++; continue; }
      blockedUntil = t + H; cnt.signals++;
      out.push({ model, arm, key: s.key, si, t, side, ts: s.ts[t], idxInSession: t });
    }
  }
  return { signals: out, counts: cnt };
}

// Forward return for a signal at horizon h (net of cost, in points / ATR / dollars). null when the exit bar is missing.
export function outcome(sessions, sig, h, costPts = P.COST_PTS) {
  const s = sessions[sig.arm][sig.si], t = sig.t, atr = s.atr[t];
  if (!Number.isFinite(s.o[t + 1]) || !Number.isFinite(s.c[t + h])) return null;
  const gross = sig.side * (s.c[t + h] - s.o[t + 1]);
  const net = gross - costPts;
  return { gross, net, atr, rNet: net / atr, usd: net * P.DPP };
}
