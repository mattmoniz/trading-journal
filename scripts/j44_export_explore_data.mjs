// J43 Step 1: Export exact J33 primary Explore events + causal daily/1m context for Phase 1.
// Window: 2023-03-09..2025-05-16 ONLY (sealed 2025-05-17..2026-06-14 never touched; asserted on every read).
import fs from 'fs';
import path from 'path';
import { query } from '../server/db.js';
import { isInsideNqRollWeek } from '../server/services/acdShared.js';
import { classifyACDOpeningCall } from '../server/services/openingCallClassifier.js';
import { computeBalanceAndResolution, computeEntryPace } from '../server/services/flushMechanics.js';
import {
  PPT, COMM, IB_END_MOD, mean, percentile, pearson,
  evalFromTrigger, realistic,
} from './lib/flushStudyLib.mjs';
import { lb, addDay, sessionIndex } from './lib/pocJoinLoader.mjs';
import {
  loadCboeVxContracts, buildDailyVxSeries, buildCausalSessionRegimeLookup, assertNoSealed,
} from './lib/vxHistRegime.mjs';

const FROM = '2023-03-09';
const TO = '2025-05-16';
const HALF_A_END = '2024-04-12';
const HALF_B_START = '2024-04-15';
const WARMUP_FROM = '2022-08-15';

async function loadBoundedNqBars(fromWarmup, toEnd) {
  assertNoSealed([fromWarmup, toEnd], 'loadBoundedNqBars_args');
  const D = { T: [], TS: [], O: [], H: [], L: [], C: [], V: [], ALL_BARS: [] };
  let cur = new Date(fromWarmup + 'T00:00:00Z');
  const end = new Date(toEnd + 'T00:00:00Z');
  end.setUTCDate(end.getUTCDate() + 1);

  const modQueues = Array.from({ length: 1440 }, () => []);
  while (cur < end) {
    const nxt = new Date(cur);
    nxt.setUTCDate(nxt.getUTCDate() + 31);
    const boundStr = nxt > end ? end.toISOString().slice(0, 10) : nxt.toISOString().slice(0, 10);
    const curStr = cur.toISOString().slice(0, 10);
    const rows = (await query(
      `SELECT ts::text ts, open::float o, high::float h, low::float l, close::float c,
              COALESCE(volume, 0)::float v,
              (COALESCE(bid_volume, 0) + COALESCE(ask_volume, 0))::float bv,
              (EXTRACT(hour FROM ts)*60 + EXTRACT(minute FROM ts))::int mod
       FROM price_bars_primary
       WHERE symbol='NQ' AND ts >= $1::date AND ts < $2::date AND ts < '2025-05-17'::date
       ORDER BY ts ASC`,
      [curStr, boundStr],
    )).rows;
    assertNoSealed(rows.map((r) => r.ts.slice(0, 10)), 'price_bars_primary');

    for (const r of rows) {
      const d = r.ts.slice(0, 10);
      const tsEpoch = Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8, 10), +r.ts.slice(11, 13), +r.ts.slice(14, 16)) / 60000;
      D.TS.push(r.ts);
      D.T.push(tsEpoch);
      D.O.push(r.o);
      D.H.push(r.h);
      D.L.push(r.l);
      D.C.push(r.c);
      D.V.push(r.v);

      const q = modQueues[r.mod];
      let volZ = null;
      if (q.length >= 30) {
        const m = mean(q);
        const sd = Math.sqrt(mean(q.map((x) => (x - m) ** 2)));
        if (sd > 0) volZ = (r.bv - m) / sd;
      }
      q.push(r.bv);
      if (q.length > 90) q.shift();

      D.ALL_BARS.push({
        ts: new Date(r.ts.replace(' ', 'T') + 'Z'),
        tsStr: r.ts,
        date: d,
        mod: r.mod,
        open: r.o,
        high: r.h,
        low: r.l,
        close: r.c,
        volume: r.bv,
        volZ,
        _idx: D.ALL_BARS.length,
      });
    }
    cur = nxt;
  }
  return D;
}

