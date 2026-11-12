// Prereg amendment A31 (docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md): the live overnight breakout-fade ("sweep reversal") rule on explore Globex bars, via its
// exported function breakoutFadeCandidates() (hr-022); are monthly levels better than weekly ones (the user's prior-month-low confluence question)? 2 counted tests.
// Stages: test | count (fires only, no outcome) | run (one look, family fable_review_overnight_breakout_fade_20261112).
// Usage: node scripts/fable_review_20261112/overnight_breakout_fade.mjs <stage>
import assert from 'node:assert/strict';
import { query } from '../../server/db.js';
import { loadBars, lb } from '../lib/pocJoinLoader.mjs';
import { breakoutFadeCandidates } from '../../server/services/overnightBreakoutFade.js';

const FROM = '2023-04-04', TO = '2025-05-16', STOP = 45, TARGET = 90, TICK = 0.25, SEED = 20261112, DRAWS = 10000;
const LEVELS = ['3M_VAL', '3M_POC', 'WS1', 'PM_POC', 'MPP', 'MONTHLY_OPEN', '10D_IB_MID', 'WR1', 'WEEKLY_OPEN', 'WEEKLY_VWAP', 'PW_VAH', 'PW_VAL', 'PW_POC', 'PW_HIGH', 'PW_LOW', 'WR2', 'WS2', 'MONTHLY_VWAP', 'PM_VAH', 'PM_VAL', 'PM_HIGH', 'PM_LOW', 'MR1', 'MR2', 'MS1', 'MS2'];
export const group = (n) => (/^(3M_|PM_|MONTHLY_)/.test(n) || ['MPP', 'MR1', 'MR2', 'MS1', 'MS2'].includes(n) ? 'MONTHLY' : (/^(PW_|WEEKLY_)/.test(n) || ['WR1', 'WR2', 'WS1', 'WS2'].includes(n) ? 'WEEKLY' : 'OTHER'));
const usd = (p) => 2 * p - 2;
const quantile = (a, q) => { const v = [...a].sort((x, y) => x - y); const p = (v.length - 1) * q, lo = Math.floor(p), hi = Math.ceil(p); return v[lo] + (v[hi] - v[lo]) * (p - lo); };
const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;

/** Trade from the trigger bar's close at bar i, side d (+1 long / -1 short), bars i+1 .. last; returns points. */
export function sim(B, i, last, d, stop = STOP, target = TARGET) {
  const entry = B.C[i], sp = entry - d * stop, tp = entry + d * target;
  for (let j = i + 1; j <= last; j++) {
    if (d * (B.O[j] - sp) <= 0) return d * (B.O[j] - entry);                                 // gapped through the stop: the bar open
    if ((d === 1 && B.L[j] <= sp) || (d === -1 && B.H[j] >= sp)) return d * (sp - d * TICK - entry);
    if ((d === 1 && B.H[j] >= tp) || (d === -1 && B.L[j] <= tp)) return d * (tp - entry);
  }
  return d * (B.C[last] - entry);
}

function tests() {
  assert.equal(group('PM_LOW'), 'MONTHLY'); assert.equal(group('3M_POC'), 'MONTHLY'); assert.equal(group('MS2'), 'MONTHLY'); assert.equal(group('PW_HIGH'), 'WEEKLY'); assert.equal(group('WS1'), 'WEEKLY'); assert.equal(group('10D_IB_MID'), 'OTHER');
  const B = { O: [100, 100, 99, 50], H: [100, 101, 99, 51], L: [100, 98, 9, 49], C: [100, 99, 10, 50] };
  assert.equal(sim(B, 0, 3, -1, 5, 80), 80, 'short from 100, target 20 reached on bar 2 (low 9): +80 points');
  assert.equal(sim({ O: [100, 106], H: [100, 107], L: [100, 105], C: [100, 106] }, 0, 1, -1, 5, 80), -6, 'gap through the stop fills at the open');
  assert.equal(sim({ O: [100, 101], H: [100, 105.5], L: [100, 100], C: [100, 101] }, 0, 1, -1, 5, 80), -5.25, 'stop touched, a tick worse');
  const bars = []; for (let k = 0; k < 10; k++) bars.push({ high: 100.5, low: 99.5, close: 99.8 }); bars.push({ high: 103, low: 100.2, close: 102.9 });
  const c = breakoutFadeCandidates({ recentBars: bars, levels: [{ levelName: 'PM_LOW', displayName: 'PM Low' }], widerLevelPrices: { PM_LOW: 100 }, widerOptMap: {}, flatStop: 45, flatTarget: 90 });
  assert.equal(c.length, 1); assert.equal(c[0].dir, 'SHORT'); assert.equal(c[0].type, 'PM_LOW_SWEEP_REVERSAL_SHORT_OVERNIGHT');
  console.log('unit tests: all pass');
}

