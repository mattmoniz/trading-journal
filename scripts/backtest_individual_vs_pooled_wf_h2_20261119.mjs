import fs from 'fs';
import { query } from '../server/db.js';
import { REAL_TRADE_FILTER } from './backtest_setup_status.mjs';
import { SIM_FORWARD_TEST } from '../server/services/setupEligibility.js';
import { logLook } from './lib/look_ledger.mjs';
import { recordClaim } from './record_claim.mjs';

const SCOPE = 'docs/INDIVIDUAL_VS_POOLED_WALKFORWARD_SCOPE_20261119.md';
const FAMILY = 'individual_vs_pooled_wf_h2_20261119';
const WINDOW = '2026-06-29..2026-11-18';
const EVAL_START = '2026-06-29';
const H2_START = '2026-09-09';
const END_EXCL = '2026-11-19';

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
const toEt = (u) => {
  const d = new Date(u + (isDst(u) ? -4 : -5) * 3600000);
  const ds = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}`;
  return { dateStr: ds, minOfDay: d.getUTCHours() * 60 + d.getUTCMinutes(), tsStr: `${ds} ${String(d.getUTCHours()).padStart(2, '0')}:${String(d.getUTCMinutes()).padStart(2, '0')}:00` };
};
const findB = (a, k, t) => { let l = 0, h = a.length - 1, ans = -1; while (l <= h) { const m = (l + h) >> 1; if (k(a[m]) < t) { ans = m; l = m + 1; } else h = m - 1; } return ans; };

async function run() {
  const vxRaw = JSON.parse(fs.readFileSync('scratch/vx_1m_2026_forward.json', 'utf8')).bars.map(b => ({ ...b, utcMs: toUtc(b.ts) })).sort((a, b) => a.utcMs - b.utcMs);
  const depthMap = JSON.parse(fs.readFileSync('scratch/depth_1m_rth_2026.json', 'utf8')).bars;
  const vPts = []; const wV = new RollingWin(5760), wS = new RollingWin(5760); let lb = -1;
  for (const b of vxRaw) {
    const bk = Math.floor(b.utcMs / 300000); if (bk === lb) continue; lb = bk;
    vPts.push({ utcMs: b.utcMs, vx1Med: wV.s.length >= 60 ? wV.pct(0.5) : null, spP33: wS.s.length >= 60 ? wS.pct(0.33) : null, spP67: wS.s.length >= 60 ? wS.pct(0.67) : null });
    wV.push(b.vx1); wS.push(b.spread);
  }
  const getVx = (u) => {
    const c = Math.floor(u / 60000) * 60000 - 900000;
    const i = findB(vxRaw, x => x.utcMs, c), qi = findB(vPts, x => x.utcMs, c);
    if (i < 0 || qi < 0 || vPts[qi].spP33 == null || (c - vxRaw[i].utcMs) > 7200000) return null;
    const b = vxRaw[i], q = vPts[qi];
    return {
      vx1Ratio: q.vx1Med > 0 ? b.vx1 / q.vx1Med : 1,
      spStress: b.spread <= q.spP33,
      spSteep: b.spread >= q.spP67,
      backwardated: b.spread < 0,
      reg: b.spread <= q.spP33 ? 'STRESS' : (b.spread >= q.spP67 ? 'CONTANGO' : 'NEUTRAL'),
    };
  };

  // Load NQ bars for ATR + Liq Pull RTH + iceberg
  const nqQ = await query(`SELECT ts::text AS ts_str,open::float AS o,high::float AS h,low::float AS l,close::float AS c,COALESCE(bid_volume,0)::float AS bv,COALESCE(ask_volume,0)::float AS av FROM price_bars_primary WHERE symbol='NQ' AND ts>='2026-06-15' AND ts<'2026-11-19' ORDER BY ts ASC`);
  const bars = nqQ.rows.map(r => { const ts = r.ts_str.slice(0, 19), u = toUtc(ts), ep = toEt(u), da = depthMap[ts] || null; return { tsStr: ts, utcMs: u, ...ep, o: r.o, h: r.h, l: r.l, c: r.c, vol: r.bv + r.av, b10: da ? da[0] : null, a10: da ? da[1] : null, d10: da ? da[0] + da[1] : null, d40: da ? da[2] + da[3] : null }; });
  const n = bars.length;
  const atr15 = new Float64Array(n), atrMed = new Float64Array(n), roc10 = new Float64Array(n), rocP95 = new Float64Array(n), d40Med = new Float64Array(n), d10Med = new Float64Array(n);
  const aW = new RollingWin(2760), rW = new RollingWin(2760), d4W = new RollingWin(500), d1W = new RollingWin(500);
  let aS = 0;
  for (let i = 0; i < n; i++) {
    const pc = i > 0 ? bars[i - 1].c : bars[i].o; aS += Math.max(bars[i].h - bars[i].l, Math.abs(bars[i].h - pc), Math.abs(bars[i].l - pc));
    if (i >= 16) { const ppc = bars[i - 16].c; aS -= Math.max(bars[i - 15].h - bars[i - 15].l, Math.abs(bars[i - 15].h - ppc), Math.abs(bars[i - 15].l - ppc)); }
    atr15[i] = i >= 15 ? aS / 15 : 0; roc10[i] = (i >= 10 && (bars[i].utcMs - bars[i - 10].utcMs) <= 1500000) ? (bars[i].c - bars[i - 10].c) : 0;
    if (i % 5 === 0) {
      if (rW.s.length >= 60) rocP95[i] = rW.pct(0.95); if (aW.s.length >= 60) atrMed[i] = aW.pct(0.5);
      if (d4W.s.length >= 60) d40Med[i] = d4W.pct(0.5); if (d1W.s.length >= 60) d10Med[i] = d1W.pct(0.5);
      if (atr15[i] > 0) { rW.push(Math.abs(roc10[i])); aW.push(atr15[i]); }
      if (bars[i].d40 != null) { d4W.push(bars[i].d40); d1W.push(bars[i].d10); }
    } else if (i > 0) { rocP95[i] = rocP95[i - 1]; atrMed[i] = atrMed[i - 1]; d40Med[i] = d40Med[i - 1]; d10Med[i] = d10Med[i - 1]; }
  }
  const ice = (idx, dir) => { if (idx < 6 || !(atr15[idx] > 0) || !(d10Med[idx] > 0)) return null; let sv = 0, sd = 0, cd = 0; for (let k = idx - 5; k < idx; k++) { sv += bars[k].vol; const s = dir === 1 ? bars[k].b10 : bars[k].a10; if (s != null) { sd += s; cd++; } } if (!cd || sv <= 0) return null; const m = Math.abs(bars[idx - 1].c - bars[idx - 5].o), ms = d10Med[idx] / 2; return ms > 0 ? (sv / (m + 0.25 * atr15[idx])) * ((sd / cd) / ms) : null; };

  // Load ALL 262 setup_types from active_setups (06/29..11/18)
  const sQ = await query(`SELECT setup_type, trade_date::text td, fired_at::text fa, resolved_at::text ra, actual_pnl::float pnl, entry_zone_high::float ez_hi, entry_zone_low::float ez_lo, stop_level::float stop_lv, mae_points::float mae_pts, mfe_points::float mfe_pts FROM active_setups WHERE ${REAL_TRADE_FILTER} AND trade_date>='2026-06-29' AND trade_date<'2026-11-19' AND is_cluster_primary=true AND resolution IN ('TARGET_HIT','STOP_HIT','TIME_EXPIRED') AND actual_pnl IS NOT NULL ORDER BY fired_at ASC`);
  const sft = new Set(SIM_FORWARD_TEST.keys());
  const allRows = [];
  const absW = new RollingWin(200);

  for (const r of sQ.rows) {
    const eu = toUtc(r.fa), v = getVx(eu); if (!v) continue;
    const bi = findB(bars, x => x.utcMs, Math.floor(eu / 60000) * 60000); if (bi < 0) continue;
    const xu = r.ra ? Math.max(eu + 60000, toUtc(r.ra)) : eu + 1800000;
    const ep = r.ez_hi ?? r.ez_lo, sd = (ep != null && r.stop_lv != null) ? Math.abs(ep - r.stop_lv) : 25;
    let fam = 'OTHER';
    if (sft.has(r.setup_type)) fam = 'SIM1_FWD';
    else if (r.setup_type.startsWith('FAILED_SWEEP_REVERSAL_')) fam = 'FAILED_SWEEP';
    else if (/^OR5_(HIGH|LOW|MID)_FADE_/.test(r.setup_type)) fam = 'OR5_FADE';
    else if (/^OR30_HIGH_FADE_/.test(r.setup_type)) fam = 'OR30_HIGH_FADE';

    let wi = false;
    if (fam === 'OR5_FADE') { const sc = ice(bi, r.setup_type.includes('_LONG') ? 1 : -1); if (sc != null) { if (absW.s.length >= 20) wi = sc <= absW.pct(0.33); absW.push(sc); } }
    allRows.push({
      setupType: r.setup_type, fam, date: r.td, entryUtc: eu, exitUtc: xu, stopDist: sd,
      netDollars: r.pnl, maxAdvDollars: r.mae_pts != null ? Math.max(0, r.mae_pts * 2) : Math.max(0, r.pnl < 0 ? -r.pnl : sd * 2),
      maxFavDollars: r.mfe_pts != null ? Math.max(0, r.mfe_pts * 2) : Math.max(0, r.pnl > 0 ? r.pnl : 0),
      atr: atr15[bi] || 15, atrRatio: atrMed[bi] > 0 ? atr15[bi] / atrMed[bi] : 1,
      weakIceberg: wi, thickBook: false, v,
    });
  }

  // Also include Liq Pull RTH in the global stream
  let busy = -1; const d4p = new RollingWin(250);
  for (let i = 20; i < n - 32; i++) {
    const b = bars[i]; if (b.dateStr < EVAL_START || b.minOfDay < 575 || b.minOfDay > 900) continue;
    if (i <= busy || !(atr15[i] > 0) || !(rocP95[i] > 0) || Math.abs(roc10[i]) < rocP95[i]) continue;
    if ((bars[i + 1].utcMs - b.utcMs) > 120000) continue;
    const eb = bars[i + 1], v = getVx(eb.utcMs); if (!v) continue;
    const dir = roc10[i] > 0 ? 1 : -1, ep = eb.o, sd = 2.5 * atr15[i], sp = dir === 1 ? ep - sd : ep + sd;
    let xi = i + 30, xp = null, ma = 0, mf = 0;
    for (let j = i + 1; j <= Math.min(n - 1, i + 30); j++) { const bj = bars[j]; if (bj.minOfDay >= 955) { xi = j; xp = bj.o; break; } if (dir === 1) { ma = Math.max(ma, ep - bj.l); mf = Math.max(mf, bj.h - ep); if (bj.l <= sp) { xi = j; xp = sp; break; } } else { ma = Math.max(ma, bj.h - ep); mf = Math.max(mf, ep - bj.l); if (bj.h >= sp) { xi = j; xp = sp; break; } } if (j === i + 30 || j === n - 1) { xi = j; xp = bj.c; break; } }
    if (xp == null) continue; busy = xi; let tb = false; const dr = (b.d40 != null && d40Med[i] > 0) ? b.d40 / d40Med[i] : null; if (dr != null) { if (d4p.s.length >= 25) tb = dr >= d4p.pct(0.67); d4p.push(dr); }
    allRows.push({
      setupType: 'LIQ_RTH', fam: 'LIQ_RTH', date: eb.dateStr, entryUtc: eb.utcMs, exitUtc: bars[xi].utcMs,
      stopDist: sd, netDollars: (dir * (xp - ep) - 1) * 2, maxAdvDollars: ma * 2, maxFavDollars: mf * 2,
      atr: atr15[i], atrRatio: atrMed[i] > 0 ? atr15[i] / atrMed[i] : 1,
      weakIceberg: false, thickBook: tb, v,
    });
  }
  allRows.sort((a, b) => a.entryUtc - b.entryUtc);

  // Build H1 (06/29..09/08) frozen qualifiers + causal rolling daily qualifiers
  const h1StatsAll = new Map(), h1StatsReg = new Map();
  for (const t of allRows) {
    if (t.date >= H2_START) continue;
    const s1 = h1StatsAll.get(t.setupType) || { n: 0, sum: 0 }; s1.n++; s1.sum += t.netDollars; h1StatsAll.set(t.setupType, s1);
    const rk = `${t.setupType}|${t.v.reg}`;
    const s2 = h1StatsReg.get(rk) || { n: 0, sum: 0 }; s2.n++; s2.sum += t.netDollars; h1StatsReg.set(rk, s2);
  }
  const h1QualifiedUnrouted = new Set([...h1StatsAll.entries()].filter(([, s]) => s.n >= 20 && (s.sum / s.n) > 0).map(([k]) => k));
  const h1QualifiedRegime = new Set([...h1StatsReg.entries()].filter(([, s]) => s.n >= 12 && (s.sum / s.n) > 0).map(([k]) => k));

  // Build causal expanding per-day stats (strictly prior days < t.date)
  const rollAll = new Map(), rollReg = new Map();
  let curDay = '';
  const dayBuf = [];
  const flushBuf = () => {
    for (const x of dayBuf) {
      const a = rollAll.get(x.setupType) || { n: 0, sum: 0 }; a.n++; a.sum += x.netDollars; rollAll.set(x.setupType, a);
      const rk = `${x.setupType}|${x.v.reg}`;
      const b = rollReg.get(rk) || { n: 0, sum: 0 }; b.n++; b.sum += x.netDollars; rollReg.set(rk, b);
    }
    dayBuf.length = 0;
  };
  for (const t of allRows) {
    if (t.date !== curDay) { flushBuf(); curDay = t.date; }
    const a = rollAll.get(t.setupType);
    t.causalAllOk = a != null && a.n >= 20 && (a.sum / a.n) > 0;
    const b = rollReg.get(`${t.setupType}|${t.v.reg}`);
    t.causalRegOk = b != null && b.n >= 15 && (b.sum / b.n) > 0;
    dayBuf.push(t);
  }
  flushBuf();

  // In-sample oracle 21 setups (strictly marked non-causal!)
  const scan262 = JSON.parse(fs.readFileSync('scratch/all_262_setups_vx_scan_20261119.json', 'utf8'));
  const oracleStress = new Set([...scan262.allWeather, ...scan262.stressWinners].map(x => x.setupType));
  const oracleCont = new Set([...scan262.allWeather, ...scan262.contangoWinners].map(x => x.setupType));

  function simStream(stream, ddLimit, maxK, riskFrac) {
    let eq = 0, hwm = 0, maxDd = 0, breaches = 0, skipped = 0, act = -1, taken = 0, wins = 0;
    for (const t of stream) {
      if (t.entryUtc <= act) continue;
      const cushion = eq - hwm + ddLimit;
      if (cushion <= 0) { skipped++; continue; }
      const scale = Math.max(t.atrRatio, t.v.vx1Ratio) * (t.v.backwardated ? 1.25 : 1);
      const rp = Math.min(Math.max(15, t.stopDist), 4 * t.atr);
      const cVar = Math.max(100, rp * (scale / Math.max(0.5, t.atrRatio)) * 2);
      const k = riskFrac === 'fixed' ? maxK : Math.min(maxK, Math.max(0, Math.floor((cushion * riskFrac) / cVar)));
      if (k < 1) { skipped++; continue; }
      act = t.exitUtc; taken++;
      const p = t.netDollars * k; if (p >= 0) wins++;
      const wi = eq - t.maxAdvDollars * k, bi = eq + t.maxFavDollars * k, pe = eq + p;
      hwm = Math.max(hwm, bi); maxDd = Math.max(maxDd, hwm - wi, hwm - pe);
      if (hwm - wi >= ddLimit) breaches++;
      eq = pe; hwm = Math.max(hwm, eq);
    }
    return { taken, skipped, wr: taken ? +(100 * wins / taken).toFixed(1) : 0, net: +eq.toFixed(2), dd: +maxDd.toFixed(2), br: breaches, lockedOut: skipped > 0 && breaches > 0, calmar: maxDd > 0 ? +(eq / maxDd).toFixed(2) : 0 };
  }

  // Evaluate all arms on HELD-OUT H2 (2026-09-09..2026-11-18)
  const h2 = allRows.filter(t => t.date >= H2_START);
  const isS = f => f === 'SIM1_FWD' || f === 'LIQ_RTH' || f === 'FAILED_SWEEP', isC = f => f === 'OR5_FADE' || f === 'OR30_HIGH_FADE';
  const pooledH2 = h2.filter(t => ((isS(t.fam) && t.v.spStress) || (isC(t.fam) && t.v.spSteep)) && !(t.fam === 'LIQ_RTH' && t.thickBook) && !(t.fam === 'OR5_FADE' && t.weakIceberg));
  const h1UnrH2 = h2.filter(t => h1QualifiedUnrouted.has(t.setupType));
  const h1RegH2 = h2.filter(t => h1QualifiedRegime.has(`${t.setupType}|${t.v.reg}`));
  const causUnrH2 = h2.filter(t => t.causalAllOk);
  const causRegH2 = h2.filter(t => t.causalRegOk);
  const oracleH2 = h2.filter(t => (t.v.spStress && oracleStress.has(t.setupType)) || (t.v.spSteep && oracleCont.has(t.setupType)));

  const arms = [
    ['1_Pooled_Core (VX+.depth)', pooledH2],
    ['2_Indiv_H1_Frozen (N>=20, EV>0, NoVX)', h1UnrH2],
    ['3_Indiv_H1_Frozen (N>=12, EV>0, +VX)', h1RegH2],
    ['4_Indiv_CausalRolling (N>=20, NoVX)', causUnrH2],
    ['5_Indiv_CausalRolling (N>=15, +VX)', causRegH2],
    ['6_ORACLE_InSample21 (NON-CAUSAL REF)', oracleH2],
  ];

  console.log(`H1 qualified individual types (N>=20, EV>0): ${h1QualifiedUnrouted.size} | (N>=12 + VX): ${h1QualifiedRegime.size}`);
  console.log('\n=== HELD-OUT H2 (2026-09-09..2026-11-18) PERFORMANCE ===');
  const out = [];
  for (const [nm, st] of arms) {
    const r1 = simStream(st, 2000, 1, 'fixed');
    const r10 = simStream(st, 4500, 10, 0.15);
    out.push({ arm: nm, m1: r1, var15_4500: r10 });
    console.log(nm.padEnd(38), `| 1MNQ: ${JSON.stringify(r1)} | $4.5kVaR15: ${JSON.stringify(r10)}`);
  }

  fs.writeFileSync('scratch/individual_vs_pooled_wf_20261119.json', JSON.stringify({ h1UnrCount: h1QualifiedUnrouted.size, h1RegCount: h1QualifiedRegime.size, h1Types: [...h1QualifiedUnrouted], h1RegTypes: [...h1QualifiedRegime], out }, null, 2));

  function byMo(st, dd, mk, rf) {
    let eq=0,hwm=0,act=-1; const m={};
    for(const t of st){
      if(t.entryUtc<=act)continue; const c=eq-hwm+dd; if(c<=0)continue;
      const sc=Math.max(t.atrRatio,t.v.vx1Ratio)*(t.v.backwardated?1.25:1), rp=Math.min(Math.max(15,t.stopDist),4*t.atr), cv=Math.max(100,rp*(sc/Math.max(0.5,t.atrRatio))*2);
      const k=rf==='fixed'?mk:Math.min(mk,Math.max(0,Math.floor((c*rf)/cv))); if(k<1)continue;
      act=t.exitUtc; const p=t.netDollars*k, mo=t.date.slice(0,7)==='2026-06'?'2026-07':t.date.slice(0,7);
      hwm=Math.max(hwm,eq+t.maxFavDollars*k); eq+=p; hwm=Math.max(hwm,eq);
      m[mo]=m[mo]||{p:0,e:0,n:0}; m[mo].p+=p; m[mo].e=eq; m[mo].n++;
    }
    return Object.entries(m).map(([k,v])=>`${k}: ${v.p>=0?'+':''}${Math.round(v.p)} (cum ${v.e>=0?'+':''}${Math.round(v.e)}, ${v.n}tr)`).join(' | ');
  }
  console.log('\nCAUSAL ROLLING INDIV+VX FULL WINDOW MONTHLY (1 MNQ):', byMo(allRows.filter(t => t.causalRegOk), 2000, 1, 'fixed'));
  console.log('CAUSAL ROLLING INDIV+VX FULL WINDOW MONTHLY ($4.5k VaR15):', byMo(allRows.filter(t => t.causalRegOk), 4500, 10, 0.15));

  await logLook({
    family: FAMILY, dataWindow: WINDOW, kind: 'FORWARD', tests: 1,
    label: 'Walk-Forward H2 Test: Individual N>=20 Setup Selection vs Pooled Families (VX + .depth)',
    script: 'scripts/backtest_individual_vs_pooled_wf_h2_20261119.mjs',
    prereg: SCOPE, claimSlug: FAMILY,
    outcome: `H2 1MNQ: Pooled=$${out[0].m1.net} (Cal ${out[0].m1.calmar}) vs CausalRoll+VX=$${out[4].m1.net} (Cal ${out[4].m1.calmar}) vs H1Frozen=$${out[1].m1.net}`,
    ref: `ind_vs_pool_${Date.now()}`,
  });
  await recordClaim({
    slug: FAMILY,
    claimText: `Walk-forward held-out H2 (${H2_START}..11-18): Pooled Core (VX+.depth) Net=$${out[0].m1.net} (Calmar ${out[0].m1.calmar}, $4.5k VaR15=$${out[0].var15_4500.net}); Individual H1-Frozen Unrouted (N>=20, ${h1QualifiedUnrouted.size} types) Net=$${out[1].m1.net}; H1-Frozen+VX (${h1QualifiedRegime.size} pairs) Net=$${out[2].m1.net}; Causal Rolling N>=20 Unrouted Net=$${out[3].m1.net}; Causal Rolling N>=15+VX Net=$${out[4].m1.net} (Calmar ${out[4].m1.calmar}).`,
    sourceFile: SCOPE,
    sampleSize: h2.length,
    rigorStatus: 'walk_forward_h2_comparison',
    status: 'PROVISIONAL',
    extra: out,
  });
  process.exit(0);
}
run().catch(e => { console.error(e); process.exit(1); });