async function loadBoundedLevels(fromWarmup, toEnd) {
  assertNoSealed([fromWarmup, toEnd], 'loadBoundedLevels_args');
  const rows = (await query(
    `SELECT trade_date::text AS d, level_name AS n, price::float AS p
     FROM level_prices
     WHERE trade_date >= $1::date AND trade_date <= $2::date AND trade_date < '2025-05-17'::date
     ORDER BY trade_date ASC`,
    [fromWarmup, toEnd],
  )).rows;
  assertNoSealed(rows.map((r) => r.d), 'level_prices');

  const levelsByDate = new Map();
  const dense = new Map();
  let cur = null;
  let latest = {};
  for (const r of rows) {
    if (r.d !== cur) {
      if (cur !== null) {
        levelsByDate.set(cur, { ...latest });
        dense.set(cur, { ...latest });
      }
      cur = r.d;
    }
    latest[r.n] = r.p;
  }
  if (cur !== null) {
    levelsByDate.set(cur, { ...latest });
    dense.set(cur, { ...latest });
  }
  const checkpoints = [...dense.keys()].sort();
  const getLevelsForDate = (td) => {
    let lo = 0, hi = checkpoints.length - 1, best = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (checkpoints[mid] <= td) { best = mid; lo = mid + 1; }
      else hi = mid - 1;
    }
    return best === -1 ? null : dense.get(checkpoints[best]);
  };
  return { levelsByDate, getLevelsForDate };
}

function computeAtr15(D) {
  const n = D.C.length;
  const tr = new Float64Array(n);
  const atr15 = new Float64Array(n);
  let sum = 0;
  for (let i = 0; i < n; i++) {
    const hl = D.H[i] - D.L[i];
    if (i === 0) {
      tr[i] = hl;
    } else {
      const hc = Math.abs(D.H[i] - D.C[i - 1]);
      const lc = Math.abs(D.L[i] - D.C[i - 1]);
      tr[i] = Math.max(hl, hc, lc);
    }
    sum += tr[i];
    if (i >= 15) sum -= tr[i - 15];
    atr15[i] = i >= 14 ? sum / 15 : sum / (i + 1);
  }
  return atr15;
}

