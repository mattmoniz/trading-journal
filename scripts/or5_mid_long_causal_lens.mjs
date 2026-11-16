// Causal day-type / time-of-day lens for OR5_MID_FADE_LONG: docs/OR5_MID_LONG_CAUSAL_LENS_PREREG_20261116.md. Developing profile letter from 1-min bars with ts <= floor(fired_at)-1min only (cv-118).
// Winners are never excluded. Sealed window 2025-05-17..2026-06-14 untouched. Read-only; changes no live behaviour.
// Usage: ulimit -v 6000000; node scripts/or5_mid_long_causal_lens.mjs
import fs from 'node:fs';
import { query } from '../server/db.js';
import { MTM_CLAUSE } from './backtest_setup_status.mjs';
import { logLook } from './lib/look_ledger.mjs';
import { mean, rnd } from './lib/payoffSim.mjs';
import { wildClusterP, olsCluster } from './lib/wildCluster.mjs';
import { computeProfile } from '../server/services/developingValueService.js';
const BOOT = 20000, MIN_BARS = 10, f2 = (n) => (Number.isFinite(n) ? n.toFixed(2) : 'n/a'), f0 = (n) => (Number.isFinite(n) ? n.toFixed(0) : 'n/a');
console.log('look logged:', await logLook({ family: 'or5_mid_long_causal_lens_a1_20261116', dataWindow: 'ACTIVE+SHADOW 2026-06-15+, BACKFILL <=2025-05-16 (explore); sealed window untouched', kind: 'EXPLORE', tests: 3, label: 'OR5_MID_FADE_LONG causal developing-letter and midday lens (T1,T2) plus control long fades', script: 'scripts/or5_mid_long_causal_lens.mjs', prereg: 'docs/OR5_MID_LONG_CAUSAL_LENS_PREREG_20261116.md' }));
const BASIS = `${MTM_CLAUSE} AND ib_window_stale_basis IS NOT TRUE AND stale_entry_price_basis IS NOT TRUE AND late_fill_past_expiry_basis IS NOT TRUE AND bad_bars_basis IS NOT TRUE AND stale_levels_basis IS NOT TRUE`;
const SEL = `SELECT id, resolution, setup_type st, origin_status o, trade_date::text d, fired_at::text f, actual_pnl::float pnl FROM active_setups WHERE is_cluster_primary AND actual_pnl IS NOT NULL AND is_rth AND NOT (fired_at::time >= '16:00' AND fired_at::time < '18:00') AND ${BASIS}`;
const mk = (r) => ({ ...r, mins: +r.f.slice(11, 13) * 60 + +r.f.slice(14, 16) });
const or5 = (await query(`${SEL} AND setup_type = 'OR5_MID_FADE_LONG' AND origin_status IN ('ACTIVE','SHADOW') AND trade_date >= '2026-06-15' ORDER BY fired_at`)).rows.map(mk);
const ctl = (await query(`${SEL} AND setup_type LIKE '%\\_FADE\\_LONG' AND setup_type <> 'OR5_MID_FADE_LONG' AND origin_status IN ('ACTIVE','SHADOW') AND trade_date >= '2026-06-15' ORDER BY fired_at`)).rows.map(mk);
const exp = (await query(`${SEL} AND setup_type = 'OR5_MID_FADE_LONG' AND origin_status = 'BACKFILL' AND trade_date <= '2025-05-16' ORDER BY fired_at`)).rows.map(mk);
console.log(`OR5 mid long forward ${or5.length}, control long fades forward ${ctl.length} (${new Set(ctl.map((r) => r.st)).size} setup types), explore ${exp.length}`);
// ---- bars and causal letters
const barCache = new Map();
async function dayBars(d) { if (barCache.has(d)) return barCache.get(d); const nx = new Date(d + 'T00:00:00Z'); nx.setUTCDate(nx.getUTCDate() + 1); const nxs = nx.toISOString().slice(0, 10);
  const rs = (await query(`SELECT to_char(ts, 'HH24:MI') t, high::float high, low::float low, volume::float volume FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= $1::timestamp AND ts < $2::timestamp ORDER BY ts`, [d + ' 09:30:00', d + ' 16:00:00'])).rows; void nxs;
  const bars = rs.map((b) => ({ m: +b.t.slice(0, 2) * 60 + +b.t.slice(3, 5), high: b.high, low: b.low, volume: b.volume })); barCache.set(d, bars); return bars; }
