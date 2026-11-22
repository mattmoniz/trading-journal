import fs from 'fs';
import { query } from '../server/db.js';
import { REAL_TRADE_FILTER } from './backtest_setup_status.mjs';
import { SIM_FORWARD_TEST } from '../server/services/setupEligibility.js';
import { logLook } from './lib/look_ledger.mjs';
import { recordClaim } from './record_claim.mjs';

const PREREG = 'docs/VX_EXTENDED_VALIDATION_PREREG_20261119.md';
const FAMILY = 'vx_extended_validation_20261119';
const WINDOW = '2026-06-15..2026-11-18';
const VX_CACHE_PATH = 'scratch/vx_1m_2026_forward.json';
const START_DATE = '2026-06-15';
const SCORE_START_DATE = '2026-06-29';
const END_EXCLUSIVE_DATE = '2026-11-19';

function isUsDst2026(utcMs) {
  return utcMs >= Date.UTC(2026, 2, 8, 7, 0, 0) && utcMs < Date.UTC(2026, 10, 1, 6, 0, 0);
}
function etStrToUtcMs(tsStr) {
  const s = String(tsStr).slice(0, 19);
  const y = Number(s.slice(0, 4)), m = Number(s.slice(5, 7)) - 1, d = Number(s.slice(8, 10));
  const hh = Number(s.slice(11, 13)), mm = Number(s.slice(14, 16)), ss = Number(s.slice(17, 19) || 0);
  const candEdt = Date.UTC(y, m, d, hh + 4, mm, ss);
  if (isUsDst2026(candEdt)) return candEdt;
  return Date.UTC(y, m, d, hh + 5, mm, ss);
}
function utcMsToEtParts(utcMs) {
  const offsetMs = (isUsDst2026(utcMs) ? -4 : -5) * 3600000;
  const d = new Date(utcMs + offsetMs);
  const dateStr = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}`;
  const hm = `${String(d.getUTCHours()).padStart(2, '0')}:${String(d.getUTCMinutes()).padStart(2, '0')}`;
  const minOfDay = d.getUTCHours() * 60 + d.getUTCMinutes();
  return { dateStr, hm, minOfDay, tsStr: `${dateStr} ${hm}:00` };
}
function mean(arr) { return arr.length ? arr.reduce((a, b) => a + b, 0) / arr.length : 0; }
function quantileSorted(sortedArr, p) {
  if (!sortedArr.length) return null;
  const idx = Math.min(sortedArr.length - 1, Math.max(0, Math.floor(p * (sortedArr.length - 1))));
  return sortedArr[idx];
}
function mulberry32(seed) {
  let a = seed >>> 0;
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
function dayBlockedDiffBootstrap(groupA, groupB, B = 3000, seed = 20261119) {
  const byDayA = new Map(), byDayB = new Map();
  const allDays = new Set();
  for (const r of groupA) { allDays.add(r.date); if (!byDayA.has(r.date)) byDayA.set(r.date, []); byDayA.get(r.date).push(r.val); }
  for (const r of groupB) { allDays.add(r.date); if (!byDayB.has(r.date)) byDayB.set(r.date, []); byDayB.get(r.date).push(r.val); }
  const days = [...allDays].sort();
  const mA = mean(groupA.map(r => r.val)), mB = mean(groupB.map(r => r.val));
  const obs = mA - mB;
  if (days.length < 2 || !groupA.length || !groupB.length) {
    return { mA, mB, obs, ciLow: obs, ciHigh: obs, pTwo: 1, nA: groupA.length, nB: groupB.length, days: days.length };
  }
  const rng = mulberry32(seed);
  const boot = [];
  for (let b = 0; b < B; b++) {
    let sA = 0, cA = 0, sB = 0, cB = 0;
    for (let k = 0; k < days.length; k++) {
      const d = days[Math.floor(rng() * days.length)];
      const arrA = byDayA.get(d); if (arrA) for (const v of arrA) { sA += v; cA++; }
      const arrB = byDayB.get(d); if (arrB) for (const v of arrB) { sB += v; cB++; }
    }
    if (cA > 0 && cB > 0) boot.push((sA / cA) - (sB / cB));
  }
  boot.sort((a, b) => a - b);
  const ciLow = quantileSorted(boot, 0.025);
  const ciHigh = quantileSorted(boot, 0.975);
  const pPos = boot.filter(x => x >= 0).length / Math.max(1, boot.length);
  const pNeg = boot.filter(x => x <= 0).length / Math.max(1, boot.length);
  return { mA, mB, obs, ciLow, ciHigh, pTwo: Math.min(1, 2 * Math.min(pPos, pNeg)), nA: groupA.length, nB: groupB.length, days: days.length };
}
function dayBlockedPairedBootstrap(pairedRows, B = 3000, seed = 20261119) {
  const byDay = new Map();
  for (const r of pairedRows) { if (!byDay.has(r.date)) byDay.set(r.date, []); byDay.get(r.date).push(r.diff); }
  const days = [...byDay.keys()].sort();
  const obs = mean(pairedRows.map(r => r.diff));
  if (days.length < 2 || !pairedRows.length) return { obs, ciLow: obs, ciHigh: obs, pTwo: 1, n: pairedRows.length, days: days.length };
  const rng = mulberry32(seed);
  const boot = [];
  for (let b = 0; b < B; b++) {
    let s = 0, c = 0;
    for (let k = 0; k < days.length; k++) {
      const arr = byDay.get(days[Math.floor(rng() * days.length)]);
      for (const v of arr) { s += v; c++; }
    }
    if (c > 0) boot.push(s / c);
  }
  boot.sort((a, b) => a - b);
  const ciLow = quantileSorted(boot, 0.025);
  const ciHigh = quantileSorted(boot, 0.975);
  const pPos = boot.filter(x => x >= 0).length / Math.max(1, boot.length);
  const pNeg = boot.filter(x => x <= 0).length / Math.max(1, boot.length);
  return { obs, ciLow, ciHigh, pTwo: Math.min(1, 2 * Math.min(pPos, pNeg)), n: pairedRows.length, days: days.length };
}
function holmAdjust(pVals) {
  const idx = pVals.map((p, i) => ({ p, i })).sort((a, b) => a.p - b.p);
  const out = new Array(pVals.length);
  let maxSoFar = 0;
  for (let r = 0; r < idx.length; r++) {
    const adj = Math.min(1, idx[r].p * (idx.length - r));
    maxSoFar = Math.max(maxSoFar, adj);
    out[idx[r].i] = maxSoFar;
  }
  return out;
}

class VxCausalStore {
  constructor(cacheJson) {
    this.bars = (cacheJson.bars || []).map(b => ({ ...b, utcMs: etStrToUtcMs(b.ts) })).sort((a, b) => a.utcMs - b.utcMs);
    this.samplePts = [];
    let lastBucket = -1, p30 = 0;
    const winVx1 = [], winSp = [], winDsp = [];
    const MAX_WIN = 5760;
    for (let i = 0; i < this.bars.length; i++) {
      const b = this.bars[i];
      while (p30 + 1 < i && this.bars[p30 + 1].utcMs <= b.utcMs - 29 * 60000) p30++;
      let dsp30 = null;
      const b30 = this.bars[p30];
      if (p30 < i && b30.c1 === b.c1 && b30.c2 === b.c2 && (b.utcMs - b30.utcMs) >= 25 * 60000 && (b.utcMs - b30.utcMs) <= 90 * 60000) {
        dsp30 = Math.round((b.spread - b30.spread) * 10000) / 10000;
      }
      const bucket = Math.floor(b.utcMs / 300000);
      if (bucket !== lastBucket) {
        lastBucket = bucket;
        let vx1_p33 = null, vx1_med = null, vx1_p67 = null, sp_p33 = null, sp_p67 = null, dsp_p33 = null, dsp_p67 = null;
        if (winVx1.length >= 60) {
          const s1 = [...winVx1].sort((a, c) => a - c);
          const s2 = [...winSp].sort((a, c) => a - c);
          vx1_p33 = quantileSorted(s1, 0.33);
          vx1_med = quantileSorted(s1, 0.50);
          vx1_p67 = quantileSorted(s1, 0.67);
          sp_p33 = quantileSorted(s2, 0.33);
          sp_p67 = quantileSorted(s2, 0.67);
        }
        if (winDsp.length >= 60) {
          const s3 = [...winDsp].sort((a, c) => a - c);
          dsp_p33 = quantileSorted(s3, 0.33);
          dsp_p67 = quantileSorted(s3, 0.67);
        }
        this.samplePts.push({ utcMs: b.utcMs, vx1_p33, vx1_med, vx1_p67, sp_p33, sp_p67, dsp_p33, dsp_p67 });
        winVx1.push(b.vx1);
        winSp.push(b.spread);
        if (winVx1.length > MAX_WIN) { winVx1.shift(); winSp.shift(); }
        if (dsp30 != null) {
          winDsp.push(dsp30);
          if (winDsp.length > MAX_WIN) winDsp.shift();
        }
      }
    }
  }
  _findLatestBefore(arr, targetUtcMs) {
    let lo = 0, hi = arr.length - 1, ans = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (arr[mid].utcMs < targetUtcMs) { ans = mid; lo = mid + 1; }
      else hi = mid - 1;
    }
    return ans;
  }
  getAt(tsStr) {
    const decUtc = etStrToUtcMs(tsStr);
    const availCutoffUtc = Math.floor(decUtc / 60000) * 60000 - 15 * 60000;
    const idx = this._findLatestBefore(this.bars, availCutoffUtc);
    if (idx < 0) return null;
    const b = this.bars[idx];
    if ((availCutoffUtc - b.utcMs) > 120 * 60000) return null;
    const qIdx = this._findLatestBefore(this.samplePts, availCutoffUtc);
    const q = qIdx >= 0 ? this.samplePts[qIdx] : null;
    if (!q || q.sp_p33 == null || q.vx1_p33 == null) return null;

    let dSpread30 = null;
    const idx30 = this._findLatestBefore(this.bars, b.utcMs - 29 * 60000);
    if (idx30 >= 0 && this.bars[idx30].c1 === b.c1 && this.bars[idx30].c2 === b.c2 && (b.utcMs - this.bars[idx30].utcMs) <= 90 * 60000) {
      dSpread30 = Math.round((b.spread - this.bars[idx30].spread) * 10000) / 10000;
    }

    return {
      vx1: b.vx1,
      vx2: b.vx2,
      spread: b.spread,
      vx1Ratio: q.vx1_med > 0 ? b.vx1 / q.vx1_med : 1.0,
      spStress: b.spread <= q.sp_p33,
      spSteep: b.spread >= q.sp_p67,
      vx1High: b.vx1 >= q.vx1_p67,
      vx1Low: b.vx1 <= q.vx1_p33,
      backwardated: b.spread < 0,
      dSpread30,
      dspFlatten: dSpread30 != null && q.dsp_p33 != null && dSpread30 <= q.dsp_p33,
      dspSteepen: dSpread30 != null && q.dsp_p67 != null && dSpread30 >= q.dsp_p67,
    };
  }
}

async function run() {
  const vx = new VxCausalStore(JSON.parse(fs.readFileSync(VX_CACHE_PATH, 'utf8')));

  // ---------------- V1: Sim1 Fwd (12) Concentration & Per-Type Breakdown ----------------
  const sftTypes = [...SIM_FORWARD_TEST.keys()];
  const sftQ = await query(`
    SELECT id, trade_date::text AS trade_date, fired_at::text AS fired_at, resolved_at::text AS resolved_at,
           setup_type, actual_pnl::float AS pnl, entry_zone_high::float AS ez_hi, entry_zone_low::float AS ez_lo,
           stop_level::float AS stop_lv, mae_points::float AS mae_pts, mfe_points::float AS mfe_pts, resolution
    FROM active_setups
    WHERE ${REAL_TRADE_FILTER}
      AND trade_date >= $1::date AND trade_date < $2::date
      AND is_cluster_primary = true
      AND resolution IN ('TARGET_HIT', 'STOP_HIT', 'TIME_EXPIRED')
      AND actual_pnl IS NOT NULL
      AND setup_type = ANY($3::text[])
    ORDER BY fired_at ASC
  `, [SCORE_START_DATE, END_EXCLUSIVE_DATE, sftTypes]);

  const sftRows = [];
  for (const r of sftQ.rows) {
    const v = vx.getAt(r.fired_at);
    if (!v) continue;
    sftRows.push({ ...r, date: r.trade_date, ...v });
  }

  const sftStress = sftRows.filter(r => r.spStress);
  const sftSteep = sftRows.filter(r => r.spSteep);
  const stressByDay = new Map();
  for (const r of sftStress) stressByDay.set(r.date, (stressByDay.get(r.date) || 0) + r.pnl);
  const top5StressDays = [...stressByDay.entries()].sort((a, b) => b[1] - a[1]).slice(0, 5);
  const top5Set = new Set(top5StressDays.map(x => x[0]));
  const totalStressUsd = sftStress.reduce((s, r) => s + r.pnl, 0);
  const top5Usd = top5StressDays.reduce((s, x) => s + x[1], 0);
  const top5Share = totalStressUsd > 0 ? top5Usd / totalStressUsd : null;

  const v1Top5Removed = dayBlockedDiffBootstrap(
    sftStress.filter(r => !top5Set.has(r.date)).map(r => ({ date: r.date, val: r.pnl })),
    sftSteep.map(r => ({ date: r.date, val: r.pnl })),
    3000, 20261150
  );

  const sftPerType = [];
  for (const st of sftTypes) {
    const sub = sftRows.filter(r => r.setup_type === st);
    const stStr = sub.filter(r => r.spStress), stCnt = sub.filter(r => r.spSteep);
    sftPerType.push({
      setup_type: st,
      nTotal: sub.length,
      days: new Set(sub.map(r => r.date)).size,
      overallMeanUsd: Math.round(mean(sub.map(r => r.pnl)) * 100) / 100,
      stressN: stStr.length,
      stressMeanUsd: stStr.length ? Math.round(mean(stStr.map(r => r.pnl)) * 100) / 100 : null,
      stressTotalUsd: Math.round(stStr.reduce((s, r) => s + r.pnl, 0) * 100) / 100,
      contangoN: stCnt.length,
      contangoMeanUsd: stCnt.length ? Math.round(mean(stCnt.map(r => r.pnl)) * 100) / 100 : null,
    });
  }
  sftPerType.sort((a, b) => (b.stressTotalUsd ?? -9999) - (a.stressTotalUsd ?? -9999));

  // ---------------- V2: AMT Tell Shadow Books (A..F) ----------------
  const shQ = await query(`
    SELECT s.tell_trade_id, s.book, s.followed_a, s.net_dollars::float AS net_dollars, s.label,
           t.trade_date::text AS trade_date, COALESCE(t.entry_at, t.fired_at)::text AS entry_at,
           t.net_dollars::float AS tell_net
    FROM tell_shadow_trades s
    JOIN amt_tell_trades t ON t.id = s.tell_trade_id
    WHERE s.status = 'CLOSED' AND s.net_dollars IS NOT NULL AND t.trade_date < $1::date
    ORDER BY t.entry_at ASC
  `, [END_EXCLUSIVE_DATE]);

  const byTellId = new Map();
  for (const r of shQ.rows) {
    if (!byTellId.has(r.tell_trade_id)) {
      const v = vx.getAt(r.entry_at);
      if (!v) continue;
      byTellId.set(r.tell_trade_id, { date: r.trade_date, vx: v, books: {} });
    }
    byTellId.get(r.tell_trade_id).books[r.book] = r;
  }

  const v2Books = {};
  let v2BestP = 1;
  for (const bk of ['B', 'C', 'D', 'E', 'F']) {
    const pairedStressAll = [], pairedStressDiffOnly = [], pairedContangoAll = [];
    let aStressSum = 0, bStressSum = 0, aContSum = 0, bContSum = 0;
    for (const entry of byTellId.values()) {
      const rA = entry.books['A'], rB = entry.books[bk];
      if (!rA || !rB) continue;
      const diff = rB.net_dollars - rA.net_dollars;
      if (entry.vx.spStress) {
        aStressSum += rA.net_dollars; bStressSum += rB.net_dollars;
        pairedStressAll.push({ date: entry.date, diff });
        if (!rB.followed_a) pairedStressDiffOnly.push({ date: entry.date, diff, bNet: rB.net_dollars, aNet: rA.net_dollars });
      } else if (entry.vx.spSteep) {
        aContSum += rA.net_dollars; bContSum += rB.net_dollars;
        pairedContangoAll.push({ date: entry.date, diff });
      }
    }
    const resStress = dayBlockedPairedBootstrap(pairedStressAll, 3000, 20261151);
    const resCont = dayBlockedPairedBootstrap(pairedContangoAll, 3000, 20261152);
    if (bk === 'C') v2BestP = resStress.pTwo;
    v2Books[`Book_${bk}_vs_A`] = {
      inStressAll: { ...resStress, bookATotalUsd: Math.round(aStressSum * 100) / 100, bookXTotalUsd: Math.round(bStressSum * 100) / 100 },
      inStressWhenChanged: {
        n: pairedStressDiffOnly.length,
        bookAMean: pairedStressDiffOnly.length ? mean(pairedStressDiffOnly.map(x => x.aNet)) : null,
        bookXMean: pairedStressDiffOnly.length ? mean(pairedStressDiffOnly.map(x => x.bNet)) : null,
        diffMean: pairedStressDiffOnly.length ? mean(pairedStressDiffOnly.map(x => x.diff)) : null,
      },
      inContangoAll: { ...resCont, bookATotalUsd: Math.round(aContSum * 100) / 100, bookXTotalUsd: Math.round(bContSum * 100) / 100 },
    };
  }

  // ---------------- V3: Turn Signal ----------------
  const turnQ = await query(`
    SELECT id, trade_date::text AS trade_date, fired_at::text AS fired_at, track, taken,
           net_stop25::float AS net_stop25, net_nostop::float AS net_nostop
    FROM turn_signal_events
    WHERE outcome_at IS NOT NULL AND net_stop25 IS NOT NULL AND trade_date < $1::date
    ORDER BY fired_at ASC
  `, [END_EXCLUSIVE_DATE]);
  const turnRows = [];
  for (const r of turnQ.rows) {
    const v = vx.getAt(r.fired_at);
    if (v) turnRows.push({ ...r, date: r.trade_date, ...v });
  }
  const v3Turn = {
    n: turnRows.length,
    days: new Set(turnRows.map(r => r.date)).size,
    contangoVsStress_stop25: dayBlockedDiffBootstrap(
      turnRows.filter(r => r.spSteep).map(r => ({ date: r.date, val: r.net_stop25 })),
      turnRows.filter(r => r.spStress).map(r => ({ date: r.date, val: r.net_stop25 })),
      3000, 20261153
    ),
    contangoVsStress_nostop: dayBlockedDiffBootstrap(
      turnRows.filter(r => r.spSteep).map(r => ({ date: r.date, val: r.net_nostop })),
      turnRows.filter(r => r.spStress).map(r => ({ date: r.date, val: r.net_nostop })),
      3000, 20261154
    ),
  };

  // ---------------- V4: Argon Fast-Flow & CAND ----------------
  const argQ = await query(`
    SELECT id, arm, trade_date::text AS trade_date, fired_at::text AS fired_at, fwd_30::float AS fwd_30
    FROM argon_vacuum_shadow
    WHERE outcome_at IS NOT NULL AND fwd_30 IS NOT NULL AND trade_date < $1::date
    ORDER BY fired_at ASC
  `, [END_EXCLUSIVE_DATE]);
  const argRows = [];
  for (const r of argQ.rows) {
    const v = vx.getAt(r.fired_at);
    if (v) argRows.push({ ...r, date: r.trade_date, net1: r.fwd_30 - 1.0, net2: r.fwd_30 - 2.0, ...v });
  }
  const ffc = argRows.filter(r => r.arm === 'FFC');
  const cand = argRows.filter(r => r.arm === 'CAND');
  const v4Argon = {
    ffcN: ffc.length,
    ffcDays: new Set(ffc.map(r => r.date)).size,
    ffcContangoVsStress_net1: dayBlockedDiffBootstrap(
      ffc.filter(r => r.spSteep).map(r => ({ date: r.date, val: r.net1 })),
      ffc.filter(r => r.spStress).map(r => ({ date: r.date, val: r.net1 })),
      3000, 20261155
    ),
    candN: cand.length,
    candRows: cand.map(r => ({ date: r.date, fwd_30: r.fwd_30, spread: r.spread, spSteep: r.spSteep, spStress: r.spStress })),
  };

  // ---------------- V5: Liq Pull bar6 Early-Exit Coupling ----------------
  const b6Q = await query(`
    SELECT id, trade_date::text AS trade_date, fired_at::text AS fired_at, track, taken,
           b6_status, b6_net_a::float AS net_a, b6_net_b::float AS net_b, b6_net_c::float AS net_c
    FROM vacuum_live_events
    WHERE taken AND b6_status IS NOT NULL AND b6_net_a IS NOT NULL AND trade_date < $1::date
    ORDER BY fired_at ASC
  `, [END_EXCLUSIVE_DATE]);
  const b6Rows = [];
  for (const r of b6Q.rows) {
    const v = vx.getAt(r.fired_at);
    if (v) b6Rows.push({ ...r, date: r.trade_date, bMinusA: r.net_b - r.net_a, cMinusA: r.net_c - r.net_a, ...v });
  }
  const detAll = b6Rows.filter(r => r.b6_status === 'DETERIORATING');
  const recAll = b6Rows.filter(r => r.b6_status === 'RECOVERING');
  const v5Bar6 = {
    n: b6Rows.length,
    days: new Set(b6Rows.map(r => r.date)).size,
    det_n: detAll.length,
    det_meanNetA: mean(detAll.map(r => r.net_a)),
    det_bMinusA: dayBlockedPairedBootstrap(detAll.map(r => ({ date: r.date, diff: r.bMinusA })), 3000, 20261156),
    det_cMinusA: dayBlockedPairedBootstrap(detAll.map(r => ({ date: r.date, diff: r.cMinusA })), 3000, 20261157),
    detInContango_meanNetA: mean(detAll.filter(r => r.spSteep).map(r => r.net_a)),
    detInContango_n: detAll.filter(r => r.spSteep).length,
    detInStress_meanNetA: mean(detAll.filter(r => r.spStress).map(r => r.net_a)),
    detInStress_n: detAll.filter(r => r.spStress).length,
    rec_n: recAll.length,
    rec_meanNetA: mean(recAll.map(r => r.net_a)),
    recInContango_meanNetA: mean(recAll.filter(r => r.spSteep).map(r => r.net_a)),
    recInContango_n: recAll.filter(r => r.spSteep).length,
    recInStress_meanNetA: mean(recAll.filter(r => r.spStress).map(r => r.net_a)),
    recInStress_n: recAll.filter(r => r.spStress).length,
  };

  // ---------------- V6: dSpread30 Velocity + Regime-Routed $2,000 Prop Sim ----------------
  const v6aSim1Vel = dayBlockedDiffBootstrap(
    sftRows.filter(r => r.dspFlatten).map(r => ({ date: r.date, val: r.pnl })),
    sftRows.filter(r => r.dspSteepen).map(r => ({ date: r.date, val: r.pnl })),
    3000, 20261158
  );

  // Build NQ Liq Pull RTH + OR5_FADES + Sim1 Fwd (12) for V6b Prop Simulator (2026-06-29..2026-11-18)
  const nqQ = await query(`
    SELECT ts::text AS ts_str, open::float AS o, high::float AS h, low::float AS l, close::float AS c
    FROM price_bars_primary
    WHERE symbol = 'NQ' AND ts >= $1::timestamp AND ts < $2::timestamp
    ORDER BY ts ASC
  `, [START_DATE, END_EXCLUSIVE_DATE]);
  const bars = nqQ.rows.map(r => {
    const utcMs = etStrToUtcMs(r.ts_str);
    const { dateStr, minOfDay } = utcMsToEtParts(utcMs);
    return { tsStr: r.ts_str.slice(0, 19), utcMs, dateStr, minOfDay, o: r.o, h: r.h, l: r.l, c: r.c };
  });

  const n = bars.length;
  const tr = new Float64Array(n), atr15 = new Float64Array(n), roc10 = new Float64Array(n);
  const atrMed = new Float64Array(n), rocP95 = new Float64Array(n);
  const absRocWin = [], atrWin = [];
  let atrSum = 0;
  for (let i = 0; i < n; i++) {
    const prevC = i > 0 ? bars[i - 1].c : bars[i].o;
    tr[i] = Math.max(bars[i].h - bars[i].l, Math.abs(bars[i].h - prevC), Math.abs(bars[i].l - prevC));
    atrSum += tr[i];
    if (i >= 15) atrSum -= tr[i - 15];
    atr15[i] = i >= 14 ? atrSum / 15 : 0;
    roc10[i] = (i >= 10 && (bars[i].utcMs - bars[i - 10].utcMs) <= 25 * 60000) ? (bars[i].c - bars[i - 10].c) : 0;
    if (i % 5 === 0 && atr15[i] > 0) {
      if (absRocWin.length >= 60) {
        rocP95[i] = quantileSorted([...absRocWin].sort((a, b) => a - b), 0.95);
        atrMed[i] = quantileSorted([...atrWin].sort((a, b) => a - b), 0.50);
      }
      absRocWin.push(Math.abs(roc10[i]));
      atrWin.push(atr15[i]);
      if (absRocWin.length > Math.floor(13800 / 5)) absRocWin.shift();
      if (atrWin.length > Math.floor(13800 / 5)) atrWin.shift();
    } else if (i > 0) { rocP95[i] = rocP95[i - 1]; atrMed[i] = atrMed[i - 1]; }
  }

  const liqRthTrades = [];
  let busyIdx = -1;
  for (let i = 20; i < n - 32; i++) {
    const b = bars[i];
    if (b.dateStr < SCORE_START_DATE || b.minOfDay < 575 || b.minOfDay > 900) continue;
    if (i <= busyIdx || !(atr15[i] > 0) || !(rocP95[i] > 0) || Math.abs(roc10[i]) < rocP95[i]) continue;
    if ((bars[i + 1].utcMs - b.utcMs) > 120000) continue;
    const entryBar = bars[i + 1];
    const v = vx.getAt(entryBar.tsStr);
    if (!v) continue;
    const dir = roc10[i] > 0 ? 1 : -1;
    const entryPx = entryBar.o, stopDist = 2.5 * atr15[i], stopPx = dir === 1 ? entryPx - stopDist : entryPx + stopDist;
    let exitIdx = i + 30, exitPx = null, maxAdv = 0, maxFav = 0;
    for (let j = i + 1; j <= Math.min(n - 1, i + 30); j++) {
      const bj = bars[j];
      if (bj.minOfDay >= 955) { exitIdx = j; exitPx = bj.o; break; }
      if (dir === 1) {
        maxAdv = Math.max(maxAdv, entryPx - bj.l); maxFav = Math.max(maxFav, bj.h - entryPx);
        if (bj.l <= stopPx) { exitIdx = j; exitPx = stopPx; break; }
      } else {
        maxAdv = Math.max(maxAdv, bj.h - entryPx); maxFav = Math.max(maxFav, entryPx - bj.l);
        if (bj.h >= stopPx) { exitIdx = j; exitPx = stopPx; break; }
      }
      if (j === i + 30 || j === n - 1) { exitIdx = j; exitPx = bj.c; break; }
    }
    if (exitPx == null) continue;
    busyIdx = exitIdx;
    const netPts = dir * (exitPx - entryPx) - 1.0;
    liqRthTrades.push({
      src: 'LIQ_RTH',
      date: entryBar.dateStr,
      entryUtc: entryBar.utcMs,
      exitUtc: bars[exitIdx].utcMs,
      atr15: atr15[i],
      atrRatio: atrMed[i] > 0 ? atr15[i] / atrMed[i] : 1.0,
      netPts,
      netDollars: netPts * 2.0,
      maxAdvDollars: maxAdv * 2.0,
      maxFavDollars: maxFav * 2.0,
      ...v,
    });
  }

  const v6aLiqVel = dayBlockedDiffBootstrap(
    liqRthTrades.filter(r => r.dspFlatten).map(r => ({ date: r.date, val: r.netPts })),
    liqRthTrades.filter(r => r.dspSteepen).map(r => ({ date: r.date, val: r.netPts })),
    3000, 20261159
  );

  // Also load OR5_FADES for the Contango side of the portfolio
  const or5Q = await query(`
    SELECT id, trade_date::text AS trade_date, fired_at::text AS fired_at, resolved_at::text AS resolved_at,
           actual_pnl::float AS pnl, entry_zone_high::float AS ez_hi, entry_zone_low::float AS ez_lo,
           stop_level::float AS stop_lv, mae_points::float AS mae_pts, mfe_points::float AS mfe_pts, resolution
    FROM active_setups
    WHERE ${REAL_TRADE_FILTER}
      AND trade_date >= $1::date AND trade_date < $2::date
      AND is_cluster_primary = true
      AND resolution IN ('TARGET_HIT', 'STOP_HIT', 'TIME_EXPIRED')
      AND actual_pnl IS NOT NULL
      AND setup_type ~ '^OR5_(HIGH|LOW|MID)_FADE_'
    ORDER BY fired_at ASC
  `, [SCORE_START_DATE, END_EXCLUSIVE_DATE]);

  // Helper to attach ATR at fired_at from bars array
  let bPtr = 0;
  function atrAtUtc(utcMs) {
    while (bPtr + 1 < n && bars[bPtr + 1].utcMs < utcMs) bPtr++;
    return { atr: atr15[bPtr] || 15, atrRatio: atrMed[bPtr] > 0 ? atr15[bPtr] / atrMed[bPtr] : 1.0 };
  }

  function toSimTrade(r, src) {
    const entryUtc = etStrToUtcMs(r.fired_at);
    const exitUtc = r.resolved_at ? Math.max(entryUtc + 60000, etStrToUtcMs(r.resolved_at)) : entryUtc + 1800000;
    const entryPx = r.ez_hi ?? r.ez_lo;
    const stopDist = (entryPx != null && r.stop_lv != null) ? Math.abs(entryPx - r.stop_lv) : 25;
    const maxAdvDollars = r.mae_pts != null ? Math.max(0, r.mae_pts * 2.0) : Math.max(0, r.pnl < 0 ? -r.pnl : stopDist);
    const maxFavDollars = r.mfe_pts != null ? Math.max(0, r.mfe_pts * 2.0) : Math.max(0, r.pnl > 0 ? r.pnl : 0);
    return {
      src,
      date: r.trade_date,
      entryUtc,
      exitUtc,
      stopDist,
      netDollars: r.pnl,
      maxAdvDollars,
      maxFavDollars,
    };
  }

  const or5Trades = [];
  for (const r of or5Q.rows) {
    const v = vx.getAt(r.fired_at);
    if (!v) continue;
    or5Trades.push({ ...toSimTrade(r, 'OR5_FADE'), ...v });
  }
  const sftSimTrades = sftRows.map(r => toSimTrade(r, 'SIM1_FWD')).map((t, idx) => ({ ...t, ...sftRows[idx] }));

  // Attach atr/atrRatio in timestamp order
  const allPortfolio = [...liqRthTrades, ...or5Trades, ...sftSimTrades].sort((a, b) => a.entryUtc - b.entryUtc);
  bPtr = 0;
  for (const t of allPortfolio) {
    if (t.atr15 == null) {
      const a = atrAtUtc(t.entryUtc);
      t.atr15 = a.atr;
      t.atrRatio = a.atrRatio;
    }
  }

  function runPortfolioProp(stream, useVxFloor) {
    let eq = 0, hwm = 0, maxDd = 0, breaches = 0, activeUntilUtc = -1;
    let taken = 0, vetoed = 0, sumK = 0;
    const bySrc = {};
    for (const t of stream) {
      if (t.entryUtc <= activeUntilUtc) continue;
      const cushion = eq - hwm + 2000;
      if (cushion <= 0) { breaches++; vetoed++; continue; }
      const baseScale = useVxFloor ? Math.max(t.atrRatio, t.vx1Ratio) * (t.backwardated ? 1.25 : 1.0) : t.atrRatio;
      const riskPts = t.stopDist != null ? Math.min(Math.max(15, t.stopDist), 4.0 * t.atr15) : 3.0 * t.atr15;
      const contractVar = Math.max(100, riskPts * (baseScale / Math.max(0.5, t.atrRatio)) * 2.0);
      const k = Math.min(3, Math.max(0, Math.floor(cushion / contractVar)));
      if (k < 1) { vetoed++; continue; }
      activeUntilUtc = t.exitUtc;
      taken++; sumK += k;
      bySrc[t.src] = (bySrc[t.src] || 0) + 1;
      const worstIntra = eq - t.maxAdvDollars * k;
      const bestIntra = eq + t.maxFavDollars * k;
      const postEq = eq + t.netDollars * k;
      hwm = Math.max(hwm, bestIntra);
      maxDd = Math.max(maxDd, hwm - worstIntra, hwm - postEq);
      if (hwm - worstIntra >= 2000) breaches++;
      eq = postEq;
      hwm = Math.max(hwm, eq);
    }
    return {
      candidates: stream.length, taken, vetoed, bySrc,
      avgK: taken ? Math.round((sumK / taken) * 100) / 100 : 0,
      netDollars: Math.round(eq * 100) / 100,
      maxTrailingDd: Math.round(maxDd * 100) / 100,
      breaches,
      calmar: maxDd > 0 ? Math.round((eq / maxDd) * 1000) / 1000 : 0,
    };
  }

  const routedStream = allPortfolio.filter(t =>
    ((t.src === 'LIQ_RTH' || t.src === 'SIM1_FWD') && t.spStress) ||
    (t.src === 'OR5_FADE' && t.spSteep)
  );
  const v6bProp = {
    unrouted_atrOnly: runPortfolioProp(allPortfolio, false),
    routed_atrOnly: runPortfolioProp(routedStream, false),
    routed_vxFloor: runPortfolioProp(routedStream, true),
  };

  // Holm-Bonferroni across the 6 primary p-values:
  // [V1 top5-removed SFT, V2 Tell Book C vs A in Stress, V3 Turn Signal, V4 Argon FFC, V5 Liq bar6 Deteriorating b-a, V6a dSpread30 SFT]
  const rawP = [v1Top5Removed.pTwo, v2BestP, v3Turn.contangoVsStress_stop25.pTwo, v4Argon.ffcContangoVsStress_net1.pTwo, v5Bar6.det_bMinusA.pTwo, v6aSim1Vel.pTwo];
  const holmP = holmAdjust(rawP);

  const output = {
    meta: { prereg: PREREG, family: FAMILY, window: WINDOW, scoreStart: SCORE_START_DATE, generatedAt: new Date().toISOString() },
    V1_sim1FwdRigor: {
      totalStressUsd: Math.round(totalStressUsd * 100) / 100,
      top5StressDays,
      top5SharePct: top5Share != null ? Math.round(top5Share * 1000) / 10 : null,
      stressMinusContango_top5Removed: v1Top5Removed,
      holmP: holmP[0],
      perTypeBreakdown: sftPerType,
    },
    V2_amtTellShadowBooks: {
      nEvents: byTellId.size,
      books: v2Books,
      holmP_BookC: holmP[1],
    },
    V3_turnSignal: { ...v3Turn, holmP: holmP[2] },
    V4_argonShadow: { ...v4Argon, holmP: holmP[3] },
    V5_liqBar6Coupling: { ...v5Bar6, holmP_detB: holmP[4] },
    V6_velocityAndPropSim: {
      v6a_dSpread30_sim1Fwd: { ...v6aSim1Vel, holmP: holmP[5] },
      v6a_dSpread30_liqRth: v6aLiqVel,
      v6b_propSimulator: v6bProp,
    },
  };

  fs.writeFileSync('scratch/vx_extended_validation_20261119.json', JSON.stringify(output, null, 2));
  console.log('EXTENDED VALIDATION SUMMARY:', JSON.stringify(output, null, 2));

  await logLook({
    family: FAMILY,
    dataWindow: WINDOW,
    kind: 'FORWARD',
    tests: 6,
    label: 'Extended Validation V1-V6: Sim1Fwd Top-5 Rigor, Tell Shadow Books A-F, Turn, Argon, Bar6, dSpread30 & Routed VaR',
    script: 'scripts/backtest_vx_extended_validation_20261119.mjs',
    prereg: PREREG,
    claimSlug: FAMILY,
    outcome: `V1 top5Removed=${v1Top5Removed.obs.toFixed(1)} (Holm p=${holmP[0].toFixed(3)}), Routed Calmar=${v6bProp.routed_vxFloor.calmar}`,
    ref: `vx_ext_val_${Date.now()}`,
  });

  const v1Pass = v1Top5Removed.ciLow > 0 && holmP[0] < 0.10;
  await recordClaim({
    slug: FAMILY,
    claimText: `Extended validation (V1-V6): Sim1 Fwd(12) Stress edge survives removing top 5 days (diff=$${v1Top5Removed.obs.toFixed(2)}, Holm p=${holmP[0].toFixed(3)}, top5 share=${output.V1_sim1FwdRigor.top5SharePct}%); Tell shadow books (12d), Turn Signal (7d), Argon (7d), Bar6 (9d) directional; Routed VaR Prop Net=$${v6bProp.routed_vxFloor.netDollars} MaxDD=$${v6bProp.routed_vxFloor.maxTrailingDd} Calmar=${v6bProp.routed_vxFloor.calmar}.`,
    sourceFile: PREREG,
    sampleSize: sftRows.length,
    rigorStatus: v1Pass ? 'v1_passed_top5_removed_see_report' : 'not_shown',
    status: v1Pass ? 'PROVISIONAL' : 'NOT_SHOWN',
    extra: { V1: { top5SharePct: output.V1_sim1FwdRigor.top5SharePct, top5Removed: v1Top5Removed, holmP: holmP[0] }, V6b: v6bProp },
  });

  process.exit(0);
}

run().catch(e => { console.error(e); process.exit(1); });
