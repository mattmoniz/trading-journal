import fs from 'fs';
import path from 'path';
import { execFileSync } from 'child_process';
import { pathToFileURL } from 'url';
import {
  RollingWin,
  etStrToUtcMs,
  utcMsToEtParts,
  findLatestIdxBefore,
  buildVxStore,
  buildMsStore,
  loadNqAndEsBars,
  buildNqIndicators,
  loadSetupCandidates,
  buildLiqRthTrades,
  holmAdjust,
} from '../backtest_multi_feed_ablation_20261119.mjs';
import { loadBreadthScids } from './scid_loaders.mjs';
import { hashSeed, mulberry32 } from '../../server/services/rigorDiagnostics.js';

export const FORWARD_START = '2026-12-03';
export const WARMUP_START = '2026-10-15'; // strictly post-seal (>= 2026-06-15), ~35+ RTH sessions warmup
export const READ_MIN_DATE = '2027-06-03';
export const MIN_GROUP_TRADES = 60;
export const BOOT_ITERS = 3000;
export const HOLM_ALPHA = 0.10;
export const DEFAULT_PREREG_PATH = 'docs/BREADTH_LEADS_FORWARD_PREREG_20261202.md';
export const DEFAULT_OUT_DIR = 'scratch/breadth_forward';
export const FAMILY = 'breadth_leads_forward_20261202';

export function shiftDateStr(dateStr, deltaDays) {
  const y = +dateStr.slice(0, 4);
  const m = +dateStr.slice(5, 7) - 1;
  const d = +dateStr.slice(8, 10);
  const dt = new Date(Date.UTC(y, m, d + deltaDays));
  return `${dt.getUTCFullYear()}-${String(dt.getUTCMonth() + 1).padStart(2, '0')}-${String(dt.getUTCDate()).padStart(2, '0')}`;
}

/**
 * RTH-only guard: breadth series do not exist in Globex (hr-002).
 * Requires RTH 09:30..15:59 ET (minOfDay in [570, 960)) and valid ms.
 */
export function isValidRthFire(fire) {
  if (!fire || !Number.isFinite(fire.entryUtc)) return false;
  const { minOfDay } = utcMsToEtParts(fire.entryUtc);
  if (minOfDay < 570 || minOfDay >= 960) return false;
  if (fire.isRth === false) return false;
  return true;
}

/**
 * Compute complete RTH sessions through 16:00 ET (bar >= 15:59 ET present).
 * Returns Set of complete dateStrs in [forwardStart, yesterdayEt].
 */
export function getCompleteRthSessions(bars, forwardStart, yesterdayEt) {
  const maxMinByDate = new Map();
  for (const b of bars) {
    if (b.dateStr < forwardStart || b.dateStr > yesterdayEt) continue;
    const prev = maxMinByDate.get(b.dateStr) ?? -1;
    if (b.minOfDay > prev) maxMinByDate.set(b.dateStr, b.minOfDay);
  }
  const complete = new Set();
  const incomplete = [];
  for (const [d, maxMin] of [...maxMinByDate.entries()].sort()) {
    if (maxMin >= 959) complete.add(d);
    else incomplete.push({ date: d, maxMinOfDay: maxMin });
  }
  return { complete, incomplete };
}

export function fireKey(population, entryUtc) {
  return `${population}|${entryUtc}`;
}

/**
 * Append-only, key-deduped writer for scratch/breadth_forward/fires.jsonl.
 * Intentionally excludes P&L fields so forward outcomes are never written or logged before --read.
 */