function letterOf(bars) { const p = computeProfile(bars); if (!p) return null; const hi = Math.max(...bars.map((b) => b.high)), lo = Math.min(...bars.map((b) => b.low)); if (hi - lo < 1e-9) return null; const pos = ((p.vah + p.val) / 2 - lo) / (hi - lo); return pos > 2 / 3 ? 'P' : pos < 1 / 3 ? 'b' : 'D'; }
const finalCache = new Map(); async function finalLetter(d) { if (!finalCache.has(d)) finalCache.set(d, letterOf(await dayBars(d))); return finalCache.get(d); }
async function label(r) { const bars = await dayBars(r.d), use = bars.filter((b) => b.m <= r.mins - 1); r.dev = use.length < MIN_BARS ? 'thin' : letterOf(use) || 'thin'; r.fin = await finalLetter(r.d); r.blk = r.mins < 720 ? 'AM' : r.mins < 840 ? 'MID' : 'PM'; r.isP = r.dev === 'P'; r.mid = r.blk === 'MID'; }
for (const set of [or5, ctl, exp]) for (const r of set) await label(r);
// ---- stats
const stat = (a) => { if (!a.length) return 'N 0'; const p = a.map((r) => r.pnl), w = p.filter((x) => x > 0), l = p.filter((x) => x <= 0); return `N ${String(a.length).padStart(4)} (${String(new Set(a.map((r) => r.d)).size).padStart(3)} d) win ${f0(100 * w.length / p.length).padStart(3)}% avgW ${f0(mean(w)).padStart(4)} avgL ${f0(mean(l)).padStart(5)} payoff ${f2(Math.abs(mean(w) / mean(l)))} mean ${f2(mean(p)).padStart(7)} sum ${f0(p.reduce((x, y) => x + y, 0))}`; };
function diffTest(set, flag, dir) {   // mean(flag) - mean(!flag); day-blocked bootstrap CI; day-level label-flip placebo for the one-sided p (dir +1: flag expected higher, -1: lower)
  const A = set.filter((r) => r[flag]), B = set.filter((r) => !r[flag]); if (A.length < 3 || B.length < 3) return { A, B, thin: true };
  const by = new Map(); for (const r of set) { if (!by.has(r.d)) by.set(r.d, []); by.get(r.d).push(r); } const days = [...by.values()];
  const dm = (grp, flipDay) => { let sa = 0, na = 0, sb = 0, nb = 0; for (const g of grp) { const fl = flipDay && rnd() < 0.5; for (const r of g) { if (r[flag] !== fl) { sa += r.pnl; na++; } else { sb += r.pnl; nb++; } } } return na && nb ? sa / na - sb / nb : NaN; };
  const obs = dm(days, false), xs = []; for (let i = 0; i < BOOT; i++) { const g = []; for (let k = 0; k < days.length; k++) g.push(days[Math.floor(rnd() * days.length)]); const v = dm(g, false); if (Number.isFinite(v)) xs.push(v); }
  xs.sort((a, b) => a - b); const wc = wildClusterP(set.map((r) => [1, r[flag] ? 1 : 0]), set.map((r) => r.pnl), set.map((r) => r.d), 1, dir), p1 = wc.p;
  return { A, B, obs, lo: xs[Math.floor(xs.length * 0.025)], hi: xs[Math.floor(xs.length * 0.975)], p1, days: days.length }; }
