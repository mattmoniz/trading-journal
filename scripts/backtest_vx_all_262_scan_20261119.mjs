import fs from 'fs';
import { query } from '../server/db.js';
import { REAL_TRADE_FILTER } from './backtest_setup_status.mjs';
import { SIM_FORWARD_TEST } from '../server/services/setupEligibility.js';
import { logLook } from './lib/look_ledger.mjs';
import { recordClaim } from './record_claim.mjs';

const SCOPE = 'docs/VX_ALL_262_TYPES_SCAN_20261119.md';
const FAMILY = 'vx_all_262_types_explore_scan_20261119';
const WINDOW = '2026-06-29..2026-11-18';
const H2_START = '2026-09-09';

class RollingWin {
  constructor(m) { this.m = m; this.q = []; this.s = []; }
  push(x) {
    if (!Number.isFinite(x)) return;
    this.q.push(x);
    let l = 0, h = this.s.length;
    while (l < h) { const mid = (l + h) >> 1; if (this.s[mid] < x) l = mid + 1; else h = mid; }
    this.s.splice(l, 0, x);
    if (this.q.length > this.m) {
      const o = this.q.shift();
      let a = 0, b = this.s.length - 1;
      while (a <= b) { const mid = (a + b) >> 1; if (this.s[mid] < o) a = mid + 1; else if (this.s[mid] > o) b = mid - 1; else { this.s.splice(mid, 1); break; } }
    }
  }
  pct(p) { return this.s.length ? this.s[Math.min(this.s.length - 1, Math.max(0, Math.floor(p * (this.s.length - 1))))] : null; }
}

const isDst = (u) => u >= Date.UTC(2026, 2, 8, 7, 0, 0) && u < Date.UTC(2026, 10, 1, 6, 0, 0);
const toUtc = (s) => {
  const y = +s.slice(0, 4), m = +s.slice(5, 7) - 1, d = +s.slice(8, 10), H = +s.slice(11, 13), M = +s.slice(14, 16), S = +(s.slice(17, 19) || 0);
  const c = Date.UTC(y, m, d, H + 4, M, S);
  return isDst(c) ? c : Date.UTC(y, m, d, H + 5, M, S);
};
const findB = (a, u) => { let l = 0, h = a.length - 1, ans = -1; while (l <= h) { const m = (l + h) >> 1; if (a[m].utcMs < u) { ans = m; l = m + 1; } else h = m - 1; } return ans; };

