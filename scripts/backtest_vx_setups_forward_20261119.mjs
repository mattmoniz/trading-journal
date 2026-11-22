import fs from 'fs';
import { query } from '../server/db.js';
import { REAL_TRADE_FILTER } from './backtest_setup_status.mjs';
import { SIM_FORWARD_TEST } from '../server/services/setupEligibility.js';
import { setupKind, getBetClass } from '../server/config/setupTypes.js';
import { logLook } from './lib/look_ledger.mjs';
import { recordClaim } from './record_claim.mjs';

const PREREG = 'docs/VX_SETUPS_FORWARD_PREREG_20261119.md';
const FAMILY = 'vx_setups_delayed_forward_20261119';
const WINDOW = '2026-06-15..2026-11-18';
const VX_CACHE_PATH = 'scratch/vx_1m_2026_forward.json';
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
  const pTwo = Math.min(1, 2 * Math.min(pPos, pNeg));
  return { mA, mB, obs, ciLow, ciHigh, pTwo, nA: groupA.length, nB: groupB.length, days: days.length };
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
    let lastBucket = -1;
    const winVx1 = [], winSp = [];
    const MAX_WIN = 5760;
    for (const b of this.bars) {
      const bucket = Math.floor(b.utcMs / 300000);
      if (bucket === lastBucket) continue;
      lastBucket = bucket;
      let vx1_p33 = null, vx1_p67 = null, sp_p33 = null, sp_p67 = null;
      if (winVx1.length >= 60) {
        const s1 = [...winVx1].sort((a, b) => a - b);
        const s2 = [...winSp].sort((a, b) => a - b);
        vx1_p33 = quantileSorted(s1, 0.33);
        vx1_p67 = quantileSorted(s1, 0.67);
        sp_p33 = quantileSorted(s2, 0.33);
        sp_p67 = quantileSorted(s2, 0.67);
      }
      this.samplePts.push({ utcMs: b.utcMs, vx1_p33, vx1_p67, sp_p33, sp_p67 });
      winVx1.push(b.vx1);
      winSp.push(b.spread);
      if (winVx1.length > MAX_WIN) { winVx1.shift(); winSp.shift(); }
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
    return {
      vx1: b.vx1,
      spread: b.spread,
      spStress: b.spread <= q.sp_p33,
      spSteep: b.spread >= q.sp_p67,
      vx1High: b.vx1 >= q.vx1_p67,
      vx1Low: b.vx1 <= q.vx1_p33,
    };
  }
}

function evalSubset(rows, mode = 'spread', seed = 20261119) {
  const grpA = rows.filter(r => mode === 'spread' ? r.spSteep : r.vx1Low).map(r => ({ date: r.date, val: r.pnl }));
  const grpB = rows.filter(r => mode === 'spread' ? r.spStress : r.vx1High).map(r => ({ date: r.date, val: r.pnl }));
  const res = dayBlockedDiffBootstrap(grpA, grpB, 3000, seed);

  // Halves stability check
  const days = [...new Set(rows.map(r => r.date))].sort();
  const midDay = days[Math.floor(days.length / 2)] || '';
  const h1 = rows.filter(r => r.date < midDay);
  const h2 = rows.filter(r => r.date >= midDay);
  const h1Diff = mean(h1.filter(r => mode === 'spread' ? r.spSteep : r.vx1Low).map(r => r.pnl)) -
                 mean(h1.filter(r => mode === 'spread' ? r.spStress : r.vx1High).map(r => r.pnl));
  const h2Diff = mean(h2.filter(r => mode === 'spread' ? r.spSteep : r.vx1Low).map(r => r.pnl)) -
                 mean(h2.filter(r => mode === 'spread' ? r.spStress : r.vx1High).map(r => r.pnl));
  return { totalN: rows.length, totalDays: days.length, ...res, h1Diff, h2Diff, stableSign: (h1Diff * h2Diff > 0) };
}

