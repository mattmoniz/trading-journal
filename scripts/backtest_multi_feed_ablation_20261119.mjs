import fs from 'fs';
import path from 'path';
import { pathToFileURL } from 'url';
import { query } from '../server/db.js';
import { REAL_TRADE_FILTER } from './backtest_setup_status.mjs';
import { SIM_FORWARD_TEST } from '../server/services/setupEligibility.js';
import { hashSeed, mulberry32 } from '../server/services/rigorDiagnostics.js';
import { logLook } from './lib/look_ledger.mjs';
import { recordClaim } from './record_claim.mjs';

const PREREG = 'docs/MULTI_FEED_INCREMENTAL_PREREG_20261119.md';
const FAMILY = 'multi_feed_incremental_ablation_20261119';
const WINDOW = '2026-06-29..2026-11-18';
const NQ_START = '2026-06-15';
const EVAL_START = '2026-06-29';
const H2_START = '2026-09-09';
const END_EXCL = '2026-11-19';
const BOOT_ITERS = 3000;

export class RollingWin {
  constructor(maxLen) {
    this.maxLen = maxLen;
    this.q = [];
    this.s = [];
  }
  push(x) {
    if (!Number.isFinite(x)) return;
    this.q.push(x);
    let lo = 0, hi = this.s.length;
    while (lo < hi) { const m = (lo + hi) >> 1; if (this.s[m] < x) lo = m + 1; else hi = m; }
    this.s.splice(lo, 0, x);
    if (this.q.length > this.maxLen) {
      const old = this.q.shift();
      let a = 0, b = this.s.length - 1;
      while (a <= b) {
        const m = (a + b) >> 1;
        if (this.s[m] < old) a = m + 1;
        else if (this.s[m] > old) b = m - 1;
        else { this.s.splice(m, 1); break; }
      }
    }
  }
  pct(p) {
    if (!this.s.length) return null;
    return this.s[Math.min(this.s.length - 1, Math.max(0, Math.floor(p * (this.s.length - 1))))];
  }
}