// ── Exact J33 replay functions (emitting extra causal metadata: stopPts, dir, exitTs, globalEntryIdx) ──
function replayStopSweep(D, S, idxOf, levelsByDate) {
  const POKE = 3, LOOK = 10, MIN_BARS = 30, CONF = 30, EXT_MIN = 3, EXT_MAX = 50, BOUNCE = 15, BUF = 5, TGT_LIVE = 30;
  const SWEEP = [['ONL', 'LOW'], ['ONH', 'HIGH'], ['PD_LOW', 'LOW'], ['PD_HIGH', 'HIGH'], ['IB_LOW', 'LOW'], ['IB_HIGH', 'HIGH']];
  const CONFN = ['PD_VAH', 'PD_VAL', 'PD_POC', 'FLOOR_S1', 'FLOOR_R1', 'FLOOR_PIVOT', 'PW_LOW', 'PW_HIGH', 'PW_VAH', 'PW_VAL'];

  const lvl = new Map();
  for (const d of S.dates) {
    if (d < FROM || d > TO || !levelsByDate.has(d)) continue;
    const L0 = { ...levelsByDate.get(d) };
    const [a] = S.rth.get(d);
    const o = lb(D.TS, d + ' 00:00:00');
    let onl = Infinity, onh = -Infinity;
    for (let k = o; k < a; k++) {
      if (D.L[k] < onl) onl = D.L[k];
      if (D.H[k] > onh) onh = D.H[k];
    }
    if (onl < Infinity) { L0.ONL = onl; L0.ONH = onh; } else { delete L0.ONL; delete L0.ONH; }
    const j = S.dates.indexOf(d);
    if (j > 0) {
      const [pa, pb] = S.rth.get(S.dates[j - 1]);
      let lo = Infinity, hi = -Infinity;
      for (let k = pa; k < pb; k++) { if (D.L[k] < lo) lo = D.L[k]; if (D.H[k] > hi) hi = D.H[k]; }
      L0.PD_LOW = lo; L0.PD_HIGH = hi;
    }
    let il = Infinity, ih = -Infinity;
    for (let k = a; k < a + 60; k++) { if (D.L[k] < il) il = D.L[k]; if (D.H[k] > ih) ih = D.H[k]; }
    L0.IB_LOW = il; L0.IB_HIGH = ih;
    lvl.set(d, L0);
  }

  function simGen(i, entry, long, sd, tgtDist, exitIdx) {
    const stop = long ? entry - sd : entry + sd;
    const tgt = tgtDist ? (long ? entry + tgtDist : entry - tgtDist) : null;
    let mae = 0;
    for (let k = i + 1; k <= exitIdx; k++) {
      if (long ? D.L[k] <= stop : D.H[k] >= stop) {
        const fill = long ? Math.min(stop, D.O[k]) : Math.max(stop, D.O[k]);
        mae = Math.max(mae, long ? Math.max(0, entry - fill) : Math.max(0, fill - entry));
        return { how: 'STOP', pts: long ? fill - entry : entry - fill, k, mae, entry };
      }
      mae = Math.max(mae, long ? Math.max(0, entry - D.L[k]) : Math.max(0, D.H[k] - entry));
      if (tgt != null && (long ? D.H[k] >= tgt : D.L[k] <= tgt)) {
        const fill = long ? Math.max(tgt, D.O[k]) : Math.min(tgt, D.O[k]);
        return { how: 'TARGET', pts: long ? fill - entry : entry - fill, k, mae, entry };
      }
    }
    return { how: 'TIME', pts: long ? D.C[exitIdx] - entry : entry - D.C[exitIdx], k: exitIdx, mae, entry };
  }

  const sessions = S.dates.filter((d) => d >= FROM && d <= TO && !isInsideNqRollWeek(d) && lvl.has(d));
  const events = [];
  for (const d of sessions) {
    const [a] = S.rth.get(d), L = lvl.get(d);
    const end = idxOf.get(d + ' 15:55:00') ?? lb(D.TS, d + ' 15:55:00');
    const exitIdx = idxOf.get(d + ' 15:58:00') ?? (lb(D.TS, d + ' 15:58:00') - 1);
    const ibStart = idxOf.get(d + ' 10:31:00') ?? lb(D.TS, d + ' 10:31:00');
    const openU = { L: -1, S: -1 }, prev = {};

    for (let i = a + MIN_BARS; i <= end; i++) {
      let lo = Infinity, hi = -Infinity;
      for (let k = i - LOOK + 1; k <= i; k++) { if (D.L[k] < lo) lo = D.L[k]; if (D.H[k] > hi) hi = D.H[k]; }
      const now = {}; let fired = null;
      for (const [n, side] of SWEEP) {
        const p = L[n]; if (p == null) continue;
        if ((n === 'IB_LOW' || n === 'IB_HIGH') && i < ibStart) { now[n] = null; continue; }
        if (!CONFN.some((c) => c !== n && L[c] != null && Math.abs(L[c] - p) <= CONF)) { now[n] = null; continue; }
        let key = null, ext = 0, extreme = null;
        if (side === 'LOW') {
          if (lo < p - POKE && D.C[i] > p) { ext = p - lo; if (ext > EXT_MIN && ext < EXT_MAX && D.C[i] - lo > BOUNCE) { key = n + 'L'; extreme = lo; } }
        } else {
          if (hi > p + POKE && D.C[i] < p) { ext = hi - p; if (ext > EXT_MIN && ext < EXT_MAX && hi - D.C[i] > BOUNCE) { key = n + 'S'; extreme = hi; } }
        }
        now[n] = key;
        if (key && !fired && prev[n] !== key) fired = { n, long: side === 'LOW', extreme };
      }
      for (const [n] of SWEEP) prev[n] = now[n] ?? null;
      if (!fired || exitIdx <= i) continue;
      const dir = fired.long ? 'L' : 'S';
      if (i <= openU[dir]) continue;
      const entry = D.C[i];
      const stopPx = fired.long ? fired.extreme - BUF : fired.extreme + BUF;
      const sd = Math.abs(entry - stopPx);
      if (sd <= 0) continue;
      const v1 = simGen(i, entry, fired.long, sd, TGT_LIVE, exitIdx);
      const lagStart = Math.min(i + 1, exitIdx);
      const vLag = simGen(lagStart, D.O[lagStart], fired.long, sd, TGT_LIVE, exitIdx);
      events.push({
        family: 'STOP_SWEEP',
        source: 'sidecar',
        sessionType: 'RTH',
        sessionDate: d,
        entryTs: D.TS[i],
        actualEntryTs: D.TS[lagStart],
        exitTs: D.TS[v1.k],
        actualExitTs: D.TS[vLag.k],
        direction: fired.long ? 'LONG' : 'SHORT',
        stopPts: sd,
        entryPrice: vLag.entry,
        maePts: vLag.mae,
        exitHow: vLag.how,
        globalIdx: i,
        pnl: v1.pts * PPT - COMM,
        pnlLag: vLag.pts * PPT - COMM,
      });
      openU[dir] = exitIdx;
    }
  }
  return events;
}

