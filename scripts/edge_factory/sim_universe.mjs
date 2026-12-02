// scripts/edge_factory/sim_universe.mjs
// Builds the 10-year simulated setup universe (2016-10..2026-11) by calling the REAL
// exported detector & level-builder functions from scripts/backtest_unified.js (hr-022).
//
// Modes:
//   --detect-only (default): runs detection only, outputs zero-outcome fire records.
//   --resolve:               additionally resolves each fire at LIVE-like 1-min fills
//                            (fills.REALISTIC: next-bar open + 1-tick slip, 1-tick stop slip
//                            with gap fill, 1-tick target trade-through, conservative same-bar
//                            stop-first, 240-bar or session-end MTM exit, $2/pt - $2 RT).
//
// Usage:
//   node scripts/edge_factory/sim_universe.mjs --in <bars.jsonl> --out <fires.jsonl> [--detect-only | --resolve] [--exclude-coil-surge]

import fs from 'fs';
import readline from 'readline';
import {
  PT, COMM, RTH_START, RTH_END,
  detectLevelFades, detectIB, detectCStandalone, detectVAResp, detectTRT,
  detectBracketBreakout, detectVwapMagnet, detectStopSweep, detectCoilSurge, detectRsiDiv,
  buildBracketLevels, buildOrMids, buildIbMids, buildMonthlyOpens,
  buildPriorMonthVAs, buildRollingVAs, buildPriorWeekLevels, buildTwoDayPOC,
  pdIbMid, floorPivots, computeVA,
} from '../backtest_unified.js';

const TICK = 0.25;
const SLIP = 1 * TICK;     // fills.REALISTIC: 1 tick entry & stop slip
const THROUGH = 1 * TICK;  // fills.REALISTIC: 1 tick target trade-through

const CONT_DETECTORS = new Set(['detectIB', 'detectCStandalone', 'detectBracketBreakout']);

// Complete coverage table metadata: what each detector covers + which live families have NO simulated counterpart.
export const DETECTOR_COVERAGE_SPEC = [
  { detector: 'detectLevelFades',      style_group: 'FADE', covers: 'RTH level fades across prior-day/week/month VA+H/L/C, Floor & Camarilla pivots, OR5, IB, ONH/ONL, Opens (~58 levels)' },
  { detector: 'detectIB',              style_group: 'CONT', covers: 'Initial Balance 30-min breakout (IB_BULLISH / IB_BEARISH)' },
  { detector: 'detectCStandalone',     style_group: 'CONT', covers: 'First OR5 breakout with no prior A-signal (C_STANDALONE_UP / DOWN)' },
  { detector: 'detectVAResp',          style_group: 'FADE', covers: 'Inside-value non-open-drive PD_VAH/VAL fade (VALUE_AREA_RESPONSIVE_LONG / SHORT)' },
  { detector: 'detectTRT',             style_group: 'FADE', covers: 'Failed A+C reversal back through OR5 (TRT_LONG / SHORT)' },
  { detector: 'detectBracketBreakout', style_group: 'CONT', covers: '5-day bracket breakout gated by NL30 (BRACKET_BREAKOUT_LONG / SHORT)' },
  { detector: 'detectVwapMagnet',      style_group: 'FADE', covers: 'RTH >= 1.5 sigma VWAP extension fade (VWAP_MAGNET_LONG / SHORT)' },
  { detector: 'detectStopSweep',       style_group: 'FADE', covers: 'Unconfluenced key-level sweep-and-reverse (STOP_SWEEP_RAW_LONG / SHORT)' },
  { detector: 'detectCoilSurge',       style_group: 'FADE', covers: 'Tight 15-bar low-vol coil + volume surge mean-reversion to VWAP (COIL_SURGE_LONG / SHORT)' },
  { detector: 'detectRsiDiv',          style_group: 'FADE', covers: '15-min RSI swing divergence reversal (RSI_DIV_BULLISH / BEARISH)' },
];

export const UNSIMULATED_LIVE_FAMILIES = [
  { family: 'AMT_TELL',            reason: 'Requires live 500V / auction-market-theory absorption & defended-level orderflow telemetry unavailable in 1-min OHLCV bars' },
  { family: 'OVERNIGHT_ORDERFLOW', reason: 'Requires Globex tick-level cumulative delta / orderflow & profit-lock tick replay; backtest_unified.js detectors are RTH-only' },
  { family: '500V_TICK_SETUPS',    reason: 'Requires 500-volume bar / sub-minute tick-speed & footprint features (VACUUM_EXP_*, GRIND_UP_*, etc.)' },
  { family: 'GLOBEX_LEVEL_FADES',  reason: 'backtest_unified.js detectors gate to RTH [09:30..16:00 ET); GLX simulated fires are 0 in this RTH detector universe' },
];

