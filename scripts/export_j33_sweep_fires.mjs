// Outcome-blind export of J33 replay fire timestamps for STOP_SWEEP and FAILED_SWEEP_REVERSAL
// (2023-03-09..2025-05-16). Reuses J33's exact detector logic (hydrogen/J33-vx-2yr) without P&L.
// Sealed window 2025-05-17..2026-06-14 never read (asserted).
import fs from 'fs';
import path from 'path';
import { query } from '/home/mmoniz/trading-journal/server/db.js';
import { isInsideNqRollWeek } from '/home/mmoniz/trading-journal/server/services/acdShared.js';

const FROM = '2023-03-09';
const TO = '2025-05-16';
const WARMUP_FROM = '2022-08-15';
const SEALED_START = '2025-05-17';
const SEALED_END = '2026-06-14';

function assertNoSealed(dates, ctx) {
  for (const d of dates) {
    if (d >= SEALED_START && d <= SEALED_END) {
      throw new Error(`SEALED WINDOW VIOLATION in ${ctx}: ${d}`);
    }
  }
}

const lb = (arr, v) => {
  let lo = 0, hi = arr.length;
  while (lo < hi) { const m = (lo + hi) >> 1; if (arr[m] < v) lo = m + 1; else hi = m; }
  return lo;
};