function replayFailedSweepReversal(D, S, idxOf, levelsByDate) {
  const STOP = 68, TARGET = 250, POKE = 3, LOOK = 10, MIN_BARS = 30;
  const LEVELS = ['PD_POC', 'PD_VAH', 'PD_VAL', 'FLOOR_PIVOT', 'FLOOR_R1', 'FLOOR_S1', 'OR5_HIGH', 'OR5_LOW'];
  const sessions = S.dates.filter((d) => d >= FROM && d <= TO && !isInsideNqRollWeek(d) && levelsByDate.has(d));

  function sim(i, entry, long, exitIdx) {
    const stop = long ? entry - STOP : entry + STOP;
    const tgt = long ? entry + TARGET : entry - TARGET;
    let mae = 0;
    for (let k = i + 1; k <= exitIdx; k++) {
      if (long ? D.L[k] <= stop : D.H[k] >= stop) {
        const fill = long ? Math.min(stop, D.O[k]) : Math.max(stop, D.O[k]);
        mae = Math.max(mae, long ? Math.max(0, entry - fill) : Math.max(0, fill - entry));
        return { how: 'STOP', pts: long ? fill - entry : entry - fill, k, mae, entry };
      }
      mae = Math.max(mae, long ? Math.max(0, entry - D.L[k]) : Math.max(0, D.H[k] - entry));
      if (long ? D.H[k] >= tgt : D.L[k] <= tgt) {
        const fill = long ? Math.max(tgt, D.O[k]) : Math.min(tgt, D.O[k]);
        return { how: 'TARGET', pts: long ? fill - entry : entry - fill, k, mae, entry };
      }
    }
    return { how: 'TIME', pts: long ? D.C[exitIdx] - entry : entry - D.C[exitIdx], k: exitIdx, mae, entry };
  }

  const events = [];
  for (const d of sessions) {
    const [a] = S.rth.get(d), L = levelsByDate.get(d);
    const end = idxOf.get(d + ' 15:55:00') ?? lb(D.TS, d + ' 15:55:00');
    const exitIdx = idxOf.get(d + ' 15:58:00') ?? (lb(D.TS, d + ' 15:58:00') - 1);
    const openUntil = { L: -1, S: -1 }, prev = {};
    const cond = (i, n, p) => {
      let lo = Infinity, hi = -Infinity;
      for (let k = i - LOOK + 1; k <= i; k++) { if (D.L[k] < lo) lo = D.L[k]; if (D.H[k] > hi) hi = D.H[k]; }
      if (lo < p - POKE && D.C[i] > p) return { long: true };
      if (hi > p + POKE && D.C[i] < p) return { long: false };
      return null;
    };
    for (let i = a + MIN_BARS; i <= end; i++) {
      let fired = null; const nowState = {};
      for (const n of LEVELS) {
        const p = L[n]; if (p == null) continue;
        const c = cond(i, n, p);
        const key = c ? n + (c.long ? 'L' : 'S') : null;
        nowState[n] = key;
        if (c && !fired && prev[n] !== key) fired = { n, c };
      }
      for (const n of LEVELS) prev[n] = nowState[n] ?? null;
      if (fired) {
        const dir = fired.c.long ? 'L' : 'S';
        if (i > openUntil[dir] && exitIdx > i) {
          const entry = D.C[i];
          const o = sim(i, entry, fired.c.long, exitIdx);
          const lagStart = Math.min(i + 1, exitIdx);
          const oLag = sim(lagStart, D.O[lagStart], fired.c.long, exitIdx);
          openUntil[dir] = o.k;
          events.push({
            family: 'FAILED_SWEEP_REVERSAL',
            source: 'sidecar',
            sessionType: 'RTH',
            sessionDate: d,
            entryTs: D.TS[i],
            actualEntryTs: D.TS[lagStart],
            exitTs: D.TS[o.k],
            actualExitTs: D.TS[oLag.k],
            direction: fired.c.long ? 'LONG' : 'SHORT',
            stopPts: STOP,
            entryPrice: oLag.entry,
            maePts: oLag.mae,
            exitHow: oLag.how,
            globalIdx: i,
            pnl: o.pts * PPT - COMM,
            pnlLag: oLag.pts * PPT - COMM,
          });
        }
      }
    }
  }
  return events;
}