function roundTick(x) {
  return Math.round(x * 4) / 4;
}

function computePoc25(bars) {
  const vbk = {};
  for (const b of bars) {
    const bk = Math.round(b.close / 25) * 25;
    vbk[bk] = (vbk[bk] || 0) + (b.vol || 0);
  }
  let bestK = null, bestV = -1;
  for (const [k, v] of Object.entries(vbk)) {
    if (v > bestV) { bestV = v; bestK = parseFloat(k); }
  }
  return bestK;
}

function computeBarDerivedAcd(bars, aMult = 0.25) {
  const orBars = bars.filter(b => b.tod >= 570 && b.tod < 575);
  if (!orBars.length) return null;
  const orH = Math.max(...orBars.map(b => b.high));
  const orL = Math.min(...orBars.map(b => b.low));
  const orRange = orH - orL;
  if (!(orRange > 0)) return null;
  const aUpLevel = roundTick(orH + orRange * aMult);
  const aDownLevel = roundTick(orL - orRange * aMult);

  let aUpTouchTod = null, aDownTouchTod = null;
  let aUpFired = false, aDownFired = false;
  let cUp = false, cDown = false;
  let aUpCd = 0, aDownCd = 0;

  for (const b of bars) {
    if (b.tod < 575) continue;
    if (aUpCd > 0) aUpCd--;
    if (aDownCd > 0) aDownCd--;

    if (!aDownFired && !aUpFired) {
      if (aUpTouchTod == null && aUpCd === 0 && b.high >= aUpLevel) aUpTouchTod = b.tod;
      if (aUpTouchTod != null) {
        if (b.low < orH) { aUpTouchTod = null; aUpCd = 15; }
        else if (b.tod - aUpTouchTod >= 5) aUpFired = true;
      }
    }
    if (!aUpFired && !aDownFired) {
      if (aDownTouchTod == null && aDownCd === 0 && b.low <= aDownLevel) aDownTouchTod = b.tod;
      if (aDownTouchTod != null) {
        if (b.high > orL) { aDownTouchTod = null; aDownCd = 15; }
        else if (b.tod - aDownTouchTod >= 5) aDownFired = true;
      }
    }
    if (!cUp && aUpFired && b.close > orH) cUp = true;
    if (!cDown && aDownFired && b.close < orL) cDown = true;
  }

  let dailyScore = 0;
  if (aUpFired) dailyScore += cUp ? 2 : 1;
  if (aDownFired) dailyScore -= cDown ? 2 : 1;
  return {
    or_high: orH, or_low: orL,
    a_up_level: aUpLevel, a_down_level: aDownLevel,
    a_up: aUpFired, a_down: aDownFired,
    c_up: cUp, c_down: cDown,
    daily_score: dailyScore,
  };
}

function buildPriorWeekExtra(dates, barsByDate) {
  const out = new Map();
  for (let i = 0; i < dates.length; i++) {
    const d = dates[i];
    const dt = new Date(d + 'T12:00:00');
    const dow = dt.getDay();
    const thisMon = new Date(dt);
    thisMon.setDate(dt.getDate() - (dow === 0 ? 6 : dow - 1));
    const lastFri = new Date(thisMon); lastFri.setDate(thisMon.getDate() - 3);
    const lastMon = new Date(lastFri); lastMon.setDate(lastFri.getDate() - 4);
    const fromStr = lastMon.toISOString().slice(0, 10);
    const toStr = lastFri.toISOString().slice(0, 10);
    const pwBars = [];
    let weeklyOpen = null;
    for (let j = i - 1; j >= 0 && dates[j] >= fromStr; j--) {
      if (dates[j] > toStr) continue;
      for (const b of (barsByDate.get(dates[j]) || [])) pwBars.push(b);
    }
    for (let j = i; j >= 0 && dates[j] >= thisMon.toISOString().slice(0, 10); j--) {
      const bs = barsByDate.get(dates[j]) || [];
      if (bs.length) weeklyOpen = bs[0].open;
    }
    let res = { weeklyOpen };
    if (pwBars.length >= 30) {
      const hi = Math.max(...pwBars.map(b => b.high));
      const lo = Math.min(...pwBars.map(b => b.low));
      const cl = pwBars[pwBars.length - 1].close;
      const va = computeVA(pwBars);
      const poc = computePoc25(pwBars);
      const wpp = roundTick((hi + lo + cl) / 3);
      res = {
        ...res,
        PW_VAH: va?.vah ?? null, PW_VAL: va?.val ?? null, PW_POC: poc,
        WPP: wpp, WR1: roundTick(2 * wpp - lo), WR2: roundTick(wpp + (hi - lo)),
        WS1: roundTick(2 * wpp - hi), WS2: roundTick(wpp - (hi - lo)),
      };
    }
    out.set(d, res);
  }
  return out;
}

