// Prospective 15-minute-delayed CFE VX term-structure service (2026-11-22, JOB J13).
// Outcome-blind tagging of new active_setups rows with the causal VX1 / VX2 / spread state
// and rolling 20-session P33/P67 regime (STRESS / CONTANGO / NEUTRAL / UNKNOWN).
//
// Reuse citations (hr-022):
//   - SIERRA_DATA_PATH env convention: server/index.js:248, server/routes/priceBars.js:10
//     (Note: server/services/priceBarService.js parses CSV bar exports only and has no binary
//     .scid reader; no JS tail-reader existed in server/, so readScidTail() below matches
//     the canonical Sierra .scid binary layout in scripts/tick_microstructure/scid_reader.py:15-56,82-130,
//     incremental tailing in scripts/amt_tell_live/tailer.py:13-45, JS Buffer decoding in
//     scripts/backtest_vix_intraday_explore_20261118.mjs:33-48, and VX close/volume extraction
//     in scratch/build_vx_1m_cache_20261119.py:30-42.)
//   - Forward-only roll schedule (RTH volume crossover + CFE expiry cutoff at 18:00 ET):
//     scratch/build_vx_1m_cache_20261119.py:11-17,44-60.
//   - Causal 15-min feed delay (< floor(t) - 15 min), 120-min staleness cutoff, 5-min quantile
//     bucketing, and quantileSorted(): VxCausalStore in scripts/backtest_vx_setups_forward_20261119.mjs:28-32,84-138.
//   - Naive ET string -> UTC epoch ms: etNaiveTimestampToMs() in server/services/acdShared.js:246-251.
//   - Calendar day shifting: shiftDays() in server/lib/dateMath.js:20-24.

import fs from 'fs';
import path from 'path';
import { query } from '../db.js';
import { logProcess } from '../lib/processLog.js';
import { shiftDays } from '../lib/dateMath.js';
import { etNaiveTimestampToMs } from './acdShared.js';

export const DEFAULT_SIERRA_DATA_DIR = '/mnt/c/SierraChart-DTC/Data';
export const SCID_EPOCH_MS = Date.UTC(1899, 11, 30);
export const SCID_HEADER_SIZE = 56;
export const SCID_RECORD_SIZE = 40;

export const VX_DELAY_MS = 15 * 60 * 1000;          // 15-minute CFE delayed feed + cv-118 strict < floor(t) - 15m
export const VX_STALE_MAX_AGE_MS = 120 * 60 * 1000; // null if latest bar is > 120 min older than cutoff
export const VX_PRIOR_SESSIONS = 20;                // hr-003: rolling 20 prior sessions
export const VX_SAMPLE_BUCKET_MS = 5 * 60 * 1000;   // 5-min sampling matching VxCausalStore
export const VX_MIN_QUANTILE_SAMPLES = 60;          // matches VxCausalStore (scripts/backtest_vx_setups_forward_20261119.mjs:96)
export const VX_TAIL_LOOKBACK_DAYS = 35;            // covers >=20 trading sessions + holidays/rolls without reading full file (hr-028)
export const VX_REFRESH_INTERVAL_MS = 60 * 1000;
export const VX_HOURLY_LOG_INTERVAL_MS = 60 * 60 * 1000;

export const VX_MONTH_CODES = Object.freeze({
  F: 1, G: 2, H: 3, J: 4, K: 5, M: 6,
  N: 7, Q: 8, U: 9, V: 10, X: 11, Z: 12,
});

const VX_FILE_RE = /^(VX([FGHJKMNQUVXZ])(\d{1,2}))_FUT_CFE\.scid$/i;
const VX_SYM_RE = /^VX([FGHJKMNQUVXZ])(\d{1,2})$/i;

function round4(x) {
  return Math.round(x * 1e4) / 1e4;
}

// ── ET Timezone Helpers (DST-exact for any year >= 2007, zero Intl overhead in hot loops) ──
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

export function utcMsToEtParts(utcMs) {
  const offsetHours = isUsDstUtcMs(utcMs) ? -4 : -5;
  const d = new Date(utcMs + offsetHours * 3600000);
  const y = d.getUTCFullYear();
  const m = String(d.getUTCMonth() + 1).padStart(2, '0');
  const day = String(d.getUTCDate()).padStart(2, '0');
  const hhNum = d.getUTCHours();
  const mmNum = d.getUTCMinutes();
  const ssNum = d.getUTCSeconds();
  const hh = String(hhNum).padStart(2, '0');
  const mm = String(mmNum).padStart(2, '0');
  const ss = String(ssNum).padStart(2, '0');
  const dateStr = `${y}-${m}-${day}`;
  return {
    dateStr,
    hour: hhNum,
    minute: mmNum,
    minOfDay: hhNum * 60 + mmNum,
    tsStr: `${dateStr} ${hh}:${mm}:${ss}`,
  };
}

export function toEtNaiveString(utcMs) {
  if (!Number.isFinite(utcMs)) return null;
  return utcMsToEtParts(utcMs).tsStr;
}

