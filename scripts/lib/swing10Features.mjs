// Shared swing10 machinery (extracted 2026-11-15 from scripts/swing10_regime.mjs so the regime and confound scripts share one detector, cv-079): bars loader, streaming swing10 / ATR /
// volume features at each fire's last completed bar (cv-118), rolling same-clock-minute ranks, fade-fire loader. Sealed window 2025-05-17..2026-06-14 is never read.
import { query } from '../../server/db.js';
import { MTM_CLAUSE } from '../backtest_setup_status.mjs';
import { isInsideNqRollWeek } from '../../server/services/acdShared.js';
export const NORM = process.env.SWING_NORM || '1m', LEN = Number(process.env.SWING_LEN || 10), ATR_N = 14, HIST_DAYS = 60, MIN_PRIOR_DAYS = 15, MIN_PRIOR_FIRES = 50;
export const PERIODS = [
  { name: 'FORWARD-ERA', bars: ['2026-06-15', '2026-11-15'], fires: ['2026-07-09', '2026-11-14'], origins: `('ACTIVE','SHADOW')` },
  { name: 'EXPLORE-BACKFILL', bars: ['2023-09-01', '2025-05-17'], fires: ['2023-11-16', '2025-05-16'], origins: `('BACKFILL')` },
];
export const BASIS = `${MTM_CLAUSE} AND ib_window_stale_basis IS NOT TRUE AND stale_entry_price_basis IS NOT TRUE AND late_fill_past_expiry_basis IS NOT TRUE AND bad_bars_basis IS NOT TRUE AND stale_levels_basis IS NOT TRUE`;
export const epochMin = (s) => Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10), +s.slice(11, 13), +s.slice(14, 16)) / 60000;
export const med = (a) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.floor(s.length / 2)] : NaN; };
export const mean = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : NaN), f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a');
let seed = 4242; export const rnd = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; };
export async function loadBars([a, b]) {   // month chunks, both bounds on every query (cv-009, hr-028)
  const D = { T: [], O: [], H: [], L: [], C: [], V: [], DATE: [], MOD: [] }; let cur = new Date(a + 'T00:00:00Z'); const end = new Date(b + 'T00:00:00Z');
  while (cur < end) { const nx = new Date(Math.min(end.getTime(), cur.getTime() + 31 * 86400000)), lo = cur.toISOString().slice(0, 10), hi = nx.toISOString().slice(0, 10);
    for (const r of (await query(`SELECT to_char(ts, 'YYYY-MM-DD HH24:MI:SS') t, open::float o, high::float h, low::float l, close::float c, COALESCE(volume, 0)::float v FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= $1::date AND ts < $2::date ORDER BY ts`, [lo, hi])).rows) {
      D.T.push(epochMin(r.t)); D.O.push(r.o); D.H.push(r.h); D.L.push(r.l); D.C.push(r.c); D.V.push(r.v); D.DATE.push(r.t.slice(0, 10)); D.MOD.push(+r.t.slice(11, 13) * 60 + +r.t.slice(14, 16)); }
    cur = nx; }
  return D;
}
export const lastLe = (T, x) => { let lo = 0, hi = T.length - 1, ans = -1; while (lo <= hi) { const m = (lo + hi) >> 1; if (T[m] <= x) { ans = m; lo = m + 1; } else hi = m - 1; } return ans; };
// rank of v among the same-clock-minute values of the previous <= HIST_DAYS dates (strictly earlier dates); null when fewer than MIN_PRIOR_DAYS
export function rankVs(store, mod, date, v) { const arr = store.get(mod); if (!arr) return null; const prior = []; for (let i = arr.length - 1; i >= 0 && prior.length < HIST_DAYS; i--) if (arr[i].d < date) prior.push(arr[i].v); if (prior.length < MIN_PRIOR_DAYS) return null; return prior.filter((x) => x < v).length / prior.length; }
export const terc = (r) => (r == null ? null : r < 1 / 3 ? 'low' : r < 2 / 3 ? 'mid' : 'high');
// ATR(14) over completed time buckets of `size` minutes; a bucket is finalised when the next one starts (a missing last minute cannot drop it).
export function mkBucket(size) {
  let b = null, atr = 0, n = 0, prev = null;
  return { feed(D, i) { const bk = Math.floor(D.MOD[i] / size);
      if (b && (b.date !== D.DATE[i] || b.bk !== bk)) { const tr = prev == null ? b.h - b.l : Math.max(b.h - b.l, Math.abs(b.h - prev), Math.abs(b.l - prev)); atr = n < ATR_N ? (atr * n + tr) / (n + 1) : (atr * (ATR_N - 1) + tr) / ATR_N; n++; prev = b.c; b = null; }
      if (!b) b = { date: D.DATE[i], bk, h: D.H[i], l: D.L[i], c: D.C[i] }; else { b.h = Math.max(b.h, D.H[i]); b.l = Math.min(b.l, D.L[i]); b.c = D.C[i]; } },
    reset() { b = null; prev = null; }, get atr() { return atr; }, get n() { return n; } };
}
// One streaming pass over the bars: swing10 active sets, 1-min ATR, 15-min ATR, trailing-60 volume. Features for each fire are read at its last completed bar c = last bar with ts <= floor(fired) - 1 minute (cv-118).
export function features(D, fires) {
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
      const behindPts = long ? Math.min(Infinity, ...lo.filter((x) => x < px).map((x) => px - x)) : Math.min(Infinity, ...hi.filter((x) => x > px).map((x) => x - px));   // placebo: the unbroken swing BEHIND the trade
      out.set(f.id, { px, px15: i >= 15 ? D.C[i - 15] : null, atr1, wallB: norm > 0 ? behindPts / norm : NaN, wall: norm > 0 ? wallPts / norm : NaN, rA: rankVs(atrStore, D.MOD[i], D.DATE[i], k15.atr), rV: rankVs(volStore, D.MOD[i], D.DATE[i], vSum) });
    }
    if (!atrStore.has(D.MOD[i])) atrStore.set(D.MOD[i], []); atrStore.get(D.MOD[i]).push({ d: D.DATE[i], v: k15.atr });   // the last COMPLETED 15-min ATR as of this clock minute, for the same-minute history
    if (!volStore.has(D.MOD[i])) volStore.set(D.MOD[i], []); volStore.get(D.MOD[i]).push({ d: D.DATE[i], v: vSum });
  }
  return out;
}
export async function loadFires(per) {
  const rows = (await query(`SELECT id, setup_type, origin_status, trade_date::text d, fired_at::text fired_at, is_rth, actual_pnl::float pnl FROM active_setups WHERE setup_type ~ '_FADE_' AND bet_class IN ('VALUE_FADE','GLOBEX_LEVEL') AND is_cluster_primary
    AND actual_pnl IS NOT NULL AND origin_status IN ${per.origins} AND trade_date BETWEEN $1::date AND $2::date AND ${BASIS} AND NOT (fired_at::time >= '16:00' AND fired_at::time < '18:00') ORDER BY fired_at, id`, per.fires)).rows;
  return rows.filter((r) => !isInsideNqRollWeek(r.d)).map((r) => ({ ...r, dir: /_LONG/.test(r.setup_type) ? 1 : /_SHORT/.test(r.setup_type) ? -1 : 0, session: r.is_rth ? 'RTH' : 'GLOBEX' })).filter((r) => r.dir !== 0);
}