async function loadBoundedNqBars(fromWarmup, toEnd) {
  assertNoSealed([fromWarmup, toEnd], 'loadBoundedNqBars_args');
  const D = { TS: [], O: [], H: [], L: [], C: [] };
  let cur = new Date(fromWarmup + 'T00:00:00Z');
  const end = new Date(toEnd + 'T00:00:00Z');
  end.setUTCDate(end.getUTCDate() + 1);
  while (cur < end) {
    const nxt = new Date(cur);
    nxt.setUTCDate(nxt.getUTCDate() + 31);
    const boundStr = nxt > end ? end.toISOString().slice(0, 10) : nxt.toISOString().slice(0, 10);
    const curStr = cur.toISOString().slice(0, 10);
    const rows = (await query(
      `SELECT ts::text ts, open::float o, high::float h, low::float l, close::float c
       FROM price_bars_primary
       WHERE symbol='NQ' AND ts >= $1::date AND ts < $2::date AND ts < '2025-05-17'::date
       ORDER BY ts ASC`,
      [curStr, boundStr],
    )).rows;
    assertNoSealed(rows.map((r) => r.ts.slice(0, 10)), 'price_bars_primary');
    for (const r of rows) {
      D.TS.push(r.ts); D.O.push(r.o); D.H.push(r.h); D.L.push(r.l); D.C.push(r.c);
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
  let cur = null, latest = {};
  for (const r of rows) {
    if (r.d !== cur) {
      if (cur !== null) levelsByDate.set(cur, { ...latest });
      cur = r.d;
    }
    latest[r.n] = r.p;
  }
  if (cur !== null) levelsByDate.set(cur, { ...latest });
  return levelsByDate;
}

function sessionIndex(D) {
  const rth = new Map();
  const seen = new Set();
  for (let i = 0; i < D.TS.length; i++) {
    const d = D.TS[i].slice(0, 10);
    if (seen.has(d)) continue;
    seen.add(d);
    const a = lb(D.TS, d + ' 09:30:00');
    const b = lb(D.TS, d + ' 16:00:00');
    if (b - a > 300) rth.set(d, [a, b]);
  }
  return { rth, dates: [...rth.keys()].sort() };
}

function replayStopSweep(D, S, idxOf, levelsByDate) {
  const POKE = 3, LOOK = 10, MIN_BARS = 30, CONF = 30, EXT_MIN = 3, EXT_MAX = 50, BOUNCE = 15, BUF = 5;
  const SWEEP = [['ONL', 'LOW'], ['ONH', 'HIGH'], ['PD_LOW', 'LOW'], ['PD_HIGH', 'HIGH'], ['IB_LOW', 'LOW'], ['IB_HIGH', 'HIGH']];
  const CONFN = ['PD_VAH', 'PD_VAL', 'PD_POC', 'FLOOR_S1', 'FLOOR_R1', 'FLOOR_PIVOT', 'PW_LOW', 'PW_HIGH', 'PW_VAH', 'PW_VAL'];
  const lvl = new Map();
  for (const d of S.dates) {
    if (d < FROM || d > TO || !levelsByDate.has(d)) continue;
    const L0 = { ...levelsByDate.get(d) };
    const [a] = S.rth.get(d);
    const o = lb(D.TS, d + ' 00:00:00');
    let onl = Infinity, onh = -Infinity;
    for (let k = o; k < a; k++) { if (D.L[k] < onl) onl = D.L[k]; if (D.H[k] > onh) onh = D.H[k]; }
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
        let key = null, extreme = null;
        if (side === 'LOW') {
          if (lo < p - POKE && D.C[i] > p) { const ext = p - lo; if (ext > EXT_MIN && ext < EXT_MAX && D.C[i] - lo > BOUNCE) { key = n + 'L'; extreme = lo; } }
        } else {
          if (hi > p + POKE && D.C[i] < p) { const ext = hi - p; if (ext > EXT_MIN && ext < EXT_MAX && hi - D.C[i] > BOUNCE) { key = n + 'S'; extreme = hi; } }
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
      if (Math.abs(entry - stopPx) <= 0) continue;
      events.push({ family: 'STOP_SWEEP', sessionDate: d, entryTs: D.TS[i], level: fired.n, side: dir });
      openU[dir] = exitIdx;
    }
  }
  return events;
}

function replayFailedSweepReversal(D, S, idxOf, levelsByDate) {
  const STOP = 68, TARGET = 250, POKE = 3, LOOK = 10, MIN_BARS = 30;
  const LEVELS = ['PD_POC', 'PD_VAH', 'PD_VAL', 'FLOOR_PIVOT', 'FLOOR_R1', 'FLOOR_S1', 'OR5_HIGH', 'OR5_LOW'];
  const sessions = S.dates.filter((d) => d >= FROM && d <= TO && !isInsideNqRollWeek(d) && levelsByDate.has(d));

  function simExitIdx(i, entry, long, exitIdx) {
    const stop = long ? entry - STOP : entry + STOP;
    const tgt = long ? entry + TARGET : entry - TARGET;
    for (let k = i + 1; k <= exitIdx; k++) {
      if (long ? D.L[k] <= stop : D.H[k] >= stop) return k;
      if (long ? D.H[k] >= tgt : D.L[k] <= tgt) return k;
    }
    return exitIdx;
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
          openUntil[dir] = simExitIdx(i, entry, fired.c.long, exitIdx);
          events.push({ family: 'FAILED_SWEEP_REVERSAL', sessionDate: d, entryTs: D.TS[i], level: fired.n, side: dir });
        }
      }
    }
  }
  return events;
}

const D = await loadBoundedNqBars(WARMUP_FROM, TO);
const levelsByDate = await loadBoundedLevels(WARMUP_FROM, TO);
const S = sessionIndex(D);
const idxOf = new Map();
for (let i = 0; i < D.TS.length; i++) idxOf.set(D.TS[i], i);

const ss = replayStopSweep(D, S, idxOf, levelsByDate);
const fsr = replayFailedSweepReversal(D, S, idxOf, levelsByDate);
const outPath = path.resolve(import.meta.dirname, '../scratch/j33_sweep_fires_explore.json');
fs.mkdirSync(path.dirname(outPath), { recursive: true });
fs.writeFileSync(outPath, JSON.stringify({ stop_sweep: ss, failed_sweep_reversal: fsr }, null, 2));
console.log(`Exported STOP_SWEEP=${ss.length}, FAILED_SWEEP_REVERSAL=${fsr.length} to ${outPath}`);
process.exit(0);