function replayRthFlush(allBars, getLevelsForDate) {
  const rthByDate = new Map();
  for (const b of allBars) {
    if (b.mod < 570 || b.mod > 959) continue;
    (rthByDate.get(b.date) || rthByDate.set(b.date, []).get(b.date)).push(b);
  }
  const dates = [...rthByDate.keys()].sort();
  const prevDate = new Map();
  dates.forEach((d, i) => prevDate.set(d, dates[i - 1]));

  const setups = [];
  for (const date of dates) {
    if (date > TO) continue;
    const sessBars = rthByDate.get(date);
    if (sessBars.length < 371) continue;
    if (isInsideNqRollWeek(date) || isInsideNqRollWeek(prevDate.get(date) || '1900-01-01')) continue;
    const ibBars = sessBars.filter((b) => b.mod < IB_END_MOD);
    let ib = null;
    if (ibBars.length >= 30) {
      const hi = Math.max(...ibBars.map((b) => b.high)), lo = Math.min(...ibBars.map((b) => b.low));
      for (let i = 0; i < sessBars.length; i++) {
        if (sessBars[i].mod < IB_END_MOD) continue;
        if (sessBars[i].close > hi || sessBars[i].close < lo) { ib = i; break; }
      }
    }
    const lv = getLevelsForDate(date), onh = lv?.ONH, onl = lv?.ONL;
    let on = null;
    if (onh != null && onl != null) {
      for (let i = 0; i < sessBars.length; i++) {
        if (sessBars[i].close > onh || sessBars[i].close < onl) { on = i; break; }
      }
    }
    const idx = ib !== null && on !== null ? Math.min(ib, on) : ib !== null ? ib : on;
    if (idx === null) continue;
    const s = evalFromTrigger(sessBars, idx);
    if (s) setups.push({ date, ...s });
  }

  const MIN_PRIOR = 30;
  const events = [];
  for (let i = 0; i < setups.length; i++) {
    const s = setups[i];
    if (s.date < FROM || s.date > TO) continue;
    const prior = setups.slice(0, i);
    if (prior.length < MIN_PRIOR) continue;
    const base = percentile(prior.map((p) => p.mfe), 0.5);
    const pv = prior.filter((p) => p.avgVolZ !== null && p.volZTrend !== null);
    let tgt = base;
    if (pv.length >= 20) {
      const am = percentile(pv.map((p) => p.avgVolZ).sort((a, b) => a - b), 0.5);
      const tm = percentile(pv.map((p) => p.volZTrend).sort((a, b) => a - b), 0.5);
      const pb = pv.filter((p) => p.avgVolZ > am && p.volZTrend > tm);
      if (pb.length >= 10 && s.avgVolZ !== null && s.volZTrend !== null && s.avgVolZ > am && s.volZTrend > tm) {
        tgt = percentile(pb.map((p) => p.mfe), 0.75);
      }
    }
    const c = realistic(s, tgt, false);
    if (!c) continue;
    const eb = s.sessBars[s.entryIdx];
    const exb = s.sessBars[c.exitIdx];
    let maePts = 0;
    for (let k = s.entryIdx + 1; k <= c.exitIdx; k++) {
      const b = s.sessBars[k];
      maePts = Math.max(maePts, c.long ? Math.max(0, c.entry - b.low) : Math.max(0, b.high - c.entry));
    }
    maePts = Math.min(maePts, Math.abs(c.entry - s.stopPrice));
    events.push({
      family: 'RTH_FLUSH',
      source: 'sidecar',
      sessionType: 'RTH',
      sessionDate: s.date,
      entryTs: eb.tsStr,
      actualEntryTs: s.sessBars[s.entryIdx + 1].tsStr,
      exitTs: exb.tsStr,
      actualExitTs: exb.tsStr,
      direction: c.long ? 'LONG' : 'SHORT',
      stopPts: Math.abs(c.entry - s.stopPrice),
      entryPrice: c.entry,
      maePts,
      exitHow: c.pnl > 0 ? 'TARGET_OR_TIME' : 'STOP_OR_TIME',
      globalIdx: eb._idx,
      pnl: c.pnl,
      pnlLag: c.pnl, // realistic() already enters at entryIdx+1 open (~11.64s sidecar lag)
    });
  }
  return events;
}