export async function collect(withOutcome, from = FROM, to = TO) {   // from / to: A33 (2026-11-12) reuses this exact loop on a fresh window; defaults = A31
  const B = await loadBars(from, to); const lv = new Map();
  for (const r of (await query(`SELECT trade_date::text d, level_name n, price::float p FROM level_prices WHERE level_name = ANY($1) AND trade_date >= $2::date - 40 AND trade_date <= $3 ORDER BY trade_date`, [LEVELS, from, to])).rows) (lv.get(r.d) || lv.set(r.d, {}).get(r.d))[r.n] = r.p;
  const lvDates = [...lv.keys()].sort(); const levels = LEVELS.map((n) => ({ levelName: n, displayName: n }));
  const fires = []; const days = []; for (let i = 0; i < B.TS.length; i++) { const d = B.TS[i].slice(0, 10); if (days[days.length - 1] !== d) days.push(d); }
  for (const td of days.filter((d) => d >= from && d <= to)) {
    const prev = days[days.indexOf(td) - 1]; if (!prev) continue;
    const a = lb(B.TS, prev + ' 18:30:00'), z = lb(B.TS, td + ' 09:25:00'), flat = lb(B.TS, td + ' 09:30:00') - 1; if (z - a < 120 || flat <= a) continue;
    const ld = lvDates[lb(lvDates, td + 'z') - 1]; if (!ld) continue; const prices = lv.get(ld); const seen = new Set();
    for (let i = a; i < z; i++) {
      const w0 = Math.max(lb(B.TS, prev + ' 18:00:00'), i - 119), recent = []; for (let k = w0; k <= i; k++) recent.push({ high: B.H[k], low: B.L[k], close: B.C[k] });
      for (const c of breakoutFadeCandidates({ recentBars: recent, levels, widerLevelPrices: prices, widerOptMap: {}, flatStop: STOP, flatTarget: TARGET })) {
        const lvl = c.levelBase.replace('_SWEEP_REVERSAL', ''); if (seen.has(lvl)) continue; seen.add(lvl);
        const d = c.dir === 'LONG' ? 1 : -1, rec = { night: td, lvl, grp: group(lvl), d, ts: B.TS[i] };
        if (withOutcome) { rec.fade = usd(sim(B, i, flat, d)); rec.flip = usd(sim(B, i, flat, -d)); }
        fires.push(rec);
      }
    }
  }
  return fires;
}