const show = (nm, t) => { if (t.thin) { console.log(`   ${nm}: too few trades in a cell (${t.A.length} vs ${t.B.length})`); return; } console.log(`   ${nm}: diff ${f2(t.obs)}  95% CI [${f2(t.lo)}, ${f2(t.hi)}]  one-sided wild-cluster p ${t.p1.toFixed(4)}  (${t.days} days)\n      flag : ${stat(t.A)}\n      other: ${stat(t.B)}`); };
console.log('\n=== SANITY: developing letter vs the final RTH letter (all forward OR5 + control fires) ===');
{ const all = [...or5, ...ctl]; for (const [n, a, b] of [['09:30-10:30', 570, 630], ['10:30-12:00', 630, 720], ['12:00-14:00', 720, 840], ['14:00-16:00', 840, 960]]) { const s = all.filter((r) => r.mins >= a && r.mins < b && r.dev !== 'thin' && r.fin), dp = s.filter((r) => r.dev === 'P'); console.log(`   ${n}: fires ${s.length}, developing letter = final letter ${f0(100 * s.filter((r) => r.dev === r.fin).length / Math.max(s.length, 1))}%; developing P fires ${dp.length}, of which the day ends P ${f0(100 * dp.filter((r) => r.fin === 'P').length / Math.max(dp.length, 1))}%; share of fires labelled P ${f0(100 * dp.length / Math.max(s.length, 1))}%; thin ${all.filter((r) => r.mins >= a && r.mins < b && r.dev === 'thin').length}`); } }
try { const L = JSON.parse(fs.readFileSync(new URL('../scratch/letters_20261103.json', import.meta.url).pathname, 'utf8')); const ds = [...new Set(or5.map((r) => r.d))].filter((d) => L[d]); console.log(`   JS final letter vs the 11-03 python letter on ${ds.length} OR5 dates: agree ${f0(100 * ds.filter((d) => finalCache.get(d) === L[d]).length / Math.max(ds.length, 1))}%`); } catch { console.log('   (11-03 python letters file not present; skipped)'); }
console.log('\n=== OR5_MID_FADE_LONG forward: descriptive cells ===');
for (const [nm, f] of [['developing P', (r) => r.dev === 'P'], ['developing D', (r) => r.dev === 'D'], ['developing b', (r) => r.dev === 'b'], ['thin (<10 bars)', (r) => r.dev === 'thin'], ['AM 09:30-12:00', (r) => r.blk === 'AM'], ['MID 12:00-14:00', (r) => r.blk === 'MID'], ['PM 14:00-16:00', (r) => r.blk === 'PM']]) console.log(`   ${nm.padEnd(18)} ${stat(or5.filter(f))}`);
console.log('\n=== PRIMARY TESTS (Holm 0.10) ===');
const T1 = diffTest(or5, 'isP', +1), T2 = diffTest(or5, 'mid', -1); console.log('T1 developing-P minus not-P (expected > 0):'); show('OR5 mid long', T1); console.log('T2 12:00-14:00 minus other blocks (expected < 0):'); show('OR5 mid long', T2);
const ps = [{ k: 'T1', p: T1.p1 }, { k: 'T2', p: T2.p1 }].filter((x) => Number.isFinite(x.p)).sort((a, b) => a.p - b.p), h = {}; let run = 0; ps.forEach((x, i) => { run = Math.max(run, Math.min(1, x.p * (ps.length - i))); h[x.k] = run; });
const t1ok = !T1.thin && T1.lo > 0 && h.T1 < 0.10, t2ok = !T2.thin && T2.hi < 0 && h.T2 < 0.10; console.log(`Holm-adjusted: T1 ${h.T1 != null ? h.T1.toFixed(3) : 'n/a'} T2 ${h.T2 != null ? h.T2.toFixed(3) : 'n/a'}  =>  T1 ${t1ok ? 'PASS' : 'not shown'}, T2 ${t2ok ? 'PASS' : 'not shown'} (before the explore-direction check)`);
console.log('\n=== CONTROL: every other RTH long fade setup, forward (is it OR5-specific or any dip-buy?) ===');
show('control developing-P minus not-P', diffTest(ctl, 'isP', +1)); show('control 12:00-14:00 minus other', diffTest(ctl, 'mid', -1));
console.log(`   control by block: AM ${stat(ctl.filter((r) => r.blk === 'AM'))}\n                     MID ${stat(ctl.filter((r) => r.blk === 'MID'))}\n                     PM ${stat(ctl.filter((r) => r.blk === 'PM'))}`);
console.log('\n=== EXPLORE replay (BACKFILL <= 2025-05-16, synthetic; reported, not tested) ===');
for (const [nm, f] of [['developing P', (r) => r.dev === 'P'], ['not P', (r) => r.dev !== 'P'], ['AM', (r) => r.blk === 'AM'], ['MID', (r) => r.blk === 'MID'], ['PM', (r) => r.blk === 'PM']]) console.log(`   ${nm.padEnd(14)} ${stat(exp.filter(f))}`);
console.log('\nP-day trades listed (OR5 forward, developing letter at fire): ' + or5.filter((r) => r.isP).map((r) => `${r.d} ${r.f.slice(11, 16)} ${f0(r.pnl)} (final ${r.fin})`).join('; '));