export function mergeFiresAppendOnly(firesPath, newFires) {
  fs.mkdirSync(path.dirname(firesPath), { recursive: true });
  const seen = new Set();
  if (fs.existsSync(firesPath)) {
    const raw = fs.readFileSync(firesPath, 'utf8');
    for (const line of raw.split('\n')) {
      const trimmed = line.trim();
      if (!trimmed) continue;
      try {
        const obj = JSON.parse(trimmed);
        if (obj.key) seen.add(obj.key);
      } catch {
        // ignore malformed trailing line if any
      }
    }
  } else {
    fs.writeFileSync(firesPath, '');
  }

  const toAppend = [];
  for (const f of newFires) {
    if (!isValidRthFire(f)) continue;
    const key = fireKey(f.fam, f.entryUtc);
    if (seen.has(key)) continue;
    seen.add(key);
    toAppend.push({
      key,
      population: f.fam,
      date: f.date,
      entryUtc: f.entryUtc,
      entryTsEt: utcMsToEtParts(f.entryUtc).tsStr,
      setupType: f.setupType,
      spStress: Boolean(f.v?.spStress),
      abvCalm: f.ms?.abvCalm ?? null,
      abvExtreme: f.ms?.abvExtreme ?? null,
      nissBalanced: f.ms?.nissBalanced ?? null,
      nissExtreme: f.ms?.nissExtreme ?? null,
    });
  }

  if (toAppend.length > 0) {
    fs.appendFileSync(firesPath, toAppend.map(x => JSON.stringify(x)).join('\n') + '\n');
  }
  return { appended: toAppend.length, total: seen.size };
}

/**
 * Build COUNTS-ONLY summary (per test: trades per group, sessions; strictly NO P&L fields).
 */
export function buildCountsSummary(firesPath, windowStr, completeSessionsCount) {
  const rows = [];
  if (fs.existsSync(firesPath)) {
    for (const line of fs.readFileSync(firesPath, 'utf8').split('\n')) {
      const t = line.trim();
      if (t) rows.push(JSON.parse(t));
    }
  }
  const t1Calm = rows.filter(r => r.population === 'OR5_FADE' && r.abvCalm === true);
  const t1Ext = rows.filter(r => r.population === 'OR5_FADE' && r.abvExtreme === true);
  const t1Sessions = new Set([...t1Calm, ...t1Ext].map(r => r.date)).size;

  const t2Ext = rows.filter(r => r.population === 'LIQ_RTH' && r.spStress === true && r.nissExtreme === true);
  const t2Bal = rows.filter(r => r.population === 'LIQ_RTH' && r.spStress === true && r.nissBalanced === true);
  const t2Sessions = new Set([...t2Ext, ...t2Bal].map(r => r.date)).size;

  return {
    generatedAt: new Date().toISOString(),
    window: windowStr,
    completeRthSessions: completeSessionsCount,
    totalLoggedFires: rows.length,
    tests: {
      T1_ABV_OR5_FADE: {
        abvCalm: t1Calm.length,
        abvExtreme: t1Ext.length,
        sessions: t1Sessions,
      },
      T2_NISS_LIQ_RTH_STRESS: {
        nissExtreme: t2Ext.length,
        nissBalanced: t2Bal.length,
        sessions: t2Sessions,
      },
    },
  };
}

/**
 * Validate all 3 --read guards before any P&L calculation or look logging:
 * 1) todayEt >= 2027-06-03
 * 2) Prereg contains Status: FROZEN
 * 3) Every group in T1 and T2 has >= 60 trades
 */
export function validateReadGuards({ todayEt, preregText, summary, t3Summary = null, minDate = READ_MIN_DATE, minN = MIN_GROUP_TRADES }) {
  const reasons = [];
  if (!todayEt || todayEt < minDate) {
    reasons.push(`date ${todayEt || 'unknown'} < ${minDate}`);
  }
  if (!preregText || !/^Status:\s*FROZEN\b/m.test(preregText)) {
    reasons.push('prereg is not Status: FROZEN');
  }
  const t1 = summary?.tests?.T1_ABV_OR5_FADE || {};
  const t2 = summary?.tests?.T2_NISS_LIQ_RTH_STRESS || {};
  if ((t1.abvCalm ?? 0) < minN) reasons.push(`T1 abvCalm=${t1.abvCalm ?? 0} < ${minN}`);
  if ((t1.abvExtreme ?? 0) < minN) reasons.push(`T1 abvExtreme=${t1.abvExtreme ?? 0} < ${minN}`);
  if ((t2.nissExtreme ?? 0) < minN) reasons.push(`T2 nissExtreme=${t2.nissExtreme ?? 0} < ${minN}`);
  if ((t2.nissBalanced ?? 0) < minN) reasons.push(`T2 nissBalanced=${t2.nissBalanced ?? 0} < ${minN}`);
  // J205 fix 1: T3 must also have >= minN per group BEFORE the one-shot look is logged
  if (!t3Summary) reasons.push('T3 summary missing (scratch/breadth_forward/t3_summary.json)');
  else {
    if ((t3Summary.top ?? 0) < minN) reasons.push(`T3 top=${t3Summary.top ?? 0} < ${minN}`);
    if ((t3Summary.bottom ?? 0) < minN) reasons.push(`T3 bottom=${t3Summary.bottom ?? 0} < ${minN}`);
  }
  return { ok: reasons.length === 0, reasons };
}