function replayGlobexFlush(allBars, getLevelsForDate) {
  function calibrate(evList) {
    const paces = evList.filter((s) => s.pace !== null).map((s) => s.pace).sort((a, b) => a - b);
    const withVol = evList.filter((s) => s.avgVolZ !== null && s.volZTrend !== null);
    const paceT2 = paces.length ? percentile(paces, 2 / 3) : Infinity;
    const avMed = withVol.length ? percentile(withVol.map((s) => s.avgVolZ).sort((a, b) => a - b), 0.5) : Infinity;
    const trMed = withVol.length ? percentile(withVol.map((s) => s.volZTrend).sort((a, b) => a - b), 0.5) : Infinity;
    const scoreOf = (s) => {
      let sc = 0;
      if (s.pace !== null && s.pace <= paceT2) sc++;
      if (s.avgVolZ !== null && s.volZTrend !== null && s.avgVolZ > avMed && s.volZTrend > trMed) sc++;
      return sc;
    };
    const tierTargets = {};
    for (const sc of [0, 1, 2]) {
      const tb = evList.filter((s) => scoreOf(s) === sc);
      tierTargets[sc] = tb.length >= 8 ? percentile(tb.map((s) => s.mfe), 0.75) : percentile(evList.map((s) => s.mfe), 0.5);
    }
    return { scoreOf, tierTargets };
  }

  const rthDates = new Set(), barsByDate = new Map();
  for (const b of allBars) {
    if (b.mod >= 570 && b.mod <= 959) rthDates.add(b.date);
    (barsByDate.get(b.date) || barsByDate.set(b.date, []).get(b.date)).push(b);
  }
  const departures = [];
  for (const date of [...rthDates].sort()) {
    if (date > TO) continue;
    const lv = getLevelsForDate(date), val = lv?.PD_VAL, vah = lv?.PD_VAH;
    if (val == null || vah == null) continue;
    for (const b of (barsByDate.get(date) || []).filter((x) => x.mod >= 959 && x.mod <= 989)) {
      if (b.close < val) { departures.push({ date, dir: 'DOWN', departurePrice: b.close, globalIdx: b._idx }); break; }
      if (b.close > vah) { departures.push({ date, dir: 'UP', departurePrice: b.close, globalIdx: b._idx }); break; }
    }
  }
  const setups = [];
  for (const dep of departures) {
    const seq = [];
    for (let i = dep.globalIdx; i < allBars.length; i++) {
      const b = allBars[i];
      if (i > dep.globalIdx && b.mod >= 570 && b.mod <= 959) break;
      seq.push(b);
    }
    if (seq.length < 60) continue;
    const res = computeBalanceAndResolution(seq.slice(1));
    if (!res) continue;
    const entryIdx = 1 + res.resolutionIdx;
    const entryBar = seq[entryIdx];
    const entryDate = entryBar.date;
    if (entryDate > TO) continue;
    if (isInsideNqRollWeek(dep.date) || isInsideNqRollWeek(entryDate) || isInsideNqRollWeek(addDay(dep.date, 1))) continue;
    const pace = computeEntryPace(dep.departurePrice, seq[0].ts, res.entryPrice, entryBar.ts);
    let mfe = 0;
    for (let i = entryIdx + 1; i < seq.length; i++) {
      const b = seq[i], fav = res.resolutionDir === 'UP' ? b.high - res.entryPrice : res.entryPrice - b.low;
      if (fav > mfe) mfe = fav;
    }
    const volZs = seq.slice(1, entryIdx + 1).map((b) => b.volZ).filter((v) => v !== null);
    const avgVolZ = volZs.length >= 5 ? mean(volZs) : null;
    const volZTrend = volZs.length >= 5 ? pearson(Array.from({ length: volZs.length }, (_, i) => i), volZs) : null;
    setups.push({
      date: dep.date, entryDate, entryTsStr: entryBar.tsStr,
      departureDir: dep.dir, resolutionDir: res.resolutionDir,
      entryPrice: res.entryPrice, stopPrice: res.stopPrice, entryIdx,
      sessBars: seq, pace, mfe, avgVolZ, volZTrend,
    });
  }

  const MIN_PRIOR_BUCKET = 15;
  const events = [];
  for (let i = 0; i < setups.length; i++) {
    const s = setups[i];
    if (s.date < FROM || s.entryDate > TO) continue;
    const prior = setups.slice(0, i).filter((p) => p.departureDir === s.departureDir && p.resolutionDir === s.resolutionDir);
    if (prior.length < MIN_PRIOR_BUCKET) continue;
    const cal = calibrate(prior), tgt = cal.tierTargets[cal.scoreOf(s)];
    const c = realistic(s, tgt, false);
    if (!c) continue;
    const eb = s.sessBars[s.entryIdx];
    const exb = s.sessBars[c.exitIdx];
    let maePts = 0;
    for (let k = s.entryIdx + 1; k <= c.exitIdx; k++) {
      const b = s.sessBars[k];
      maePts = Math.max(maePts, c.long ? Math.max(0, c.entry - b.low) : Math.max(0, b.high - c.entry));
    }
    maePts = Math.min(maePts, Math.abs(c.entry - s.stopPrice));
    const effDate = Number(s.entryTsStr.slice(11, 13)) >= 18 ? addDay(s.entryDate, 1) : s.entryDate;
    events.push({
      family: 'GLOBEX_FLUSH',
      source: 'sidecar',
      sessionType: 'GLOBEX',
      sessionDate: effDate,
      entryTs: s.entryTsStr,
      actualEntryTs: s.sessBars[s.entryIdx + 1].tsStr,
      exitTs: exb.tsStr,
      actualExitTs: exb.tsStr,
      direction: c.long ? 'LONG' : 'SHORT',
      stopPts: Math.abs(c.entry - s.stopPrice),
      entryPrice: c.entry,
      maePts,
      exitHow: c.pnl > 0 ? 'TARGET_OR_TIME' : 'STOP_OR_TIME',
      globalIdx: eb._idx,
      pnl: c.pnl,
      pnlLag: c.pnl,
    });
  }
  return events;
}

