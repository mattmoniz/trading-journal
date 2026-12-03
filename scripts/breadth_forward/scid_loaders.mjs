import fs from 'fs';
import path from 'path';
import { utcMsToEtParts } from '../backtest_multi_feed_ablation_20261119.mjs';

const SC_EPOCH_US = 2209161600000000n;
const DEFAULT_DATA_DIR = '/mnt/c/SierraChart-DTC/Data';

/**
 * Parse 1-minute close bars from a SierraChart .scid file between [minUnixS, maxUnixS).
 * Reuses the binary search + 40-byte record layout from scratch/build_multifeed_1m_cache_20261119.mjs.
 */
export function parseScid1mClose(filePath, minUnixS, maxUnixS, { pxMin = -1e12, pxMax = 1e12, includeVol = false } = {}) {
  if (!fs.existsSync(filePath)) return new Map();
  const fd = fs.openSync(filePath, 'r');
  try {
    const sz = fs.fstatSync(fd).size;
    const totalRecs = Math.floor((sz - 56) / 40);
    if (totalRecs <= 0) return new Map();

    const targetStartScUs = BigInt(minUnixS) * 1000000n + SC_EPOCH_US;
    let lo = 0, hi = totalRecs - 1;
    const recBuf = Buffer.allocUnsafe(40);
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      fs.readSync(fd, recBuf, 0, 8, 56 + mid * 40);
      const tUs = recBuf.readBigInt64LE(0);
      if (tUs < targetStartScUs) lo = mid + 1;
      else hi = mid;
    }

    const bars = new Map();
    const CHUNK_RECS = 131072;
    const buf = Buffer.allocUnsafe(CHUNK_RECS * 40);
    let curMin = -1;
    let c = 0, v = 0, hasBar = false;

    for (let idx = lo; idx < totalRecs; idx += CHUNK_RECS) {
      const cnt = Math.min(CHUNK_RECS, totalRecs - idx);
      const bytesRead = fs.readSync(fd, buf, 0, cnt * 40, 56 + idx * 40);
      const actualCnt = Math.floor(bytesRead / 40);
      for (let i = 0; i < actualCnt; i++) {
        const off = i * 40;
        const tUs = buf.readBigInt64LE(off);
        const unixS = Number((tUs - SC_EPOCH_US) / 1000000n);
        if (unixS < minUnixS) continue;
        if (unixS >= maxUnixS) {
          idx = totalRecs;
          break;
        }
        const closePx = buf.readFloatLE(off + 20);
        if (!Number.isFinite(closePx) || closePx < pxMin || closePx > pxMax) continue;
        const vol = includeVol ? buf.readUInt32LE(off + 28) : 0;
        const minS = Math.floor(unixS / 60) * 60;
        if (minS !== curMin) {
          if (hasBar) bars.set(curMin, includeVol ? [c, v] : c);
          curMin = minS;
          c = closePx;
          v = vol;
          hasBar = true;
        } else {
          c = closePx;
          v += vol;
        }
      }
    }
    if (hasBar) bars.set(curMin, includeVol ? [c, v] : c);
    return bars;
  } finally {
    fs.closeSync(fd);
  }
}

export function loadBreadthScids(minUnixS, maxUnixS, dataDir = process.env.SIERRA_DATA_PATH || DEFAULT_DATA_DIR) {
  const nissMap = parseScid1mClose(path.join(dataDir, 'NISS-NQ.scid'), minUnixS, maxUnixS, { pxMin: -200, pxMax: 200 });
  const abvdMap = parseScid1mClose(path.join(dataDir, 'ABVDIFF-NQ.scid'), minUnixS, maxUnixS, { pxMin: -1e12, pxMax: 1e12 });
  const niss = {};
  for (const [m, val] of nissMap.entries()) niss[m] = +val.toFixed(1);
  const abvd = {};
  for (const [m, val] of abvdMap.entries()) abvd[m] = Math.round(val);
  return { niss, abvd };
}

const VX_MONTH_CODES = { F: 1, G: 2, H: 3, J: 4, K: 5, M: 6, N: 7, Q: 8, U: 9, V: 10, X: 11, Z: 12 };
const VX_FILE_RE = /^(VX([FGHJKMNQUVXZ])(\d{2}))_FUT_CFE\.scid$/i;

