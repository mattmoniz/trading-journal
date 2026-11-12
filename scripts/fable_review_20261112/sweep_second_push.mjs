// Prereg amendment A28 (docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md; blueprint C of docs/STRATEGY_REVIEW_V31_ANSWER_20261111.md): the merged sweep rule's
// fires on explore 1-minute bars (its own exported evaluateSweepReversal, hr-022), arm 1 (enter at the first reclaim) against arm 2 (wait for a second push beyond the
// first extreme and a second reclaim) and the control (arm 1's exit with arm 2's entry price). 1 counted test, a pass is a LEAD only.
// Stages: test | count (fires only, no outcome) | run (one look, family fable_review_sweep_second_push_20261112).
// Usage: node scripts/fable_review_20261112/sweep_second_push.mjs <stage>
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { query } from '../../server/db.js';
import { loadBars, sessionIndex, lb } from '../lib/pocJoinLoader.mjs';
import { isInsideNqRollWeek } from '../../server/services/acdShared.js';
import { evaluateSweepReversal } from '../../server/services/sweepReversalMerged.js';

const FROM = '2023-04-04', TO = '2025-05-16', TICK = 0.25, STOP = 68, TARGET = 250, MIN_CAND = 500, MIN_W = 30, SEED = 20261112, DRAWS = 10000;
const TABLE = ['PD_POC', 'PD_VAH', 'PD_VAL', 'FLOOR_PIVOT', 'FLOOR_R1', 'FLOOR_S1', 'OR5_HIGH', 'OR5_LOW'];
const OUT = new URL('../../scratch/fable_review_20261112/', import.meta.url).pathname;
const usd = (pts) => pts * 2 - 2;
export const quantile = (a, q) => { const v = [...a].sort((x, y) => x - y); if (!v.length) return null; const p = (v.length - 1) * q, lo = Math.floor(p), hi = Math.ceil(p); return v[lo] + (v[hi] - v[lo]) * (p - lo); };

/** One trade from entry bar e (enter at O[e] +/- 1 tick) with the calibrated stop/target, out at the bar index `flat` open at the latest. Returns { pts, exitIdx, exitPx, why }. */
export function simTrade(D, e, d, flat, stop = STOP, target = TARGET) {
  const entry = D.O[e] + d * TICK, sp = entry - d * stop, tp = entry + d * target;
  for (let j = e; j <= flat; j++) {
    if (j === flat) return { entry, pts: d * (D.O[j] - d * TICK - entry), exitIdx: j, exitPx: D.O[j] - d * TICK, why: 'TIME' };
    if (j > e && d * (D.O[j] - sp) <= 0) return { entry, pts: d * (D.O[j] - d * TICK - entry), exitIdx: j, exitPx: D.O[j] - d * TICK, why: 'STOP_GAP' };
    if ((d === 1 && D.L[j] <= sp) || (d === -1 && D.H[j] >= sp)) return { entry, pts: d * (sp - d * TICK - entry), exitIdx: j, exitPx: sp - d * TICK, why: 'STOP' };
    if ((d === 1 && D.H[j] >= tp + TICK) || (d === -1 && D.L[j] <= tp - TICK)) return { entry, pts: d * (tp - entry), exitIdx: j, exitPx: tp, why: 'TARGET' };
  }
  return null;
}

/** Arm 2: after fire bar i, the first bar trading beyond `extreme` (any amount), then the first bar from there closing back inside `level`; entry bar = that bar + 1. Deadline = last bar index allowed for the reclaim. */
export function secondReclaim(D, i, d, level, extreme, deadline) {
  let pushed = false;
  for (let j = i + 1; j <= deadline; j++) {
    if (!pushed && ((d === 1 && D.L[j] < extreme) || (d === -1 && D.H[j] > extreme))) pushed = true;
    if (pushed && ((d === 1 && D.C[j] > level) || (d === -1 && D.C[j] < level))) return j;
  }
  return null;
}