/**
 * One-sided day-blocked bootstrap (3,000 resamples, sum(pnl)/N per group) for H1: mean(A) - mean(B) > 0.
 */
export function dayBlockedDiffOneSided(arrA, arrB, seedStr, bootIters = BOOT_ITERS) {
  const mapA = new Map(), mapB = new Map();
  for (const x of arrA) { const l = mapA.get(x.date) || []; l.push(x.val); mapA.set(x.date, l); }
  for (const x of arrB) { const l = mapB.get(x.date) || []; l.push(x.val); mapB.set(x.date, l); }
  const days = [...new Set([...mapA.keys(), ...mapB.keys()])].sort();
  const meanA = arrA.length ? arrA.reduce((s, x) => s + x.val, 0) / arrA.length : 0;
  const meanB = arrB.length ? arrB.reduce((s, x) => s + x.val, 0) / arrB.length : 0;
  const obs = meanA - meanB;
  if (arrA.length < 10 || arrB.length < 10 || days.length < 8) {
    return { nA: arrA.length, nB: arrB.length, days: days.length, meanA: +meanA.toFixed(2), meanB: +meanB.toFixed(2), diff: +obs.toFixed(2), lo: null, hi: null, rawP: 1 };
  }
  const rng = mulberry32(hashSeed(seedStr));
  const diffs = [];
  for (let it = 0; it < bootIters; it++) {
    let sA = 0, cA = 0, sB = 0, cB = 0;
    for (let k = 0; k < days.length; k++) {
      const d = days[Math.floor(rng() * days.length)];
      const la = mapA.get(d); if (la) { for (const v of la) { sA += v; cA++; } }
      const lb = mapB.get(d); if (lb) { for (const v of lb) { sB += v; cB++; } }
    }
    if (cA > 0 && cB > 0) diffs.push(sA / cA - sB / cB);
  }
  diffs.sort((a, b) => a - b);
  const lo = diffs[Math.floor(0.025 * diffs.length)];
  const hi = diffs[Math.floor(0.975 * diffs.length)];
  const rawP = diffs.filter(x => x <= 0).length / diffs.length;
  return {
    nA: arrA.length, nB: arrB.length, days: days.length,
    meanA: +meanA.toFixed(2), meanB: +meanB.toFixed(2), diff: +obs.toFixed(2),
    lo: +lo.toFixed(2), hi: +hi.toFixed(2), rawP: +rawP.toFixed(4),
  };
}

function loadVxBarsForWindow(minUnixS, maxUnixS) {
  // ONLY the parity-proven forward cache (scripts/breadth_forward/build_vx_1m_forward.py = the 11-19 builder, parametrised; byte-identical
  // to scratch/vx_1m_2026_forward.json on 2026-06-15..11-18). Claude's J203 audit: the scid re-implementation disagreed (spread differed
  // almost every minute, spStress agreement 12-97% by week), so there is no fallback: a stale cache fails closed.
  const vxCachePath = 'scratch/breadth_forward/vx_1m_forward.json';
  if (!fs.existsSync(vxCachePath)) throw new Error(`VX cache missing: ${vxCachePath} (run build_vx_1m_forward.py first)`);
  const vxJson = JSON.parse(fs.readFileSync(vxCachePath, 'utf8'));
  const n = vxJson.bars?.length || 0;
  const lastUtcS = n ? Math.floor(etStrToUtcMs(vxJson.bars[n - 1].ts) / 1000) : 0;
  if (lastUtcS < maxUnixS - 86400) throw new Error(`VX cache stale (last ${n ? vxJson.bars[n - 1].ts : 'none'}); rebuild before scoring`);
  return vxJson.bars;
}

