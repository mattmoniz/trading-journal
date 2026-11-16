// Payoff-shape evaluation of two Globex shadow setups: docs/PAYOFF_SHAPE_EVAL_PREREG_20261116.md (look 356). Big winners are INCLUDED in every number; no criterion excludes them.
// Usage: ulimit -v 6000000; node scripts/payoff_shape_eval.mjs     (sealed window 2025-05-17..2026-06-14 is never read)
import { query } from '../server/db.js';
import { MTM_CLAUSE } from './backtest_setup_status.mjs';
const SETUPS = ['PW_POC_FADE_SHORT_OVERNIGHT', 'GLOBEX_FLUSH_REVERSAL_SHORT'], MIRROR = ['GLOBEX_FLUSH_REVERSAL_LONG'], BOOT = 3000, SIMS = 20000, TARGET = 3000, TRAIL = 2000, CAP = 300;
const PERIODS = [['FORWARD (ACTIVE+SHADOW)', `origin_status IN ('ACTIVE','SHADOW') AND trade_date >= '2026-06-15'`], ['EXPLORE (BACKFILL replay)', `origin_status = 'BACKFILL' AND trade_date <= '2025-05-16'`]];
const BASIS = `${MTM_CLAUSE} AND ib_window_stale_basis IS NOT TRUE AND stale_entry_price_basis IS NOT TRUE AND late_fill_past_expiry_basis IS NOT TRUE AND bad_bars_basis IS NOT TRUE AND stale_levels_basis IS NOT TRUE`;
const mean = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : NaN), f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a'), f0 = (n) => (Number.isFinite(n) ? n.toFixed(0) : 'n/a');
let seed = 20261116; const rnd = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; };
async function simulate(row, dir) {   // flipped / original direction with the SAME entry, stop distance, target distance and clock window; pnl in dollars (points x 2 - 2)
  if (!row.expires_at) return null; const end = row.expires_at, bars = (await query(`SELECT open::float o, high::float h, low::float l, close::float c FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= date_trunc('minute', $1::timestamp) + interval '1 minute' AND ts < $2::timestamp ORDER BY ts`, [row.fired_at, end])).rows;
  if (!bars.length) return null; const e = row.entry, sPx = e - dir * row.sd, tPx = e + dir * row.td;
  for (const b of bars) { if (dir > 0 ? b.l <= sPx : b.h >= sPx) { const fill = dir > 0 ? Math.min(sPx, b.o) : Math.max(sPx, b.o); return dir * (fill - e) * 2 - 2; } if (dir > 0 ? b.h >= tPx : b.l <= tPx) return row.td * 2 - 2; }
  return dir * (bars[bars.length - 1].c - e) * 2 - 2;
}
function dayBoot(rows, valFn) {   // day-blocked bootstrap of the mean; +1-smoothed two-sided p
  const by = new Map(); for (const r of rows) { if (!by.has(r.d)) by.set(r.d, []); by.get(r.d).push(valFn(r)); } const days = [...by.values()], xs = [];
  for (let i = 0; i < BOOT; i++) { let s = 0, n = 0; for (let k = 0; k < days.length; k++) { const g = days[Math.floor(rnd() * days.length)]; for (const v of g) { s += v; n++; } } xs.push(s / n); }
  xs.sort((a, b) => a - b); const le = xs.filter((x) => x <= 0).length, ge = xs.filter((x) => x >= 0).length; return { lo: xs[Math.floor(xs.length * 0.025)], hi: xs[Math.floor(xs.length * 0.975)], p: Math.min(1, 2 * (Math.min(le, ge) + 1) / (xs.length + 1)), days: days.length };
}
function passRace(rows) {   // v2: resample NIGHTS (a replica pool per simulation = estimation uncertainty), trailing limit applied at the END of each night; success +TARGET before a TRAIL drawdown from the running high
  const by = new Map(); for (const r of rows) by.set(r.d, (by.get(r.d) || 0) + r.pnl); const nights = [...by.values()]; let pass = 0, fail = 0; const n = [];
  for (let s2 = 0; s2 < SIMS; s2++) { const pool = nights.map(() => nights[Math.floor(rnd() * nights.length)]); let bal = 0, hi = 0, t = 0; for (; t < CAP; t++) { bal += pool[Math.floor(rnd() * pool.length)]; if (bal > hi) hi = bal; if (bal >= TARGET) { pass++; break; } if (hi - bal >= TRAIL) { fail++; break; } } n.push(t + 1); }
  n.sort((x, y) => x - y); return { pass: pass / SIMS, fail: fail / SIMS, open: 1 - (pass + fail) / SIMS, medN: n[Math.floor(n.length / 2)], nights: nights.length };
}
const results = [];
for (const [pname, pwhere] of PERIODS) for (const st of [...SETUPS, ...MIRROR]) {
  const rows = (await query(`SELECT id, setup_type, trade_date::text d, fired_at::text fired_at, expires_at::text expires_at, resolved_at::text resolved_at, entry_zone_low::float entry, stop_level::float stop, t1_level::float t1, actual_pnl::float pnl, resolution FROM active_setups
    WHERE setup_type = $1 AND is_cluster_primary AND actual_pnl IS NOT NULL AND stop_level IS NOT NULL AND t1_level IS NOT NULL AND entry_zone_low IS NOT NULL AND ${pwhere} AND ${BASIS} ORDER BY fired_at`, [st])).rows.map((r) => ({ ...r, sd: Math.abs(r.entry - r.stop), td: Math.abs(r.t1 - r.entry), dir: /_SHORT$|_SHORT_/.test(r.setup_type) ? -1 : 1 }));
  console.log(`\n===== ${st}  |  ${pname}: N=${rows.length}, nights ${new Set(rows.map((r) => r.d)).size}${MIRROR.includes(st) ? '   [MIRROR, context only]' : ''}`);
  if (rows.length < 3) { results.push({ st, pname, n: rows.length }); continue; }
  const pn = rows.map((r) => r.pnl), wins = pn.filter((x) => x > 0), losses = pn.filter((x) => x <= 0), aw = mean(wins), al = mean(losses), wr = wins.length / pn.length, pr = al ? Math.abs(aw / al) : NaN, be = Math.abs(al) / (aw + Math.abs(al));
  let streak = 0, worstStreak = 0; for (const x of pn) { streak = x <= 0 ? streak + 1 : 0; worstStreak = Math.max(worstStreak, streak); }
  const ci = dayBoot(rows, (r) => r.pnl), srt = [...pn].sort((a, b) => a - b);
  console.log(`  payoff: win rate ${f0(100 * wr)}%  avg win ${f0(aw)}  avg loss ${f0(al)}  payoff ratio ${f2(pr)}  break-even win rate at that payoff ${f0(100 * be)}%  target-hit ${f0(100 * rows.filter((r) => r.resolution === 'TARGET_HIT').length / rows.length)}%  worst loss ${f0(srt[0])}  longest losing streak ${worstStreak}`);
  console.log(`  MEAN per trade (all trades, winners included) ${f2(mean(pn))}  day-block CI [${f2(ci.lo)}, ${f2(ci.hi)}]  median ${f2(srt[Math.floor(srt.length / 2)])}  total ${f0(pn.reduce((a, b) => a + b, 0))}`);
  const dayPnl = new Map(); for (const r of rows) dayPnl.set(r.d, (dayPnl.get(r.d) || 0) + r.pnl); const dp = [...dayPnl.values()].sort((a, b) => b - a), tot = dp.reduce((a, b) => a + b, 0); console.log(`  (descriptor only) top-5 nights hold ${f0(100 * dp.slice(0, 5).reduce((a, b) => a + b, 0) / Math.max(Math.abs(tot), 1))}% of the total; ${dp.filter((x) => x > 0).length} of ${dp.length} nights positive`);
  const race = passRace(rows); console.log(`  1-contract pass race v2 (+${TARGET} before -${TRAIL} trailing at the END of each night, ${race.nights} observed nights resampled with a replica pool, <=${CAP} nights): pass ${f0(100 * race.pass)}%  fail ${f0(100 * race.fail)}%  unresolved ${f0(100 * race.open)}%  median nights ${race.medN}`);
  // placebo: same entry / stop distance / target distance / window, direction as recorded (sanity) and flipped (placebo)
  const sim = []; for (const r of rows) { const o = await simulate(r, r.dir), fl = await simulate(r, -r.dir); if (o != null && fl != null) sim.push({ ...r, o, fl }); }
  const agree = sim.filter((r) => (r.o > 0) === (r.pnl > 0)).length / Math.max(sim.length, 1), absGap = mean(sim.map((r) => Math.abs(r.o - r.pnl)));
  console.log(`  simulator sanity: ${sim.length} of ${rows.length} rows simulated; original-direction sim agrees with the recorded win/loss on ${f0(100 * agree)}% (mean absolute dollar gap ${f2(absGap)}) ${agree < 0.8 ? '  ** BELOW 80%: the placebo comparison is UNRELIABLE, nothing is concluded from it **' : ''}`);
  if (sim.length >= 5) { const d = dayBoot(sim, (r) => r.pnl - r.fl); console.log(`  PLACEBO flipped-direction mean ${f2(mean(sim.map((r) => r.fl)))}   recorded mean ${f2(mean(sim.map((r) => r.pnl)))}   PAIRED (recorded - flipped) ${f2(mean(sim.map((r) => r.pnl - r.fl)))} day-block CI [${f2(d.lo)}, ${f2(d.hi)}]  p ${d.p.toFixed(4)}`); const dc = dayBoot(sim, (r) => r.o - r.fl); console.log(`  CLEAN paired (SIMULATED original - SIMULATED flipped) ${f2(mean(sim.map((r) => r.o - r.fl)))} day-block CI [${f2(dc.lo)}, ${f2(dc.hi)}]  p ${dc.p.toFixed(4)}`);
    results.push({ st, pname, n: rows.length, mean: mean(pn), ci, paired: d, pairedMean: mean(sim.map((r) => r.pnl - r.fl)), agree, race, sim }); }
  else results.push({ st, pname, n: rows.length, mean: mean(pn), ci, agree });
}
// ---- A1 counted test: same-night RANDOM-TIME placebo (same direction, stop and target distances, window length) -> is the setup's timing better than ambient overnight drift?
const R = 40, rt = [];
for (const st of SETUPS) { const f = results.find((r) => r.pname.startsWith('FORWARD') && r.st === st); if (!f || !f.sim) continue; const diffs = [];
  for (const r of f.sim) { const fire = new Date(r.fired_at.replace(' ', 'T') + 'Z').getTime(), hh = new Date(fire).getUTCHours(), sd0 = new Date(fire); sd0.setUTCHours(18, 0, 0, 0); if (hh < 18) sd0.setUTCDate(sd0.getUTCDate() - 1);
    const start = sd0.toISOString().slice(0, 19).replace('T', ' '), endS = new Date(sd0.getTime() + 15.5 * 3600 * 1000).toISOString().slice(0, 19).replace('T', ' '), dur = new Date(r.expires_at.replace(' ', 'T') + 'Z').getTime() - fire;
    const bars = (await query(`SELECT to_char(ts, 'YYYY-MM-DD HH24:MI:SS') t, open::float o, high::float h, low::float l, close::float c FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= $1::timestamp AND ts < $2::timestamp ORDER BY ts`, [start, endS])).rows;
    const cand = bars.map((b, i) => ({ b, i })).filter((x) => Math.abs(new Date(x.b.t.replace(' ', 'T') + 'Z').getTime() - fire) > 30 * 60000 && new Date(x.b.t.replace(' ', 'T') + 'Z').getTime() >= new Date(start.replace(' ', 'T') + 'Z').getTime() + 30 * 60000 && new Date(x.b.t.replace(' ', 'T') + 'Z').getTime() + 5 * 60000 < new Date(endS.replace(' ', 'T') + 'Z').getTime()); const sims = [];
    for (let k = 0; k < R && cand.length; k++) { const c = cand[Math.floor(rnd() * cand.length)], t0 = new Date(c.b.t.replace(' ', 'T') + 'Z').getTime(), e = c.b.c, sPx = e + r.sd, tPx = e - r.td; let pnl = null;   // short only: both setups are shorts
      for (let j = c.i + 1; j < bars.length; j++) { const bt = new Date(bars[j].t.replace(' ', 'T') + 'Z').getTime(); if (bt - t0 > dur) { pnl = (e - bars[j - 1].c) * 2 - 2; break; } const b = bars[j]; if (b.h >= sPx) { pnl = (e - Math.max(sPx, b.o)) * 2 - 2; break; } if (b.l <= tPx) { pnl = r.td * 2 - 2; break; } }
      if (pnl == null) pnl = (e - bars[bars.length - 1].c) * 2 - 2; sims.push(pnl); }
    if (sims.length) diffs.push({ d: r.d, v: r.pnl - mean(sims), vo: r.o - mean(sims), rand: mean(sims) }); }
  const ci = dayBoot(diffs, (x) => x.v), cio = dayBoot(diffs, (x) => x.vo); rt.push({ st, p: ci.p, ci, n: diffs.length }); console.log(`  (same-simulator version: SIMULATED original - random ${f2(mean(diffs.map((x) => x.vo)))} CI [${f2(cio.lo)}, ${f2(cio.hi)}] p ${cio.p.toFixed(4)})`); console.log(`${st}: RANDOM-TIME short placebo (same night, ${R} draws per row): mean ${f2(mean(diffs.map((x) => x.rand)))}  recorded - random ${f2(mean(diffs.map((x) => x.v)))} day-block CI [${f2(ci.lo)}, ${f2(ci.hi)}] p ${ci.p.toFixed(4)} (N ${diffs.length} rows)`); }
{ const ord = [...rt].sort((a, b) => a.p - b.p); let run = 0; ord.forEach((x, k) => { run = Math.max(run, Math.min(1, x.p * (rt.length - k))); x.holm = run; }); for (const x of rt) console.log(`  ${x.st}: timing beats ambient overnight short drift? Holm p ${f2(x.holm)} => ${x.ci.lo > 0 && x.holm < 0.10 ? 'YES' : 'NOT SHOWN (consistent with drift)'}`); }
console.log('\n=== VERDICT (pre-registered; winners included; Holm 0.10 over the 2 FORWARD paired tests) ===');
const fwd = results.filter((r) => r.pname.startsWith('FORWARD') && SETUPS.includes(r.st) && r.paired), ord = [...fwd].sort((a, b) => a.paired.p - b.paired.p); let run = 0; ord.forEach((r, k) => { run = Math.max(run, Math.min(1, r.paired.p * (fwd.length - k))); r.holm = run; });
for (const st of SETUPS) { const f = results.find((r) => r.pname.startsWith('FORWARD') && r.st === st), x = results.find((r) => r.pname.startsWith('EXPLORE') && r.st === st);
  if (!f) { console.log(`${st}: no forward rows`); continue; }
  const dec = f.n >= 20, okMean = f.ci && f.ci.lo > 0, okPair = f.paired && f.paired.lo > 0 && f.holm < 0.10 && f.agree >= 0.8, okExp = !x || x.n < 20 || (x.mean > 0), pass = dec && okMean && okPair && okExp;
  console.log(`${st}: forward N ${f.n}${dec ? '' : ' (N < 20: NOT DECISIVE)'}; mean ${f2(f.mean)} CI [${f2(f.ci?.lo)}, ${f2(f.ci?.hi)}]; paired ${f2(f.pairedMean)} CI [${f2(f.paired?.lo)}, ${f2(f.paired?.hi)}] Holm p ${f2(f.holm)}; explore N ${x?.n ?? 0}${x && x.n >= 20 ? ` mean ${f2(x.mean)}` : ' (descriptive)'} => ${pass ? 'PASS' : !dec ? 'NOT DECISIVE (N < 20): keep SHADOW and keep counting' : 'NOT SHOWN / mixed'}`); }
process.exit(0);
