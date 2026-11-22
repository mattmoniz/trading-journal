import fs from 'fs';
import { query } from '../server/db.js';
import { hashSeed, mulberry32 } from '../server/services/rigorDiagnostics.js';
import { logLook } from './lib/look_ledger.mjs';
import { recordClaim } from './record_claim.mjs';

const PREREG = 'docs/SETUP_FREE_PIVOT_PREREG_20261119.md';
const FAMILY = 'setup_free_pivot_detection_20261119';
const WINDOW = '2026-07-15..2026-11-18';
const NQ_START = '2026-07-01';
const EVAL_START = '2026-07-15';
const H2_START = '2026-09-15';
const END_EXCL = '2026-11-19';
const BOOT_ITERS = 3000;

class RollingWin {
  constructor(maxLen) { this.maxLen = maxLen; this.q = []; this.s = []; }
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
  pct(p) { return this.s.length ? this.s[Math.min(this.s.length - 1, Math.max(0, Math.floor(p * (this.s.length - 1))))] : null; }
}

function isUsDst2026(utcMs) { return utcMs >= Date.UTC(2026, 2, 8, 7, 0, 0) && utcMs < Date.UTC(2026, 10, 1, 6, 0, 0); }
function etStrToUtcMs(tsStr) {
  const s = String(tsStr).slice(0, 19);
  const y = +s.slice(0, 4), m = +s.slice(5, 7) - 1, d = +s.slice(8, 10);
  const hh = +s.slice(11, 13), mm = +s.slice(14, 16), ss = +(s.slice(17, 19) || 0);
  const c = Date.UTC(y, m, d, hh + 4, mm, ss);
  return isUsDst2026(c) ? c : Date.UTC(y, m, d, hh + 5, mm, ss);
}
function utcMsToEtParts(utcMs) {
  const off = (isUsDst2026(utcMs) ? -4 : -5) * 3600000;
  const d = new Date(utcMs + off);
  const ds = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}`;
  const hm = `${String(d.getUTCHours()).padStart(2, '0')}:${String(d.getUTCMinutes()).padStart(2, '0')}`;
  return { dateStr: ds, minOfDay: d.getUTCHours() * 60 + d.getUTCMinutes(), tsStr: `${ds} ${hm}:00` };
}
function findB(arr, kFn, t) {
  let lo = 0, hi = arr.length - 1, ans = -1;
  while (lo <= hi) { const m = (lo + hi) >> 1; if (kFn(arr[m]) < t) { ans = m; lo = m + 1; } else hi = m - 1; }
  return ans;
}
function dayBlockedDiff(arr, seedStr) {
  // arr: [{ date, val, ctrl }]
  const byDay = new Map();
  for (const x of arr) {
    const l = byDay.get(x.date) || { v: [], c: [] };
    l.v.push(x.val); l.c.push(x.ctrl);
    byDay.set(x.date, l);
  }
  const days = [...byDay.keys()].sort();
  const n = arr.length;
  const meanVal = n ? arr.reduce((s, x) => s + x.val, 0) / n : 0;
  const meanCtrl = n ? arr.reduce((s, x) => s + x.ctrl, 0) / n : 0;
  const obsDiff = meanVal - meanCtrl;
  if (n < 15 || days.length < 10) return { n, days: days.length, meanVal: +meanVal.toFixed(2), meanCtrl: +meanCtrl.toFixed(2), diff: +obsDiff.toFixed(2), lo: null, hi: null, rawP: 1 };
  const rng = mulberry32(hashSeed(seedStr));
  const dist = [];
  for (let it = 0; it < BOOT_ITERS; it++) {
    let sD = 0, cnt = 0;
    for (let k = 0; k < days.length; k++) {
      const o = byDay.get(days[Math.floor(rng() * days.length)]);
      for (let j = 0; j < o.v.length; j++) { sD += o.v[j] - o.c[j]; cnt++; }
    }
    if (cnt) dist.push(sD / cnt);
  }
  dist.sort((a, b) => a - b);
  const lo = dist[Math.floor(0.025 * dist.length)], hi = dist[Math.floor(0.975 * dist.length)];
  const pos = dist.filter(x => x >= 0).length / dist.length;
  const neg = dist.filter(x => x <= 0).length / dist.length;
  return { n, days: days.length, meanVal: +meanVal.toFixed(2), meanCtrl: +meanCtrl.toFixed(2), diff: +obsDiff.toFixed(2), lo: +lo.toFixed(2), hi: +hi.toFixed(2), rawP: +Math.min(1, 2 * Math.min(pos, neg)).toFixed(4) };
}
function holmAdjust(ps) {
  const m = ps.length, idx = ps.map((p, i) => ({ p, i })).sort((a, b) => a.p - b.p), out = new Array(m);
  let prev = 0;
  for (let k = 0; k < m; k++) { prev = Math.min(1, Math.max(prev, (m - k) * idx[k].p)); out[idx[k].i] = +prev.toFixed(4); }
  return out;
}

async function run() {
  const vxRaw = JSON.parse(fs.readFileSync('scratch/vx_1m_2026_forward.json', 'utf8')).bars.map(b => ({ ...b, utcMs: etStrToUtcMs(b.ts) })).sort((a, b) => a.utcMs - b.utcMs);
  const depthMap = JSON.parse(fs.readFileSync('scratch/depth_1m_rth_2026.json', 'utf8')).bars;
  const vxPts = []; const wS = new RollingWin(5760); let lb = -1;
  for (const b of vxRaw) {
    const bk = Math.floor(b.utcMs / 300000); if (bk === lb) continue; lb = bk;
    vxPts.push({ utcMs: b.utcMs, spP33: wS.s.length >= 60 ? wS.pct(0.33) : null, spP67: wS.s.length >= 60 ? wS.pct(0.67) : null });
    wS.push(b.spread);
  }
  const getVx = (u) => {
    const cut = Math.floor(u / 60000) * 60000 - 900000;
    const i = findB(vxRaw, x => x.utcMs, cut), qi = findB(vxPts, x => x.utcMs, cut);
    if (i < 0 || qi < 0 || vxPts[qi].spP33 == null || (cut - vxRaw[i].utcMs) > 7200000) return null;
    const sp = vxRaw[i].spread, q = vxPts[qi];
    return sp <= q.spP33 ? 'STRESS' : (sp >= q.spP67 ? 'CONTANGO' : 'NEUTRAL');
  };

  const nqQ = await query(`
    SELECT ts::text AS ts_str, open::float AS o, high::float AS h, low::float AS l, close::float AS c,
           COALESCE(bid_volume, 0)::float AS bv, COALESCE(ask_volume, 0)::float AS av
    FROM price_bars_primary
    WHERE symbol = 'NQ' AND ts >= $1::timestamp AND ts < $2::timestamp
    ORDER BY ts ASC
  `, [NQ_START, END_EXCL]);

  const bars = nqQ.rows.map(r => {
    const ts = r.ts_str.slice(0, 19), u = etStrToUtcMs(ts), ep = utcMsToEtParts(u), da = depthMap[ts] || null;
    return { tsStr: ts, utcMs: u, ...ep, o: r.o, h: r.h, l: r.l, c: r.c, vol: r.bv + r.av, b10: da ? da[0] : null, a10: da ? da[1] : null, d10: da ? (da[0] + da[1]) : null, d40: da ? (da[2] + da[3]) : null };
  });
  const n = bars.length;

  const atr15 = new Float64Array(n), mv5 = new Float64Array(n), mv5P85 = new Float64Array(n);
  const d40Med = new Float64Array(n), d40P33 = new Float64Array(n), d10Med = new Float64Array(n);
  const gVwap = new Float64Array(n), gStretch = new Float64Array(n), gStretchP90 = new Float64Array(n);
  const mvWin = new RollingWin(2760), d4Win = new RollingWin(600), d1Win = new RollingWin(600), stWin = new RollingWin(2760);
  const iceWin = new RollingWin(600);
  let atrSum = 0, gvNum = 0, gvDen = 0;

  for (let i = 0; i < n; i++) {
    const b = bars[i];
    const pc = i > 0 ? bars[i - 1].c : b.o;
    atrSum += Math.max(b.h - b.l, Math.abs(b.h - pc), Math.abs(b.l - pc));
    if (i >= 16) { const ppc = bars[i - 16].c; atrSum -= Math.max(bars[i - 15].h - bars[i - 15].l, Math.abs(bars[i - 15].h - ppc), Math.abs(bars[i - 15].l - ppc)); }
    atr15[i] = i >= 15 ? atrSum / 15 : 0;
    mv5[i] = (i >= 5 && (b.utcMs - bars[i - 5].utcMs) <= 10 * 60000) ? (b.c - bars[i - 5].c) : 0;

    // Globex session VWAP resets at 18:00 ET (minOfDay >= 1080 after < 1080)
    if (i > 0 && b.minOfDay >= 1080 && bars[i - 1].minOfDay < 1080) { gvNum = 0; gvDen = 0; }
    const tp = (b.h + b.l + b.c) / 3;
    if (b.vol > 0) { gvNum += tp * b.vol; gvDen += b.vol; }
    gVwap[i] = gvDen > 0 ? gvNum / gvDen : b.c;
    const isGbx = b.minOfDay >= 1110 || b.minOfDay < 560;
    gStretch[i] = (isGbx && atr15[i] > 0) ? Math.abs(b.c - gVwap[i]) / atr15[i] : 0;

    if (i % 5 === 0) {
      if (mvWin.s.length >= 100) mv5P85[i] = mvWin.pct(0.85);
      if (d4Win.s.length >= 60) { d40Med[i] = d4Win.pct(0.5); d40P33[i] = d4Win.pct(0.33); }
      if (d1Win.s.length >= 60) d10Med[i] = d1Win.pct(0.5);
      if (stWin.s.length >= 100) gStretchP90[i] = stWin.pct(0.90);
      if (atr15[i] > 0 && mv5[i] !== 0) mvWin.push(Math.abs(mv5[i]));
      if (b.d40 != null) { d4Win.push(b.d40); d1Win.push(b.d10); }
      if (isGbx && gStretch[i] > 0) stWin.push(gStretch[i]);
    } else if (i > 0) {
      mv5P85[i] = mv5P85[i - 1]; d40Med[i] = d40Med[i - 1]; d40P33[i] = d40P33[i - 1]; d10Med[i] = d10Med[i - 1]; gStretchP90[i] = gStretchP90[i - 1];
    }
  }

  function simBarTrade(sigIdx, dir, isRth) {
    if (sigIdx + 1 >= n || !(atr15[sigIdx] > 0) || (bars[sigIdx + 1].utcMs - bars[sigIdx].utcMs) > 120000) return null;
    const ep = bars[sigIdx + 1].o, dist = 2.5 * atr15[sigIdx];
    const sp = dir === 1 ? ep - dist : ep + dist;
    const tp = dir === 1 ? ep + dist : ep - dist;
    let xp = null, xi = Math.min(n - 1, sigIdx + 30);
    for (let j = sigIdx + 1; j <= Math.min(n - 1, sigIdx + 30); j++) {
      const bj = bars[j];
      if (isRth && bj.minOfDay >= 955) { xi = j; xp = bj.o; break; }
      if (!isRth && bj.minOfDay >= 565 && bj.minOfDay < 575) { xi = j; xp = bj.o; break; }
      if (dir === 1) {
        if (bj.l <= sp) { xi = j; xp = sp; break; }
        if (bj.h >= tp) { xi = j; xp = tp; break; }
      } else {
        if (bj.h >= sp) { xi = j; xp = sp; break; }
        if (bj.l <= tp) { xi = j; xp = tp; break; }
      }
      if (j === sigIdx + 30 || j === n - 1) { xi = j; xp = bj.c; break; }
    }
    return xp == null ? null : { exitIdx: xi, net: (dir * (xp - ep) - 1.0) * 2.0 };
  }

  // Bucket random eligible bars by (dateStr, isRth, vxRegime) for matched control draws
  const poolBars = new Map();
  const barRegime = new Array(n).fill(null);
  for (let i = 20; i < n - 32; i++) {
    const b = bars[i];
    if (b.dateStr < EVAL_START) continue;
    const isRth = b.minOfDay >= 575 && b.minOfDay <= 925;
    const isGbx = b.minOfDay >= 1110 || b.minOfDay <= 560;
    if (!isRth && !isGbx) continue;
    const reg = getVx(bars[i + 1].utcMs);
    if (!reg) continue;
    barRegime[i] = reg;
    const key = `${b.dateStr}|${isRth ? 'R' : 'G'}|${reg}`;
    const arr = poolBars.get(key) || [];
    arr.push(i);
    poolBars.set(key, arr);
  }

  const rngCtrl = mulberry32(hashSeed('setup_free_ctrl'));
  function ctrlMean(dateStr, isRth, reg, dir) {
    const cands = poolBars.get(`${dateStr}|${isRth ? 'R' : 'G'}|${reg}`) || [];
    if (!cands.length) return null;
    let s = 0, c = 0;
    for (let k = 0; k < 20; k++) {
      const idx = cands[Math.floor(rngCtrl() * cands.length)];
      const r = simBarTrade(idx, dir, isRth);
      if (r) { s += r.net; c++; }
    }
    return c ? s / c : null;
  }

  const p1 = [], p2 = [], p3 = [], p4 = [];
  let busyR = -1, busyG = -1;
  for (let i = 20; i < n - 32; i++) {
    const b = bars[i], reg = barRegime[i];
    if (!reg || !(atr15[i] > 0)) continue;
    const isRth = b.minOfDay >= 575 && b.minOfDay <= 925;
    const isGbx = b.minOfDay >= 1110 || b.minOfDay <= 560;

    if (isRth && i >= 30 && b.d40 != null && d10Med[i] > 0) {
      const pushDir = mv5[i] > 0 ? 1 : -1;
      const fadeDir = -pushDir;
      let sv = 0, sd = 0, cd = 0;
      for (let k = i - 4; k <= i; k++) { sv += bars[k].vol; const s = fadeDir === 1 ? bars[k].b10 : bars[k].a10; if (s != null) { sd += s; cd++; } }
      const ice = (cd && sv > 0 && d10Med[i] > 0) ? (sv / (Math.abs(mv5[i]) + 0.25 * atr15[i])) * ((sd / cd) / (d10Med[i] / 2)) : null;
      const highIce = ice != null && iceWin.s.length >= 60 && ice >= iceWin.pct(0.67);
      if (ice != null && i % 5 === 0) iceWin.push(ice);

      if (i > busyR && mv5P85[i] > 0 && Math.abs(mv5[i]) >= mv5P85[i]) {
        if (reg === 'CONTANGO' && highIce) {
          const res = simBarTrade(i, fadeDir, true), ctrl = ctrlMean(b.dateStr, true, reg, fadeDir);
          if (res && ctrl != null) { p1.push({ date: b.dateStr, val: res.net, ctrl }); busyR = res.exitIdx; }
        } else if (reg === 'STRESS' && d40P33[i] > 0 && b.d40 <= d40P33[i]) {
          const res = simBarTrade(i, pushDir, true), ctrl = ctrlMean(b.dateStr, true, reg, pushDir);
          if (res && ctrl != null) { p2.push({ date: b.dateStr, val: res.net, ctrl }); busyR = res.exitIdx; }
        }
      }
    }

    if (isGbx && i > busyG && gStretchP90[i] > 0 && gStretch[i] >= gStretchP90[i]) {
      // Counter-close rejection hook relative to VWAP stretch
      const fadeDir = gVwap[i] > b.c ? 1 : -1;
      const barRejects = fadeDir === 1 ? b.c > b.o : b.c < b.o;
      if (barRejects && (reg === 'STRESS' || reg === 'CONTANGO')) {
        const res = simBarTrade(i, fadeDir, false), ctrl = ctrlMean(b.dateStr, false, reg, fadeDir);
        if (res && ctrl != null) {
          if (reg === 'STRESS') p3.push({ date: b.dateStr, val: res.net, ctrl });
          else p4.push({ date: b.dateStr, val: res.net, ctrl });
          busyG = res.exitIdx;
        }
      }
    }
  }

  const evalArm = (id, arr) => {
    const full = dayBlockedDiff(arr, id);
    const h1 = dayBlockedDiff(arr.filter(x => x.date < H2_START), id + '_h1');
    const h2 = dayBlockedDiff(arr.filter(x => x.date >= H2_START), id + '_h2');
    return { id, ...full, h1Diff: h1.diff, h2Diff: h2.diff, h1Val: h1.meanVal, h2Val: h2.meanVal };
  };
  const results = [
    evalArm('P1_RTH_Contango_DepthIcebergFade', p1),
    evalArm('P2_RTH_Stress_ThinBookPush', p2),
    evalArm('P3_GBX_Stress_VwapStretchHook', p3),
    evalArm('P4_GBX_Contango_VwapStretchHook', p4),
  ];
  const holm = holmAdjust(results.map(x => x.rawP));
  results.forEach((x, idx) => {
    x.holmP = holm[idx];
    x.passed = x.holmP < 0.10 && x.meanVal > 0 && x.lo != null && x.lo > 0 && x.h1Diff > 0 && x.h2Diff > 0;
  });

  const out = { meta: { prereg: PREREG, family: FAMILY, window: WINDOW, generatedAt: new Date().toISOString() }, tests: results };
  fs.writeFileSync('scratch/setup_free_pivots_20261119.json', JSON.stringify(out, null, 2));
  console.log('\n=== SETUP-FREE PIVOT TESTS (P1..P4 vs Matched Random Minutes, Holm alpha=0.10) ===');
  for (const r of results) console.log(r.id, JSON.stringify(r));

  await logLook({
    family: FAMILY, dataWindow: WINDOW, kind: 'FORWARD', tests: 4,
    label: 'Setup-Free Bar-Level Pivot Detection (.depth + VX + Globex VWAP Hook) vs Matched Random Minutes',
    script: 'scripts/backtest_setup_free_pivots_20261119.mjs',
    prereg: PREREG, claimSlug: FAMILY,
    outcome: `Passed ${results.filter(x => x.passed).length}/4 Holm tests (${results.map(x => `${x.id.slice(0,2)}:$${x.meanVal} vs $${x.meanCtrl}`).join(', ')})`,
    ref: `sf_pivots_${Date.now()}`,
  });
  await recordClaim({
    slug: FAMILY,
    claimText: `Pre-registered 4-test Holm audit of setup-free bar pivots (${WINDOW}): P1 RTH Contango Absorption=$${results[0].meanVal} vs ctrl $${results[0].meanCtrl} (Holm ${results[0].holmP}), P2 RTH Stress ThinBook=$${results[1].meanVal} vs $${results[1].meanCtrl} (Holm ${results[1].holmP}), P3 GBX Stress VWAP Hook=$${results[2].meanVal} vs $${results[2].meanCtrl} (Holm ${results[2].holmP}), P4 GBX Contango VWAP Hook=$${results[3].meanVal} vs $${results[3].meanCtrl} (Holm ${results[3].holmP}).`,
    sourceFile: PREREG,
    sampleSize: results.reduce((s, x) => s + x.n, 0),
    rigorStatus: results.some(x => x.passed) ? 'partial_pass_see_report' : 'not_shown',
    status: 'PROVISIONAL',
    extra: out,
  });
  process.exit(0);
}
run().catch(e => { console.error(e); process.exit(1); });