function replaySetupD(allBars) {
  const rthByDate = new Map();
  for (const b of allBars) {
    if (b.mod < 570 || b.mod > 959) continue;
    (rthByDate.get(b.date) || rthByDate.set(b.date, []).get(b.date)).push(b);
  }
  const events = [];
  for (const [date, bars] of [...rthByDate.entries()].sort((a, b) => a[0].localeCompare(b[0]))) {
    if (date < FROM || date > TO || isInsideNqRollWeek(date)) continue;
    const orBars = bars.filter((b) => b.mod >= 570 && b.mod < 585);
    const confirmBars = bars.filter((b) => b.mod >= 570 && b.mod < 615);
    if (orBars.length < 3 || confirmBars.length < 5) continue;
    const orH = Math.max(...orBars.map((b) => b.high));
    const orL = Math.min(...orBars.map((b) => b.low));
    const call = classifyACDOpeningCall(confirmBars, orH, orL);
    if (!call || call.type !== 'OPEN_DRIVE') continue;
    const isLong = call.driveDirection === 'UP';
    const confirmEndIdx = bars.findIndex((b) => b.mod >= 615);
    if (confirmEndIdx === -1) continue;
    let entryIdx = null;
    for (let i = confirmEndIdx; i < bars.length && bars[i].mod < 960; i++) {
      const px = bars[i].close;
      const hit = isLong ? (px >= orH - 15 && px <= orH + 5) : (px <= orL + 15 && px >= orL - 5);
      if (hit) { entryIdx = i; break; }
    }
    if (entryIdx == null || entryIdx + 1 >= bars.length) continue;

    const simSetupD = (startIdx) => {
      const entry = bars[startIdx].open;
      const stop = isLong ? orL : orH;
      const sd = Math.abs(entry - stop);
      if (sd <= 0) return null;
      const tgt = isLong ? entry + 2 * sd : entry - 2 * sd;
      let exit = bars[bars.length - 1].close;
      let exitBarIdx = bars.length - 1;
      let how = 'TIME';
      let mae = 0;
      const beyond = isLong ? entry <= stop : entry >= stop;
      if (beyond) {
        exit = entry;
        exitBarIdx = startIdx;
        how = 'STOP';
      } else {
        for (let i = startIdx; i < bars.length; i++) {
          const b = bars[i];
          const stopHit = isLong ? b.low <= stop : b.high >= stop;
          const tgtHit = isLong ? b.high >= tgt : b.low <= tgt;
          if (stopHit) {
            exit = isLong ? Math.min(stop, b.open) : Math.max(stop, b.open);
            mae = Math.max(mae, isLong ? Math.max(0, entry - exit) : Math.max(0, exit - entry));
            exitBarIdx = i;
            how = 'STOP';
            break;
          }
          mae = Math.max(mae, isLong ? Math.max(0, entry - b.low) : Math.max(0, b.high - entry));
          if (tgtHit) { exit = isLong ? Math.max(tgt, b.open) : Math.min(tgt, b.open); exitBarIdx = i; how = 'TARGET'; break; }
        }
      }
      return { pnl: (isLong ? exit - entry : entry - exit) * PPT - COMM, sd, exitBarIdx, mae, entry, how };
    };

    const r0 = simSetupD(entryIdx + 1);
    if (!r0) continue;
    const lagStart = Math.min(entryIdx + 2, bars.length - 1); // acd p50=90.19s (~2 bars)
    const rLag = simSetupD(lagStart) || r0;
    events.push({
      family: 'SETUP_D',
      source: 'acd',
      sessionType: 'RTH',
      sessionDate: date,
      entryTs: bars[entryIdx].tsStr,
      actualEntryTs: bars[lagStart].tsStr,
      exitTs: bars[r0.exitBarIdx].tsStr,
      actualExitTs: bars[rLag.exitBarIdx].tsStr,
      direction: isLong ? 'LONG' : 'SHORT',
      stopPts: rLag.sd,
      entryPrice: rLag.entry,
      maePts: rLag.mae,
      exitHow: rLag.how,
      globalIdx: bars[entryIdx]._idx,
      pnl: r0.pnl,
      pnlLag: rLag.pnl,
    });
  }
  return events;
}