// ---- T3: difference-in-differences, OR5 vs the control long fades (prereg A1)
{ console.log('\n=== T3 DIFFERENCE-IN-DIFFERENCES (prereg A1): (OR5 midday - OR5 other) - (control midday - control other), expected < 0 ===');
  const pool = [...or5.map((r) => ({ ...r, isO: 1 })), ...ctl.map((r) => ({ ...r, isO: 0 }))], X = pool.map((r) => [1, r.isO, r.mid ? 1 : 0, r.isO && r.mid ? 1 : 0]), y = pool.map((r) => r.pnl), cl = pool.map((r) => r.d);
  const wc = wildClusterP(X, y, cl, 3, -1), by = new Map(); for (const r of pool) { if (!by.has(r.d)) by.set(r.d, []); by.get(r.d).push(r); } const days = [...by.values()], xs = [];
  const cell = (rs, o, m) => { const a = rs.filter((r) => r.isO === o && !!r.mid === m); return a.length ? mean(a.map((r) => r.pnl)) : NaN; };
  for (let i = 0; i < BOOT; i++) { const g = []; for (let k = 0; k < days.length; k++) g.push(...days[Math.floor(rnd() * days.length)]); const v = (cell(g, 1, true) - cell(g, 1, false)) - (cell(g, 0, true) - cell(g, 0, false)); if (Number.isFinite(v)) xs.push(v); }
  xs.sort((a, b) => a - b); console.log(`   beta3 ${f2(wc.beta)}  joint day-blocked bootstrap 95% CI [${f2(xs[Math.floor(xs.length * 0.025)])}, ${f2(xs[Math.floor(xs.length * 0.975)])}]  clustered t ${f2(wc.t)}  one-sided wild-cluster p ${wc.p.toFixed(4)}  (${days.length} union days)`);
  console.log(`   cells: OR5 mid ${f2(cell(pool, 1, true))}, OR5 other ${f2(cell(pool, 1, false))}, control mid ${f2(cell(pool, 0, true))}, control other ${f2(cell(pool, 0, false))}`); }
// ---- descriptive leads from Hydrogen High (uncounted)
{ console.log('\n=== DESCRIPTIVE LEADS (uncounted; post hoc) ===');
  const tg = new Map((await query(`SELECT setup_id, tight FROM swing10_fade_tags WHERE setup_id = ANY($1)`, [or5.map((r) => r.id)])).rows.map((t) => [t.setup_id, t.tight]));
  console.log('OR5 forward by block x swing10 tag (tags from 2026-07-21):'); for (const b of ['AM', 'MID', 'PM']) for (const [nm, f] of [['tight wall', (r) => tg.get(r.id) === true], ['wide wall', (r) => tg.get(r.id) === false], ['untagged', (r) => !tg.has(r.id)]]) console.log(`   ${b} ${nm.padEnd(10)} ${stat(or5.filter((r) => r.blk === b && f(r)))}`);
  console.log('OR5 forward by block x origin:'); for (const b of ['AM', 'MID', 'PM']) for (const o of ['ACTIVE', 'SHADOW']) console.log(`   ${b} ${o.padEnd(7)} ${stat(or5.filter((r) => r.blk === b && r.o === o))}`);
  console.log('PM split:'); for (const [nm, a, b] of [['14:00-15:00', 840, 900], ['15:00-16:00', 900, 960]]) console.log(`   ${nm} ${stat(or5.filter((r) => r.mins >= a && r.mins < b))}`);
  console.log('by block x before/after 2026-07-16 (OR5 mid gate era):'); for (const b of ['AM', 'MID', 'PM']) for (const [nm, f] of [['before 07-16', (r) => r.d < '2026-07-16'], ['07-16 on', (r) => r.d >= '2026-07-16']]) console.log(`   ${b} ${nm.padEnd(12)} ${stat(or5.filter((r) => r.blk === b && f(r)))}`);
  console.log('resolution mix by block:'); for (const b of ['AM', 'MID', 'PM']) { const s = or5.filter((r) => r.blk === b), m = {}; for (const r of s) m[r.resolution] = (m[r.resolution] || 0) + 1; console.log(`   ${b}: ${JSON.stringify(m)}`); }
  console.log('thin bucket (fired before 09:40) vs 09:40-12:00:'); console.log(`   thin     ${stat(or5.filter((r) => r.dev === 'thin'))}\n   09:40-12 ${stat(or5.filter((r) => r.dev !== 'thin' && r.blk === 'AM'))}`); }
console.log('\n(MDE note: with ~95 trades in 43 days, a day-blocked difference of two groups has a CI half-width of roughly +-25-35 dollars; a real effect below that cannot be detected here.)');
process.exit(0);
