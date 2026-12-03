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
