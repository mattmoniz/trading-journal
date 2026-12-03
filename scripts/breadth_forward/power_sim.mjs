import { hashSeed, mulberry32 } from '../../server/services/rigorDiagnostics.js';
import { holmAdjust } from '../backtest_multi_feed_ablation_20261119.mjs';

const SESSIONS = 120;
const TRIALS = 2000;
const ALPHA = 0.10;

// Empirical fire rates (per RTH session) and per-trade SDs ($) from the 11-19 history window (103 RTH sessions)
const PARAMS = {
  T1: {
    name: 'T1_ABV_OR5_FADE',
    nA: Math.round(1.291 * SESSIONS), // ~155
    nB: Math.round(2.544 * SESSIONS), // ~305
    sdA: 78.61,
    sdB: 75.59,
    histDiff: 14.39,
  },
  T2: {
    name: 'T2_NISS_LIQ_RTH_STRESS',
    nA: Math.round(1.262 * SESSIONS), // ~151
    nB: Math.round(0.990 * SESSIONS), // ~119
    sdA: 162.07,
    sdB: 145.04,
    histDiff: 48.84,
  },
};

function randn(rng) {
  const u1 = Math.max(1e-12, rng());
  const u2 = rng();
  return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
}

// Normal CDF approximation (Abramowitz & Stegun 7.1.26)
function normCdf(z) {
  const t = 1 / (1 + 0.2316419 * Math.abs(z));
  const d = 0.3989422804014327 * Math.exp(-0.5 * z * z);
  const p = d * t * (0.31938153 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))));
  return z > 0 ? 1 - p : p;
}

function simPower(testSpec, delta, otherRawPMode = 'null', seedStr = 'power') {
  const rng = mulberry32(hashSeed(`${seedStr}_${testSpec.name}_${delta}_${otherRawPMode}`));
  let passHolm = 0;
  let passRaw05 = 0;
  const se = Math.sqrt((testSpec.sdA ** 2) / testSpec.nA + (testSpec.sdB ** 2) / testSpec.nB);

  for (let i = 0; i < TRIALS; i++) {
    let sA = 0, sB = 0;
    for (let k = 0; k < testSpec.nA; k++) sA += delta + testSpec.sdA * randn(rng);
    for (let k = 0; k < testSpec.nB; k++) sB += testSpec.sdB * randn(rng);
    const diff = (sA / testSpec.nA) - (sB / testSpec.nB);
    const z = diff / se;
    const p1 = 1 - normCdf(z);
    if (p1 < ALPHA / 2) passRaw05++;
    const pOther = otherRawPMode === 'null' ? rng() : 0.01;
    const [h1] = holmAdjust([p1, pOther]);
    if (h1 < ALPHA) passHolm++;
  }
  return {
    delta,
    se: +se.toFixed(2),
    powerHolmWorstCase: +(passRaw05 / TRIALS).toFixed(3),
    powerHolmVsNull: +(passHolm / TRIALS).toFixed(3),
  };
}

function findMde(testSpec) {
  let lo = 1, hi = 120;
  let mdeWorst = null;
  let mdeVsNull = null;
  for (let d = 5; d <= 100; d += 1) {
    const r = simPower(testSpec, d, 'null', 'mde_scan');
    if (mdeVsNull === null && r.powerHolmVsNull >= 0.80) mdeVsNull = r;
    if (mdeWorst === null && r.powerHolmWorstCase >= 0.80) mdeWorst = r;
  }
  const atHist = simPower(testSpec, testSpec.histDiff, 'null', 'hist');
  return {
    test: testSpec.name,
    sessions: SESSIONS,
    nA: testSpec.nA,
    nB: testSpec.nB,
    sdA: testSpec.sdA,
    sdB: testSpec.sdB,
    mde80_Holm_vsNull: mdeVsNull,
    mde80_Holm_worstCaseBonferroni: mdeWorst,
    powerAt1119Effect: atHist,
  };
}

const results = [findMde(PARAMS.T1), findMde(PARAMS.T2)];
console.log(JSON.stringify(results, null, 2));