async function main() {
  const vxDir = '/home/mmoniz/trading-journal/scratch/vx_hist';
  let vxLookup = null;
  if (fs.existsSync(vxDir)) {
    const contracts = loadCboeVxContracts(vxDir);
    const histDaily = buildDailyVxSeries(contracts, '2023-01-01', TO);
    assertNoSealed(histDaily.keys(), 'histDaily');
    vxLookup = buildCausalSessionRegimeLookup(histDaily, 20);
  }

  const D = await loadBoundedNqBars(WARMUP_FROM, TO);
  const S = sessionIndex(D);
  const idxOf = new Map();
  for (let i = 0; i < D.TS.length; i++) idxOf.set(D.TS[i], i);
  const atr15 = computeAtr15(D);
  const { levelsByDate, getLevelsForDate } = await loadBoundedLevels(WARMUP_FROM, TO);

  // Build daily RTH range and Globex overnight range (strictly before 09:30 ET of session d)
  const dailyContext = {};
  for (const d of S.dates) {
    assertNoSealed([d], 'session_date');
    const [a, b] = S.rth.get(d);
    let rLo = Infinity, rHi = -Infinity;
    for (let k = a; k < b; k++) {
      if (D.L[k] < rLo) rLo = D.L[k];
      if (D.H[k] > rHi) rHi = D.H[k];
    }
    const rthRange = rHi > rLo ? rHi - rLo : null;

    // Globex range: from prior session's 18:00 ET (or 00:00 ET if no prior) up to a-1 (< 09:30 ET)
    let glxStart = lb(D.TS, d + ' 00:00:00');
    const dPrev = addDay(d, -1);
    const glx18 = lb(D.TS, dPrev + ' 18:00:00');
    if (glx18 < a) glxStart = glx18;
    let gLo = Infinity, gHi = -Infinity;
    for (let k = glxStart; k < a; k++) {
      if (D.L[k] < gLo) gLo = D.L[k];
      if (D.H[k] > gHi) gHi = D.H[k];
    }
    const glxRange = gHi > gLo ? gHi - gLo : null;
    const vx = vxLookup ? vxLookup.getRegimeForRthDate(d) : { vx1: null, vx2: null };
    dailyContext[d] = {
      rthRange,
      glxRange,
      rthBars: b - a,
      vx1: vx.vx1 ?? null,
      vx2: vx.vx2 ?? null,
    };
  }

  const rawEvents = [
    ...replayStopSweep(D, S, idxOf, levelsByDate),
    ...replayFailedSweepReversal(D, S, idxOf, levelsByDate),
    ...replayRthFlush(D.ALL_BARS, getLevelsForDate),
    ...replayGlobexFlush(D.ALL_BARS, getLevelsForDate),
    ...replaySetupD(D.ALL_BARS),
  ];

  assertNoSealed(rawEvents.map((e) => e.sessionDate), 'events_sessionDate');
  assertNoSealed(rawEvents.map((e) => e.entryTs.slice(0, 10)), 'events_entryTs');

  const seen = new Set();
  const events = [];
  for (const e of rawEvents) {
    const k = `${e.family}|${e.entryTs}`;
    if (seen.has(k)) continue;
    seen.add(k);
    const vx = vxLookup
      ? (e.sessionType === 'GLOBEX'
        ? vxLookup.getRegimeForGlobexEntry(e.entryTs)
        : vxLookup.getRegimeForRthDate(e.sessionDate))
      : { vx1: null, vx2: null, regime: 'ALL' };
    if (vx.regime === 'UNKNOWN') continue;
    const half = e.sessionDate <= HALF_A_END ? 'A' : (e.sessionDate >= HALF_B_START ? 'B' : 'GAP');
    if (half === 'GAP') continue;
    events.push({
      family: e.family,
      source: e.source,
      sessionType: e.sessionType,
      sessionDate: e.sessionDate,
      entryTs: e.entryTs,
      actualEntryTs: e.actualEntryTs,
      exitTs: e.exitTs,
      actualExitTs: e.actualExitTs,
      direction: e.direction,
      stopPts: e.stopPts,
      entryPrice: e.entryPrice,
      maePts: e.maePts,
      exitHow: e.exitHow,
      atr15: atr15[e.globalIdx],
      vx1: vx.vx1,
      vx2: vx.vx2,
      regime: vx.regime,
      half,
      pnl: e.pnl,
      pnlLag: e.pnlLag,
    });
  }

  // Also export a compact 1m ATR15 lookup (ts -> atr15) for 2023-03-09..2025-05-16 for secondary VACUUM cohort
  const atrLookup = {};
  for (let i = 0; i < D.TS.length; i++) {
    const d = D.TS[i].slice(0, 10);
    if (d >= FROM && d <= TO) {
      atrLookup[D.TS[i].slice(0, 16)] = Math.round(atr15[i] * 1000) / 1000;
    }
  }

  fs.mkdirSync('scratch', { recursive: true });
  fs.writeFileSync('scratch/j44_explore_primary.json', JSON.stringify({
    window: `${FROM}..${TO}`,
    count: events.length,
    events,
  }));

  console.log(`Exported ${events.length} primary events (J33 parity check: expected 3219), ${Object.keys(dailyContext).length} daily contexts.`);
  process.exit(0);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