function vxContractSortKey(sym) {
  const m = sym.match(/^VX([FGHJKMNQUVXZ])(\d{2})$/i);
  if (!m) return 0;
  return (2000 + Number(m[2])) * 100 + VX_MONTH_CODES[m[1].toUpperCase()];
}

function approxVxExpiryCutoff(sym) {
  // Approximate 3rd-Wednesday CFE settlement safety backstop (matching build_vx_1m_cache_20261119.py)
  const m = sym.match(/^VX([FGHJKMNQUVXZ])(\d{2})$/i);
  if (!m) return '2099-12-31';
  const yr = 2000 + Number(m[2]);
  const mo = VX_MONTH_CODES[m[1].toUpperCase()];
  const d1 = new Date(Date.UTC(yr, mo - 1, 1));
  const wed1 = 1 + ((3 - d1.getUTCDay() + 7) % 7);
  const wed3 = wed1 + 14;
  return `${yr}-${String(mo).padStart(2, '0')}-${String(Math.max(1, wed3 - 2)).padStart(2, '0')}`;
}

/**
 * Build 1m VX1/VX2/spread bars directly from VX*_FUT_CFE.scid using causal RTH volume-crossover roll.
 */
export function loadVxBarsFromScids(minUnixS, maxUnixS, dataDir = process.env.SIERRA_DATA_PATH || DEFAULT_DATA_DIR) {
  if (!fs.existsSync(dataDir)) return [];
  const files = fs.readdirSync(dataDir)
    .map(f => {
      const m = f.match(VX_FILE_RE);
      return m ? { file: f, sym: m[1].toUpperCase(), key: vxContractSortKey(m[1].toUpperCase()) } : null;
    })
    .filter(x => x && x.key >= 202610)
    .sort((a, b) => a.key - b.key);

  if (files.length < 2) return [];

  const perSym = new Map();
  const rthVol = new Map();
  const allMins = new Set();

  for (const { file, sym } of files) {
    const bars = parseScid1mClose(path.join(dataDir, file), minUnixS, maxUnixS, { pxMin: 0.01, pxMax: 200, includeVol: true });
    if (bars.size === 0) continue;
    perSym.set(sym, bars);
    for (const [m, [, vol]] of bars.entries()) {
      allMins.add(m);
      const { dateStr, minOfDay } = utcMsToEtParts(m * 1000);
      if (minOfDay >= 570 && minOfDay < 960) {
        let rv = rthVol.get(dateStr);
        if (!rv) { rv = {}; rthVol.set(dateStr, rv); }
        rv[sym] = (rv[sym] || 0) + vol;
      }
    }
  }

  const chain = [...perSym.keys()].sort((a, b) => vxContractSortKey(a) - vxContractSortKey(b));
  if (chain.length < 2) return [];

  const rollEvents = [];
  let k = 0;
  for (const d of [...rthVol.keys()].sort()) {
    if (k + 2 >= chain.length) break;
    const cur = chain[k], nxt = chain[k + 1];
    const vCur = rthVol.get(d)[cur] || 0;
    const vNxt = rthVol.get(d)[nxt] || 0;
    const expHit = d >= approxVxExpiryCutoff(cur);
    if ((vNxt > vCur && vNxt > 0) || expHit) {
      rollEvents.push({ ts: `${d} 18:00:00`, idx: k + 1 });
      k++;
    }
  }

  const sortedMins = [...allMins].sort((a, b) => a - b);
  const rows = [];
  let curIdx = 0, evIdx = 0;
  const lastPx = {};
  for (const m of sortedMins) {
    const ts = utcMsToEtParts(m * 1000).tsStr;
    while (evIdx < rollEvents.length && ts >= rollEvents[evIdx].ts) {
      curIdx = rollEvents[evIdx].idx;
      evIdx++;
    }
    for (const sym of chain) {
      const b = perSym.get(sym).get(m);
      if (b) lastPx[sym] = b[0];
    }
    const s1 = chain[curIdx], s2 = chain[curIdx + 1];
    const p1 = lastPx[s1], p2 = lastPx[s2];
    if (p1 != null && p2 != null) {
      rows.push({
        ts,
        c1: s1,
        c2: s2,
        vx1: +p1.toFixed(4),
        vx2: +p2.toFixed(4),
        spread: +(p2 - p1).toFixed(4),
      });
    }
  }
  return rows;
}