async function run() {
  const vx = new VxCausalStore(JSON.parse(fs.readFileSync(VX_CACHE_PATH, 'utf8')));
  const { rows } = await query(`
    SELECT id, trade_date::text AS trade_date, fired_at::text AS fired_at, setup_type,
           is_rth, actual_pnl::float AS pnl, bet_class
    FROM active_setups
    WHERE ${REAL_TRADE_FILTER}
      AND trade_date >= $1::date AND trade_date < $2::date
      AND is_cluster_primary = true
      AND resolution IN ('TARGET_HIT', 'STOP_HIT', 'TIME_EXPIRED')
      AND actual_pnl IS NOT NULL
    ORDER BY fired_at ASC
  `, [SCORE_START_DATE, END_EXCLUSIVE_DATE]);

  const enriched = [];
  for (const r of rows) {
    const v = vx.getAt(r.fired_at);
    if (!v) continue;
    enriched.push({
      id: r.id,
      date: r.trade_date,
      setup_type: r.setup_type,
      kind: setupKind(r.setup_type),
      bet_class: getBetClass(r.setup_type),
      is_rth: r.is_rth,
      is_sft: SIM_FORWARD_TEST.has(r.setup_type),
      pnl: r.pnl,
      ...v,
    });
  }

  const sftRows = enriched.filter(r => r.is_sft);
  const levelRthRows = enriched.filter(r => r.kind === 'LEVEL' && r.is_rth);
  const gbxLevelRows = enriched.filter(r => r.bet_class === 'GLOBEX_LEVEL');
  const mmRows = enriched.filter(r => r.kind === 'MARKET_MECHANICS' && !r.setup_type.startsWith('AMT_TELL_') && !r.setup_type.startsWith('VACUUM_EXP_'));
  const structRows = enriched.filter(r => r.kind === 'STRUCTURE');

  const s1 = evalSubset(sftRows, 'spread', 20261131);
  const s2 = evalSubset(levelRthRows, 'spread', 20261132);
  const s3 = evalSubset(gbxLevelRows, 'spread', 20261133);
  const s4 = evalSubset(mmRows, 'spread', 20261134);
  const s5 = evalSubset(structRows, 'spread', 20261135);
  const s6 = evalSubset(enriched, 'vx1', 20261136);

  const holmP = holmAdjust([s1.pTwo, s2.pTwo, s3.pTwo, s4.pTwo, s5.pTwo, s6.pTwo]);

  // Exploratory subgroup breakdown for major families (N >= 40, days >= 15)
  const familyBuckets = [
    ['STOP_SWEEP_*', r => r.setup_type.startsWith('STOP_SWEEP_')],
    ['FAILED_SWEEP_REVERSAL_*', r => r.setup_type.startsWith('FAILED_SWEEP_REVERSAL_')],
    ['STACK_VOL_BREAK_LIVE_*', r => r.setup_type.startsWith('STACK_VOL_BREAK_LIVE_')],
    ['POC_ROTATION_JOIN_*', r => r.setup_type.startsWith('POC_ROTATION_JOIN_')],
    ['GLOBEX_VWAP_FADE_*', r => r.setup_type.startsWith('GLOBEX_VWAP_FADE_')],
    ['GLOBEX_VWAP_MAGNET_*', r => r.setup_type.startsWith('GLOBEX_VWAP_MAGNET_')],
    ['PD_VAL/VAH/POC_FADE', r => /^PD_(VAL|VAH|POC)_FADE_/.test(r.setup_type)],
    ['IB_HIGH/LOW/MID_FADE', r => /^IB_(HIGH|LOW|MID_SCALP)_FADE_/.test(r.setup_type)],
    ['OR5_FADES', r => /^OR5_(HIGH|LOW|MID)_FADE_/.test(r.setup_type)],
    ['RTH_FLUSH_*', r => r.setup_type.startsWith('RTH_FLUSH_')],
  ];
  const subgroups = {};
  for (const [name, pred] of familyBuckets) {
    const sub = enriched.filter(pred);
    const dCnt = new Set(sub.map(r => r.date)).size;
    if (sub.length >= 40 && dCnt >= 15) {
      subgroups[name] = {
        spread: evalSubset(sub, 'spread', 20261140),
        vx1: evalSubset(sub, 'vx1', 20261141),
      };
    }
  }

  const out = {
    meta: { prereg: PREREG, family: FAMILY, window: WINDOW, scoreStart: SCORE_START_DATE, enrichedN: enriched.length },
    countedTests: {
      S1_sim1Fwd12_spread: { ...s1, holmP: holmP[0] },
      S2_levelRth_spread: { ...s2, holmP: holmP[1] },
      S3_globexLevel_spread: { ...s3, holmP: holmP[2] },
      S4_mktMechExTellVac_spread: { ...s4, holmP: holmP[3] },
      S5_structure_spread: { ...s5, holmP: holmP[4] },
      S6_allPrimary_vx1Level: { ...s6, holmP: holmP[5] },
    },
    exploratorySubgroups: subgroups,
  };

  fs.writeFileSync('scratch/vx_setups_forward_20261119.json', JSON.stringify(out, null, 2));
  console.log('SETUPS RESULT:', JSON.stringify(out, null, 2));

  await logLook({
    family: FAMILY,
    dataWindow: WINDOW,
    kind: 'FORWARD',
    tests: 6,
    label: 'Delayed 15m VX1 + VX2-VX1 Term Structure Across All Primary Setup Families',
    script: 'scripts/backtest_vx_setups_forward_20261119.mjs',
    prereg: PREREG,
    claimSlug: FAMILY,
    outcome: `N=${enriched.length}; S1..S6 minHolmP=${Math.min(...holmP).toFixed(3)}`,
    ref: `vx_setups_forward_${Date.now()}`,
  });

  const anyPassed = Object.values(out.countedTests).some(t => t.holmP < 0.10 && t.totalDays >= 10 && t.stableSign);
  await recordClaim({
    slug: FAMILY,
    claimText: `2026 forward test (15m delayed VX1 + VX2-VX1 term structure) across ${enriched.length} cluster-primary setups (S1-S6): S1 Sim1Fwd=$${s1.obs.toFixed(2)} (Holm=${holmP[0].toFixed(3)}), S2 LevelRTH=$${s2.obs.toFixed(2)} (Holm=${holmP[1].toFixed(3)}), S3 GBXLevel=$${s3.obs.toFixed(2)} (Holm=${holmP[2].toFixed(3)}), S4 MktMech=$${s4.obs.toFixed(2)} (Holm=${holmP[3].toFixed(3)}), S5 Struct=$${s5.obs.toFixed(2)} (Holm=${holmP[4].toFixed(3)}), S6 VX1=$${s6.obs.toFixed(2)} (Holm=${holmP[5].toFixed(3)}).`,
    sourceFile: PREREG,
    sampleSize: enriched.length,
    rigorStatus: anyPassed ? 'partial_pass_see_report' : 'not_shown',
    status: anyPassed ? 'PROVISIONAL' : 'NOT_SHOWN',
    extra: out.countedTests,
  });

  process.exit(0);
}

run().catch(e => { console.error(e); process.exit(1); });