function tests() {
  const D = { O: [100, 100, 101, 99, 95, 96, 98, 100, 103, 104], H: [101, 101, 102, 100, 96, 99, 101, 104, 105, 106], L: [99, 98, 99, 94, 93, 95, 97, 99, 102, 103], C: [100, 100, 100, 95, 95, 98, 100.5, 103, 104, 105] };
  assert.equal(secondReclaim(D, 2, 1, 100, 98, 9), 6, 'pushes below 98 at bar 3, first close back above 100 at bar 6');
  assert.equal(secondReclaim(D, 2, 1, 100, 98, 5), null, 'deadline before the reclaim');
  assert.equal(secondReclaim(D, 2, 1, 100, 90, 9), null, 'never beyond the first extreme');
  const t = simTrade(D, 2, 1, 9, 3, 2.5); assert.equal(t.why, 'STOP'); assert.equal(t.pts, -3.25, 'long from 101.25, stop 98.25 touched on bar 3, filled a tick worse');
  const g = simTrade({ O: [100, 90], H: [100, 91], L: [100, 89], C: [100, 90] }, 0, 1, 1, 5, 50); assert.equal(g.why, 'TIME', 'flat bar reached first');
  const u = simTrade({ O: [100, 100, 120], H: [100, 100, 121], L: [100, 100, 119], C: [100, 100, 120] }, 0, 1, 2, 5, 10); assert.equal(u.why, 'TIME');
  const tg = simTrade({ O: [100, 101, 112], H: [100, 111, 113], L: [100, 100, 111], C: [100, 110, 112] }, 0, 1, 2, 5, 10); assert.equal(tg.why, 'TARGET'); assert.equal(tg.pts, 10);
  assert.equal(quantile([1, 2, 3, 4], 0.5), 2.5); assert.equal(usd(10), 18);
  console.log('unit tests: all pass');
}