const _dstBoundsCache = new Map();
function getUsDstBounds(year) {
  let b = _dstBoundsCache.get(year);
  if (b) return b;
  const mar1Dow = new Date(Date.UTC(year, 2, 1)).getUTCDay();
  const mar2ndSun = 1 + ((7 - mar1Dow) % 7) + 7;
  const nov1Dow = new Date(Date.UTC(year, 10, 1)).getUTCDay();
  const nov1stSun = 1 + ((7 - nov1Dow) % 7);
  b = {
    startUtcMs: Date.UTC(year, 2, mar2ndSun, 7, 0, 0),
    endUtcMs: Date.UTC(year, 10, nov1stSun, 6, 0, 0),
  };
  _dstBoundsCache.set(year, b);
  return b;
}
export function isUsDstUtcMs(utcMs) {
  const yr = new Date(utcMs).getUTCFullYear();
  const { startUtcMs, endUtcMs } = getUsDstBounds(yr);
  return utcMs >= startUtcMs && utcMs < endUtcMs;
}
export function etStrToUtcMs(tsStr) {
  const s = String(tsStr).slice(0, 19);
  const y = +s.slice(0, 4), m = +s.slice(5, 7) - 1, d = +s.slice(8, 10);
  const hh = +s.slice(11, 13), mm = +s.slice(14, 16), ss = +(s.slice(17, 19) || 0);
  const candEdt = Date.UTC(y, m, d, hh + 4, mm, ss);
  return isUsDstUtcMs(candEdt) ? candEdt : Date.UTC(y, m, d, hh + 5, mm, ss);
}
export function utcMsToEtParts(utcMs) {
  const off = (isUsDstUtcMs(utcMs) ? -4 : -5) * 3600000;
  const d = new Date(utcMs + off);
  const dateStr = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}`;
  const hm = `${String(d.getUTCHours()).padStart(2, '0')}:${String(d.getUTCMinutes()).padStart(2, '0')}`;
  const minOfDay = d.getUTCHours() * 60 + d.getUTCMinutes();
  return { dateStr, hm, minOfDay, tsStr: `${dateStr} ${hm}:00` };
}

export function findLatestIdxBefore(arr, keyFn, target) {
  let lo = 0, hi = arr.length - 1, ans = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (keyFn(arr[mid]) < target) { ans = mid; lo = mid + 1; } else hi = mid - 1;
  }
  return ans;
}

function buildOhlcSeriesStore(mapObj, winPts = 2880, stepBars = 5) {
  const mins = Object.keys(mapObj).map(Number).sort((a, b) => a - b);
  const bars = [];
  const atrWin = new RollingWin(winPts);
  let atrSum = 0;
  const qAtr = [];
  for (let i = 0; i < mins.length; i++) {
    const m = mins[i];
    const [o, h, l, c, v] = mapObj[String(m)];
    const prevC = i > 0 ? bars[i - 1].c : o;
    const tr = Math.max(h - l, Math.abs(h - prevC), Math.abs(l - prevC));
    qAtr.push(tr);
    atrSum += tr;
    if (qAtr.length > 15) atrSum -= qAtr.shift();
    const atr15 = qAtr.length === 15 ? atrSum / 15 : null;
    const p33 = atrWin.s.length >= 60 ? atrWin.pct(0.33) : null;
    const p67 = atrWin.s.length >= 60 ? atrWin.pct(0.67) : null;
    const med = atrWin.s.length >= 60 ? atrWin.pct(0.50) : null;
    bars.push({ m, o, h, l, c, v, atr15, p33, p67, med });
    if (atr15 != null && i % stepBars === 0) atrWin.push(atr15);
  }
  return {
    bars,
    getAt(cutoffUnixS, maxAgeS = 7200) {
      // Bar minute m represents [m, m+60), so require m + 60 <= cutoffUnixS (strictly m < cutoffUnixS - 59)
      const i = findLatestIdxBefore(bars, b => b.m, cutoffUnixS - 59);
      if (i < 0 || (cutoffUnixS - bars[i].m) > maxAgeS) return null;
      const b = bars[i];
      if (b.p33 == null || b.atr15 == null) return null;
      return {
        c: b.c, atr15: b.atr15, med: b.med,
        calm: b.atr15 <= b.p33,
        shock: b.atr15 >= b.p67,
        atrRatio: b.med > 0 ? b.atr15 / b.med : 1,
      };
    },
  };
}

export function dayBlockedDiff(arrA, arrB, seedStr) {
  // Group A and B by trade_date -> compute mean(A) - mean(B)
  const mapA = new Map(), mapB = new Map();
  for (const x of arrA) { const l = mapA.get(x.date) || []; l.push(x.val); mapA.set(x.date, l); }
  for (const x of arrB) { const l = mapB.get(x.date) || []; l.push(x.val); mapB.set(x.date, l); }
  const days = [...new Set([...mapA.keys(), ...mapB.keys()])].sort();
  const meanA = arrA.length ? arrA.reduce((s, x) => s + x.val, 0) / arrA.length : 0;
  const meanB = arrB.length ? arrB.reduce((s, x) => s + x.val, 0) / arrB.length : 0;
  const obs = meanA - meanB;
  if (arrA.length < 10 || arrB.length < 10 || days.length < 8) {
    return { nA: arrA.length, nB: arrB.length, days: days.length, meanA, meanB, diff: obs, lo: null, hi: null, rawP: 1 };
  }
  const rng = mulberry32(hashSeed(seedStr));
  const diffs = [];
  for (let it = 0; it < BOOT_ITERS; it++) {
    let sA = 0, cA = 0, sB = 0, cB = 0;
    for (let k = 0; k < days.length; k++) {
      const d = days[Math.floor(rng() * days.length)];
      const la = mapA.get(d); if (la) { for (const v of la) { sA += v; cA++; } }
      const lb = mapB.get(d); if (lb) { for (const v of lb) { sB += v; cB++; } }
    }
    if (cA > 0 && cB > 0) diffs.push(sA / cA - sB / cB);
  }
  diffs.sort((a, b) => a - b);
  const lo = diffs[Math.floor(0.025 * diffs.length)];
  const hi = diffs[Math.floor(0.975 * diffs.length)];
  const pos = diffs.filter(x => x >= 0).length / diffs.length;
  const neg = diffs.filter(x => x <= 0).length / diffs.length;
  const rawP = Math.min(1, 2 * Math.min(pos, neg));
  return { nA: arrA.length, nB: arrB.length, days: days.length, meanA: +meanA.toFixed(2), meanB: +meanB.toFixed(2), diff: +obs.toFixed(2), lo: +lo.toFixed(2), hi: +hi.toFixed(2), rawP: +rawP.toFixed(4) };
}

function dayBlockedPaired(pairs, seedStr) {
  // pairs: [{ date, diff }]
  const byDay = new Map();
  for (const p of pairs) { const l = byDay.get(p.date) || []; l.push(p.diff); byDay.set(p.date, l); }
  const days = [...byDay.keys()].sort();
  const obs = pairs.length ? pairs.reduce((s, p) => s + p.diff, 0) / pairs.length : 0;
  if (pairs.length < 10 || days.length < 8) return { n: pairs.length, days: days.length, diff: +obs.toFixed(2), lo: null, hi: null, rawP: 1 };
  const rng = mulberry32(hashSeed(seedStr));
  const dist = [];
  for (let it = 0; it < BOOT_ITERS; it++) {
    let s = 0, c = 0;
    for (let k = 0; k < days.length; k++) {
      const l = byDay.get(days[Math.floor(rng() * days.length)]);
      for (const v of l) { s += v; c++; }
    }
    if (c > 0) dist.push(s / c);
  }
  dist.sort((a, b) => a - b);
  const lo = dist[Math.floor(0.025 * dist.length)];
  const hi = dist[Math.floor(0.975 * dist.length)];
  const pos = dist.filter(x => x >= 0).length / dist.length;
  const neg = dist.filter(x => x <= 0).length / dist.length;
  const rawP = Math.min(1, 2 * Math.min(pos, neg));
  return { n: pairs.length, days: days.length, diff: +obs.toFixed(2), lo: +lo.toFixed(2), hi: +hi.toFixed(2), rawP: +rawP.toFixed(4) };
}

export function holmAdjust(pVals) {
  const m = pVals.length;
  const idx = pVals.map((p, i) => ({ p, i })).sort((a, b) => a.p - b.p);
  const out = new Array(m);
  let prev = 0;
  for (let k = 0; k < m; k++) {
    const adj = Math.min(1, Math.max(prev, (m - k) * idx[k].p));
    prev = adj;
    out[idx[k].i] = +adj.toFixed(4);
  }
  return out;
}

export function buildVxStore(vxBars) {
  const vxRaw = vxBars.map(b => ({ ...b, utcMs: etStrToUtcMs(b.ts) })).sort((a, b) => a.utcMs - b.utcMs);
  const vxPts = [];
  const wV = new RollingWin(5760), wS = new RollingWin(5760);
  let lastBkt = -1;
  for (const b of vxRaw) {
    const bkt = Math.floor(b.utcMs / 300000);
    if (bkt === lastBkt) continue;
    lastBkt = bkt;
    vxPts.push({
      utcMs: b.utcMs,
      vx1Med: wV.s.length >= 60 ? wV.pct(0.5) : null,
      vx1P33: wV.s.length >= 60 ? wV.pct(0.33) : null,
      vx1P67: wV.s.length >= 60 ? wV.pct(0.67) : null,
      spP33: wS.s.length >= 60 ? wS.pct(0.33) : null,
      spP67: wS.s.length >= 60 ? wS.pct(0.67) : null,
    });
    wV.push(b.vx1); wS.push(b.spread);
  }
  const getVx = (utcMs) => {
    const cutoff = Math.floor(utcMs / 60000) * 60000 - 15 * 60000;
    const i = findLatestIdxBefore(vxRaw, x => x.utcMs, cutoff);
    if (i < 0 || (cutoff - vxRaw[i].utcMs) > 120 * 60000) return null;
    const qi = findLatestIdxBefore(vxPts, x => x.utcMs, cutoff);
    if (qi < 0 || vxPts[qi].spP33 == null) return null;
    const b = vxRaw[i], q = vxPts[qi];
    return {
      vx1: b.vx1, spread: b.spread,
      vx1Ratio: q.vx1Med > 0 ? b.vx1 / q.vx1Med : 1,
      vx1Low: b.vx1 <= q.vx1P33, vx1High: b.vx1 >= q.vx1P67,
      spStress: b.spread <= q.spP33, spSteep: b.spread >= q.spP67,
      backwardated: b.spread < 0,
    };
  };
  return { vxRaw, vxPts, getVx };
}

export function buildMsStore(mf, { breadthOnly = false } = {}) {
  // Market Stats (real-time causal, RTH >= 09:35 ET, rolling quantiles built strictly across RTH 09:35..15:59)
  const tickWins = { burst: new RollingWin(3000) };
  const udvrWin = new RollingWin(3000);
  const nissWin = new RollingWin(3000);
  const abvWin = new RollingWin(3000);
  const msArr = [];
  const tickMins = breadthOnly
    ? [...new Set([...Object.keys(mf.abvd || {}), ...Object.keys(mf.niss || {})])].map(Number).sort((a, b) => a - b)
    : Object.keys(mf.tick).map(Number).sort((a, b) => a - b);
  const recentTickMax = [];
  let lastAbv = null;
  for (let i = 0; i < tickMins.length; i++) {
    const m = tickMins[i];
    const msStr = String(m);
    const { dateStr, minOfDay } = utcMsToEtParts(m * 1000);
    if (minOfDay < 575 || minOfDay >= 960) {
      if (minOfDay < 570) { recentTickMax.length = 0; lastAbv = null; }
      continue;
    }
    let tickBurst5 = null;
    if (mf.tick && mf.tick[msStr]) {
      const [tH, tL] = mf.tick[msStr];
      const tAbs = Math.max(Math.abs(tH), Math.abs(tL));
      recentTickMax.push(tAbs);
      if (recentTickMax.length > 5) recentTickMax.shift();
      tickBurst5 = Math.max(...recentTickMax);
    }

    const uVal = mf.udvr ? mf.udvr[msStr] : null;
    const udvrSkew = uVal != null && uVal > 0 ? Math.abs(Math.log(uVal)) : null;
    const nVal = mf.niss ? mf.niss[msStr] : null;
    const nissAbs = nVal != null ? Math.abs(nVal) : null;
    const aVal = mf.abvd ? mf.abvd[msStr] : null;
    const prev15Min = i >= 15 ? tickMins[i - 15] : null;
    const aPrev15 = (prev15Min != null && (m - prev15Min) <= 1200 && utcMsToEtParts(prev15Min * 1000).dateStr === dateStr && mf.abvd)
      ? mf.abvd[String(prev15Min)]
      : null;
    const abvDiff15 = (aVal != null && aPrev15 != null) ? Math.abs(aVal - aPrev15) : null;

    msArr.push({
      m, dateStr, minOfDay,
      tickBurst5,
      tickHigh: tickBurst5 != null && tickWins.burst.s.length >= 100 ? tickBurst5 >= tickWins.burst.pct(0.67) : null,
      tickLow: tickBurst5 != null && tickWins.burst.s.length >= 100 ? tickBurst5 <= tickWins.burst.pct(0.33) : null,
      udvrVal: uVal, udvrSkew,
      udvrExtreme: udvrSkew != null && udvrWin.s.length >= 100 ? udvrSkew >= udvrWin.pct(0.67) : null,
      udvrBalanced: udvrSkew != null && udvrWin.s.length >= 100 ? udvrSkew <= udvrWin.pct(0.33) : null,
      nissVal: nVal, nissAbs,
      nissExtreme: nissAbs != null && nissWin.s.length >= 100 ? nissAbs >= nissWin.pct(0.67) : null,
      nissBalanced: nissAbs != null && nissWin.s.length >= 100 ? nissAbs <= nissWin.pct(0.33) : null,
      abvDiff15,
      abvExtreme: abvDiff15 != null && abvWin.s.length >= 100 ? abvDiff15 >= abvWin.pct(0.67) : null,
      abvCalm: abvDiff15 != null && abvWin.s.length >= 100 ? abvDiff15 <= abvWin.pct(0.33) : null,
    });
    if (i % 3 === 0) {
      if (tickBurst5 != null) tickWins.burst.push(tickBurst5);
      if (udvrSkew != null) udvrWin.push(udvrSkew);
      if (nissAbs != null) nissWin.push(nissAbs);
      if (abvDiff15 != null) abvWin.push(abvDiff15);
    }
  }
  const msMap = new Map(msArr.map(x => [x.m, x]));
  const getMs = (utcMs) => {
    const floorS = Math.floor(utcMs / 60000) * 60;
    const { minOfDay } = utcMsToEtParts(floorS * 1000);
    if (minOfDay < 576 || minOfDay >= 960) return null; // strictly after 09:36 so prev completed bar >= 09:35
    const idx = findLatestIdxBefore(msArr, x => x.m, floorS - 59);
    if (idx < 0 || (floorS - msArr[idx].m) > 180) return null;
    return msArr[idx];
  };
  return { msArr, msMap, getMs };
}

export async function loadNqAndEsBars({ nqStart, endExcl, depthMap = {}, includeEs = true }) {
  const nqQ = await query(`
    SELECT ts::text AS ts_str, open::float AS o, high::float AS h, low::float AS l, close::float AS c,
           COALESCE(bid_volume, 0)::float AS bv, COALESCE(ask_volume, 0)::float AS av
    FROM price_bars_primary
    WHERE symbol = 'NQ' AND ts >= $1::timestamp AND ts < $2::timestamp
    ORDER BY ts ASC
  `, [nqStart, endExcl]);

  const esByUnixS = new Map();
  if (includeEs) {
    const esQ = await query(`
      SELECT ts::text AS ts_str, close::float AS c
      FROM price_bars_es_front
      WHERE ts >= $1::timestamp AND ts < $2::timestamp
      ORDER BY ts ASC
    `, [nqStart, endExcl]);
    for (const r of esQ.rows) {
      const s = Math.floor(etStrToUtcMs(r.ts_str.slice(0, 19)) / 1000);
      esByUnixS.set(s, r.c);
    }
  }

  return nqQ.rows.map(r => {
    const tsStr = r.ts_str.slice(0, 19);
    const utcMs = etStrToUtcMs(tsStr);
    const unixS = Math.floor(utcMs / 1000);
    const ep = utcMsToEtParts(utcMs);
    const da = depthMap[tsStr] || null;
    return {
      tsStr, utcMs, unixS, ...ep, o: r.o, h: r.h, l: r.l, c: r.c, vol: r.bv + r.av,
      b10: da ? da[0] : null, a10: da ? da[1] : null, d10: da ? (da[0] + da[1]) : null, d40: da ? (da[2] + da[3]) : null,
      esC: esByUnixS.get(unixS) || null,
    };
  });
}

export function buildNqIndicators(bars) {
  const n = bars.length;
  const atr15 = new Float64Array(n), atrMed = new Float64Array(n), roc10 = new Float64Array(n), rocP95 = new Float64Array(n);
  const d40Med = new Float64Array(n), d10Med = new Float64Array(n);
  const esDivAbs = new Float64Array(n), esDivHigh = new Uint8Array(n), esDivLow = new Uint8Array(n);
  const aWin = new RollingWin(2760), rWin = new RollingWin(2760), d4Win = new RollingWin(500), d1Win = new RollingWin(500);
  const esWin = new RollingWin(2760);
  let atrSum = 0;
  const betaWin = []; let sxy = 0, sxx = 0;

  for (let i = 0; i < n; i++) {
    const pc = i > 0 ? bars[i - 1].c : bars[i].o;
    atrSum += Math.max(bars[i].h - bars[i].l, Math.abs(bars[i].h - pc), Math.abs(bars[i].l - pc));
    if (i >= 16) {
      const ppc = bars[i - 16].c;
      atrSum -= Math.max(bars[i - 15].h - bars[i - 15].l, Math.abs(bars[i - 15].h - ppc), Math.abs(bars[i - 15].l - ppc));
    }
    atr15[i] = i >= 15 ? atrSum / 15 : 0;
    roc10[i] = (i >= 10 && (bars[i].utcMs - bars[i - 10].utcMs) <= 25 * 60000) ? (bars[i].c - bars[i - 10].c) : 0;

    if (i > 0 && bars[i].esC && bars[i - 1].esC && (bars[i].unixS - bars[i - 1].unixS) === 60) {
      const rn = Math.log(bars[i].c / bars[i - 1].c), re = Math.log(bars[i].esC / bars[i - 1].esC);
      betaWin.push([rn * re, re * re]); sxy += rn * re; sxx += re * re;
      if (betaWin.length > 5000) { const old = betaWin.shift(); sxy -= old[0]; sxx -= old[1]; }
    }
    let edv = 0;
    if (i >= 30 && bars[i].esC && bars[i - 30].esC && (bars[i].unixS - bars[i - 30].unixS) <= 2400 && sxx > 0) {
      const beta = Math.min(2.5, Math.max(0.4, sxy / sxx));
      edv = Math.abs(Math.log(bars[i].c / bars[i - 30].c) - beta * Math.log(bars[i].esC / bars[i - 30].esC));
      esDivAbs[i] = edv;
    }

    if (i % 5 === 0) {
      if (rWin.s.length >= 60) rocP95[i] = rWin.pct(0.95);
      if (aWin.s.length >= 60) atrMed[i] = aWin.pct(0.5);
      if (d4Win.s.length >= 60) d40Med[i] = d4Win.pct(0.5);
      if (d1Win.s.length >= 60) d10Med[i] = d1Win.pct(0.5);
      if (esWin.s.length >= 60 && edv > 0) {
        esDivHigh[i] = edv >= esWin.pct(0.67) ? 1 : 0;
        esDivLow[i] = edv <= esWin.pct(0.33) ? 1 : 0;
      }
      if (atr15[i] > 0) { rWin.push(Math.abs(roc10[i])); aWin.push(atr15[i]); }
      if (bars[i].d40 != null) { d4Win.push(bars[i].d40); d1Win.push(bars[i].d10); }
      if (edv > 0) esWin.push(edv);
    } else if (i > 0) {
      rocP95[i] = rocP95[i - 1]; atrMed[i] = atrMed[i - 1]; d40Med[i] = d40Med[i - 1]; d10Med[i] = d10Med[i - 1];
      esDivHigh[i] = esDivHigh[i - 1]; esDivLow[i] = esDivLow[i - 1];
    }
  }

  const icebergAt = (idx, dir) => {
    if (idx < 6 || !(atr15[idx] > 0) || !(d10Med[idx] > 0)) return null;
    let sv = 0, sd = 0, cd = 0;
    for (let k = idx - 5; k < idx; k++) {
      sv += bars[k].vol;
      const s = dir === 1 ? bars[k].b10 : bars[k].a10;
      if (s != null) { sd += s; cd++; }
    }
    if (!cd || sv <= 0) return null;
    const mv = Math.abs(bars[idx - 1].c - bars[idx - 5].o), ms = d10Med[idx] / 2;
    return ms > 0 ? (sv / (mv + 0.25 * atr15[idx])) * ((sd / cd) / ms) : null;
  };

  return { atr15, atrMed, roc10, rocP95, d40Med, d10Med, esDivAbs, esDivHigh, esDivLow, icebergAt };
}

export async function loadSetupCandidates({ evalStart, endExcl, enrichFeatures, icebergAt, or5Only = false }) {
  const sftTypes = [...SIM_FORWARD_TEST.keys()];
  const typeFilter = or5Only
    ? `AND setup_type ~ '^OR5_(HIGH|LOW|MID)_FADE_'`
    : `AND (setup_type = ANY($3::text[])
        OR setup_type ~ '^FAILED_SWEEP_REVERSAL_'
        OR setup_type ~ '^OR5_(HIGH|LOW|MID)_FADE_'
        OR setup_type ~ '^OR30_HIGH_FADE_')`;
  const params = or5Only ? [evalStart, endExcl] : [evalStart, endExcl, sftTypes];
  const sQ = await query(`
    SELECT id, trade_date::text AS trade_date, fired_at::text AS fired_at, resolved_at::text AS resolved_at,
           expires_at::text AS expires_at,
           setup_type, actual_pnl::float AS pnl, entry_zone_high::float AS ez_hi, entry_zone_low::float AS ez_lo,
           stop_level::float AS stop_lv, t1_level::float AS t1_lv, mae_points::float AS mae_pts, mfe_points::float AS mfe_pts
    FROM active_setups
    WHERE ${REAL_TRADE_FILTER}
      AND trade_date >= $1::date AND trade_date < $2::date
      AND is_cluster_primary = true
      AND resolution IN ('TARGET_HIT', 'STOP_HIT', 'TIME_EXPIRED')
      AND actual_pnl IS NOT NULL
      ${typeFilter}
    ORDER BY fired_at ASC
  `, params);

  const pool = [];
  const absWin = new RollingWin(200);
  for (const r of sQ.rows) {
    const entryUtc = etStrToUtcMs(r.fired_at);
    const f = enrichFeatures(entryUtc);
    if (!f.v) continue;
    const exitUtc = r.resolved_at ? Math.max(entryUtc + 60000, etStrToUtcMs(r.resolved_at)) : entryUtc + 1800000;
    const expRaw = r.expires_at ? etStrToUtcMs(r.expires_at) : null;
    const expUtc = (expRaw && expRaw > entryUtc) ? expRaw : (entryUtc + 120 * 60000);
    const ep = r.ez_hi ?? r.ez_lo;
    const sd = (ep != null && r.stop_lv != null) ? Math.abs(ep - r.stop_lv) : 25;
    const dir = r.setup_type.includes('_LONG') ? 1 : (r.setup_type.includes('_SHORT') ? -1 : (r.t1_lv != null && ep != null ? (r.t1_lv > ep ? 1 : -1) : null));
    const adv = r.mae_pts != null ? Math.max(0, r.mae_pts * 2) : Math.max(0, r.pnl < 0 ? -r.pnl : sd * 2);
    const fav = r.mfe_pts != null ? Math.max(0, r.mfe_pts * 2) : Math.max(0, r.pnl > 0 ? r.pnl : 0);

    let fam = 'SIM1_FWD';
    if (r.setup_type.startsWith('FAILED_SWEEP_REVERSAL_')) fam = 'FAILED_SWEEP';
    else if (/^OR5_/.test(r.setup_type)) fam = 'OR5_FADE';
    else if (/^OR30_/.test(r.setup_type)) fam = 'OR30_HIGH_FADE';

    let weakIceberg = false;
    if (fam === 'OR5_FADE' && f.bi >= 0 && dir != null && icebergAt) {
      const sc = icebergAt(f.bi, dir);
      if (sc != null) {
        if (absWin.s.length >= 20) weakIceberg = sc <= absWin.pct(0.33);
        absWin.push(sc);
      }
    }
    pool.push({
      id: r.id, fam, setupType: r.setup_type, date: r.trade_date, entryUtc, exitUtc, expUtc,
      dir, ep, stopLv: r.stop_lv, t1Lv: r.t1_lv, stopDist: sd,
      netDollars: r.pnl, maxAdvDollars: adv, maxFavDollars: fav,
      weakIceberg, thickBook: false, ...f,
    });
  }
  return pool;
}

export function buildLiqRthTrades({ bars, atr15, roc10, rocP95, d40Med, evalStart, enrichFeatures }) {
  const n = bars.length;
  const d4WinPre = new RollingWin(250);
  const liqTrades = [];
  let busyIdx = -1;
  for (let i = 20; i < n - 32; i++) {
    const b = bars[i];
    if (b.dateStr < evalStart || b.minOfDay < 575 || b.minOfDay > 900) continue;
    if (i <= busyIdx || !(atr15[i] > 0) || !(rocP95[i] > 0) || Math.abs(roc10[i]) < rocP95[i]) continue;
    if ((bars[i + 1].utcMs - b.utcMs) > 120000) continue;
    const eb = bars[i + 1];
    const f = enrichFeatures(eb.utcMs);
    if (!f.v) continue;
    const dir = roc10[i] > 0 ? 1 : -1;
    const ep = eb.o, sd = 2.5 * atr15[i], sp = dir === 1 ? ep - sd : ep + sd;
    let xi = i + 30, xp = null, ma = 0, mf = 0;
    for (let j = i + 1; j <= Math.min(n - 1, i + 30); j++) {
      const bj = bars[j];
      if (bj.minOfDay >= 955) { xi = j; xp = bj.o; break; }
      if (dir === 1) { ma = Math.max(ma, ep - bj.l); mf = Math.max(mf, bj.h - ep); if (bj.l <= sp) { xi = j; xp = sp; break; } }
      else { ma = Math.max(ma, bj.h - ep); mf = Math.max(mf, ep - bj.l); if (bj.h >= sp) { xi = j; xp = sp; break; } }
      if (j === i + 30 || j === n - 1) { xi = j; xp = bj.c; break; }
    }
    if (xp == null) continue;
    busyIdx = xi;
    let thickBook = false;
    const d4Rat = (b.d40 != null && d40Med[i] > 0) ? b.d40 / d40Med[i] : null;
    if (d4Rat != null) {
      if (d4WinPre.s.length >= 25) thickBook = d4Rat >= d4WinPre.pct(0.67);
      d4WinPre.push(d4Rat);
    }
    const baseNet = (dir * (xp - ep) - 1) * 2;
    liqTrades.push({
      fam: 'LIQ_RTH', setupType: 'LIQ_RTH', date: eb.dateStr,
      entryIdx: i + 1, entryUtc: eb.utcMs, exitUtc: bars[xi].utcMs,
      dir, ep, atr15AtSig: atr15[i], stopDist: sd,
      netDollars: baseNet, maxAdvDollars: ma * 2, maxFavDollars: mf * 2,
      weakIceberg: false, thickBook, ...f,
    });
  }
  return liqTrades;
}

async function run() {
  console.log('Loading cached VX, depth, and multi-feed SCID caches...');
  const vxJson = JSON.parse(fs.readFileSync('scratch/vx_1m_2026_forward.json', 'utf8'));
  const depthMap = JSON.parse(fs.readFileSync('scratch/depth_1m_rth_2026.json', 'utf8')).bars;
  const mf = JSON.parse(fs.readFileSync('scratch/multifeed_1m_2026.json', 'utf8'));

  // Build fast VX store with RollingWin
  const { getVx } = buildVxStore(vxJson.bars);

  // ZN (10m10s = 610s delay) & FESX (15m = 900s delay)
  const znStore = buildOhlcSeriesStore(mf.zn, 2880, 5);
  const fesxStore = buildOhlcSeriesStore(mf.fesx, 2880, 5);

  const { msMap, getMs } = buildMsStore(mf);

  // Load NQ 1m bars + ES 1m bars (price_bars_es_front)
  const bars = await loadNqAndEsBars({ nqStart: NQ_START, endExcl: END_EXCL, depthMap, includeEs: true });
  const n = bars.length;
  const { atr15, atrMed, roc10, rocP95, d40Med, esDivHigh, esDivLow, icebergAt } = buildNqIndicators(bars);

  function enrichFeatures(utcMs) {
    const v = getVx(utcMs);
    const unixS = Math.floor(utcMs / 1000);
    const zn = znStore.getAt(unixS - 610);
    const fesx = fesxStore.getAt(unixS - 900);
    const ms = getMs(utcMs);
    const bi = findLatestIdxBefore(bars, x => x.utcMs, Math.floor(utcMs / 60000) * 60000);
    const atr = bi >= 0 && atr15[bi] > 0 ? atr15[bi] : 15;
    const atrRatio = bi >= 0 && atrMed[bi] > 0 ? atr15[bi] / atrMed[bi] : 1;
    const esHigh = bi >= 0 ? esDivHigh[bi] === 1 : null;
    const esLow = bi >= 0 ? esDivLow[bi] === 1 : null;
    const { minOfDay } = utcMsToEtParts(utcMs);
    return {
      v, zn, fesx, ms, atr, atrRatio, esHigh, esLow,
      inEuroGbx: minOfDay >= 120 && minOfDay < 570,
      isRth: minOfDay >= 570 && minOfDay < 960,
      bi,
    };
  }

  // Load candidate setups (2026-06-29..2026-11-18)
  const pool = await loadSetupCandidates({ evalStart: EVAL_START, endExcl: END_EXCL, enrichFeatures, icebergAt });

  // Liq Pull RTH causal replay (2026-06-29..2026-11-18) + bar-by-bar 1m path tracking
  const liqTrades = buildLiqRthTrades({ bars, atr15, roc10, rocP95, d40Med, evalStart: EVAL_START, enrichFeatures });
  for (const tr of liqTrades) pool.push(tr);
  pool.sort((a, b) => a.entryUtc - b.entryUtc);
  console.log(`Loaded pool=${pool.length} candidates (${liqTrades.length} Liq Pull RTH) over ${WINDOW}`);

  // === PART 1: COUNTED TESTS T1..T5 ===
  const tests = [];
  const sim1 = pool.filter(t => t.fam === 'SIM1_FWD');
  const gbxEuro = pool.filter(t => (t.fam === 'SIM1_FWD' || t.fam === 'FAILED_SWEEP') && t.inEuroGbx);
  const rthFades = pool.filter(t => t.isRth && (t.fam === 'OR5_FADE' || t.fam === 'OR30_HIGH_FADE' || t.fam === 'SIM1_FWD'));
  const rthFadeEs = pool.filter(t => t.isRth && (t.fam === 'OR5_FADE' || t.fam === 'SIM1_FWD'));
  const liqStress = liqTrades.filter(t => t.v.spStress);

  const mkArr = (arr) => arr.map(t => ({ date: t.date, val: t.netDollars }));
  tests.push({ id: 'T1_ZN_Sim1', ...dayBlockedDiff(mkArr(sim1.filter(t => t.zn?.calm)), mkArr(sim1.filter(t => t.zn?.shock)), 'T1') });
  tests.push({ id: 'T2_FESX_EuroGbx', ...dayBlockedDiff(mkArr(gbxEuro.filter(t => t.fesx?.calm)), mkArr(gbxEuro.filter(t => t.fesx?.shock)), 'T2') });
  tests.push({ id: 'T3_ES_RthFades', ...dayBlockedDiff(mkArr(rthFadeEs.filter(t => t.esLow === true)), mkArr(rthFadeEs.filter(t => t.esHigh === true)), 'T3') });
  tests.push({ id: 'T4_UDVR_RthFades', ...dayBlockedDiff(mkArr(rthFades.filter(t => t.ms?.udvrBalanced === true)), mkArr(rthFades.filter(t => t.ms?.udvrExtreme === true)), 'T4') });
  tests.push({ id: 'T5_TICK_LiqStress', ...dayBlockedDiff(mkArr(liqStress.filter(t => t.ms?.tickHigh === true)), mkArr(liqStress.filter(t => t.ms?.tickLow === true)), 'T5') });

  // === PART 2: 1-BY-1 SETUP MATRIX + H1/H2 SPLIT ===
  const feedDefs = [
    ['ZN_Calm_vs_Shock', t => t.zn?.calm === true, t => t.zn?.shock === true],
    ['FESX_Calm_vs_Shock', t => t.fesx?.calm === true, t => t.fesx?.shock === true],
    ['ES_Aligned_vs_Div', t => t.esLow === true, t => t.esHigh === true],
    ['UDVR_Balanced_vs_Ext', t => t.ms?.udvrBalanced === true, t => t.ms?.udvrExtreme === true],
    ['TICK_Low_vs_High', t => t.ms?.tickLow === true, t => t.ms?.tickHigh === true],
    ['NISS_Balanced_vs_Ext', t => t.ms?.nissBalanced === true, t => t.ms?.nissExtreme === true],
    ['ABVDIFF_Calm_vs_Ext', t => t.ms?.abvCalm === true, t => t.ms?.abvExtreme === true],
  ];
  const cohorts = [
    ['Sim1_All', t => t.fam === 'SIM1_FWD'],
    ['Sim1_GBX', t => t.fam === 'SIM1_FWD' && !t.isRth],
    ['Sim1_RTH', t => t.fam === 'SIM1_FWD' && t.isRth],
    ['LiqPull_RTH', t => t.fam === 'LIQ_RTH'],
    ['LiqPull_Stress', t => t.fam === 'LIQ_RTH' && t.v.spStress],
    ['OR5_FADE', t => t.fam === 'OR5_FADE'],
    ['FAILED_SWEEP', t => t.fam === 'FAILED_SWEEP'],
  ];
  const matrix = [];
  for (const [fn, pA, pB] of feedDefs) {
    for (const [cn, cp] of cohorts) {
      const sub = pool.filter(cp);
      const A = sub.filter(pA), B = sub.filter(pB);
      if (A.length < 15 || B.length < 15) continue;
      const full = dayBlockedDiff(mkArr(A), mkArr(B), `M_${fn}_${cn}`);
      const h1 = dayBlockedDiff(mkArr(A.filter(t => t.date < H2_START)), mkArr(B.filter(t => t.date < H2_START)), `M1_${fn}_${cn}`);
      const h2 = dayBlockedDiff(mkArr(A.filter(t => t.date >= H2_START)), mkArr(B.filter(t => t.date >= H2_START)), `M2_${fn}_${cn}`);
      matrix.push({ feed: fn, cohort: cn, ...full, h1Diff: h1.diff, h2Diff: h2.diff });
    }
  }

  // === PART 3: INCREMENTAL STEPWISE ABLATION (H1 vs H2 & Full, 1 MNQ + $4,500 DD 15% VaR) ===
  function simArm(stream, ddLimit, maxK, riskFrac) {
    let eq = 0, hwm = 0, maxDd = 0, breaches = 0, act = -1, taken = 0, wins = 0, vetoed = 0;
    const daily = new Map();
    for (const t of stream) {
      if (t.entryUtc <= act) continue;
      const cushion = eq - hwm + ddLimit;
      if (cushion <= 0) { vetoed++; continue; }
      const scale = Math.max(t.atrRatio, t.v.vx1Ratio) * (t.v.backwardated ? 1.25 : 1);
      const rp = Math.min(Math.max(15, t.stopDist), 4 * t.atr);
      const cVar = Math.max(100, rp * (scale / Math.max(0.5, t.atrRatio)) * 2);
      const k = riskFrac === 'fixed' ? maxK : Math.min(maxK, Math.max(0, Math.floor((cushion * riskFrac) / cVar)));
      if (k < 1) { vetoed++; continue; }
      act = t.exitUtc; taken++;
      const pnl = t.netDollars * k;
      if (pnl >= 0) wins++;
      const wi = eq - t.maxAdvDollars * k, bi = eq + t.maxFavDollars * k, pe = eq + pnl;
      hwm = Math.max(hwm, bi); maxDd = Math.max(maxDd, hwm - wi, hwm - pe);
      if (hwm - wi >= ddLimit) breaches++;
      eq = pe; hwm = Math.max(hwm, eq);
      daily.set(t.date, (daily.get(t.date) || 0) + pnl);
    }
    return {
      taken, vetoed, wr: taken ? +(100 * wins / taken).toFixed(1) : 0,
      net: +eq.toFixed(2), maxDd: +maxDd.toFixed(2), breaches,
      calmar: maxDd > 0 ? +(eq / maxDd).toFixed(2) : 0,
      daily,
    };
  }

  const isS = (f) => f === 'SIM1_FWD' || f === 'LIQ_RTH' || f === 'FAILED_SWEEP';
  const isC = (f) => f === 'OR5_FADE' || f === 'OR30_HIGH_FADE';
  const arm1 = pool.filter(t => (isS(t.fam) && t.v.spStress) || (isC(t.fam) && t.v.spSteep));
  const arm2 = arm1.filter(t => !(t.fam === 'LIQ_RTH' && t.thickBook) && !(t.fam === 'OR5_FADE' && t.weakIceberg));

  // Candidate single-feed overlays tested on Arm 2 in H1 to pick top H1 external filter for T6 in H2
  const candidateOverlays = [
    ['ZN_SkipShock', t => !t.zn?.shock],
    ['ZN_OnlyCalmOrNeutral', t => !t.zn?.shock],
    ['FESX_SkipEuroShockInGbx', t => !(t.inEuroGbx && t.fesx?.shock)],
    ['ES_SkipExtDivInRthFade', t => !(t.isRth && (t.fam === 'OR5_FADE' || t.fam === 'SIM1_FWD') && t.esHigh)],
    ['UDVR_SkipExtSkewInRthFade', t => !(t.isRth && isC(t.fam) && t.ms?.udvrExtreme)],
    ['TICK_SkipLowBurstInLiq', t => !(t.fam === 'LIQ_RTH' && t.ms?.tickLow)],
    ['NISS_SkipExtInRthFade', t => !(t.isRth && isC(t.fam) && t.ms?.nissExtreme)],
    ['ABV_SkipExtInRthFade', t => !(t.isRth && isC(t.fam) && t.ms?.abvExtreme)],
  ];
  let bestOverlay = candidateOverlays[0];
  let bestH1Calmar = -1e9;
  const h1Dates = new Set(pool.filter(t => t.date < H2_START).map(t => t.date));
  const h2Dates = new Set(pool.filter(t => t.date >= H2_START).map(t => t.date));
  const baseH1 = simArm(arm2.filter(t => h1Dates.has(t.date)), 2000, 1, 'fixed');
  for (const [nm, fn] of candidateOverlays) {
    const r = simArm(arm2.filter(t => h1Dates.has(t.date) && fn(t)), 2000, 1, 'fixed');
    if (r.taken >= 80 && r.calmar > bestH1Calmar) { bestH1Calmar = r.calmar; bestOverlay = [nm, fn]; }
  }
  const baseH2 = simArm(arm2.filter(t => h2Dates.has(t.date)), 2000, 1, 'fixed');
  const ovH2 = simArm(arm2.filter(t => h2Dates.has(t.date) && bestOverlay[1](t)), 2000, 1, 'fixed');
  const allH2Days = [...new Set([...baseH2.daily.keys(), ...ovH2.daily.keys()])].sort();
  const h2Pairs = allH2Days.map(d => ({ date: d, diff: (ovH2.daily.get(d) || 0) - (baseH2.daily.get(d) || 0) }));
  tests.push({ id: `T6_IncH2_${bestOverlay[0]}`, h1BaseCalmar: baseH1.calmar, h1OvCalmar: bestH1Calmar, h2BaseNet: baseH2.net, h2OvNet: ovH2.net, ...dayBlockedPaired(h2Pairs, 'T6') });

  // Stepwise ablation table across H1, H2, Full (both 1 MNQ & $4,500 DD 15% VaR)
  const ladder = [
    ['0_Unrouted', pool],
    ['1_VX2_VX1', arm1],
    ['2_+Depth', arm2],
    ['3a_+ZN_NoShock', arm2.filter(t => !t.zn?.shock)],
    ['3b_+FESX_NoEuroShock', arm2.filter(t => !(t.inEuroGbx && t.fesx?.shock))],
    ['3c_+ES_NoDivRth', arm2.filter(t => !(t.isRth && (t.fam === 'OR5_FADE' || t.fam === 'SIM1_FWD') && t.esHigh))],
    ['3d_+UDVR_NoExtFade', arm2.filter(t => !(t.isRth && isC(t.fam) && t.ms?.udvrExtreme))],
    ['3e_+TICK_NoLowLiq', arm2.filter(t => !(t.fam === 'LIQ_RTH' && t.ms?.tickLow))],
    ['3f_+NISS_NoExtFade', arm2.filter(t => !(t.isRth && isC(t.fam) && t.ms?.nissExtreme))],
    ['4_AllCombined', arm2.filter(t => !t.zn?.shock && !(t.inEuroGbx && t.fesx?.shock) && !(t.isRth && isC(t.fam) && t.ms?.udvrExtreme))],
  ];
  const ladderOut = ladder.map(([name, st]) => {
    const f1 = simArm(st, 2000, 1, 'fixed');
    const f10 = simArm(st, 4500, 10, 0.15);
    const h1 = simArm(st.filter(t => h1Dates.has(t.date)), 2000, 1, 'fixed');
    const h2 = simArm(st.filter(t => h2Dates.has(t.date)), 2000, 1, 'fixed');
    return {
      arm: name,
      full1MNQ: { taken: f1.taken, vetoed: f1.vetoed, wr: f1.wr, net: f1.net, dd: f1.maxDd, br: f1.breaches, cal: f1.calmar },
      h1_1MNQ: { taken: h1.taken, net: h1.net, dd: h1.maxDd, cal: h1.calmar },
      h2_1MNQ: { taken: h2.taken, net: h2.net, dd: h2.maxDd, cal: h2.calmar },
      full4500_VaR15: { taken: f10.taken, vetoed: f10.vetoed, net: f10.net, dd: f10.maxDd, br: f10.breaches, cal: f10.calmar },
    };
  });

  // === PART 4: 1-MINUTE PATH EXIT REPLACEMENTS (Liq Pull RTH Stress + Active Setups Replay) ===
  function simLiqVariant(tr, mode) {
    // 1-minute causal bar-by-bar replay from tr.entryIdx, conservative stop-first
    const d = tr.dir, ep = tr.ep, atr = tr.atr15AtSig;
    let stopMult = 2.5, targetMult = null;
    if (mode === 'vx1_adaptive') {
      if (tr.v.vx1High) { stopMult = 3.125; targetMult = 3.5; }
      else if (tr.v.vx1Low) { stopMult = 2.0; targetMult = 1.5; }
      else { stopMult = 2.5; targetMult = 2.5; }
    } else if (mode === 'partial_lock') {
      // 2 MNQ: 1 MNQ out at +1.25*ATR15, trail remaining 1 MNQ at 1.5*ATR15
      let stop1 = d === 1 ? ep - 2.5 * atr : ep + 2.5 * atr;
      const tp1 = d === 1 ? ep + 1.25 * atr : ep - 1.25 * atr;
      let leg1Done = false, leg1Pnl = 0, bestPx = ep;
      let xi = Math.min(n - 1, tr.entryIdx + 29), xp = bars[xi].c;
      for (let j = tr.entryIdx; j <= Math.min(n - 1, tr.entryIdx + 29); j++) {
        const bj = bars[j];
        if (bj.minOfDay >= 955) { xp = bj.o; break; }
        const curStop = leg1Done ? (d === 1 ? Math.max(stop1, bestPx - 1.5 * atr) : Math.min(stop1, bestPx + 1.5 * atr)) : stop1;
        if (d === 1 ? bj.l <= curStop : bj.h >= curStop) { xp = curStop; break; }
        if (!leg1Done && (d === 1 ? bj.h >= tp1 : bj.l <= tp1)) {
          leg1Done = true;
          leg1Pnl = (d * (tp1 - ep) - 1) * 2;
        }
        bestPx = d === 1 ? Math.max(bestPx, bj.h) : Math.min(bestPx, bj.l);
        if (j === tr.entryIdx + 29 || j === n - 1) { xp = bj.c; break; }
      }
      const leg2Pnl = (d * (xp - ep) - 1) * 2;
      return leg1Done ? (leg1Pnl + leg2Pnl) : (leg2Pnl * 2);
    } else if (mode === 'tick_exhaustion') {
      stopMult = 2.5;
    }

    const sp = d === 1 ? ep - stopMult * atr : ep + stopMult * atr;
    const tp = targetMult != null ? (d === 1 ? ep + targetMult * atr : ep - targetMult * atr) : null;
    let xp = null;
    for (let j = tr.entryIdx; j <= Math.min(n - 1, tr.entryIdx + 29); j++) {
      const bj = bars[j];
      if (bj.minOfDay >= 955) { xp = bj.o; break; }
      if (d === 1 ? bj.l <= sp : bj.h >= sp) { xp = sp; break; }
      if (tp != null && (d === 1 ? bj.h >= tp : bj.l <= tp)) { xp = tp; break; }
      if (mode === 'tick_exhaustion' && j >= tr.entryIdx + 4) {
        const ms = msMap.get(bj.unixS);
        if (ms && ms.tickHigh && ms.udvrExtreme) {
          // If extreme NQ tick + UDVR occurs AGAINST trade direction, exit at close
          const udvrBull = ms.udvrVal > 1.0;
          if ((d === 1 && !udvrBull) || (d === -1 && udvrBull)) { xp = bj.c; break; }
        }
      }
      if (j === tr.entryIdx + 29 || j === n - 1) { xp = bj.c; break; }
    }
    return (d * (xp - ep) - 1) * 2;
  }

  const t7Pairs = [], t8Pairs = [], exTickPairs = [];
  let sumBase1 = 0, sumVxAdapt = 0, sumTickEx = 0, sumBase2 = 0, sumPart = 0;
  for (const tr of liqStress) {
    const b1 = tr.netDollars;
    const v1 = simLiqVariant(tr, 'vx1_adaptive');
    const tk = simLiqVariant(tr, 'tick_exhaustion');
    const p2 = simLiqVariant(tr, 'partial_lock');
    sumBase1 += b1; sumVxAdapt += v1; sumTickEx += tk;
    sumBase2 += b1 * 2; sumPart += p2;
    t7Pairs.push({ date: tr.date, diff: v1 - b1 });
    t8Pairs.push({ date: tr.date, diff: p2 - (b1 * 2) });
    exTickPairs.push({ date: tr.date, diff: tk - b1 });
  }
  tests.push({ id: 'T7_1mPath_Vx1Adapt', baseNet: +sumBase1.toFixed(2), altNet: +sumVxAdapt.toFixed(2), ...dayBlockedPaired(t7Pairs, 'T7') });
  tests.push({ id: 'T8_1mPath_PartialLock_2MNQ', baseNet: +sumBase2.toFixed(2), altNet: +sumPart.toFixed(2), ...dayBlockedPaired(t8Pairs, 'T8') });

  // Also test 1m-path replacement on Routed Active Setups (`Sim1 Fwd`, `OR5_FADE`, `FAILED_SWEEP`) with valid stop/t1
  const routedSetups = arm2.filter(t => t.fam !== 'LIQ_RTH' && t.dir != null && t.ep != null && t.stopLv != null && t.t1Lv != null && t.bi >= 0);
  const setupComp = { n: 0, dbNet: 0, pathOrigNet: 0, pathVxAdaptNet: 0, pathPartial2Net: 0, pathOrigNet2: 0 };
  const sAdaptPairs = [], sPartPairs = [];
  for (const t of routedSetups) {
    // Causal start bar strictly >= entry minute
    const bi = findLatestIdxBefore(bars, x => x.utcMs, Math.floor(t.entryUtc / 60000) * 60000 + 1);
    if (bi < 0 || bi + 2 >= n) continue;
    const ep = t.ep, d = t.dir, origSp = t.stopLv, origTp = t.t1Lv;
    const origSd = Math.abs(ep - origSp), origTd = Math.abs(origTp - ep);
    if (!(origSd > 1) || !(origTd > 1)) continue;

    // Ex-ante max horizon using setup expires_at (capped at 120 bars; RTH setups close by 15:55 ET)
    const maxJ = Math.min(n - 1, bi + Math.min(120, Math.max(15, Math.round((t.expUtc - t.entryUtc) / 60000))));
    const simSet = (sp, tp) => {
      let xp = bars[maxJ].c;
      for (let j = bi + 1; j <= maxJ; j++) {
        const bj = bars[j];
        if (t.isRth && bj.dateStr !== bars[bi].dateStr) { xp = bars[j - 1].c; break; }
        if (d === 1 ? bj.l <= sp : bj.h >= sp) { xp = sp; break; }
        if (d === 1 ? bj.h >= tp : bj.l <= tp) { xp = tp; break; }
        if (t.isRth && bj.minOfDay >= 955) { xp = bj.c; break; }
      }
      return (d * (xp - ep) - 1) * 2;
    };
    const rOrig = simSet(origSp, origTp);
    const mult = t.v.vx1High ? 1.25 : (t.v.vx1Low ? 0.80 : 1.0);
    const rAdapt = simSet(d === 1 ? ep - origSd * mult : ep + origSd * mult, d === 1 ? ep + origTd * mult : ep - origTd * mult);

    // Partial lock: 1 MNQ at 0.5*origTd (or 1.25*ATR), trail other at 1.5*ATR
    let leg1 = false, leg1Pnl = 0, bestPx = ep, xp2 = bars[maxJ].c;
    const tpHalf = d === 1 ? ep + Math.min(origTd * 0.6, 1.25 * t.atr) : ep - Math.min(origTd * 0.6, 1.25 * t.atr);
    for (let j = bi + 1; j <= maxJ; j++) {
      const bj = bars[j];
      if (t.isRth && bj.dateStr !== bars[bi].dateStr) { xp2 = bars[j - 1].c; break; }
      const spCur = leg1 ? (d === 1 ? Math.max(origSp, bestPx - 1.5 * t.atr) : Math.min(origSp, bestPx + 1.5 * t.atr)) : origSp;
      if (d === 1 ? bj.l <= spCur : bj.h >= spCur) { xp2 = spCur; break; }
      if (!leg1 && (d === 1 ? bj.h >= tpHalf : bj.l <= tpHalf)) { leg1 = true; leg1Pnl = (d * (tpHalf - ep) - 1) * 2; }
      bestPx = d === 1 ? Math.max(bestPx, bj.h) : Math.min(bestPx, bj.l);
      if (t.isRth && bj.minOfDay >= 955) { xp2 = bj.c; break; }
    }
    const rPart2 = leg1 ? (leg1Pnl + (d * (xp2 - ep) - 1) * 2) : (d * (xp2 - ep) - 1) * 4;

    setupComp.n++;
    setupComp.dbNet += t.netDollars;
    setupComp.pathOrigNet += rOrig;
    setupComp.pathVxAdaptNet += rAdapt;
    setupComp.pathOrigNet2 += rOrig * 2;
    setupComp.pathPartial2Net += rPart2;
    sAdaptPairs.push({ date: t.date, diff: rAdapt - rOrig });
    sPartPairs.push({ date: t.date, diff: rPart2 - rOrig * 2 });
  }

  // Holm-Bonferroni on T1..T8
  const holmP = holmAdjust(tests.map(x => x.rawP));
  tests.forEach((x, idx) => { x.holmP = holmP[idx]; x.passed = x.holmP < 0.10 && x.lo != null && (x.lo > 0 || x.hi < 0); });

  const out = {
    meta: { prereg: PREREG, family: FAMILY, window: WINDOW, splitH2: H2_START, generatedAt: new Date().toISOString() },
    countedTests_T1_to_T8: tests,
    oneByOneMatrix: matrix,
    incrementalLadder: ladderOut,
    liqPull_1mExit_tickExtra: { baseNet: +sumBase1.toFixed(2), tickExNet: +sumTickEx.toFixed(2), ...dayBlockedPaired(exTickPairs, 'T_tickex') },
    activeSetups_1mPathReplay: {
      ...setupComp,
      adaptVsOrig1m: dayBlockedPaired(sAdaptPairs, 'S_adapt'),
      partialVsOrig2MNQ: dayBlockedPaired(sPartPairs, 'S_part'),
    },
  };

  fs.writeFileSync('scratch/multi_feed_ablation_20261119.json', JSON.stringify(out, null, 2));
  console.log('\n=== COUNTED TESTS (T1..T8, Holm alpha=0.10) ===');
  for (const t of tests) console.log(t.id, JSON.stringify(t));
  console.log('\n=== INCREMENTAL ABLATION LADDER (H1 vs H2 & $4.5k VaR15) ===');
  for (const l of ladderOut) console.log(l.arm, JSON.stringify(l));
  console.log('\n=== 1M PATH EXIT ON ACTIVE SETUPS ===', JSON.stringify(out.activeSetups_1mPathReplay));

  if (!process.argv.includes('--no-log')) {
    await logLook({
      family: FAMILY, dataWindow: WINDOW, kind: 'FORWARD', tests: 8,
      label: 'Multi-Feed (ZN, FESX, ES, TICK-NQ, UDVR-NQ, NISS-NQ, ABVDIFF-NQ) 1-by-1 & Stepwise Ablation + 1m Path Exits',
      script: 'scripts/backtest_multi_feed_ablation_20261119.mjs',
      prereg: PREREG, claimSlug: FAMILY,
      outcome: `Passed ${tests.filter(x => x.passed).length}/8 Holm tests; best H2 overlay=${bestOverlay[0]} (Holm p=${tests[5].holmP})`,
      ref: `mf_ablation_${Date.now()}`,
    });

    await recordClaim({
      slug: FAMILY,
      claimText: `Pre-registered 8-test Holm ablation (${WINDOW}, split H1/H2=${H2_START}): T1 ZN diff=${tests[0].diff} (Holm ${tests[0].holmP}), T2 FESX diff=${tests[1].diff} (Holm ${tests[1].holmP}), T3 ES diff=${tests[2].diff} (Holm ${tests[2].holmP}), T4 UDVR diff=${tests[3].diff} (Holm ${tests[3].holmP}), T5 TICK diff=${tests[4].diff} (Holm ${tests[4].holmP}), T6 H2 overlay=${bestOverlay[0]} diff=${tests[5].diff}/d (Holm ${tests[5].holmP}), T7 1m VX1 adapt=${tests[6].diff} (Holm ${tests[6].holmP}), T8 1m partial lock=${tests[7].diff} (Holm ${tests[7].holmP}).`,
      sourceFile: PREREG,
      sampleSize: pool.length,
      rigorStatus: tests.some(x => x.passed) ? 'partial_pass_see_report' : 'null_incremental_above_vx',
      status: 'PROVISIONAL',
      extra: out,
    });
  }

  process.exit(0);
}

const isMain = process.argv[1] && pathToFileURL(path.resolve(process.argv[1])).href === import.meta.url;
if (isMain) {
  run().catch(e => { console.error(e); process.exit(1); });
}