/** CFE/CME Globex session date: bars at or after 18:00 ET belong to the next calendar day (matches build_vx_1m_cache_20261119.py:57). */
export function vxSessionDate(utcMs) {
  const { dateStr, hour } = utcMsToEtParts(utcMs);
  return hour >= 18 ? shiftDays(dateStr, 1) : dateStr;
}

export function parseTimestampToUtcMs(input) {
  if (typeof input === 'number') return Number.isFinite(input) ? input : NaN;
  if (input instanceof Date) return input.getTime();
  if (typeof input === 'string') {
    const s = input.trim();
    if (!s) return NaN;
    // Explicit timezone suffix (Z or +HH:MM / -HH:MM) -> parse as instant; otherwise treat as naive ET wall-clock
    if (/(?:Z|[+-]\d{2}:?\d{2})$/i.test(s)) return Date.parse(s);
    const normalized = s.length === 16 ? `${s}:00` : s;
    return etNaiveTimestampToMs(normalized);
  }
  return NaN;
}

// ── CFE VX Contract Metadata & Expiry Calendar ──────────────────────────────
function easterSundayUtc(year) {
  // Anonymous Gregorian Easter algorithm (for Good Friday holiday check on 3rd Friday)
  const a = year % 19;
  const b = Math.floor(year / 100);
  const c = year % 100;
  const d = Math.floor(b / 4);
  const e = b % 4;
  const f = Math.floor((b + 8) / 25);
  const g = Math.floor((b - f + 1) / 3);
  const h = (19 * a + b - d - g + 15) % 30;
  const i = Math.floor(c / 4);
  const k = c % 4;
  const l = (32 + 2 * e + 2 * i - h - k) % 7;
  const m = Math.floor((a + 11 * h + 22 * l) / 451);
  const month = Math.floor((h + l - 7 * m + 114) / 31);
  const day = ((h + l - 7 * m + 114) % 31) + 1;
  return `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
}

/**
 * CFE VIX futures final settlement date: the Wednesday that is 30 calendar days prior to the
 * 3rd Friday of the following calendar month (if that Friday is Good Friday, move back 1 day).
 */
export function computeCfeExpiryDate(year, month) {
  const nextMonth = month === 12 ? 1 : month + 1;
  const nextYear = month === 12 ? year + 1 : year;
  const firstDow = new Date(Date.UTC(nextYear, nextMonth - 1, 1)).getUTCDay();
  const firstFri = 1 + ((5 - firstDow + 7) % 7);
  const thirdFri = firstFri + 14;
  let thirdFriStr = `${nextYear}-${String(nextMonth).padStart(2, '0')}-${String(thirdFri).padStart(2, '0')}`;
  const goodFriday = shiftDays(easterSundayUtc(nextYear), -2);
  // CFE rule: a holiday on that Friday moves the reference to the business day before it, and a holiday on the
  // resulting expiry day moves expiry to the business day before. Juneteenth (Jun 19, a CFE holiday since 2022) is the
  // only fixed-date holiday that can fall on either day (3rd Friday is the 15th-21st; expiry = that minus 30 days).
  // Verified against data by Hydrogen J34: VXM24 expired 2024-06-18 (Wed 06-19 holiday), VXK26 2026-05-19 (Fri 2026-06-19 holiday).
  const isJuneteenth = (d) => d.slice(5) === '06-19' && Number(d.slice(0, 4)) >= 2022;
  if (thirdFriStr === goodFriday || isJuneteenth(thirdFriStr)) thirdFriStr = shiftDays(thirdFriStr, -1);
  let expiry = shiftDays(thirdFriStr, -30);
  if (isJuneteenth(expiry)) expiry = shiftDays(expiry, -1);
  return expiry;
}

/** Friday preceding CFE expiry week (expiry - 5 days), matching EXPIRY_CUTOFF in scratch/build_vx_1m_cache_20261119.py:11-17. */
export function getRollCutoffDate(year, month) {
  return shiftDays(computeCfeExpiryDate(year, month), -5);
}

export function parseVxSymbol(symOrFilename) {
  const base = path.basename(String(symOrFilename || ''));
  const mFile = VX_FILE_RE.exec(base);
  const mSym = mFile ? null : VX_SYM_RE.exec(base);
  const match = mFile || mSym;
  if (!match) return null;
  const monthCode = (mFile ? match[2] : match[1]).toUpperCase();
  const yyStr = mFile ? match[3] : match[2];
  const month = VX_MONTH_CODES[monthCode];
  if (!month) return null;
  const yy = parseInt(yyStr, 10);
  const year = yyStr.length === 1 ? 2020 + yy : 2000 + yy;
  const symbol = `VX${monthCode}${String(year).slice(2)}`;
  const expiryDate = computeCfeExpiryDate(year, month);
  const rollCutoffDate = getRollCutoffDate(year, month);
  const expiryCutoffUtcMs = etNaiveTimestampToMs(`${expiryDate} 09:00:00`);
  return {
    symbol,
    monthCode,
    month,
    year,
    sortKey: year * 12 + month,
    expiryDate,
    rollCutoffDate,
    expiryCutoffUtcMs,
  };
}

// ── Tail-Only Sierra Chart .scid Reader (hr-028, hr-022) ──────────────────────
function readScidRecordTsUtcMs(fd, headerSize, idx, tsBuf) {
  fs.readSync(fd, tsBuf, 0, 8, headerSize + idx * SCID_RECORD_SIZE);
  const us = Number(tsBuf.readBigInt64LE(0));
  return SCID_EPOCH_MS + us / 1000;
}

function seekScidIndexForUtcMs(fd, headerSize, nRecords, minUtcMs) {
  let lo = 0;
  let hi = nRecords;
  const tsBuf = Buffer.allocUnsafe(8);
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    const ts = readScidRecordTsUtcMs(fd, headerSize, mid, tsBuf);
    if (ts < minUtcMs) lo = mid + 1;
    else hi = mid;
  }
  return Math.max(0, lo - 100); // conservative backoff (matches scid_reader.py:98)
}

/**
 * Tail-reads a Sierra Chart .scid file without loading the whole file (hr-028).
 * Supports both initial bounded tail reads (via binary search to `minUtcMs`) and
 * incremental byte-offset reads (`fromOffset` + `hdrSig` check, matching tailer.py:13-45).
 * Record format (<qffffIIII): scripts/tick_microstructure/scid_reader.py:15-56,110-130.
 */
export function readScidTail(filePath, {
  minUtcMs = Date.now() - VX_TAIL_LOOKBACK_DAYS * 86400000,
  fromOffset = null,
  hdrSig = null,
} = {}) {
  const fd = fs.openSync(filePath, 'r');
  try {
    const hdr = Buffer.allocUnsafe(SCID_HEADER_SIZE);
    const hdrBytes = fs.readSync(fd, hdr, 0, SCID_HEADER_SIZE, 0);
    if (hdrBytes < SCID_HEADER_SIZE) {
      throw new Error(`${path.basename(filePath)}: incomplete .scid header (${hdrBytes} bytes)`);
    }
    const magic = hdr.toString('ascii', 0, 4);
    if (magic !== 'SCID') {
      throw new Error(`${path.basename(filePath)}: invalid .scid magic '${magic}'`);
    }
    const headerSize = hdr.readUInt32LE(4);
    const recSize = hdr.readUInt32LE(8);
    if (recSize !== SCID_RECORD_SIZE) {
      throw new Error(`${path.basename(filePath)}: unexpected record size ${recSize}, expected ${SCID_RECORD_SIZE}`);
    }
    const curSig = hdr.subarray(0, 12).toString('hex');
    const fileSize = fs.fstatSync(fd).size;
    if (fileSize <= headerSize) {
      return {
        minuteCloses: new Map(),
        rthVolumeByDate: new Map(),
        nextOffset: headerSize,
        hdrSig: curSig,
        fileSize,
        recordsRead: 0,
        reset: false,
      };
    }

    const nRecords = Math.floor((fileSize - headerSize) / recSize);
    const wholeEndOffset = headerSize + nRecords * recSize;

    let startOffset;
    let reset = false;
    if (fromOffset != null && hdrSig === curSig && fileSize >= fromOffset && fromOffset >= headerSize) {
      startOffset = fromOffset;
    } else {
      reset = fromOffset != null;
      const startIdx = seekScidIndexForUtcMs(fd, headerSize, nRecords, minUtcMs);
      startOffset = headerSize + startIdx * recSize;
    }

    const minuteCloses = new Map();
    const rthVolumeByDate = new Map();
    if (wholeEndOffset <= startOffset) {
      return {
        minuteCloses,
        rthVolumeByDate,
        nextOffset: wholeEndOffset,
        hdrSig: curSig,
        fileSize,
        recordsRead: 0,
        reset,
      };
    }

    const CHUNK_RECS = 100_000; // 4 MB buffer per chunk
    const buf = Buffer.allocUnsafe(CHUNK_RECS * recSize);
    let pos = startOffset;
    let recordsRead = 0;

    while (pos < wholeEndOffset) {
      const remBytes = wholeEndOffset - pos;
      const toRead = Math.min(CHUNK_RECS * recSize, remBytes);
      const nRead = fs.readSync(fd, buf, 0, toRead, pos);
      if (nRead < recSize) break;
      const recsInChunk = Math.floor(nRead / recSize);
      for (let i = 0; i < recsInChunk; i++) {
        const off = i * recSize;
        const us = Number(buf.readBigInt64LE(off));
        const utcMs = SCID_EPOCH_MS + us / 1000;
        if (!Number.isFinite(utcMs) || utcMs < minUtcMs) continue;
        const c = buf.readFloatLE(off + 20);
        if (!Number.isFinite(c) || c <= 0 || c > 200) continue; // matches build_vx_1m_cache_20261119.py:32
        const v = buf.readUInt32LE(off + 28);
        const minKey = Math.floor(utcMs / 60000) * 60000;
        minuteCloses.set(minKey, c);
        if (v > 0) {
          const { dateStr, minOfDay } = utcMsToEtParts(utcMs);
          if (minOfDay >= 570 && minOfDay < 960) {
            rthVolumeByDate.set(dateStr, (rthVolumeByDate.get(dateStr) || 0) + v);
          }
        }
      }
      pos += recsInChunk * recSize;
      recordsRead += recsInChunk;
    }

    return {
      minuteCloses,
      rthVolumeByDate,
      nextOffset: pos,
      hdrSig: curSig,
      fileSize,
      recordsRead,
      reset,
    };
  } finally {
    fs.closeSync(fd);
  }
}

// ── Quantile & Binary Search Helpers (from VxCausalStore) ─────────────────────
export function quantileSorted(sortedArr, p) {
  if (!sortedArr.length) return null;
  const idx = Math.min(sortedArr.length - 1, Math.max(0, Math.floor(p * (sortedArr.length - 1))));
  return sortedArr[idx];
}

function findLatestIdxBefore(arr, targetUtcMs) {
  let lo = 0;
  let hi = arr.length - 1;
  let ans = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (arr[mid].utcMs < targetUtcMs) {
      ans = mid;
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }
  return ans;
}

// ── Pure Causal VX Term-Structure Store ───────────────────────────────────────
export class VxTermStructureStore {
  /**
   * @param {Array<{symbol: string, minuteCloses: Map<number, number>|Object, rthVolumeByDate?: Map<string, number>|Object}>} contractsInput
   * @param {object} [opts]
   */
  constructor(contractsInput = [], opts = {}) {
    this.delayMs = opts.delayMs ?? VX_DELAY_MS;
    this.staleMaxAgeMs = opts.staleMaxAgeMs ?? VX_STALE_MAX_AGE_MS;
    this.priorSessions = opts.priorSessions ?? VX_PRIOR_SESSIONS;
    this.minQuantileSamples = opts.minQuantileSamples ?? VX_MIN_QUANTILE_SAMPLES;

    const parsed = [];
    for (const item of contractsInput) {
      const meta = parseVxSymbol(item.symbol);
      if (!meta) continue;
      const minuteCloses = item.minuteCloses instanceof Map
        ? item.minuteCloses
        : new Map(Object.entries(item.minuteCloses || {}).map(([k, v]) => [Number(k), Number(v)]));
      const rthVolumeByDate = item.rthVolumeByDate instanceof Map
        ? item.rthVolumeByDate
        : new Map(Object.entries(item.rthVolumeByDate || {}).map(([k, v]) => [String(k), Number(v)]));

      const bars = [];
      for (const [utcMs, close] of minuteCloses.entries()) {
        if (Number.isFinite(utcMs) && Number.isFinite(close) && close > 0 && close <= 200) {
          bars.push({ utcMs, close });
        }
      }
      bars.sort((a, b) => a.utcMs - b.utcMs);
      parsed.push({ ...meta, bars, minuteCloses, rthVolumeByDate });
    }

    parsed.sort((a, b) => a.sortKey - b.sortKey);
    this.chain = parsed;
    this.rollEvents = this._buildRollSchedule();
    this.samples = this._buildQuantileSamples();
  }

  /**
   * Deterministic forward-only roll schedule at 18:00 ET after completed RTH days.
   * Logic taken from scratch/build_vx_1m_cache_20261119.py:44-60.
   */
  _buildRollSchedule() {
    if (this.chain.length < 2) return [];
    const dateSet = new Set();
    for (const c of this.chain) {
      for (const d of c.rthVolumeByDate.keys()) dateSet.add(d);
    }
    const allDates = [...dateSet].sort();
    const rollEvents = [];
    let k = 0;

    // Advance past contracts that already expired strictly before the earliest RTH date in window
    if (allDates.length > 0) {
      const firstDate = allDates[0];
      while (k + 1 < this.chain.length && firstDate > this.chain[k].expiryDate) {
        k++;
      }
    }

    for (const d of allDates) {
      while (k + 1 < this.chain.length) {
        const cur = this.chain[k];
        const nxt = this.chain[k + 1];
        const vCur = cur.rthVolumeByDate.get(d) || 0;
        const vNxt = nxt.rthVolumeByDate.get(d) || 0;
        const expHit = d >= cur.rollCutoffDate;
        if ((vNxt > vCur && vNxt > 0) || expHit) {
          const effectiveUtcMs = etNaiveTimestampToMs(`${d} 18:00:00`);
          rollEvents.push({
            date: d,
            effectiveUtcMs,
            frontIdx: k + 1,
            from: cur.symbol,
            to: nxt.symbol,
            vCur,
            vNxt,
            reason: expHit ? 'EXPIRY_CUTOFF' : 'RTH_VOL_CROSS',
          });
          k++;
          if (!expHit) break; // volume crossover advances one step per RTH date
        } else {
          break;
        }
      }
    }
    return rollEvents;
  }

  /**
   * Resolves (front, next) contracts at `utcMs`, strictly forward-only and never selecting
   * a contract past its CFE expiry (09:00 ET on final settlement Wednesday).
   */
  getContractsAt(utcMs) {
    if (!this.chain.length) return { front: null, next: null, frontIdx: -1 };
    let idx = 0;
    for (const ev of this.rollEvents) {
      if (utcMs >= ev.effectiveUtcMs) idx = ev.frontIdx;
      else break;
    }
    while (idx < this.chain.length && utcMs >= this.chain[idx].expiryCutoffUtcMs) {
      idx++;
    }
    if (idx >= this.chain.length) return { front: null, next: null, frontIdx: -1 };
    return {
      front: this.chain[idx],
      next: idx + 1 < this.chain.length ? this.chain[idx + 1] : null,
      frontIdx: idx,
    };
  }

  /**
   * Builds 5-minute sampled (vx1, spread) observations with session dates for causal
   * prior-20-session P33/P67 lookup (matches VxCausalStore bucketing in
   * scripts/backtest_vx_setups_forward_20261119.mjs:87-108).
   */
  _buildQuantileSamples() {
    if (this.chain.length < 2) return [];
    const minSet = new Set();
    for (const c of this.chain) {
      for (const b of c.bars) minSet.add(b.utcMs);
    }
    const allMins = [...minSet].sort((a, b) => a - b);
    const lastBar = new Map();
    const samples = [];
    let lastBucket = -1;

    for (const m of allMins) {
      for (const c of this.chain) {
        const px = c.minuteCloses.get(m);
        if (px !== undefined) lastBar.set(c.symbol, { utcMs: m, close: px });
      }
      const { front, next } = this.getContractsAt(m);
      if (!front || !next) continue;
      const b1 = lastBar.get(front.symbol);
      const b2 = lastBar.get(next.symbol);
      if (!b1 || !b2) continue;
      if ((m - b1.utcMs) > this.staleMaxAgeMs || (m - b2.utcMs) > this.staleMaxAgeMs) continue;

      const bucket = Math.floor(m / VX_SAMPLE_BUCKET_MS);
      if (bucket === lastBucket) continue;
      lastBucket = bucket;

      samples.push({
        utcMs: m,
        sessionDate: vxSessionDate(m),
        vx1: round4(b1.close),
        spread: round4(b2.close - b1.close),
      });
    }
    return samples;
  }

  _computePriorSessionQuantiles(tUtcMs, availCutoffUtc) {
    const curSession = vxSessionDate(tUtcMs);
    const vx1Vals = [];
    const spVals = [];
    const seenSessions = new Set();

    let hi = findLatestIdxBefore(this.samples, availCutoffUtc);
    for (let i = hi; i >= 0; i--) {
      const s = this.samples[i];
      if (s.sessionDate >= curSession) continue; // strictly prior sessions only (hr-003, no same-session lookahead)
      if (!seenSessions.has(s.sessionDate)) {
        if (seenSessions.size >= this.priorSessions) break;
        seenSessions.add(s.sessionDate);
      }
      vx1Vals.push(s.vx1);
      spVals.push(s.spread);
    }

    if (vx1Vals.length < this.minQuantileSamples) {
      return {
        ok: false,
        reason: 'INSUFFICIENT_HISTORY',
        sessionsUsed: seenSessions.size,
        samplesUsed: vx1Vals.length,
      };
    }

    vx1Vals.sort((a, b) => a - b);
    spVals.sort((a, b) => a - b);
    return {
      ok: true,
      vx1_p33: round4(quantileSorted(vx1Vals, 0.33)),
      vx1_p67: round4(quantileSorted(vx1Vals, 0.67)),
      spread_p33: round4(quantileSorted(spVals, 0.33)),
      spread_p67: round4(quantileSorted(spVals, 0.67)),
      sessionsUsed: seenSessions.size,
      samplesUsed: vx1Vals.length,
    };
  }

  /**
   * Returns causal 15-min-delayed VX state as of decision time `tInput`.
   * Strict rule: latest 1-min close with barStart < floor(t) - 15 min; null if > 120 min old.
   */
  getAt(tInput) {
    const tUtcMs = parseTimestampToUtcMs(tInput);
    if (!Number.isFinite(tUtcMs)) {
      return {
        vx1: null, vx2: null, spread: null,
        vx1_p33: null, vx1_p67: null, spread_p33: null, spread_p67: null,
        regime: 'UNKNOWN', vx_bar_ts: null, reason: 'INVALID_TIMESTAMP',
        front_contract: null, next_contract: null,
      };
    }

    const availCutoffUtc = Math.floor(tUtcMs / 60000) * 60000 - this.delayMs;
    const { front, next } = this.getContractsAt(availCutoffUtc);

    if (!front) {
      return {
        vx1: null, vx2: null, spread: null,
        vx1_p33: null, vx1_p67: null, spread_p33: null, spread_p67: null,
        regime: 'UNKNOWN', vx_bar_ts: null, reason: 'VX1_MISSING',
        front_contract: null, next_contract: null,
      };
    }

    const idx1 = findLatestIdxBefore(front.bars, availCutoffUtc);
    if (idx1 < 0) {
      return {
        vx1: null, vx2: null, spread: null,
        vx1_p33: null, vx1_p67: null, spread_p33: null, spread_p67: null,
        regime: 'UNKNOWN', vx_bar_ts: null, reason: `VX1_MISSING:${front.symbol}`,
        front_contract: front.symbol, next_contract: next?.symbol ?? null,
      };
    }

    const bar1 = front.bars[idx1];
    if ((availCutoffUtc - bar1.utcMs) > this.staleMaxAgeMs) {
      return {
        vx1: null, vx2: null, spread: null,
        vx1_p33: null, vx1_p67: null, spread_p33: null, spread_p67: null,
        regime: 'UNKNOWN', vx_bar_ts: toEtNaiveString(bar1.utcMs), reason: `VX1_STALE:${front.symbol}`,
        front_contract: front.symbol, next_contract: next?.symbol ?? null,
      };
    }

    const vx1 = round4(bar1.close);

    if (!next) {
      return {
        vx1, vx2: null, spread: null,
        vx1_p33: null, vx1_p67: null, spread_p33: null, spread_p67: null,
        regime: 'UNKNOWN', vx_bar_ts: toEtNaiveString(bar1.utcMs), reason: `VX2_MISSING:no_next_after_${front.symbol}`,
        front_contract: front.symbol, next_contract: null,
      };
    }

    const idx2 = findLatestIdxBefore(next.bars, availCutoffUtc);
    if (idx2 < 0) {
      return {
        vx1, vx2: null, spread: null,
        vx1_p33: null, vx1_p67: null, spread_p33: null, spread_p67: null,
        regime: 'UNKNOWN', vx_bar_ts: toEtNaiveString(bar1.utcMs), reason: `VX2_MISSING:${next.symbol}`,
        front_contract: front.symbol, next_contract: next.symbol,
      };
    }

    const bar2 = next.bars[idx2];
    if ((availCutoffUtc - bar2.utcMs) > this.staleMaxAgeMs) {
      return {
        vx1, vx2: null, spread: null,
        vx1_p33: null, vx1_p67: null, spread_p33: null, spread_p67: null,
        regime: 'UNKNOWN', vx_bar_ts: toEtNaiveString(bar1.utcMs), reason: `VX2_STALE:${next.symbol}`,
        front_contract: front.symbol, next_contract: next.symbol,
      };
    }

    const vx2 = round4(bar2.close);
    const spread = round4(vx2 - vx1);
    const vxBarUtcMs = Math.max(bar1.utcMs, bar2.utcMs);
    const vx_bar_ts = toEtNaiveString(vxBarUtcMs);

    const q = this._computePriorSessionQuantiles(tUtcMs, availCutoffUtc);
    if (!q.ok) {
      return {
        vx1, vx2, spread,
        vx1_p33: null, vx1_p67: null, spread_p33: null, spread_p67: null,
        regime: 'UNKNOWN', vx_bar_ts,
        reason: `${q.reason}:sessions=${q.sessionsUsed},samples=${q.samplesUsed}`,
        front_contract: front.symbol, next_contract: next.symbol,
      };
    }

    let regime = 'NEUTRAL';
    if (spread <= q.spread_p33) regime = 'STRESS';
    else if (spread >= q.spread_p67) regime = 'CONTANGO';

    return {
      vx1,
      vx2,
      spread,
      vx1_p33: q.vx1_p33,
      vx1_p67: q.vx1_p67,
      spread_p33: q.spread_p33,
      spread_p67: q.spread_p67,
      regime,
      vx_bar_ts,
      reason: null,
      front_contract: front.symbol,
      next_contract: next.symbol,
    };
  }

  getRollSchedule() {
    return this.rollEvents;
  }

  getStatus() {
    const latestSample = this.samples.length ? this.samples[this.samples.length - 1] : null;
    const cur = this.getContractsAt(Date.now() - this.delayMs);
    return {
      contractsLoaded: this.chain.map(c => c.symbol),
      frontContract: cur.front?.symbol ?? null,
      nextContract: cur.next?.symbol ?? null,
      sampleCount: this.samples.length,
      latestSampleTs: latestSample ? toEtNaiveString(latestSample.utcMs) : null,
      rollEventsCount: this.rollEvents.length,
    };
  }
}

// ── In-Process Cache + Incremental Tail Refresh (fail-soft) ───────────────────
const _fileStates = new Map(); // symbol -> { filePath, meta, minuteCloses, rthVolumeByDate, nextOffset, hdrSig, lastSize, lastMtimeMs }
let _store = null;
let _lastRefreshAt = 0;
let _lastRefreshError = null;
let _refreshInFlight = null;

function pruneContractMaps(state, minKeepUtcMs) {
  for (const k of state.minuteCloses.keys()) {
    if (k < minKeepUtcMs) state.minuteCloses.delete(k);
  }
  const minKeepDate = utcMsToEtParts(minKeepUtcMs).dateStr;
  for (const d of state.rthVolumeByDate.keys()) {
    if (d < minKeepDate) state.rthVolumeByDate.delete(d);
  }
}

export function resetVxCacheForTests() {
  _fileStates.clear();
  _store = null;
  _lastRefreshAt = 0;
  _lastRefreshError = null;
  _refreshInFlight = null;
}

export async function refreshVxCache({
  dataDir = process.env.SIERRA_DATA_PATH || DEFAULT_SIERRA_DATA_DIR,
  force = false,
  nowMs = Date.now(),
} = {}) {
  const now = nowMs;
  if (!force && _store && (now - _lastRefreshAt) < VX_REFRESH_INTERVAL_MS) {
    return { ok: true, cached: true, error: _lastRefreshError, status: _store.getStatus() };
  }
  if (_refreshInFlight) return _refreshInFlight;

  // 2026-11-23 (Claude): the body below has no await, so an async IIFE runs to completion SYNCHRONOUSLY - its old `finally { _refreshInFlight = null }`
  // ran BEFORE the outer assignment stored the promise, leaving _refreshInFlight permanently set to the FIRST (boot) result: every later refresh
  // returned that stale result and the live store froze at the 2026-11-22 19:35 bar. Now the promise is stored first and cleared when it settles.
  const p = (async () => {
    try {
      if (!fs.existsSync(dataDir)) {
        throw new Error(`SIERRA_DATA_PATH directory not found: ${dataDir}`);
      }
      const lookbackMs = VX_TAIL_LOOKBACK_DAYS * 86400000;
      const minUtcMs = now - lookbackMs;
      const minExpiryDate = utcMsToEtParts(minUtcMs).dateStr;
      const entries = fs.readdirSync(dataDir);

      const candidates = [];
      for (const name of entries) {
        if (!VX_FILE_RE.test(name)) continue;
        const meta = parseVxSymbol(name);
        if (!meta) continue;
        if (meta.expiryDate < minExpiryDate) continue; // skip contracts expired >35 days ago
        candidates.push({ filePath: path.join(dataDir, name), meta });
      }
      candidates.sort((a, b) => a.meta.sortKey - b.meta.sortKey);

      let anyChanged = !_store;
      const activeSymbols = new Set(candidates.map(c => c.meta.symbol));
      for (const existingSym of _fileStates.keys()) {
        if (!activeSymbols.has(existingSym)) {
          _fileStates.delete(existingSym);
          anyChanged = true;
        }
      }

      for (const { filePath, meta } of candidates) {
        // 2026-11-23 (Claude): the path-stat "unchanged" shortcut was removed for simplicity (the 2026-11-22 freeze itself was the _refreshInFlight
        // ordering bug below, not stale stats); readScidTail() reads only bytes after nextOffset, so an always-read costs ~ms.
        const st = fs.statSync(filePath);
        let state = _fileStates.get(meta.symbol);
        const tail = readScidTail(filePath, {
          minUtcMs,
          fromOffset: state ? state.nextOffset : null,
          hdrSig: state ? state.hdrSig : null,
        });
        if (!state || tail.reset) {
          state = {
            filePath,
            meta,
            minuteCloses: new Map(),
            rthVolumeByDate: new Map(),
            nextOffset: 0,
            hdrSig: null,
            lastSize: 0,
            lastMtimeMs: 0,
          };
          _fileStates.set(meta.symbol, state);
        }
        for (const [m, c] of tail.minuteCloses.entries()) state.minuteCloses.set(m, c);
        for (const [d, v] of tail.rthVolumeByDate.entries()) {
          state.rthVolumeByDate.set(d, (state.rthVolumeByDate.get(d) || 0) + v);
        }
        pruneContractMaps(state, minUtcMs - 5 * 86400000);
        state.nextOffset = tail.nextOffset;
        state.hdrSig = tail.hdrSig;
        state.lastSize = tail.fileSize ?? st.size;   // handle-based size (fstat), not the path stat
        state.lastMtimeMs = st.mtimeMs;
        if (tail.recordsRead > 0 || tail.reset) anyChanged = true;
      }

      if (anyChanged || !_store) {
        _store = new VxTermStructureStore([..._fileStates.values()].map(s => ({
          symbol: s.meta.symbol,
          minuteCloses: s.minuteCloses,
          rthVolumeByDate: s.rthVolumeByDate,
        })));
      }
      _lastRefreshAt = now;
      _lastRefreshError = null;
      return { ok: true, cached: false, error: null, status: _store.getStatus() };
    } catch (err) {
      _lastRefreshError = err.message;
      _lastRefreshAt = now;
      return { ok: false, cached: Boolean(_store), error: err.message, status: _store ? _store.getStatus() : null };
    }
  })();
  _refreshInFlight = p;
  p.finally(() => { if (_refreshInFlight === p) _refreshInFlight = null; });
  return p;
}

/**
 * Fail-soft public lookup of the 15-minute-delayed CFE VX state at time `t` (default now).
 * Never throws into caller.
 */
export async function getVxStateAt(t = Date.now(), opts = {}) {
  try {
    const res = await refreshVxCache(opts);
    if (!_store) {
      return {
        vx1: null, vx2: null, spread: null,
        vx1_p33: null, vx1_p67: null, spread_p33: null, spread_p67: null,
        regime: 'UNKNOWN', vx_bar_ts: null,
        reason: `READ_ERROR:${res.error || 'store_unavailable'}`,
        front_contract: null, next_contract: null,
      };
    }
    return _store.getAt(t);
  } catch (err) {
    return {
      vx1: null, vx2: null, spread: null,
      vx1_p33: null, vx1_p67: null, spread_p33: null, spread_p67: null,
      regime: 'UNKNOWN', vx_bar_ts: null,
      reason: `READ_ERROR:${err.message}`,
      front_contract: null, next_contract: null,
    };
  }
}

export function getVxCacheStatus() {
  return {
    loaded: Boolean(_store),
    lastRefreshAt: _lastRefreshAt || null,
    lastError: _lastRefreshError,
    status: _store ? _store.getStatus() : null,
  };
}

// ── Prospective Persistence Job (fire_vx_tags only; never touches active_setups/orders) ──
export async function tagUntaggedFires({
  queryFn = query,
  addedDate = '2026-11-23',
  limit = 500,
  dataDir,
} = {}) {
  const refreshRes = await refreshVxCache({ dataDir });
  const { rows } = await queryFn(`
    SELECT a.id, a.fired_at::text AS fired_at
    FROM active_setups a
    LEFT JOIN fire_vx_tags f ON f.setup_id = a.id
    WHERE a.fired_at >= $1::timestamp
      AND a.origin_status IN ('ACTIVE', 'SHADOW')   -- real fires only (hr-006; Claude audit 2026-11-22: BACKFILL rows are deleted / re-inserted by the weekly backtests)
      AND f.setup_id IS NULL
    ORDER BY a.fired_at ASC, a.id ASC
    LIMIT $2
  `, [addedDate, limit]);

  let inserted = 0;
  let unknown = 0;
  // Hydrogen J24 QA finding 4c (2026-11-22): if the VX store could not be built at all, DEFER (write nothing) so these fires get a real tag on the next
  // successful read, instead of a permanent READ_ERROR / UNKNOWN row (ON CONFLICT DO NOTHING would never re-tag them).
  if (!_store) {
    return { scanned: rows.length, inserted: 0, unknown: 0, deferred: rows.length, refreshOk: refreshRes.ok, refreshError: refreshRes.error, status: null };
  }
  for (const row of rows) {
    const tag = _store
      ? _store.getAt(row.fired_at)
      : {
          vx1: null, vx2: null, spread: null,
          vx1_p33: null, vx1_p67: null, spread_p33: null, spread_p67: null,
          regime: 'UNKNOWN', vx_bar_ts: null,
          reason: `READ_ERROR:${refreshRes.error || 'store_unavailable'}`,
        };

    const res = await queryFn(`
      INSERT INTO fire_vx_tags (
        setup_id, vx1, vx2, spread,
        vx1_p33, vx1_p67, spread_p33, spread_p67,
        regime, vx_bar_ts, reason
      )
      VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10::timestamp, $11)
      ON CONFLICT (setup_id) DO NOTHING
    `, [
      row.id,
      tag.vx1,
      tag.vx2,
      tag.spread,
      tag.vx1_p33,
      tag.vx1_p67,
      tag.spread_p33,
      tag.spread_p67,
      tag.regime,
      tag.vx_bar_ts,
      tag.reason,
    ]);
    if (res.rowCount > 0) inserted++;
    if (tag.regime === 'UNKNOWN') unknown++;
  }

  return {
    scanned: rows.length,
    inserted,
    unknown,
    refreshOk: refreshRes.ok,
    refreshError: refreshRes.error,
    status: _store ? _store.getStatus() : null,
  };
}

let _jobTimer = null;
let _lastHourlyLogAt = 0;
let _hourlyInserted = 0;
let _hourlyUnknown = 0;
let _jobRunning = false;

export function startVxTaggingJob(config = { enabled: true, addedDate: '2026-11-23' }) {
  if (!config?.enabled) return null;
  if (_jobTimer) return _jobTimer;

  const addedDate = config.addedDate || '2026-11-23';

  const runTick = async () => {
    if (_jobRunning) return;
    _jobRunning = true;
    try {
      const res = await tagUntaggedFires({ addedDate });
      _hourlyInserted += res.inserted;
      _hourlyUnknown += res.unknown;

      if (!res.refreshOk) {
        await logProcess('VX_TAGGING', async () => {
          throw new Error(res.refreshError || 'VX cache refresh failed');
        }).catch(() => {});
        return;
      }

      const now = Date.now();
      if (now - _lastHourlyLogAt >= VX_HOURLY_LOG_INTERVAL_MS) {
        const count = _hourlyInserted;
        const unknown = _hourlyUnknown;
        await logProcess('VX_TAGGING', async () => ({
          count,
          unknown,
          addedDate,
          ...(res.status || {}),
        })).catch(() => {});
        _lastHourlyLogAt = now;
        _hourlyInserted = 0;
        _hourlyUnknown = 0;
      }
    } catch (err) {
      console.error('[VX_TAGGING] tick error:', err.message);
      await logProcess('VX_TAGGING', async () => {
        throw err;
      }).catch(() => {});
    } finally {
      _jobRunning = false;
    }
  };

  // Non-blocking initial warmup/pass shortly after boot, then every 60s
  const bootTimer = setTimeout(() => { runTick().catch(() => {}); }, 2500);
  if (bootTimer.unref) bootTimer.unref();

  _jobTimer = setInterval(() => { runTick().catch(() => {}); }, VX_REFRESH_INTERVAL_MS);
  if (_jobTimer.unref) _jobTimer.unref();
  return _jobTimer;
}