function buildPriorMonthExtra(dates, barsByDate) {
  const byMonth = new Map();
  for (const d of dates) {
    const mo = d.slice(0, 7);
    if (!byMonth.has(mo)) byMonth.set(mo, []);
    for (const b of (barsByDate.get(d) || [])) byMonth.get(mo).push(b);
  }
  const statsByMonth = new Map();
  for (const [mo, bs] of byMonth) {
    if (!bs.length) continue;
    const hi = Math.max(...bs.map(b => b.high));
    const lo = Math.min(...bs.map(b => b.low));
    const cl = bs[bs.length - 1].close;
    const poc = computePoc25(bs);
    const mpp = roundTick((hi + lo + cl) / 3);
    statsByMonth.set(mo, {
      PM_HIGH: hi, PM_LOW: lo, PM_POC: poc,
      MPP: mpp, MR1: roundTick(2 * mpp - lo), MR2: roundTick(mpp + (hi - lo)),
      MS1: roundTick(2 * mpp - hi), MS2: roundTick(mpp - (hi - lo)),
    });
  }
  const out = new Map();
  for (const d of dates) {
    const [yr, mo] = d.slice(0, 7).split('-').map(Number);
    const prevMo = mo === 1 ? `${yr - 1}-12` : `${yr}-${String(mo - 1).padStart(2, '0')}`;
    if (statsByMonth.has(prevMo)) out.set(d, statsByMonth.get(prevMo));
  }
  return out;
}

/**
 * LIVE-like 1-minute resolution (fills.REALISTIC):
 *   - Enters at next bar open (entryIdx + 1) + 1 tick adverse slip (cv-030)
 *   - Checks bars j >= entryIdx + 1 up to entryIdx + maxBars (or session close)
 *   - Stop fills at min(open, stop) - SLIP (long) / max(open, stop) + SLIP (short)
 *   - Target fills at target only on 1-tick trade-through (high >= target + THROUGH)
 *   - Conservative same-bar rule: stop wins over target
 *   - Expiry / session-end marks to market at last examined bar close - side * SLIP
 *   - Net P&L = side * (exitFill - entryFill) * PT - COMM
 */
export function resolveLiveLike1m(bars, entryIdx, direction, stop, target, maxBars = 240) {
  if (entryIdx == null || entryIdx < 0 || entryIdx + 1 >= bars.length) {
    return { filled: false, outcome: 'UNFILLED', pnl: 0.0, bars_held: 0, exit_tod: null };
  }
  const isLong = direction === 'LONG';
  const side = isLong ? 1 : -1;
  const entryFill = bars[entryIdx + 1].open + side * SLIP;

  // Guard against degenerate geometry after 1-tick slip
  if (isLong && (stop >= entryFill || target <= entryFill)) {
    return { filled: false, outcome: 'UNFILLED', pnl: 0.0, bars_held: 0, exit_tod: null };
  }
  if (!isLong && (stop <= entryFill || target >= entryFill)) {
    return { filled: false, outcome: 'UNFILLED', pnl: 0.0, bars_held: 0, exit_tod: null };
  }

  const endIdx = Math.min(bars.length - 1, entryIdx + maxBars);
  for (let j = entryIdx + 1; j <= endIdx; j++) {
    const b = bars[j];
    const stopHit = isLong ? b.low <= stop : b.high >= stop;
    const tgtHit = isLong ? b.high >= target + THROUGH : b.low <= target - THROUGH;
    if (stopHit) {
      const stopFill = isLong ? Math.min(b.open, stop) - SLIP : Math.max(b.open, stop) + SLIP;
      const pnl = side * (stopFill - entryFill) * PT - COMM;
      return { filled: true, outcome: 'STOP_HIT', entry_fill: entryFill, exit_fill: stopFill, pnl, bars_held: j - entryIdx, exit_tod: b.tod };
    }
    if (tgtHit) {
      const pnl = side * (target - entryFill) * PT - COMM;
      return { filled: true, outcome: 'TARGET_HIT', entry_fill: entryFill, exit_fill: target, pnl, bars_held: j - entryIdx, exit_tod: b.tod };
    }
  }
  const bLast = bars[endIdx];
  const exitFill = bLast.close - side * SLIP;
  const pnl = side * (exitFill - entryFill) * PT - COMM;
  return { filled: true, outcome: 'TIME_EXPIRED', entry_fill: entryFill, exit_fill: exitFill, pnl, bars_held: endIdx - entryIdx, exit_tod: bLast.tod };
}