function boot(rows, fn) {
  const nights = [...new Set(rows.map((r) => r.night))].sort(), by = new Map(nights.map((d) => [d, []])); for (const r of rows) by.get(r.night).push(r);
  let s = SEED; const rnd = () => { s = (s * 1103515245 + 12345) % 2147483648; return s / 2147483648; }; const out = [];
  for (let b = 0; b < DRAWS; b++) { const pick = []; for (let k = 0; k < nights.length; k++) pick.push(...by.get(nights[Math.floor(rnd() * nights.length)])); const v = fn(pick); if (Number.isFinite(v)) out.push(v); }
  return out;
}
function line(tag, rows, fn) {
  const v = fn(rows), B = boot(rows, fn), nights = [...new Set(rows.map((r) => r.night))].sort(), half = nights[Math.floor(nights.length / 2)];
  const best = [...rows.reduce((m, r) => m.set(r.night, (m.get(r.night) || 0) + (r.grp === 'MONTHLY' ? r.fade : 0) + (fn === dif ? 0 : 0)), new Map())].sort((x, y) => y[1] - x[1]).slice(0, 5).map((x) => x[0]);
  const nb = fn(rows.filter((r) => !best.includes(r.night)));
  console.log(`  ${tag.padEnd(46)} ${v.toFixed(2)} [${quantile(B, 0.05).toFixed(2)}, ${quantile(B, 0.95).toFixed(2)}] p ${(B.filter((x) => x <= 0).length / B.length).toFixed(4)} | halves ${fn(rows.filter((r) => r.night < half)).toFixed(2)} / ${fn(rows.filter((r) => r.night >= half)).toFixed(2)} | without the 5 best nights ${nb.toFixed(2)}`);
  return { v, p: B.filter((x) => x <= 0).length / B.length, h: [fn(rows.filter((r) => r.night < half)), fn(rows.filter((r) => r.night >= half))], nb };
}
const monthly = (rows) => mean(rows.filter((r) => r.grp === 'MONTHLY').map((r) => r.fade));
const dif = (rows) => monthly(rows) - mean(rows.filter((r) => r.grp === 'WEEKLY').map((r) => r.fade));

async function main() {
  const st = process.argv[2] || 'test'; tests(); if (st === 'test') return;
  const F = await collect(st === 'run'); const cnt = (g) => F.filter((r) => r.grp === g).length;
  console.log(`explore ${FROM}..${TO}: fires ${F.length} on ${new Set(F.map((r) => r.night)).size} nights | MONTHLY ${cnt('MONTHLY')} WEEKLY ${cnt('WEEKLY')} OTHER ${cnt('OTHER')} | shorts ${F.filter((r) => r.d === -1).length}`);
  if (st !== 'run') return;
  console.log('\nCOUNTED (dollars per trade, flat 45 / 90, 1 MNQ):');
  const a = line('T22a MONTHLY-level fades', F, monthly), b = line('T22b MONTHLY minus WEEKLY', F, dif);
  const ps = [a.p, b.p], o = [0, 1].sort((x, y) => ps[x] - ps[y]), adj = [0, 0]; let mx = 0; o.forEach((i, r) => { mx = Math.max(mx, Math.min(1, ps[i] * (2 - r))); adj[i] = mx; });
  [['T22a', a, adj[0]], ['T22b', b, adj[1]]].forEach(([n, x, p]) => console.log(`  ${n}: Holm p ${p.toFixed(4)}; LEAD: ${p < 0.10 && Math.min(...x.h) > 0 && x.nb > 0}`));
  console.log('\nDESCRIPTIVE');
  for (const g of ['MONTHLY', 'WEEKLY', 'OTHER']) { const x = F.filter((r) => r.grp === g); if (x.length) console.log(`  ${g.padEnd(8)} N ${String(x.length).padStart(4)} fade ${mean(x.map((r) => r.fade)).toFixed(2)} win share ${(x.filter((r) => r.fade > 0).length / x.length).toFixed(2)} | go-with placebo ${mean(x.map((r) => r.flip)).toFixed(2)}`); }
  console.log(`  ALL      N ${F.length} fade ${mean(F.map((r) => r.fade)).toFixed(2)} win share ${(F.filter((r) => r.fade > 0).length / F.length).toFixed(2)} (the 2026-08-25 claim: +109.79, 0.747; live: 3 wins in 15)`);
  const pm = F.filter((r) => r.lvl === 'PM_LOW' || r.lvl === 'PM_HIGH'); if (pm.length) console.log(`  PM_LOW / PM_HIGH alone: N ${pm.length} fade ${mean(pm.map((r) => r.fade)).toFixed(2)} win share ${(pm.filter((r) => r.fade > 0).length / pm.length).toFixed(2)}`);
  const by = {}; for (const r of F) (by[r.lvl] ||= []).push(r.fade); console.log('  by level (N, mean):', Object.entries(by).sort((x, y) => y[1].length - x[1].length).map(([k, v]) => `${k} ${v.length} ${mean(v).toFixed(0)}`).join(' | '));
}
if (import.meta.url === `file://${process.argv[1]}`) main().then(() => process.exit(0)).catch((e) => { console.error(e); process.exit(1); });
