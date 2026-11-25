// Hydrogen J102 (Part A): OVERNIGHT_ORDERFLOW_* 200-pt ($400) vs 400-pt ($800) stop replay on non-sealed history.
// Prereg: docs/OVN_ORDERFLOW_200PT_STOP_PREREG_20261125.md
import { writeFileSync } from 'node:fs';
import { query, default as pool } from '../server/db.js';
import { detectRotationLegs } from '../server/services/rotationDetector.js';
import { OVN_ORDERFLOW_MIN_LEGS } from '../server/services/overnightOrderflowEntryDetector.js';

const DOLLAR_PER_PT = 2.0;
const COMMISSION = 2.0;
const EXIT_TIME = '14:30';
const SEALED_START = '2025-05-17';
const SEALED_END = '2026-06-14';
const END_DATE = '2026-11-25';

function getNqRollWeekDates(year) {
  const excluded = new Set();
  for (const month of [2, 5, 8, 11]) {
    const d = new Date(year, month, 1);
    const thursdays = [], fridays = [];
    while (d.getMonth() === month) {
      if (d.getDay() === 4) thursdays.push(new Date(d));
      if (d.getDay() === 5) fridays.push(new Date(d));
      d.setDate(d.getDate() + 1);
    }
    const secondThursday = thursdays[1], thirdFriday = fridays[2];
    const mondayBefore = new Date(thirdFriday); mondayBefore.setDate(mondayBefore.getDate() - 4);
    const curr = new Date(secondThursday);
    while (curr <= mondayBefore) { excluded.add(curr.toISOString().slice(0, 10)); curr.setDate(curr.getDate() + 1); }
  }
  return excluded;
}
const excludedDates = new Set();
for (let y = 2023; y <= 2027; y++) getNqRollWeekDates(y).forEach((d) => excludedDates.add(d));

function minSince6pm(isoDate, timeStr, tDay) {
  const [hh, mm] = timeStr.split(':').map(Number);
  if (isoDate < tDay) return (hh - 18) * 60 + mm;
  return 360 + hh * 60 + mm;
}