function buildDvlRow(bars) {
  if (!bars || !bars.length) return null;
  const va = computeVA(bars);
  const poc = computePoc25(bars);
  const h = Math.max(...bars.map(b => b.high));
  const l = Math.min(...bars.map(b => b.low));
  const c = bars[bars.length - 1].close;
  const tpv = bars.reduce((s, b) => s + ((b.high + b.low + b.close) / 3) * (b.vol || 1), 0);
  const tv = bars.reduce((s, b) => s + (b.vol || 1), 0);
  const vwap = tv > 0 ? tpv / tv : c;
  return {
    poc, vah: va?.vah ?? null, val: va?.val ?? null,
    session_high: h, session_low: l, session_close: c,
    close_vs_vwap: c - vwap,
  };
}

function stddev(vals) {
  if (vals.length < 2) return null;
  const m = vals.reduce((a, b) => a + b, 0) / vals.length;
  const v = vals.reduce((s, x) => s + (x - m) ** 2, 0) / (vals.length - 1);
  return Math.sqrt(v);
}

export function runSimUniverse(sessions, { resolveOutcomes = false, minHistoryDays = 20, excludeCoilSurge = false } = {}) {
  const dates = [];
  const barsByDate = new Map();
  const metaByDate = new Map();
  const acdByDate = new Map();
  const dvlByDate = new Map();

  for (const s of sessions) {
    if (!s.rth || s.rth.length < 30) continue;
    const acd = computeBarDerivedAcd(s.rth);
    if (!acd) continue;
    dates.push(s.date);
    barsByDate.set(s.date, s.rth);
    metaByDate.set(s.date, {
      onh: s.onh ?? null, onl: s.onl ?? null,
      dailyOpen: s.dailyOpen ?? s.rth[0].open,
      prevContractSame: s.prevContractSame !== false,
    });
    acdByDate.set(s.date, acd);
    dvlByDate.set(s.date, buildDvlRow(s.rth));
  }
  dates.sort();

  // Causal rolling NL30 (strictly prior 30 sessions) and causal 30-session VWAP std (strictly prior sessions)
  const nl30ByDate = new Map();
  const vwapStdByDate = new Map();
  const vwapStdFallbackByDate = new Map();
  const scoreRing = [];
  const cvRing = [];
  const priorVwapStdOver10 = [];
  let priorVwapStdSum = 0;
  for (const d of dates) {
    nl30ByDate.set(d, scoreRing.reduce((a, b) => a + b, 0));
    const acd = acdByDate.get(d);
    scoreRing.push(acd.daily_score);
    if (scoreRing.length > 30) scoreRing.shift();

    vwapStdFallbackByDate.set(
      d,
      priorVwapStdOver10.length >= 10 ? priorVwapStdSum / priorVwapStdOver10.length : 130,
    );
    if (cvRing.length >= 10) {
      const sd = stddev(cvRing);
      if (sd != null) {
        vwapStdByDate.set(d, sd);
        if (sd > 10) {
          priorVwapStdOver10.push(sd);
          priorVwapStdSum += sd;
        }
      }
    }
    const dvl = dvlByDate.get(d);
    if (dvl && Number.isFinite(dvl.close_vs_vwap)) {
      cvRing.push(dvl.close_vs_vwap);
      if (cvRing.length > 30) cvRing.shift();
    }
  }

  // Reuse backtest_unified.js level builders
  const bracketByDate = buildBracketLevels(dates, barsByDate);
  const or5MidByDate = buildOrMids(dates, acdByDate);
  const ib10MidByDate = buildIbMids(dates, barsByDate);
  const monthOpenByDate = buildMonthlyOpens(dates, barsByDate);
  const pmVAByDate = buildPriorMonthVAs(dates, barsByDate);
  const { m1VAByDate, m3VAByDate } = buildRollingVAs(dates, barsByDate);
  const pwByDate = buildPriorWeekLevels(dates, barsByDate);
  const twoDayPOCByDate = buildTwoDayPOC(dates, barsByDate);
  const pwExtraByDate = buildPriorWeekExtra(dates, barsByDate);
  const pmExtraByDate = buildPriorMonthExtra(dates, barsByDate);

  const firesOut = [];
  for (let di = Math.max(5, minHistoryDays); di < dates.length; di++) {
    const date = dates[di];
    const bars = barsByDate.get(date);
    const acd = acdByDate.get(date);
    const meta = metaByDate.get(date);
    const prevDate = dates[di - 1];
    const prevDvl = dvlByDate.get(prevDate);
    const prevBars = barsByDate.get(prevDate);
    const prevAcd = acdByDate.get(prevDate);

    // Roll-hygiene: when contract rolled across sessions, mask prior-contract levels (cv-118 / features_v3_fix)
    const samePd = meta.prevContractSame;
    const pdVAH = samePd ? (prevDvl?.vah ?? null) : null;
    const pdVAL = samePd ? (prevDvl?.val ?? null) : null;
    const pdPOC = samePd ? (prevDvl?.poc ?? null) : null;
    const orH = acd.or_high, orL = acd.or_low;
    const fpLevels = (samePd && prevDvl?.session_high && prevDvl?.session_low && prevDvl?.session_close)
      ? floorPivots(prevDvl.session_high, prevDvl.session_low, prevDvl.session_close)
      : {};
    let extraFloor = {}, camLevels = {};
    if (samePd && prevDvl?.session_high != null && prevDvl?.session_low != null && prevDvl?.session_close != null) {
      const h = prevDvl.session_high, l = prevDvl.session_low, c = prevDvl.session_close;
      const piv = (h + l + c) / 3, rng = h - l, cam = rng * 1.1;
      extraFloor = {
        FLOOR_R2: roundTick(piv + rng), FLOOR_R3: roundTick(h + 2 * (piv - l)),
        FLOOR_S2: roundTick(piv - rng), FLOOR_S3: roundTick(l - 2 * (h - piv)),
      };
      camLevels = {
        CAM_R1: roundTick(c + cam / 12), CAM_R2: roundTick(c + cam / 6),
        CAM_R3: roundTick(c + cam / 4), CAM_R4: roundTick(c + cam / 2),
        CAM_S1: roundTick(c - cam / 12), CAM_S2: roundTick(c - cam / 6),
        CAM_S3: roundTick(c - cam / 4), CAM_S4: roundTick(c - cam / 2),
      };
    }

    const prevIbBars = samePd && prevBars ? prevBars.filter(b => b.tod >= 570 && b.tod < 630) : [];
    const pdIbH = prevIbBars.length >= 3 ? Math.max(...prevIbBars.map(b => b.high)) : null;
    const pdIbL = prevIbBars.length >= 3 ? Math.min(...prevIbBars.map(b => b.low)) : null;
    const pdIbM = samePd ? pdIbMid(prevBars) : null;
    const pdOrMid = (samePd && prevAcd?.or_high && prevAcd?.or_low) ? (prevAcd.or_high + prevAcd.or_low) / 2 : null;

    const ibBarsToday = bars.filter(b => b.tod >= 570 && b.tod < 630);
    const ibH = ibBarsToday.length >= 3 ? Math.max(...ibBarsToday.map(b => b.high)) : null;
    const ibL = ibBarsToday.length >= 3 ? Math.min(...ibBarsToday.map(b => b.low)) : null;

    const pmVA = samePd ? pmVAByDate.get(date) : null;
    const m1VA = samePd ? m1VAByDate.get(date) : null;
    const m3VA = samePd ? m3VAByDate.get(date) : null;
    const pwe = samePd ? (pwExtraByDate.get(date) || {}) : {};
    const pme = samePd ? (pmExtraByDate.get(date) || {}) : {};
    const pd2Dvl = samePd ? dvlByDate.get(dates[di - 2]) : null;

    const fadeLevels = {
      PD_POC: pdPOC, PD_VAH: pdVAH, PD_VAL: pdVAL,
      PD_HIGH: samePd ? (prevDvl?.session_high ?? null) : null,
      PD_LOW: samePd ? (prevDvl?.session_low ?? null) : null,
      PD_CLOSE: samePd ? (prevDvl?.session_close ?? null) : null,
      PD_IB_HIGH: pdIbH, PD_IB_LOW: pdIbL, PD_IB_MID: pdIbM, PD_OR_MID: pdOrMid,
      PD_SESSION_MID: (samePd && prevDvl?.session_high && prevDvl?.session_low) ? (prevDvl.session_high + prevDvl.session_low) / 2 : null,
      FLOOR_PIVOT: fpLevels.FLOOR_PIVOT ?? null,
      FLOOR_R1: fpLevels.FLOOR_R1 ?? null, FLOOR_S1: fpLevels.FLOOR_S1 ?? null,
      ...extraFloor,
      OR5_HIGH: orH, OR5_LOW: orL, IB_HIGH: ibH, IB_LOW: ibL,
      ONH: meta.onh, ONL: meta.onl,
      DAILY_OPEN: meta.dailyOpen,
      WEEKLY_OPEN: samePd ? (pwe.weeklyOpen ?? null) : null,
      MONTHLY_OPEN: samePd ? (monthOpenByDate.get(date) ?? null) : null,
      PW_HIGH: samePd ? (pwByDate.get(date)?.high ?? null) : null,
      PW_LOW: samePd ? (pwByDate.get(date)?.low ?? null) : null,
      PW_VAH: pwe.PW_VAH ?? null, PW_VAL: pwe.PW_VAL ?? null, PW_POC: pwe.PW_POC ?? null,
      PM_VAH: pmVA?.vah ?? null, PM_VAL: pmVA?.val ?? null,
      PM_HIGH: pme.PM_HIGH ?? null, PM_LOW: pme.PM_LOW ?? null, PM_POC: pme.PM_POC ?? null,
      M1_VAH: m1VA?.vah ?? null, M1_VAL: m1VA?.val ?? null,
      M3_VAH: m3VA?.vah ?? null, M3_VAL: m3VA?.val ?? null,
      ...camLevels,
      WPP: pwe.WPP ?? null, WR1: pwe.WR1 ?? null, WR2: pwe.WR2 ?? null, WS1: pwe.WS1 ?? null, WS2: pwe.WS2 ?? null,
      MPP: pme.MPP ?? null, MR1: pme.MR1 ?? null, MR2: pme.MR2 ?? null, MS1: pme.MS1 ?? null, MS2: pme.MS2 ?? null,
      '5D_OR_MID': samePd ? (or5MidByDate.get(date) ?? null) : null,
      '10D_IB_MID': samePd ? (ib10MidByDate.get(date) ?? null) : null,
      '2D_POC': samePd ? (twoDayPOCByDate.get(date) ?? null) : null,
      PD2_VAH: pd2Dvl?.vah ?? null, PD2_VAL: pd2Dvl?.val ?? null,
      IB_MID_SCALP: (ibH && ibL) ? { price: (ibH + ibL) / 2, stop: 50, target: 15 } : null,
      OR5_MID: (orH && orL) ? { price: (orH + orL) / 2, stop: 35, target: 20 } : null,
    };

    const nl30 = nl30ByDate.get(date) || 0;
    const isMonday = new Date(date + 'T12:00:00').getDay() === 1;
    const vwapStd = vwapStdByDate.get(date);
    const vwapStdFallback = vwapStdFallbackByDate.get(date) ?? 130;

    const tagged = [
      ...detectLevelFades(bars, fadeLevels, isMonday).map(f => ({ ...f, detector: 'detectLevelFades' })),
      ...detectIB(bars, orH, orL, pdVAH, pdVAL).map(f => ({ ...f, detector: 'detectIB' })),
      ...detectCStandalone(bars, orH, orL, acd.a_up, acd.a_down, pdVAH, pdVAL, acd.c_up || acd.c_down, fadeLevels.PD2_VAH, fadeLevels.PD2_VAL).map(f => ({ ...f, detector: 'detectCStandalone' })),
      ...detectVAResp(bars, pdVAH, pdVAL, orH, orL, {}).map(f => ({ ...f, detector: 'detectVAResp' })),
      ...detectTRT(bars, orH, orL, acd.a_up, acd.a_down, acd.c_up, acd.c_down, pdVAH, pdVAL, acd.a_up_level, acd.a_down_level).map(f => ({ ...f, detector: 'detectTRT' })),
      ...detectBracketBreakout(bars, samePd ? bracketByDate.get(date) : null, orH, orL, nl30, pdVAH, pdVAL).map(f => ({ ...f, detector: 'detectBracketBreakout' })),
      ...detectVwapMagnet(bars, vwapStd, vwapStdFallback, {}).map(f => ({ ...f, detector: 'detectVwapMagnet' })),
      ...detectStopSweep(bars, { pdPOC, pdVAH, pdVAL, orH, orL, ...fpLevels }).map(f => ({
        ...f, type: f.type === 'STOP_SWEEP_LONG' ? 'STOP_SWEEP_RAW_LONG' : 'STOP_SWEEP_RAW_SHORT', detector: 'detectStopSweep',
      })),
      ...(excludeCoilSurge ? [] : detectCoilSurge(bars).map(f => ({ ...f, detector: 'detectCoilSurge' }))),
      ...detectRsiDiv(bars).map(f => ({ ...f, detector: 'detectRsiDiv' })),
    ];

    for (const fire of tagged) {
      if (fire.entryIdx == null || fire.entryIdx < 0) continue;
      if (!fire.stop || !fire.target) continue;
      const isLong = fire.direction === 'LONG';
      if (isLong && (fire.stop >= fire.entry || fire.target <= fire.entry)) continue;
      if (!isLong && (fire.stop <= fire.entry || fire.target >= fire.entry)) continue;
      const b = bars[fire.entryIdx];
      const styleGroup = CONT_DETECTORS.has(fire.detector) ? 'CONT' : 'FADE';
      const sess = 'RTH';
      const rec = {
        date,
        tod: b.tod,
        entryIdx: fire.entryIdx,
        setup_type: fire.type,
        direction: fire.direction,
        detector: fire.detector,
        style_group: styleGroup,
        sess,
        unit_dir: `${styleGroup}|${fire.direction}|${sess}`,
      };
      if (resolveOutcomes) {
        const res = resolveLiveLike1m(bars, fire.entryIdx, fire.direction, fire.stop, fire.target, 240);
        Object.assign(rec, res);
      }
      firesOut.push(rec);
    }
  }
  return firesOut;
}

