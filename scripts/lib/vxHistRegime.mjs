import fs from 'fs';
import path from 'path';
import { quantileSorted } from '../../server/services/vxTermStructure.js';

export const SEALED_START = '2025-05-17';
export const SEALED_END = '2026-06-14';

export function assertNoSealed(datesIter, label = 'data') {
  for (const d of datesIter) {
    const s = String(d).slice(0, 10);
    if (s >= SEALED_START && s <= SEALED_END) {
      throw new Error(`SEALED_WINDOW_VIOLATION in ${label}: ${s} is inside ${SEALED_START}..${SEALED_END}`);
    }
  }
}

function shiftDays(dateStr, deltaDays) {
  const d = new Date(dateStr + 'T12:00:00Z');
  d.setUTCDate(d.getUTCDate() + deltaDays);
  return d.toISOString().slice(0, 10);
}

/**
 * Load CBOE VX historical CSVs from scratch/vx_hist/ using manifest.json + any extra VX_YYYY-MM-DD.csv files.
 * Returns sorted list of contracts: { sym, expiry, rollCutoff, rowsByDate: Map<date, {settle, volume}> }.
 */
export function loadCboeVxContracts(histDir = path.resolve('scratch/vx_hist')) {
  const files = fs.readdirSync(histDir).filter(f => /^VX_\d{4}-\d{2}-\d{2}\.csv$/.test(f)).sort();
  const contracts = [];
  for (const fname of files) {
    const expiry = fname.slice(3, 13);
    const rollCutoff = shiftDays(expiry, -5);
    const lines = fs.readFileSync(path.join(histDir, fname), 'utf8').trim().split('\n');
    const hdr = lines[0].split(',').map(s => s.trim());
    const idxDate = hdr.indexOf('Trade Date');
    const idxFut = hdr.indexOf('Futures');
    const idxSettle = hdr.indexOf('Settle');
    const idxVol = hdr.indexOf('Total Volume');
    if (idxDate < 0 || idxSettle < 0 || idxVol < 0) {
      throw new Error(`Unexpected CSV header in ${fname}: ${lines[0]}`);
    }
    let sym = expiry;
    const rowsByDate = new Map();
    for (let i = 1; i < lines.length; i++) {
      const cols = lines[i].split(',');
      if (cols.length < hdr.length) continue;
      const d = cols[idxDate].trim();
      if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) continue;
      if (idxFut >= 0 && cols[idxFut].trim()) sym = cols[idxFut].trim();
      const settle = parseFloat(cols[idxSettle]);
      const volume = parseFloat(cols[idxVol]) || 0;
      if (!Number.isFinite(settle) || settle <= 0) continue;
      rowsByDate.set(d, { settle, volume });
    }
    contracts.push({ sym, expiry, rollCutoff, fname, rowsByDate });
  }
  contracts.sort((a, b) => a.expiry.localeCompare(b.expiry));
  return contracts;
}

/**
 * Build daily settle (vx1, vx2, spread) using the SAME roll rule as server/services/vxTermStructure.js:
 * - On each trading date d, active front is contracts[k], second is contracts[k+1].
 * - After RTH close on d, roll k -> k+1 if (vNxt > vCur && vNxt > 0) || d >= cur.rollCutoff.
 * - Never select a contract past its expiryDate.
 *
 * Returns Map<tradeDate, { tradeDate, front, next, vx1, vx2, spread, rolledAfterClose }>
 */
export function buildDailyVxSeries(contracts, minDate = '2023-01-01', maxDate = '2026-12-31') {
  const dateSet = new Set();
  for (const c of contracts) {
    for (const d of c.rowsByDate.keys()) {
      if (d >= minDate && d <= maxDate) dateSet.add(d);
    }
  }
  const allDates = [...dateSet].sort();
  const daily = new Map();
  let k = 0;

  for (const d of allDates) {
    while (k + 1 < contracts.length && d > contracts[k].expiry) k++;
    if (k + 1 >= contracts.length) break;

    const cur = contracts[k];
    const nxt = contracts[k + 1];
    const rCur = cur.rowsByDate.get(d);
    const rNxt = nxt.rowsByDate.get(d);

    if (rCur && rNxt) {
      daily.set(d, {
        tradeDate: d,
        front: cur.sym,
        next: nxt.sym,
        frontExpiry: cur.expiry,
        nextExpiry: nxt.expiry,
        vx1: rCur.settle,
        vx2: rNxt.settle,
        spread: Math.round((rNxt.settle - rCur.settle) * 1e4) / 1e4,
        vCur: rCur.volume,
        vNxt: rNxt.volume,
      });
    }

    // Check roll after close of d (effective for next session)
    while (k + 1 < contracts.length) {
      const c0 = contracts[k];
      const c1 = contracts[k + 1];
      const v0 = c0.rowsByDate.get(d)?.volume || 0;
      const v1 = c1.rowsByDate.get(d)?.volume || 0;
      const expHit = d >= c0.rollCutoff;
      if ((v1 > v0 && v1 > 0) || expHit) {
        k++;
        if (!expHit) break;
      } else {
        break;
      }
    }
  }
  return daily;
}