// Opening-hour confound rows (shared by scripts/swing10_confound.mjs and scripts/swing10_regression.mjs): FORWARD-ERA RTH fade fires with the tight / behind-wall labels (rolling past-only median cutoffs),
// prior-day / overnight range flags, level-distance and 15-minute-impulse terciles, ATR15 tercile and the setup-type-demeaned pnl.
export async function buildConfoundRows(per = PERIODS[0]) {
  const LEVELS = ['PD_HIGH', 'PD_LOW', 'PD_VAH', 'PD_VAL', 'PW_HIGH', 'PW_LOW', 'ONH', 'ONL'];
  const minOf = (t) => +t.slice(11, 13) * 60 + +t.slice(14, 16);
  const fires = (await loadFires(per)).filter((r) => r.session === 'RTH');
  const D = await loadBars(per.bars), feat = features(D, fires);
  const lv = new Map(); for (const r of (await query(`SELECT trade_date::text d, level_name n, price::float p FROM level_prices WHERE trade_date BETWEEN $1::date AND $2::date AND level_name = ANY($3)`, [per.fires[0], per.fires[1], LEVELS])).rows) { if (!lv.has(r.d)) lv.set(r.d, {}); lv.get(r.d)[r.n] = r.p; }
  let rows = []; for (const f of fires) { const x = feat.get(f.id); if (x && (Number.isFinite(x.wall) || x.wall === Infinity) && x.rA != null) rows.push({ ...f, ...x }); }
  // rolling tight cutoff (same as the regime script): median wall of the previous 60 calendar days' RTH fires, past only
  const cut = (r, key) => { const dMs = Date.parse(r.d + 'T00:00:00Z'), pool = rows.filter((q) => q.fired_at < r.fired_at && q.d < r.d && Date.parse(q.d + 'T00:00:00Z') >= dMs - HIST_DAYS * 86400000).map((q) => (q[key] === Infinity ? 1e9 : q[key])); return pool.length >= MIN_PRIOR_FIRES ? med(pool) : null; };
  const kept = []; for (const r of rows) { const c = cut(r, 'wall'), cb = cut(r, 'wallB'); if (c == null || cb == null) continue; const L = lv.get(r.d) || {}, px = r.px, long = r.dir > 0;
    const ahead = LEVELS.map((n) => L[n]).filter((v) => Number.isFinite(v) && (long ? v > px : v < px)).map((v) => Math.abs(v - px)), lvd = ahead.length && r.atr1 > 0 ? Math.min(...ahead) / r.atr1 : null;
    kept.push({ ...r, cutW: c, cutB: cb, tight: Number.isFinite(r.wall) && r.wall < c, tightB: Number.isFinite(r.wallB) && r.wallB < cb, lvd, inPd: L.PD_LOW != null && L.PD_HIGH != null ? (px >= L.PD_LOW && px <= L.PD_HIGH ? 1 : 0) : null, inOn: L.ONL != null && L.ONH != null ? (px >= L.ONL && px <= L.ONH ? 1 : 0) : null, m: minOf(r.fired_at) }); }
  // level-distance terciles from the past-only rolling distribution of the same stat
  for (const r of kept) { const dMs = Date.parse(r.d + 'T00:00:00Z'), pool = kept.filter((q) => q.lvd != null && q.d < r.d && Date.parse(q.d + 'T00:00:00Z') >= dMs - HIST_DAYS * 86400000).map((q) => q.lvd).sort((a, b) => a - b);
    r.lvT = r.lvd == null || pool.length < MIN_PRIOR_FIRES ? 'na' : r.lvd < pool[Math.floor(pool.length / 3)] ? 'near' : r.lvd < pool[Math.floor(2 * pool.length / 3)] ? 'mid' : 'far'; }
  const stm = new Map(); for (const r of kept) { if (!stm.has(r.setup_type)) stm.set(r.setup_type, []); stm.get(r.setup_type).push(r.pnl); } for (const r of kept) r.pnlD = r.pnl - mean(stm.get(r.setup_type));
  // A4 covariates (past-only rolling terciles): pre-fire 15-minute move size in 1m ATR (opening-drive impulse); the 15-minute ATR tercile comes from the rank `rA`
  for (const r of kept) r.imp = r.px15 != null && r.atr1 > 0 ? Math.abs(r.px - r.px15) / r.atr1 : null;
  for (const r of kept) { const dMs = Date.parse(r.d + 'T00:00:00Z'), pool = kept.filter((q) => q.imp != null && q.d < r.d && Date.parse(q.d + 'T00:00:00Z') >= dMs - HIST_DAYS * 86400000).map((q) => q.imp).sort((a, b) => a - b);
    r.impT = r.imp == null || pool.length < MIN_PRIOR_FIRES ? 'na' : r.imp < pool[Math.floor(pool.length / 3)] ? 'low' : r.imp < pool[Math.floor(2 * pool.length / 3)] ? 'mid' : 'high'; r.aT = r.rA == null ? 'na' : r.rA < 1 / 3 ? 'low' : r.rA < 2 / 3 ? 'mid' : 'high'; }
  return kept;
}