async function main() {
  const args = process.argv.slice(2);
  const getArg = (flag) => {
    const idx = args.indexOf(flag);
    return idx >= 0 && idx + 1 < args.length ? args[idx + 1] : null;
  };
  const inPath = getArg('--in');
  const outPath = getArg('--out');
  const resolveOutcomes = args.includes('--resolve') && !args.includes('--detect-only');
  const excludeCoilSurge = args.includes('--exclude-coil-surge');
  if (!inPath || !outPath) {
    console.error('Usage: node scripts/edge_factory/sim_universe.mjs --in <bars.jsonl> --out <fires.jsonl> [--detect-only | --resolve] [--exclude-coil-surge]');
    process.exit(2);
  }
  const sessions = [];
  const rl = readline.createInterface({ input: fs.createReadStream(inPath, { encoding: 'utf-8' }), crlfDelay: Infinity });
  for await (const line of rl) {
    if (line.trim()) sessions.push(JSON.parse(line));
  }
  const fires = runSimUniverse(sessions, { resolveOutcomes, excludeCoilSurge });
  const fh = fs.createWriteStream(outPath, { encoding: 'utf-8' });
  for (const f of fires) fh.write(JSON.stringify(f) + '\n');
  await new Promise((res) => fh.end(res));
  console.log(JSON.stringify({
    sessions: sessions.length,
    fires: fires.length,
    resolve_outcomes: resolveOutcomes,
    exclude_coil_surge: excludeCoilSurge,
    coverage_spec: DETECTOR_COVERAGE_SPEC,
    unsimulated_live_families: UNSIMULATED_LIVE_FAMILIES,
  }));
  process.exit(0);
}

import { fileURLToPath } from 'url';
if (process.argv[1] && process.argv[1] === fileURLToPath(import.meta.url)) {
  main().catch((e) => { console.error(e); process.exit(1); });
}