async function collect(withOutcome) {
  const D = await loadBars(FROM, TO), S = sessionIndex(D); const idx = new Map(); for (let i = 0; i < D.TS.length; i++) idx.set(D.TS[i], i);
  const lvl = new Map(); for (const r of (await query(`SELECT trade_date::text d, level_name n, price::float p FROM level_prices WHERE level_name = ANY($1) AND trade_date >= $2 AND trade_date <= $3`, [TABLE, FROM, TO])).rows) (lvl.get(r.d) || lvl.set(r.d, {}).get(r.d))[r.n] = r.p;
  const cand = [], fires = [], gaps = []; let skipped = 0;
  for (const d of S.dates.filter((x) => x >= FROM && x <= TO)) {
    if (isInsideNqRollWeek(d) || !lvl.has(d)) { skipped++; continue; }
    const [a] = S.rth.get(d), atr = S.atr20(d), j = S.dates.indexOf(d); if (!(atr > 0) || j < 1) { skipped++; continue; }
    const L = { ...lvl.get(d) }; let onl = Infinity, onh = -Infinity; for (let k = lb(D.TS, d + ' 00:00:00'); k < a; k++) { onl = Math.min(onl, D.L[k]); onh = Math.max(onh, D.H[k]); }
    L.ONL = Number.isFinite(onl) ? onl : null; L.ONH = Number.isFinite(onh) ? onh : null;
    const [pa, pb] = S.rth.get(S.dates[j - 1]); let lo = Infinity, hi = -Infinity; for (let k = pa; k < pb; k++) { lo = Math.min(lo, D.L[k]); hi = Math.max(hi, D.H[k]); } L.PD_LOW = lo; L.PD_HIGH = hi;
    let il = Infinity, ih = -Infinity; for (let k = a; k < a + 60; k++) { il = Math.min(il, D.L[k]); ih = Math.max(ih, D.H[k]); } L.IB_LOW = il; L.IB_HIGH = ih;
    const cutoff = cand.length >= MIN_CAND ? quantile(cand, 0.8) : null;                         // from EARLIER sessions only
    const i0 = idx.get(d + ' 10:00:00') ?? lb(D.TS, d + ' 10:00:00'), i1 = idx.get(d + ' 15:55:00') ?? lb(D.TS, d + ' 15:55:00'), flat = idx.get(d + ' 15:58:00') ?? lb(D.TS, d + ' 15:58:00');
    const blocked = new Set(), last10 = {}, prevKey = {}, todayCand = [];
    for (let i = i0; i <= i1 && i < flat; i++) {
      if (D.TS[i].slice(0, 10) !== d) break;
      const bars = []; for (let k = Math.max(0, i - 80); k <= i; k++) bars.push({ high: D.H[k], low: D.L[k] });
      const etMin = +D.TS[i].slice(11, 13) * 60 + +D.TS[i].slice(14, 16);
      const c = evaluateSweepReversal({ levels: L, bars, price: D.C[i], atr20: atr, etMin, requireTight: false });   // candidate pool for the rolling cutoff (calibration form)
      const key = c ? c.name + c.dir : null;
      if (c && prevKey.k !== key && (last10[c.dir] == null || etMin - last10[c.dir] >= 10)) { todayCand.push(c.drive); last10[c.dir] = etMin; }
      prevKey.k = key;
      if (cutoff == null || blocked.size === 2) continue;
      const f = evaluateSweepReversal({ levels: L, bars, price: D.C[i], atr20: atr, etMin, blockedDirs: blocked, cutoff, requireTight: true });
      if (!f) continue;
      blocked.add(f.dir); const s = f.dir === 'LONG' ? 1 : -1, rec = { d, i, etMin, s, name: f.name, level: f.level, extreme: f.extreme, drive: f.drive };
      if (withOutcome) {
        const W = gaps.length >= MIN_W ? Math.round(quantile(gaps, 0.5)) : null, dl = W == null ? i1 : Math.min(i1, i + W);
        const a1 = simTrade(D, i + 1, s, flat); const r2 = secondReclaim(D, i, s, f.level, f.extreme, dl);
        const a2 = r2 != null && r2 + 1 < flat ? simTrade(D, r2 + 1, s, flat) : null;
        const full = secondReclaim(D, i, s, f.level, f.extreme, i1); if (full != null) rec.gapBars = full - i;   // history for the rolling deadline (any second reclaim of this fire)
        Object.assign(rec, { W, a1: usd(a1.pts), a1why: a1.why, a1min: a1.exitIdx - (i + 1), a2: a2 ? usd(a2.pts) : null, a2why: a2?.why ?? null,
          ctl: a2 ? usd(s * (a1.exitPx - a2.entry)) : null });
      }
      fires.push(rec);
    }
    for (const r of fires.filter((x) => x.d === d && x.gapBars != null)) gaps.push(r.gapBars);   // a session's second reclaims enter the history after the session
    cand.push(...todayCand);
  }
  return { fires, skipped, nCand: cand.length };
}

function boot(rows, fn) {
  const days = [...new Set(rows.map((r) => r.d))].sort(), by = new Map(days.map((d) => [d, []])); for (const r of rows) by.get(r.d).push(r);
  let s = SEED; const rnd = () => { s = (s * 1103515245 + 12345) % 2147483648; return s / 2147483648; }; const out = [];
  for (let b = 0; b < DRAWS; b++) { const pick = []; for (let k = 0; k < days.length; k++) pick.push(...by.get(days[Math.floor(rnd() * days.length)])); const v = fn(pick); if (Number.isFinite(v)) out.push(v); }
  return out;
}
const m = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : NaN);
const perTradeDiff = (rows) => m(rows.filter((r) => r.a2 != null).map((r) => r.a2)) - m(rows.map((r) => r.a1));