export async function runForward({
  nowMs = Date.now(),
  readMode = false,
  outDir = DEFAULT_OUT_DIR,
  preregPath = DEFAULT_PREREG_PATH,
} = {}) {
  const todayEt = utcMsToEtParts(nowMs).dateStr;
  const yesterdayEt = shiftDateStr(todayEt, -1);
  const firesPath = path.join(outDir, 'fires.jsonl');
  const summaryPath = path.join(outDir, 'summary.json');

  if (yesterdayEt < FORWARD_START) {
    const emptySummary = buildCountsSummary(firesPath, `${FORWARD_START}..${yesterdayEt}`, 0);
    fs.mkdirSync(outDir, { recursive: true });
    if (!fs.existsSync(firesPath)) fs.writeFileSync(firesPath, '');
    fs.writeFileSync(summaryPath, JSON.stringify(emptySummary, null, 2));
    console.log(`[breadth_forward] No complete forward sessions yet (yesterdayEt=${yesterdayEt} < ${FORWARD_START}).`);
    if (readMode) {
      const preregText = fs.existsSync(preregPath) ? fs.readFileSync(preregPath, 'utf8') : '';
      const guard = validateReadGuards({ todayEt, preregText, summary: emptySummary });
      console.error(`[breadth_forward] --read REFUSED: ${guard.reasons.join('; ')}`);
      process.exitCode = 1;
    }
    return { summary: emptySummary, refused: readMode };
  }

  const endExcl = todayEt;
  const minUnixS = Math.floor(etStrToUtcMs(`${WARMUP_START} 00:00:00`) / 1000);
  const maxUnixS = Math.floor(etStrToUtcMs(`${endExcl} 00:00:00`) / 1000);

  const mfBreadth = loadBreadthScids(minUnixS, maxUnixS);
  const { getMs } = buildMsStore(mfBreadth, { breadthOnly: true });

  const vxBars = loadVxBarsForWindow(minUnixS, maxUnixS);
  const { getVx } = buildVxStore(vxBars);

  const bars = await loadNqAndEsBars({ nqStart: WARMUP_START, endExcl, includeEs: false });
  const { complete: nqComplete, incomplete } = getCompleteRthSessions(bars, FORWARD_START, yesterdayEt);
  // J205 fix 4: a session counts only when breadth (both series to >= 15:55 ET) and VX (to >= 15:45 ET, the 15-minute delay
  // for a 15:59 decision) are complete too; otherwise defer it (nothing appended, retried next night) instead of locking in nulls.
  const lastMin = (keys) => {
    const out = new Map();
    for (const k of keys) {
      const { dateStr, minOfDay } = utcMsToEtParts(Number(k) * 1000);
      if (minOfDay >= 570 && minOfDay < 960 && minOfDay > (out.get(dateStr) ?? -1)) out.set(dateStr, minOfDay);
    }
    return out;
  };
  const abvLast = lastMin(Object.keys(mfBreadth.abvd || {}));
  const nissLast = lastMin(Object.keys(mfBreadth.niss || {}));
  const vxLast = new Map();
  for (const b of vxBars) {
    const d = b.ts.slice(0, 10);
    const hm = Number(b.ts.slice(11, 13)) * 60 + Number(b.ts.slice(14, 16));
    if (hm >= 570 && hm < 960 && hm > (vxLast.get(d) ?? -1)) vxLast.set(d, hm);
  }
  const completeSessions = new Set();
  for (const d of nqComplete) {
    if ((abvLast.get(d) ?? -1) >= 955 && (nissLast.get(d) ?? -1) >= 955 && (vxLast.get(d) ?? -1) >= 945) completeSessions.add(d);
    else incomplete.push({ date: d, deferred: 'breadth or VX incomplete', abv: abvLast.get(d) ?? null, niss: nissLast.get(d) ?? null, vx: vxLast.get(d) ?? null });
  }
  if (incomplete.length > 0) {
    console.warn(`[breadth_forward] Skipping incomplete RTH sessions (<16:00 ET): ${JSON.stringify(incomplete)}`);
  }

  const { atr15, atrMed, roc10, rocP95, d40Med, esDivHigh, esDivLow } = buildNqIndicators(bars);
  const enrichFeatures = (utcMs) => {
    const v = getVx(utcMs);
    const ms = getMs(utcMs);
    const bi = findLatestIdxBefore(bars, x => x.utcMs, Math.floor(utcMs / 60000) * 60000);
    const atr = bi >= 0 && atr15[bi] > 0 ? atr15[bi] : 15;
    const atrRatio = bi >= 0 && atrMed[bi] > 0 ? atr15[bi] / atrMed[bi] : 1;
    const esHigh = bi >= 0 ? esDivHigh[bi] === 1 : null;
    const esLow = bi >= 0 ? esDivLow[bi] === 1 : null;
    const { minOfDay } = utcMsToEtParts(utcMs);
    return {
      v, zn: null, fesx: null, ms, atr, atrRatio, esHigh, esLow,
      inEuroGbx: minOfDay >= 120 && minOfDay < 570,
      isRth: minOfDay >= 570 && minOfDay < 960,
      bi,
    };
  };

  const or5Rows = await loadSetupCandidates({
    evalStart: FORWARD_START,
    endExcl,
    enrichFeatures,
    icebergAt: null,
    or5Only: true,
  });
  const liqRows = buildLiqRthTrades({
    bars, atr15, roc10, rocP95, d40Med,
    evalStart: FORWARD_START,
    enrichFeatures,
  });

  const validFires = [...or5Rows, ...liqRows]
    .filter(f => completeSessions.has(f.date) && isValidRthFire(f))
    .sort((a, b) => a.entryUtc - b.entryUtc);

  const { appended, total } = mergeFiresAppendOnly(firesPath, validFires);
  const summary = buildCountsSummary(firesPath, `${FORWARD_START}..${yesterdayEt}`, completeSessions.size);
  fs.writeFileSync(summaryPath, JSON.stringify(summary, null, 2));

  console.log(`[breadth_forward] Window ${summary.window}: completeSessions=${completeSessions.size}, appended=${appended}, totalFires=${total}`);
  console.log(`[breadth_forward] Counts:`, JSON.stringify(summary.tests));

  if (!readMode) {
    return { summary };
  }

  // --read mode: check ALL 3 guards before computing/printing any P&L or logging a look
  const preregText = fs.existsSync(preregPath) ? fs.readFileSync(preregPath, 'utf8') : '';
  const t3SummaryPath = path.join(outDir, 't3_summary.json');
  const t3Summary = fs.existsSync(t3SummaryPath) ? JSON.parse(fs.readFileSync(t3SummaryPath, 'utf8')) : null;
  const guard = validateReadGuards({ todayEt, preregText, summary, t3Summary });
  if (!guard.ok) {
    console.error(`[breadth_forward] --read REFUSED: ${guard.reasons.join('; ')}`);
    process.exitCode = 1;
    return { summary, refused: true, reasons: guard.reasons };
  }

  // Log ONE FORWARD look FIRST (hr-023), covering T1-T3; then T3 (python, under this look id), then T1 / T2
  const lookPayload = {
    family: FAMILY,
    dataWindow: summary.window,
    kind: 'FORWARD',
    tests: 3,
    label: 'NASDAQ breadth leads forward read (T1 ABV OR5_FADE; T2 NISS LIQ_RTH stress; T3 ABV -> T5A 2h residual)',
    script: 'scripts/breadth_forward/breadth_forward.mjs + scripts/stat_model/next_tests/breadth_t3_forward.py',
    prereg: preregPath,
  };
  const lookRes = JSON.parse(execFileSync('node', ['scripts/msm/log_look.mjs', JSON.stringify(lookPayload)], { encoding: 'utf8' }).trim().split('\n').pop());
  if (!Number.isInteger(lookRes?.id)) throw new Error(`look logging returned no id: ${JSON.stringify(lookRes)}`);
  execFileSync('scratch/.venv/bin/python', ['-W', 'ignore', 'scripts/stat_model/next_tests/breadth_t3_forward.py', '--read', '--look-id', String(lookRes.id)],
    { encoding: 'utf8', stdio: ['ignore', 'inherit', 'inherit'] });

  // Compute T1 and T2 (section 3: one-sided, day-blocked bootstrap 3,000, sum(pnl)/N); Holm over T1-T3 below
  const mkArr = (arr) => arr.map(t => ({ date: t.date, val: t.netDollars }));
  const t1Calm = or5Rows.filter(t => completeSessions.has(t.date) && isValidRthFire(t) && t.ms?.abvCalm === true);
  const t1Ext = or5Rows.filter(t => completeSessions.has(t.date) && isValidRthFire(t) && t.ms?.abvExtreme === true);
  const t2Ext = liqRows.filter(t => completeSessions.has(t.date) && isValidRthFire(t) && t.v?.spStress === true && t.ms?.nissExtreme === true);
  const t2Bal = liqRows.filter(t => completeSessions.has(t.date) && isValidRthFire(t) && t.v?.spStress === true && t.ms?.nissBalanced === true);

  const t1 = { id: 'T1_ABV_OR5_FADE', ...dayBlockedDiffOneSided(mkArr(t1Calm), mkArr(t1Ext), 'BF_T1') };
  const t2 = { id: 'T2_NISS_LIQ_RTH_STRESS', ...dayBlockedDiffOneSided(mkArr(t2Ext), mkArr(t2Bal), 'BF_T2') };
  // Holm m = 3 (prereg amended 12-02 ~22:50: T3 = advance-decline speed -> T5A 2h residual, computed by
  // scripts/stat_model/next_tests/breadth_t3_forward.py --read into scratch/breadth_forward/t3_read.json; required, fails closed)
  const t3Path = path.join(outDir, 't3_read.json');
  if (!fs.existsSync(t3Path)) throw new Error(`T3 read missing: ${t3Path} (run breadth_t3_forward.py --read first)`);
  const t3 = JSON.parse(fs.readFileSync(t3Path, 'utf8'));
  if (!(Number.isFinite(t3.rawP) && Number.isFinite(t3.diff))) throw new Error('T3 read malformed');
  const holmP = holmAdjust([t1.rawP, t2.rawP, t3.rawP]);
  t1.holmP = holmP[0];
  t1.passed = t1.holmP <= HOLM_ALPHA && t1.diff > 0;
  t2.holmP = holmP[1];
  t2.passed = t2.holmP <= HOLM_ALPHA && t2.diff > 0;
  t3.holmP = holmP[2];
  t3.passed = t3.holmP <= HOLM_ALPHA && t3.diff > 0;

  const readReport = {
    lookId: lookRes.id,
    window: summary.window,
    tests: [t1, t2, t3],
    descriptives: {
      T1_groupMeans: { abvCalm: { n: t1.nA, mean: t1.meanA }, abvExtreme: { n: t1.nB, mean: t1.meanB } },
      T2_groupMeans: { nissExtreme: { n: t2.nA, mean: t2.meanA }, nissBalanced: { n: t2.nB, mean: t2.meanB } },
    },
  };
  fs.writeFileSync(path.join(outDir, 'read_result.json'), JSON.stringify(readReport, null, 2));
  console.log('[breadth_forward] --read RESULT:', JSON.stringify(readReport, null, 2));
  return { summary, readReport };
}

const isMain = process.argv[1] && pathToFileURL(path.resolve(process.argv[1])).href === import.meta.url;
if (isMain) {
  const readMode = process.argv.includes('--read');
  runForward({ readMode })
    .then(() => process.exit(process.exitCode || 0))
    .catch(err => {
      console.error(err);
      process.exit(1);
    });
}
