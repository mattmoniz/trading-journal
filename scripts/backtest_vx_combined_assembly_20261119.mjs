import fs from 'fs';
import { query } from '../server/db.js';
import { REAL_TRADE_FILTER } from './backtest_setup_status.mjs';
import { SIM_FORWARD_TEST } from '../server/services/setupEligibility.js';
import { logLook } from './lib/look_ledger.mjs';
import { recordClaim } from './record_claim.mjs';

const SCOPE = 'docs/VX_COMBINED_ASSEMBLY_SCOPE_20261119.md';
const FAMILY = 'vx_combined_assembly_audit_20261119';
const WINDOW = '2026-07-15..2026-11-18';
const VX_CACHE_PATH = 'scratch/vx_1m_2026_forward.json';
const DEPTH_CACHE_PATH = 'scratch/depth_1m_rth_2026.json';
const NQ_START_DATE = '2026-07-01';
const EVAL_START_DATE = '2026-07-15';
const END_EXCLUSIVE_DATE = '2026-11-19';

function isUsDst2026(utcMs) { return utcMs >= Date.UTC(2026, 2, 8, 7, 0, 0) && utcMs < Date.UTC(2026, 10, 1, 6, 0, 0); }
function etStrToUtcMs(tsStr) {
  const s = String(tsStr).slice(0, 19);
  const y = Number(s.slice(0, 4)), m = Number(s.slice(5, 7)) - 1, d = Number(s.slice(8, 10));
  const hh = Number(s.slice(11, 13)), mm = Number(s.slice(14, 16)), ss = Number(s.slice(17, 19) || 0);
  const candEdt = Date.UTC(y, m, d, hh + 4, mm, ss);
  return isUsDst2026(candEdt) ? candEdt : Date.UTC(y, m, d, hh + 5, mm, ss);
}
function utcMsToEtParts(utcMs) {
  const offsetMs = (isUsDst2026(utcMs) ? -4 : -5) * 3600000;
  const d = new Date(utcMs + offsetMs);
  const dateStr = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}`;
  const hm = `${String(d.getUTCHours()).padStart(2, '0')}:${String(d.getUTCMinutes()).padStart(2, '0')}`;
  const minOfDay = d.getUTCHours() * 60 + d.getUTCMinutes();
  return { dateStr, hm, minOfDay, tsStr: `${dateStr} ${hm}:00` };
}
function quantileSorted(sortedArr, p) {
  if (!sortedArr.length) return null;
  return sortedArr[Math.min(sortedArr.length - 1, Math.max(0, Math.floor(p * (sortedArr.length - 1))))];
}

class VxCausalStore {
  constructor(cacheJson) {
    this.bars = (cacheJson.bars || []).map(b => ({ ...b, utcMs: etStrToUtcMs(b.ts) })).sort((a, b) => a.utcMs - b.utcMs);
    this.samplePts = [];
    let lastBucket = -1;
    const winVx1 = [], winSp = [];
    for (const b of this.bars) {
      const bucket = Math.floor(b.utcMs / 300000);
      if (bucket === lastBucket) continue;
      lastBucket = bucket;
      let vx1_med = null, vx1_p67 = null, sp_p33 = null, sp_p67 = null;
      if (winSp.length >= 60) {
        const s1 = [...winVx1].sort((a, c) => a - c), s2 = [...winSp].sort((a, c) => a - c);
        vx1_med = quantileSorted(s1, 0.50); vx1_p67 = quantileSorted(s1, 0.67);
        sp_p33 = quantileSorted(s2, 0.33); sp_p67 = quantileSorted(s2, 0.67);
      }
      this.samplePts.push({ utcMs: b.utcMs, vx1_med, vx1_p67, sp_p33, sp_p67 });
      winVx1.push(b.vx1); winSp.push(b.spread);
      if (winVx1.length > 5760) { winVx1.shift(); winSp.shift(); }
    }
  }
  _findLatestBefore(arr, targetUtcMs) {
    let lo = 0, hi = arr.length - 1, ans = -1;
    while (lo <= hi) { const mid = (lo + hi) >> 1; if (arr[mid].utcMs < targetUtcMs) { ans = mid; lo = mid + 1; } else hi = mid - 1; }
    return ans;
  }
  getDelayed(tsStr) {
    const floorMin = Math.floor(etStrToUtcMs(tsStr) / 60000) * 60000;
    const cutoff = floorMin - 15 * 60000;
    const idx = this._findLatestBefore(this.bars, cutoff);
    if (idx < 0) return null;
    const b = this.bars[idx];
    if ((cutoff - b.utcMs) > 120 * 60000) return null;
    const qIdx = this._findLatestBefore(this.samplePts, cutoff);
    const q = qIdx >= 0 ? this.samplePts[qIdx] : null;
    if (!q || q.sp_p33 == null || q.vx1_med == null) return null;
    return {
      vx1: b.vx1,
      spread: b.spread,
      vx1Ratio: q.vx1_med > 0 ? b.vx1 / q.vx1_med : 1.0,
      vx1High: b.vx1 >= q.vx1_p67,
      spStress: b.spread <= q.sp_p33,
      spSteep: b.spread >= q.sp_p67,
      backwardated: b.spread < 0,
    };
  }
}

async function run() {
  const vx = new VxCausalStore(JSON.parse(fs.readFileSync(VX_CACHE_PATH, 'utf8')));
  const depthMap = JSON.parse(fs.readFileSync(DEPTH_CACHE_PATH, 'utf8')).bars;

  const nqQ = await query(`
    SELECT ts::text AS ts_str, open::float AS o, high::float AS h, low::float AS l, close::float AS c,
           COALESCE(bid_volume, 0)::float AS bv, COALESCE(ask_volume, 0)::float AS av
    FROM price_bars_primary
    WHERE symbol = 'NQ' AND ts >= $1::timestamp AND ts < $2::timestamp
    ORDER BY ts ASC
  `, [NQ_START_DATE, END_EXCLUSIVE_DATE]);

  const bars = nqQ.rows.map(r => {
    const tsStr = r.ts_str.slice(0, 19);
    const utcMs = etStrToUtcMs(tsStr);
    const { dateStr, minOfDay } = utcMsToEtParts(utcMs);
    const dArr = depthMap[tsStr] || null;
    return {
      tsStr, utcMs, dateStr, minOfDay, o: r.o, h: r.h, l: r.l, c: r.c, vol: r.bv + r.av,
      b10: dArr ? dArr[0] : null, a10: dArr ? dArr[1] : null,
      d10: dArr ? (dArr[0] + dArr[1]) : null,
      d40: dArr ? (dArr[2] + dArr[3]) : null,
    };
  });
  const n = bars.length;
  const barIdxByTs = new Map(bars.map((b, i) => [b.tsStr, i]));

  const atr15 = new Float64Array(n), atrMed = new Float64Array(n), roc10 = new Float64Array(n), rocP95 = new Float64Array(n);
  const d40Med = new Float64Array(n), d10Med = new Float64Array(n);
  let atrSum = 0;
  const absRocWin = [], atrWin = [], d40Win = [], d10Win = [];

  for (let i = 0; i < n; i++) {
    const prevC = i > 0 ? bars[i - 1].c : bars[i].o;
    atrSum += Math.max(bars[i].h - bars[i].l, Math.abs(bars[i].h - prevC), Math.abs(bars[i].l - prevC));
    if (i >= 16) {
      const pPrevC = bars[i - 16].c;
      atrSum -= Math.max(bars[i - 15].h - bars[i - 15].l, Math.abs(bars[i - 15].h - pPrevC), Math.abs(bars[i - 15].l - pPrevC));
    }
    atr15[i] = i >= 15 ? atrSum / 15 : 0;
    roc10[i] = (i >= 10 && (bars[i].utcMs - bars[i - 10].utcMs) <= 25 * 60000) ? (bars[i].c - bars[i - 10].c) : 0;

    if (i % 5 === 0) {
      if (absRocWin.length >= 60) rocP95[i] = quantileSorted([...absRocWin].sort((a, b) => a - b), 0.95);
      if (atrWin.length >= 60) atrMed[i] = quantileSorted([...atrWin].sort((a, b) => a - b), 0.50);
      if (d40Win.length >= 60) d40Med[i] = quantileSorted([...d40Win].sort((a, b) => a - b), 0.50);
      if (d10Win.length >= 60) d10Med[i] = quantileSorted([...d10Win].sort((a, b) => a - b), 0.50);
      if (atr15[i] > 0) {
        absRocWin.push(Math.abs(roc10[i])); if (absRocWin.length > 2760) absRocWin.shift();
        atrWin.push(atr15[i]); if (atrWin.length > 2760) atrWin.shift();
      }
      if (bars[i].d40 != null) {
        d40Win.push(bars[i].d40); if (d40Win.length > 500) d40Win.shift();
        d10Win.push(bars[i].d10); if (d10Win.length > 500) d10Win.shift();
      }
    } else if (i > 0) {
      rocP95[i] = rocP95[i - 1]; atrMed[i] = atrMed[i - 1]; d40Med[i] = d40Med[i - 1]; d10Med[i] = d10Med[i - 1];
    }
  }

  let bPtr = 0;
  function atrAtUtc(utcMs) {
    while (bPtr + 1 < n && bars[bPtr + 1].utcMs < utcMs) bPtr++;
    return { atr: atr15[bPtr] || 15, atrRatio: atrMed[bPtr] > 0 ? atr15[bPtr] / atrMed[bPtr] : 1.0 };
  }
  function icebergScoreAt(idx, dir) {
    if (idx < 6 || !(atr15[idx] > 0) || !(d10Med[idx] > 0)) return null;
    let sumVol = 0, sumD10 = 0, cntD = 0;
    for (let k = idx - 5; k < idx; k++) {
      sumVol += bars[k].vol;
      const sideD = dir === 1 ? bars[k].b10 : bars[k].a10;
      if (sideD != null) { sumD10 += sideD; cntD++; }
    }
    if (cntD === 0 || sumVol <= 0) return null;
    const move5m = Math.abs(bars[idx - 1].c - bars[idx - 5].o);
    const medSide = d10Med[idx] / 2.0;
    return medSide > 0 ? (sumVol / (move5m + 0.25 * atr15[idx])) * ((sumD10 / cntD) / medSide) : null;
  }

  // 1) Load active_setups candidates: Sim1 Fwd (12), FAILED_SWEEP_REVERSAL, OR5_FADES, OR30_HIGH_FADE
  const sftTypes = [...SIM_FORWARD_TEST.keys()];
  const setupsQ = await query(`
    SELECT id, trade_date::text AS trade_date, fired_at::text AS fired_at, resolved_at::text AS resolved_at,
           setup_type, actual_pnl::float AS pnl, entry_zone_high::float AS ez_hi, entry_zone_low::float AS ez_lo,
           stop_level::float AS stop_lv, mae_points::float AS mae_pts, mfe_points::float AS mfe_pts
    FROM active_setups
    WHERE ${REAL_TRADE_FILTER}
      AND trade_date >= $1::date AND trade_date < $2::date
      AND is_cluster_primary = true
      AND resolution IN ('TARGET_HIT', 'STOP_HIT', 'TIME_EXPIRED')
      AND actual_pnl IS NOT NULL
      AND (
        setup_type = ANY($3::text[])
        OR setup_type ~ '^FAILED_SWEEP_REVERSAL_'
        OR setup_type ~ '^OR5_(HIGH|LOW|MID)_FADE_'
        OR setup_type ~ '^OR30_HIGH_FADE_'
      )
    ORDER BY fired_at ASC
  `, [EVAL_START_DATE, END_EXCLUSIVE_DATE, sftTypes]);

  const absWin = [];
  const pool = [];
  for (const r of setupsQ.rows) {
    const v = vx.getDelayed(r.fired_at);
    if (!v) continue;
    const entryUtc = etStrToUtcMs(r.fired_at);
    const exitUtc = r.resolved_at ? Math.max(entryUtc + 60000, etStrToUtcMs(r.resolved_at)) : entryUtc + 1800000;
    const entryPx = r.ez_hi ?? r.ez_lo;
    const stopDist = (entryPx != null && r.stop_lv != null) ? Math.abs(entryPx - r.stop_lv) : 25;
    const maxAdvDollars = r.mae_pts != null ? Math.max(0, r.mae_pts * 2.0) : Math.max(0, r.pnl < 0 ? -r.pnl : stopDist * 2.0);
    const maxFavDollars = r.mfe_pts != null ? Math.max(0, r.mfe_pts * 2.0) : Math.max(0, r.pnl > 0 ? r.pnl : 0);

    let fam = 'SIM1_FWD';
    if (r.setup_type.startsWith('FAILED_SWEEP_REVERSAL_')) fam = 'FAILED_SWEEP';
    else if (/^OR5_(HIGH|LOW|MID)_FADE_/.test(r.setup_type)) fam = 'OR5_FADE';
    else if (r.setup_type.startsWith('OR30_HIGH_FADE_')) fam = 'OR30_HIGH_FADE';

    // Depth check for OR5_FADE
    let weakIceberg = false;
    if (fam === 'OR5_FADE') {
      const bIdx = barIdxByTs.get(r.fired_at.slice(0, 16) + ':00');
      if (bIdx != null) {
        const sc = icebergScoreAt(bIdx, r.setup_type.includes('_LONG') ? 1 : -1);
        if (sc != null) {
          if (absWin.length >= 20) {
            const s = [...absWin].sort((a, b) => a - b);
            weakIceberg = sc <= quantileSorted(s, 0.33);
          }
          absWin.push(sc); if (absWin.length > 200) absWin.shift();
        }
      }
    }

    pool.push({
      fam, date: r.trade_date, entryUtc, exitUtc, stopDist,
      netDollars: r.pnl, maxAdvDollars, maxFavDollars, weakIceberg, thickBook: false, ...v,
    });
  }

  // 2) Add Liq Pull RTH replay
  let busyIdx = -1;
  const d40PreWin = [];
  for (let i = 20; i < n - 32; i++) {
    const b = bars[i];
    if (b.dateStr < EVAL_START_DATE || b.minOfDay < 575 || b.minOfDay > 900) continue;
    if (i <= busyIdx || !(atr15[i] > 0) || !(rocP95[i] > 0) || Math.abs(roc10[i]) < rocP95[i]) continue;
    if ((bars[i + 1].utcMs - b.utcMs) > 120000) continue;
    const entryBar = bars[i + 1];
    const v = vx.getDelayed(entryBar.tsStr);
    if (!v) continue;
    const dir = roc10[i] > 0 ? 1 : -1;
    const entryPx = entryBar.o, stopDist = 2.5 * atr15[i], stopPx = dir === 1 ? entryPx - stopDist : entryPx + stopDist;
    let exitIdx = i + 30, exitPx = null, maxAdv = 0, maxFav = 0;
    for (let j = i + 1; j <= Math.min(n - 1, i + 30); j++) {
      const bj = bars[j];
      if (bj.minOfDay >= 955) { exitIdx = j; exitPx = bj.o; break; }
      if (dir === 1) { maxAdv = Math.max(maxAdv, entryPx - bj.l); maxFav = Math.max(maxFav, bj.h - entryPx); if (bj.l <= stopPx) { exitIdx = j; exitPx = stopPx; break; } }
      else { maxAdv = Math.max(maxAdv, bj.h - entryPx); maxFav = Math.max(maxFav, entryPx - bj.l); if (bj.h >= stopPx) { exitIdx = j; exitPx = stopPx; break; } }
      if (j === i + 30 || j === n - 1) { exitIdx = j; exitPx = bj.c; break; }
    }
    if (exitPx == null) continue;
    busyIdx = exitIdx;
    let thickBook = false;
    const d40Rat = (b.d40 != null && d40Med[i] > 0) ? (b.d40 / d40Med[i]) : null;
    if (d40Rat != null) {
      if (d40PreWin.length >= 25) thickBook = d40Rat >= quantileSorted([...d40PreWin].sort((a, c) => a - c), 0.67);
      d40PreWin.push(d40Rat); if (d40PreWin.length > 250) d40PreWin.shift();
    }
    pool.push({
      fam: 'LIQ_RTH', date: entryBar.dateStr, entryUtc: entryBar.utcMs, exitUtc: bars[exitIdx].utcMs,
      stopDist, netDollars: (dir * (exitPx - entryPx) - 1.0) * 2.0,
      maxAdvDollars: maxAdv * 2.0, maxFavDollars: maxFav * 2.0,
      weakIceberg: false, thickBook, ...v,
    });
  }

  pool.sort((a, b) => a.entryUtc - b.entryUtc);
  bPtr = 0;
  for (const t of pool) { const a = atrAtUtc(t.entryUtc); t.atr15 = a.atr; t.atrRatio = a.atrRatio; }

  // 3) Load real AMT Tell + Shadow Book C (2026-10-28..2026-11-18 overlap window)
  const tellQ = await query(`
    SELECT t.id, t.trade_date::text AS trade_date, COALESCE(t.entry_at, t.fired_at)::text AS entry_at,
           t.exit_bar_start::text AS exit_at, t.net_dollars::float AS tell_net, t.risk_points::float AS risk_pts,
           c.net_dollars::float AS bookc_net, c.followed_a AS c_followed_a
    FROM amt_tell_trades t
    LEFT JOIN tell_shadow_trades c ON c.tell_trade_id = t.id AND c.book = 'C' AND c.status = 'CLOSED'
    WHERE t.book = 'V1' AND t.bar_rule = 'split' AND t.status = 'CLOSED'
      AND t.trade_date >= '2026-10-28' AND t.trade_date < $1::date AND t.net_dollars IS NOT NULL
    ORDER BY t.entry_at ASC
  `, [END_EXCLUSIVE_DATE]);

  const tellPool = [];
  const tellDaySeen = new Map();
  bPtr = 0;
  for (const r of tellQ.rows) {
    const v = vx.getDelayed(r.entry_at);
    if (!v) continue;
    const cnt = tellDaySeen.get(r.trade_date) || 0;
    tellDaySeen.set(r.trade_date, cnt + 1);
    const entryUtc = etStrToUtcMs(r.entry_at);
    const exitUtc = r.exit_at ? Math.max(entryUtc + 60000, etStrToUtcMs(r.exit_at)) : entryUtc + 1800000;
    const a = atrAtUtc(entryUtc);
    const useBookC = v.spStress && r.bookc_net != null;
    const fullStackNet = useBookC ? r.bookc_net : r.tell_net;
    const blockedT2 = cnt > 0 && v.spStress && v.vx1High && !useBookC;
    tellPool.push({
      fam: 'AMT_TELL', date: r.trade_date, entryUtc, exitUtc, stopDist: r.risk_pts || 30,
      netDollars: r.tell_net,
      fullStackNet,
      blockedT2,
      maxAdvDollars: Math.max(0, r.tell_net < 0 ? -r.tell_net : (r.risk_pts || 30) * 2.0),
      maxFavDollars: Math.max(0, r.tell_net > 0 ? r.tell_net : 0),
      weakIceberg: false, thickBook: false, atr15: a.atr, atrRatio: a.atrRatio, ...v,
    });
  }

  function sim1Mnq(stream, useVarVeto, useFullNetField = false) {
    let eq = 0, hwm = 0, maxDd = 0, breaches = 0, activeUntil = -1;
    let taken = 0, wins = 0, vetoed = 0;
    const byFam = {};
    for (const t of stream) {
      if (t.entryUtc <= activeUntil) continue;
      if (useVarVeto) {
        const cushion = eq - hwm + 2000;
        const scale = Math.max(t.atrRatio, t.vx1Ratio) * (t.backwardated ? 1.25 : 1.0);
        const riskPts = Math.min(Math.max(15, t.stopDist), 4.0 * t.atr15);
        const contractVar = Math.max(100, riskPts * (scale / Math.max(0.5, t.atrRatio)) * 2.0);
        if (cushion < contractVar) { vetoed++; continue; }
      }
      const pnl = useFullNetField && t.fullStackNet != null ? t.fullStackNet : t.netDollars;
      activeUntil = t.exitUtc;
      taken++;
      if (pnl >= 0) wins++;
      byFam[t.fam] = (byFam[t.fam] || 0) + 1;
      const adv = useFullNetField && t.fullStackNet != null ? Math.max(0, pnl < 0 ? -pnl : t.stopDist * 2.0) : t.maxAdvDollars;
      const fav = useFullNetField && t.fullStackNet != null ? Math.max(0, pnl > 0 ? pnl : 0) : t.maxFavDollars;
      const worstIntra = eq - adv, bestIntra = eq + fav, postEq = eq + pnl;
      hwm = Math.max(hwm, bestIntra);
      maxDd = Math.max(maxDd, hwm - worstIntra, hwm - postEq);
      if (hwm - worstIntra >= 2000) breaches++;
      eq = postEq;
      hwm = Math.max(hwm, eq);
    }
    return {
      candidates: stream.length, taken, vetoed, byFam,
      winRatePct: taken ? Math.round((wins / taken) * 1000) / 10 : 0,
      evPerTrade: taken ? Math.round((eq / taken) * 100) / 100 : 0,
      netDollars: Math.round(eq * 100) / 100,
      maxTrailingDd: Math.round(maxDd * 100) / 100,
      breaches,
      calmar: maxDd > 0 ? Math.round((eq / maxDd) * 1000) / 1000 : 0,
    };
  }

  const isStressFam = (f) => f === 'SIM1_FWD' || f === 'LIQ_RTH' || f === 'FAILED_SWEEP';
  const isContFam = (f) => f === 'OR5_FADE' || f === 'OR30_HIGH_FADE';

  const arm1Pool = pool.filter(t => (isStressFam(t.fam) && t.spStress) || (isContFam(t.fam) && t.spSteep));
  const arm2Pool = arm1Pool.filter(t => !(t.fam === 'LIQ_RTH' && t.thickBook) && !(t.fam === 'OR5_FADE' && t.weakIceberg));

  // Overlap sub-window (Oct 28 - Nov 18) including AMT Tell
  const octPool0 = [...pool.filter(t => t.date >= '2026-10-28'), ...tellPool].sort((a, b) => a.entryUtc - b.entryUtc);
  const octPool1 = octPool0.filter(t =>
    (isStressFam(t.fam) && t.spStress) ||
    (isContFam(t.fam) && t.spSteep) ||
    (t.fam === 'AMT_TELL' && t.spSteep)
  );
  const octPool2 = octPool0.filter(t =>
    ((isStressFam(t.fam) && t.spStress) && !(t.fam === 'LIQ_RTH' && t.thickBook)) ||
    ((isContFam(t.fam) && t.spSteep) && !(t.fam === 'OR5_FADE' && t.weakIceberg)) ||
    (t.fam === 'AMT_TELL' && !t.blockedT2)
  );

  const output = {
    meta: { scope: SCOPE, family: FAMILY, window: WINDOW, note: 'IN-WINDOW ASSEMBLY AUDIT (NOT OOS)', generatedAt: new Date().toISOString() },
    fullWindow_Jul15_Nov18_1MNQ: {
      arm0_unrouted: sim1Mnq(pool, false),
      arm1_vxRouted: sim1Mnq(arm1Pool, false),
      arm2_fullStack_depthAndVar: sim1Mnq(arm2Pool, true),
    },
    overlapWindow_Oct28_Nov18_withAmtTell_1MNQ: {
      arm0_unrouted: sim1Mnq(octPool0, false),
      arm1_vxRouted: sim1Mnq(octPool1, false),
      arm2_fullStack_withBookCAndDepth: sim1Mnq(octPool2, true, true),
    },
  };

  fs.writeFileSync('scratch/vx_combined_assembly_20261119.json', JSON.stringify(output, null, 2));
  console.log('COMBINED ASSEMBLY (1 MNQ):', JSON.stringify(output, null, 2));

  await logLook({
    family: FAMILY, dataWindow: WINDOW, kind: 'FORWARD', tests: 1,
    label: 'In-Window Combined Assembly Check (1 MNQ: Unrouted vs VX-Routed vs Full Stack + Book C + Depth + VaR)',
    script: 'scripts/backtest_vx_combined_assembly_20261119.mjs',
    prereg: SCOPE, claimSlug: FAMILY,
    outcome: `Arm0=$${output.fullWindow_Jul15_Nov18_1MNQ.arm0_unrouted.netDollars} -> Arm2=$${output.fullWindow_Jul15_Nov18_1MNQ.arm2_fullStack_depthAndVar.netDollars}`,
    ref: `vx_assembly_${Date.now()}`,
  });

  await recordClaim({
    slug: FAMILY,
    claimText: `IN-WINDOW ASSEMBLY CHECK ONLY (non-OOS, 1 MNQ, 2026-07-15..11-18): Arm0 Unrouted Net=$${output.fullWindow_Jul15_Nov18_1MNQ.arm0_unrouted.netDollars} (DD $${output.fullWindow_Jul15_Nov18_1MNQ.arm0_unrouted.maxTrailingDd}) -> Arm1 VX-Routed Net=$${output.fullWindow_Jul15_Nov18_1MNQ.arm1_vxRouted.netDollars} (DD $${output.fullWindow_Jul15_Nov18_1MNQ.arm1_vxRouted.maxTrailingDd}) -> Arm2 Full Stack=$${output.fullWindow_Jul15_Nov18_1MNQ.arm2_fullStack_depthAndVar.netDollars} (DD $${output.fullWindow_Jul15_Nov18_1MNQ.arm2_fullStack_depthAndVar.maxTrailingDd}).`,
    sourceFile: SCOPE,
    sampleSize: output.fullWindow_Jul15_Nov18_1MNQ.arm2_fullStack_depthAndVar.taken,
    rigorStatus: 'in_window_assembly_audit_non_oos',
    status: 'PROVISIONAL',
    extra: output,
  });

  process.exit(0);
}
run().catch(e => { console.error(e); process.exit(1); });