async function main() {
  const st = process.argv[2] || 'test'; tests(); if (st === 'test') return;
  const { fires, skipped, nCand } = await collect(st === 'run');
  console.log(`explore ${FROM}..${TO}: fires ${fires.length} on ${new Set(fires.map((r) => r.d)).size} days (sessions skipped: roll week / no levels ${skipped}); candidate pool at the end ${nCand}; longs ${fires.filter((r) => r.s === 1).length}`);
  const byName = {}; for (const r of fires) byName[r.name] = (byName[r.name] || 0) + 1; console.log('by level:', JSON.stringify(byName));
  if (st !== 'run') return;
  fs.writeFileSync(OUT + 'sweep_second_push_events.json', JSON.stringify(fires));
  const t2 = fires.filter((r) => r.a2 != null), diff = perTradeDiff(fires), B = boot(fires, perTradeDiff), lo = quantile(B, 0.05), hi = quantile(B, 0.95), p = B.filter((x) => x <= 0).length / B.length;
  const days = [...new Set(fires.map((r) => r.d))].sort(), half = days[Math.floor(days.length / 2)], h1 = perTradeDiff(fires.filter((r) => r.d < half)), h2 = perTradeDiff(fires.filter((r) => r.d >= half));
  const ctl = m(t2.map((r) => r.a2 - r.ctl)), fill = t2.length / fires.length;
  console.log(`\nARM 1 (first reclaim): ${fires.length} trades, ${m(fires.map((r) => r.a1)).toFixed(2)} dollars a trade | ARM 2 (second reclaim): ${t2.length} trades (fill ${(100 * fill).toFixed(1)} percent), ${m(t2.map((r) => r.a2)).toFixed(2)} a trade`);
  console.log(`COUNTED T20: arm 2 minus arm 1, dollars per trade ${diff.toFixed(2)} [${lo.toFixed(2)}, ${hi.toFixed(2)}] p ${p.toFixed(4)} | halves ${h1.toFixed(2)} / ${h2.toFixed(2)} | MDE ${(2.12 * Math.sqrt(m(B.map((x) => (x - m(B)) ** 2)))).toFixed(2)} | arm 2 minus control ${ctl.toFixed(2)} (N ${t2.length})`);
  console.log(`LEAD by the A28 rule: ${diff >= 5 && lo > 0 && h1 > 0 && h2 > 0 && fill >= 0.5 && ctl > 0}`);
  console.log('\nDESCRIPTIVE');
  console.log(`  per signal (no trade = 0): arm 1 ${m(fires.map((r) => r.a1)).toFixed(2)}, arm 2 ${m(fires.map((r) => r.a2 ?? 0)).toFixed(2)}; on the fires where arm 2 traded, arm 1 ${m(t2.map((r) => r.a1)).toFixed(2)} vs arm 2 ${m(t2.map((r) => r.a2)).toFixed(2)} vs control ${m(t2.map((r) => r.ctl)).toFixed(2)}`);
  for (const [nm, f] of [['long', (r) => r.s === 1], ['short', (r) => r.s === -1]]) { const x = fires.filter(f), y = x.filter((r) => r.a2 != null); console.log(`  ${nm}: N ${x.length} arm 1 ${m(x.map((r) => r.a1)).toFixed(2)} | arm 2 N ${y.length} ${m(y.map((r) => r.a2)).toFixed(2)}`); }
  const ex = {}; for (const r of fires) ex[r.a1why] = (ex[r.a1why] || 0) + 1; console.log('  arm 1 exits', JSON.stringify(ex), '| median hold min', quantile(fires.map((r) => r.a1min), 0.5));
  const wins = fires.filter((r) => r.a1 > 0).length; console.log(`  arm 1 win share ${(wins / fires.length).toFixed(2)}; the deadline W used at the last fire ${fires.at(-1)?.W}`);
}
main().then(() => process.exit(0)).catch((e) => { console.error(e); process.exit(1); });