async function run() {
  const vxRaw = JSON.parse(fs.readFileSync('scratch/vx_1m_2026_forward.json', 'utf8')).bars.map(b => ({ ...b, utcMs: toUtc(b.ts) })).sort((a, b) => a.utcMs - b.utcMs);
  const vPts = []; const wS = new RollingWin(5760); let lb = -1;
  for (const b of vxRaw) {
    const bk = Math.floor(b.utcMs / 300000); if (bk === lb) continue; lb = bk;
    vPts.push({ utcMs: b.utcMs, p33: wS.s.length >= 60 ? wS.pct(0.33) : null, p67: wS.s.length >= 60 ? wS.pct(0.67) : null });
    wS.push(b.spread);
  }
  const getVx = (ts) => {
    const c = Math.floor(toUtc(ts) / 60000) * 60000 - 900000;
    const i = findB(vxRaw, c), qi = findB(vPts, c);
    if (i < 0 || qi < 0 || vPts[qi].p33 == null || (c - vxRaw[i].utcMs) > 7200000) return null;
    const s = vxRaw[i].spread, q = vPts[qi];
    return s <= q.p33 ? 'STRESS' : (s >= q.p67 ? 'CONTANGO' : 'NEUTRAL');
  };

  const q = await query(`
    SELECT setup_type, trade_date::text AS td, fired_at::text AS fa, actual_pnl::float AS pnl, status, origin_status
    FROM active_setups
    WHERE ${REAL_TRADE_FILTER}
      AND trade_date >= '2026-06-29' AND trade_date < '2026-11-19'
      AND is_cluster_primary = true
      AND resolution IN ('TARGET_HIT', 'STOP_HIT', 'TIME_EXPIRED')
      AND actual_pnl IS NOT NULL
    ORDER BY fired_at ASC
  `);

  const sft = new Set(SIM_FORWARD_TEST.keys());
  const byType = new Map();
  for (const r of q.rows) {
    const vx = getVx(r.fa);
    if (!vx) continue;
    const half = r.td < H2_START ? 'H1' : 'H2';
    let o = byType.get(r.setup_type);
    if (!o) {
      o = {
        setupType: r.setup_type, inSft: sft.has(r.setup_type),
        n: 0, net: 0, h1n: 0, h1net: 0, h2n: 0, h2net: 0,
        stN: 0, stNet: 0, stH1n: 0, stH1net: 0, stH2n: 0, stH2net: 0,
        coN: 0, coNet: 0, coH1n: 0, coH1net: 0, coH2n: 0, coH2net: 0,
        nuN: 0, nuNet: 0,
      };
      byType.set(r.setup_type, o);
    }
    o.n++; o.net += r.pnl;
    if (half === 'H1') { o.h1n++; o.h1net += r.pnl; } else { o.h2n++; o.h2net += r.pnl; }
    if (vx === 'STRESS') {
      o.stN++; o.stNet += r.pnl;
      if (half === 'H1') { o.stH1n++; o.stH1net += r.pnl; } else { o.stH2n++; o.stH2net += r.pnl; }
    } else if (vx === 'CONTANGO') {
      o.coN++; o.coNet += r.pnl;
      if (half === 'H1') { o.coH1n++; o.coH1net += r.pnl; } else { o.coH2n++; o.coH2net += r.pnl; }
    } else {
      o.nuN++; o.nuNet += r.pnl;
    }
  }

  const all = [...byType.values()];
  const n15 = all.filter(x => x.n >= 15);
  const ev = (s, n) => (n > 0 ? s / n : null);

  const stressWinners = [];
  const contangoWinners = [];
  const allWeather = [];
  const losersOrUnstable = [];

  for (const x of n15) {
    const stEv = ev(x.stNet, x.stN), coEv = ev(x.coNet, x.coN);
    const stH1 = ev(x.stH1net, x.stH1n), stH2 = ev(x.stH2net, x.stH2n);
    const coH1 = ev(x.coH1net, x.coH1n), coH2 = ev(x.coH2net, x.coH2n);
    const row = {
      setupType: x.setupType, inSft: x.inSft, n: x.n, net: +x.net.toFixed(0), ev: +(x.net / x.n).toFixed(2),
      stN: x.stN, stEv: stEv != null ? +stEv.toFixed(2) : null, stH1: stH1 != null ? +stH1.toFixed(2) : null, stH2: stH2 != null ? +stH2.toFixed(2) : null,
      coN: x.coN, coEv: coEv != null ? +coEv.toFixed(2) : null, coH1: coH1 != null ? +coH1.toFixed(2) : null, coH2: coH2 != null ? +coH2.toFixed(2) : null,
    };

    const isAllW = x.stN >= 5 && x.coN >= 5 && stEv >= 5 && coEv >= 5 && stH1 > 0 && stH2 > 0 && coH1 > 0 && coH2 > 0;
    const isStWin = x.stN >= 6 && stEv >= 5 && stH1 > 0 && stH2 > 0 && (x.coN < 5 || (coEv < stEv && (stH1 - (coH1 ?? 0)) > 0 && (stH2 - (coH2 ?? 0)) > 0));
    const isCoWin = x.coN >= 6 && coEv >= 5 && coH1 > 0 && coH2 > 0 && (x.stN < 5 || (stEv < coEv && ((coH1 - (stH1 ?? 0)) > 0 && (coH2 - (stH2 ?? 0)) > 0)));

    if (isAllW) allWeather.push(row);
    else if (isStWin) stressWinners.push(row);
    else if (isCoWin) contangoWinners.push(row);
    else losersOrUnstable.push(row);
  }

  stressWinners.sort((a, b) => (b.stEv * Math.min(b.stN, 40)) - (a.stEv * Math.min(a.stN, 40)));
  contangoWinners.sort((a, b) => (b.coEv * Math.min(b.coN, 40)) - (a.coEv * Math.min(a.coN, 40)));
  allWeather.sort((a, b) => b.net - a.net);

  const summary = {
    totalDistinctResolved: all.length,
    totalWithN15: n15.length,
    totalUnderN15: all.length - n15.length,
    allWeatherCount: allWeather.length,
    stressWinnersCount: stressWinners.length,
    contangoWinnersCount: contangoWinners.length,
    losersOrUnstableCount: losersOrUnstable.length,
  };

  fs.writeFileSync('scratch/all_262_setups_vx_scan_20261119.json', JSON.stringify({ summary, allWeather, stressWinners, contangoWinners, losersOrUnstable }, null, 2));
  console.log('SUMMARY:', JSON.stringify(summary));
  console.log('\nALL-WEATHER (positive Stress & Contango + both halves):', allWeather.length);
  for (const r of allWeather) console.log(' ', r.setupType.padEnd(36), `N=${r.n} $${r.net} | St=${r.stEv}(${r.stN}) Co=${r.coEv}(${r.coN})`);
  console.log('\nSTRESS WINNERS (both halves + Stress > Contango):', stressWinners.length);
  for (const r of stressWinners) console.log(' ', r.setupType.padEnd(36), `sft=${r.inSft} N=${r.n} | St=${r.stEv}(${r.stN}, H1=${r.stH1}/H2=${r.stH2}) vs Co=${r.coEv}(${r.coN})`);
  console.log('\nCONTANGO WINNERS (both halves + Contango > Stress):', contangoWinners.length);
  for (const r of contangoWinners) console.log(' ', r.setupType.padEnd(36), `sft=${r.inSft} N=${r.n} | Co=${r.coEv}(${r.coN}, H1=${r.coH1}/H2=${r.coH2}) vs St=${r.stEv}(${r.stN})`);

  await logLook({
    family: FAMILY, dataWindow: WINDOW, kind: 'FORWARD', tests: 1,
    label: 'Exploratory Scan of All 262 Resolved Setup Types Under VX2 - VX1 Stress vs Contango (H1/H2 Split)',
    script: 'scripts/backtest_vx_all_262_scan_20261119.mjs',
    prereg: SCOPE, claimSlug: FAMILY,
    outcome: `Scanned ${all.length} types (${n15.length} N>=15): ${allWeather.length} all-weather, ${stressWinners.length} Stress-consistent, ${contangoWinners.length} Contango-consistent, ${losersOrUnstable.length} unstable/negative`,
    ref: `vx_scan262_${Date.now()}`,
  });
  await recordClaim({
    slug: FAMILY,
    claimText: `EXPLORATORY ONLY (non-confirmatory scan across all ${all.length} resolved setup_types, ${WINDOW}, H1/H2=${H2_START}): ${n15.length} had N>=15; ${allWeather.length} all-weather, ${stressWinners.length} H1+H2 Stress-consistent, ${contangoWinners.length} H1+H2 Contango-consistent, ${losersOrUnstable.length} negative or half-unstable.`,
    sourceFile: SCOPE,
    sampleSize: q.rows.length,
    rigorStatus: 'exploratory_hypothesis_generator_non_confirmatory',
    status: 'PROVISIONAL',
    extra: summary,
  });
  process.exit(0);
}
run().catch(e => { console.error(e); process.exit(1); });