/**
 * Compute causal VX regime for session date D (or any session whose prior settle is `priorSettleDate`).
 * Matches server/services/vxTermStructure.js:637-639:
 *   STRESS   if spread <= p33
 *   CONTANGO if spread >= p67
 *   NEUTRAL  otherwise
 * where p33, p67 are quantileSorted(prior20Spreads, 0.33 / 0.67) over the 20 trading sessions strictly
 * prior to `priorSettleDate` (i.e. [t-21 .. t-2] relative to session D = t).
 */
export function buildCausalSessionRegimeLookup(dailyMap, priorSessions = 20) {
  const dates = [...dailyMap.keys()].sort();
  const idxOf = new Map(dates.map((d, i) => [d, i]));

  function getRegimeForSettleDate(settleDate) {
    const idx = idxOf.get(settleDate);
    if (idx == null || idx < priorSessions) return { regime: 'UNKNOWN', reason: 'INSUFFICIENT_HISTORY' };
    const cur = dailyMap.get(settleDate);
    const window = [];
    for (let j = idx - priorSessions; j < idx; j++) {
      window.push(dailyMap.get(dates[j]).spread);
    }
    window.sort((a, b) => a - b);
    const p33 = quantileSorted(window, 0.33);
    const p67 = quantileSorted(window, 0.67);
    let regime = 'NEUTRAL';
    if (cur.spread <= p33) regime = 'STRESS';
    else if (cur.spread >= p67) regime = 'CONTANGO';
    return {
      regime,
      settleDate,
      vx1: cur.vx1,
      vx2: cur.vx2,
      spread: cur.spread,
      p33,
      p67,
      front: cur.front,
      next: cur.next,
    };
  }

  // Given a session date D (RTH), its causal prior settle is the latest trading date strictly < D
  function getRegimeForRthDate(sessionDate) {
    let lo = 0, hi = dates.length - 1, ans = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (dates[mid] < sessionDate) { ans = mid; lo = mid + 1; }
      else hi = mid - 1;
    }
    if (ans < 0) return { regime: 'UNKNOWN', reason: 'NO_PRIOR_SETTLE' };
    return getRegimeForSettleDate(dates[ans]);
  }

  // Given a Globex fire timestamp (ET naive 'YYYY-MM-DD HH:MM:SS' or Date), causal settle is latest trading date
  // strictly before the 18:00 ET session open (or strictly before the fire date if before 18:00 ET).
  function getRegimeForGlobexEntry(entryTsStr) {
    const d = entryTsStr.slice(0, 10);
    const hh = parseInt(entryTsStr.slice(11, 13), 10);
    // If fire is >= 18:00 ET on date d, d's RTH settle (~16:15 ET) is already published and causal.
    // If fire is < 18:00 ET on date d (e.g. overnight 02:00 ET), d's RTH hasn't happened yet -> latest settle < d.
    if (hh >= 18) {
      // latest settle <= d
      let lo = 0, hi = dates.length - 1, ans = -1;
      while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        if (dates[mid] <= d) { ans = mid; lo = mid + 1; }
        else hi = mid - 1;
      }
      if (ans < 0) return { regime: 'UNKNOWN', reason: 'NO_PRIOR_SETTLE' };
      return getRegimeForSettleDate(dates[ans]);
    } else {
      return getRegimeForRthDate(d);
    }
  }

  return { dates, getRegimeForSettleDate, getRegimeForRthDate, getRegimeForGlobexEntry };
}