function isNonSealed(tDay) {
  return tDay >= '2023-03-01' && tDay < END_DATE && !(tDay >= SEALED_START && tDay <= SEALED_END);
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function blockBootstrapCI90(vals, nBoot = 5000, block = 5, seed = 20261125) {
  const N = vals.length;
  if (N === 0) return [null, null];
  const rng = mulberry32(seed);
  const means = [];
  for (let b = 0; b < nBoot; b++) {
    let sum = 0, cnt = 0;
    while (cnt < N) {
      const s = Math.floor(rng() * N);
      for (let k = 0; k < block && s + k < N && cnt < N; k++) {
        sum += vals[s + k];
        cnt++;
      }
    }
    means.push(sum / N);
  }
  means.sort((a, b) => a - b);
  return [
    +means[Math.floor(0.05 * nBoot)].toFixed(2),
    +means[Math.floor(0.95 * nBoot)].toFixed(2),
  ];
}

function summarize(trades, stopDist) {
  const pnls = trades.map((t) => {
    const stopped = t.maeAtExit >= stopDist;
    const pts = stopped ? -stopDist : (t.exitClose - t.entryPrice) * t.direction;
    return { usd: pts * DOLLAR_PER_PT - COMMISSION, stopped, tDay: t.tDay };
  });
  const n = pnls.length;
  const net = pnls.reduce((a, b) => a + b.usd, 0);
  const mean = n ? net / n : 0;
  const wr = n ? pnls.filter((p) => p.usd > 0).length / n : 0;
  const worst = n ? Math.min(...pnls.map((p) => p.usd)) : 0;
  const stoppedPct = n ? (100 * pnls.filter((p) => p.stopped).length) / n : 0;
  let eq = 0, peak = 0, maxDd = 0;
  for (const p of pnls) {
    eq += p.usd;
    if (eq > peak) peak = eq;
    if (peak - eq > maxDd) maxDd = peak - eq;
  }
  const mid = Math.floor(n / 2);
  const h1 = pnls.slice(0, mid);
  const h2 = pnls.slice(mid);
  const pre = pnls.filter((p) => p.tDay < SEALED_START);
  const post = pnls.filter((p) => p.tDay > SEALED_END);
  const avg = (arr) => (arr.length ? +(arr.reduce((a, b) => a + b.usd, 0) / arr.length).toFixed(2) : null);
  const sum = (arr) => (arr.length ? +arr.reduce((a, b) => a + b.usd, 0).toFixed(2) : null);
  return {
    stopDist,
    n,
    netUsd: +net.toFixed(2),
    meanUsd: +mean.toFixed(2),
    winRate: +(wr * 100).toFixed(1),
    worstUsd: +worst.toFixed(2),
    maxDdUsd: +maxDd.toFixed(2),
    stoppedPct: +stoppedPct.toFixed(1),
    h1: { n: h1.length, netUsd: sum(h1), meanUsd: avg(h1) },
    h2: { n: h2.length, netUsd: sum(h2), meanUsd: avg(h2) },
    preSeal: { n: pre.length, netUsd: sum(pre), meanUsd: avg(pre) },
    postSeal: { n: post.length, netUsd: sum(post), meanUsd: avg(post) },
    pnls: pnls.map((p) => p.usd),
  };
}

async function main() {
  // Query strictly outside the sealed window 2025-05-17..2026-06-14
  const res = await query(`
    SELECT ts AT TIME ZONE 'America/New_York' as ts_et, open, high, low, close, bid_volume, ask_volume
    FROM price_bars_primary
    WHERE symbol = 'NQ'
      AND ts >= '2023-03-01 00:00:00'
      AND ts < '2026-11-25 00:00:00'
      AND (ts < '2025-05-16 18:00:00' OR ts >= '2026-06-14 18:00:00')
    ORDER BY ts ASC
  `);
  const bars = res.rows.map((b, idx) => {
    const d = new Date(b.ts_et + 'Z');
    return {
      idx, ts: d, isoDate: d.toISOString().slice(0, 10), timeStr: d.toISOString().slice(11, 16),
      dayOfWeek: d.getUTCDay(), open: Number(b.open), high: Number(b.high), low: Number(b.low), close: Number(b.close),
      bid_volume: Number(b.bid_volume || 0), ask_volume: Number(b.ask_volume || 0),
    };
  });

  const days = new Map();
  for (const bar of bars) {
    let tDay = bar.isoDate;
    if (bar.timeStr >= '18:00') {
      const nextD = new Date(bar.ts); nextD.setUTCDate(nextD.getUTCDate() + (bar.dayOfWeek === 5 ? 3 : 1)); tDay = nextD.toISOString().slice(0, 10);
    } else if (bar.dayOfWeek === 0) {
      const nextD = new Date(bar.ts); nextD.setUTCDate(nextD.getUTCDate() + 1); tDay = nextD.toISOString().slice(0, 10);
    } else if (bar.dayOfWeek === 6) {
      const nextD = new Date(bar.ts); nextD.setUTCDate(nextD.getUTCDate() + 2); tDay = nextD.toISOString().slice(0, 10);
    }
    if (!days.has(tDay)) days.set(tDay, { overnight: [], rth: [] });
    if (bar.timeStr >= '09:30' && bar.timeStr < '16:00') {
      if (tDay === bar.isoDate) days.get(tDay).rth.push(bar);
    } else {
      days.get(tDay).overnight.push(bar);
    }
  }

  const trades = [];
  for (const [tDay, data] of days.entries()) {
    if (!isNonSealed(tDay) || excludedDates.has(tDay)) continue;
    const rth = data.rth, ov = data.overnight;
    if (rth.length < 300) continue;
    ov.sort((a, b) => a.ts - b.ts); rth.sort((a, b) => a.ts - b.ts);
    const validOv = ov.filter((b) => (b.isoDate < tDay && b.timeStr >= '18:00') || (b.isoDate === tDay && b.timeStr < '09:30'));
    if (validOv.length < 100) continue;
    validOv.sort((a, b) => minSince6pm(a.isoDate, a.timeStr, tDay) - minSince6pm(b.isoDate, b.timeStr, tDay));

    const bars12am = validOv.filter((b) => minSince6pm(b.isoDate, b.timeStr, tDay) <= 360);
    if (detectRotationLegs(bars12am).length < OVN_ORDERFLOW_MIN_LEGS) continue;

    const bars9pm = validOv.filter((b) => minSince6pm(b.isoDate, b.timeStr, tDay) <= 180);
    if (bars9pm.length < 5) continue;
    let ask = 0, bid = 0;
    for (const b of bars9pm) { ask += b.ask_volume; bid += b.bid_volume; }
    const share9pm = (ask + bid) > 0 ? ask / (ask + bid) : 0.5;
    const direction = share9pm > 0.5 ? 1 : -1;

    const after12am = validOv.filter((b) => minSince6pm(b.isoDate, b.timeStr, tDay) >= 360);
    if (!after12am.length) continue;
    const entryBar = after12am[0];
    const entryPrice = entryBar.open;

    const exitMatch = rth.find((b) => b.timeStr >= EXIT_TIME) || rth[rth.length - 1];
    const exitIdx = exitMatch.idx;
    let maeSoFar = 0;
    for (let barPtr = entryBar.idx; barPtr <= exitIdx; barPtr++) {
      const b = bars[barPtr];
      if (!b) continue;
      const adverse = direction === 1 ? (entryPrice - b.low) : (b.high - entryPrice);
      if (adverse > maeSoFar) maeSoFar = adverse;
    }
    trades.push({ tDay, direction, entryPrice, maeAtExit: maeSoFar, exitClose: bars[exitIdx].close });
  }
  trades.sort((a, b) => a.tDay.localeCompare(b.tDay));

  const s400 = summarize(trades, 400);
  const s200 = summarize(trades, 200);
  const diffs = s200.pnls.map((v, i) => v - s400.pnls[i]);
  const diffMean = +(diffs.reduce((a, b) => a + b, 0) / diffs.length).toFixed(2);
  const diffNet = +diffs.reduce((a, b) => a + b, 0).toFixed(2);
  const diffCi90 = blockBootstrapCI90(diffs, 5000, 5, 20261125);
  const mid = Math.floor(diffs.length / 2);
  const diffH1 = +(diffs.slice(0, mid).reduce((a, b) => a + b, 0) / mid).toFixed(2);
  const diffH2 = +(diffs.slice(mid).reduce((a, b) => a + b, 0) / (diffs.length - mid)).toFixed(2);

  delete s400.pnls;
  delete s200.pnls;

  const out = {
    window: '2023-03-01..2025-05-16 + 2026-06-15..2026-11-24 (non-sealed)',
    exitTime: EXIT_TIME,
    s400,
    s200,
    diff_200_minus_400: { meanUsd: diffMean, netUsd: diffNet, ci90: diffCi90, h1MeanUsd: diffH1, h2MeanUsd: diffH2 },
  };
  writeFileSync('reports/ovn_orderflow_200pt_stop_2026-11-25.json', JSON.stringify(out, null, 2));
  console.log(JSON.stringify(out, null, 2));
  await pool.end();
}

main().catch((e) => { console.error(e); process.exit(1); });
