// Row 589 (prereg docs/OVN_ORDERFLOW_SCALED_GATE_PREREG_20261215.md): the overnight order-flow trade with its leg gate scaled to ADR20
// vs the live fixed 65-point gate. Population, direction, entry, MAE and exit prices come from the calibration script's own fetchTrades()
// (hr-022); only the gate is swapped through its optional legGate argument. simTrade mirrors that script's unexported 3-line simTrade().
import fs from 'fs';
import { fetchTrades } from '../calibrate_overnight_orderflow_entry.mjs';
import { detectRotationLegs, ROTATION_LEG_THRESHOLD } from '../../server/services/rotationDetector.js';
import { OVN_ORDERFLOW_MIN_LEGS } from '../../server/services/overnightOrderflowEntryDetector.js';
import pool from '../../server/db.js';
const STOP = 400, EXIT = '14:30', JUDGE_FROM = '2026-08-01', REF_FROM = '2025-12-01', REF_TO = '2026-07-31', REPS = 4000;
const sim = (t) => (t.maeAtExitIdx[EXIT] >= STOP ? -STOP : (t.priceAtExit(EXIT) - t.entryPrice) * t.direction);
const live = await fetchTrades();
const all = await fetchTrades({ legGate: () => true });
const same = await fetchTrades({ legGate: (b) => detectRotationLegs(b).length >= OVN_ORDERFLOW_MIN_LEGS });
const key = (x) => x.trades.map((t) => t.tDay).join(',');
if (key(live) !== key(same)) { console.error('parity gate failed'); process.exit(1); }
console.log('parity ok: live-gated nights', live.trades.length, '| all candidate nights', all.trades.length);
// ADR20 known before each night
const rth = new Map();
for (const b of all.bars) if (b.timeStr >= '09:30' && b.timeStr < '16:00') { const r = rth.get(b.isoDate) || { hi: -1e9, lo: 1e9, n: 0 }; r.hi = Math.max(r.hi, b.high); r.lo = Math.min(r.lo, b.low); r.n++; rth.set(b.isoDate, r); }
const days = [...rth.entries()].filter(([, r]) => r.n >= 300).sort((a, b) => a[0].localeCompare(b[0])); const adr = new Map();
for (let i = 0; i < days.length; i++) { const w = days.slice(Math.max(0, i - 20), i); if (w.length >= 15) adr.set(days[i][0], w.reduce((s, [, r]) => s + r.hi - r.lo, 0) / w.length); }
const med = (v) => { const s = [...v].sort((a, b) => a - b); return s.length % 2 ? s[(s.length - 1) / 2] : (s[s.length / 2 - 1] + s[s.length / 2]) / 2; };
const N = all.trades.filter((t) => adr.has(t.tDay)).map((t) => ({ d: t.tDay, dir: t.direction, pts: sim(t), stopped: t.maeAtExitIdx[EXIT] >= STOP, adr: adr.get(t.tDay), bars: t.sessionBarsAtEntry, drift: (t.priceAtExit(EXIT) - t.entryPrice) }));
const adrRef = med(N.filter((n) => n.d >= REF_FROM && n.d <= REF_TO).map((n) => n.adr));
for (const n of N) { n.R = ROTATION_LEG_THRESHOLD * n.adr / adrRef; n.legsA = detectRotationLegs(n.bars, ROTATION_LEG_THRESHOLD).length; n.legsB = detectRotationLegs(n.bars, n.R).length; n.A = n.legsA >= OVN_ORDERFLOW_MIN_LEGS; n.B = n.legsB >= OVN_ORDERFLOW_MIN_LEGS; delete n.bars; }
console.log('ADR reference (median ADR20', REF_FROM, '..', REF_TO, ')', adrRef.toFixed(1), '| nights with ADR20', N.length);
const st = (g) => g.length ? `n ${String(g.length).padStart(3)} right ${(100 * g.filter((x) => x.pts > 0).length / g.length).toFixed(0).padStart(3)}% ${(g.reduce((s, x) => s + x.pts, 0) / g.length).toFixed(0).padStart(5)} pts a trade, total ${g.reduce((s, x) => s + x.pts, 0).toFixed(0).padStart(6)}, stopped ${(100 * g.filter((x) => x.stopped).length / g.length).toFixed(0)}%` : 'n   0';
console.log('\nmonth    nights ADR20 leg-size | LIVE gate fires                                      | SCALED gate fires');
const months = [...new Set(N.map((n) => n.d.slice(0, 7)))].sort();
for (const m of months) { const g = N.filter((n) => n.d.startsWith(m)); console.log(m, String(g.length).padStart(6), (g.reduce((s, x) => s + x.adr, 0) / g.length).toFixed(0).padStart(5), (g.reduce((s, x) => s + x.R, 0) / g.length).toFixed(0).padStart(8), '|', st(g.filter((x) => x.A)).padEnd(52), '|', st(g.filter((x) => x.B))); }
const show = (title, g) => { console.log('\n' + title); console.log('  live gate          ', st(g.filter((x) => x.A))); console.log('  scaled gate        ', st(g.filter((x) => x.B))); console.log('  live takes, scaled SKIPS', st(g.filter((x) => x.A && !x.B))); console.log('  scaled ADDS (live skips)', st(g.filter((x) => !x.A && x.B))); console.log('  both               ', st(g.filter((x) => x.A && x.B))); console.log('  neither (never traded)  ', st(g.filter((x) => !x.A && !x.B))); for (const [nm, f] of [['longs', (x) => x.dir > 0], ['shorts', (x) => x.dir < 0]]) console.log(`  ${nm}: live ${st(g.filter((x) => x.A && f(x)))} | scaled ${st(g.filter((x) => x.B && f(x)))}`); };
const J = N.filter((n) => n.d >= JUDGE_FROM), E = N.filter((n) => n.d < JUDGE_FROM);
show(`JUDGED nights ${JUDGE_FROM}..12-15`, J); show('EARLIER nights (described)', E);
// the counted statistic: per night, scaled-arm points minus live-arm points, over nights where either fires
const diff = J.filter((n) => n.A || n.B).map((n) => (n.B ? n.pts : 0) - (n.A ? n.pts : 0));
let seed = 589; const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
const mean = (v) => v.reduce((a, b) => a + b, 0) / v.length; const obs = mean(diff); let le = 0; const bs = [];
for (let r = 0; r < REPS; r++) { let s = 0; for (let i = 0; i < diff.length; i++) s += diff[Math.floor(rnd() * diff.length)]; bs.push(s / diff.length); if (s <= 0) le++; }
bs.sort((a, b) => a - b); const res = { nights: diff.length, D_pts_per_night: +obs.toFixed(1), total_pts: +diff.reduce((a, b) => a + b, 0).toFixed(0), p_one_sided: +(le / REPS).toFixed(4), ci90: [+bs[Math.floor(0.05 * REPS)].toFixed(1), +bs[Math.floor(0.95 * REPS)].toFixed(1)], adrRef: +adrRef.toFixed(1) };
console.log('\nCOUNTED:', JSON.stringify(res));
// the night's own direction (does the trade just follow the drift?)
for (const [nm, g] of [['judged', J], ['earlier', E]]) { const a = g.filter((x) => x.A); console.log(`${nm}: live-gate nights where midnight->14:30 went UP ${a.filter((x) => x.drift > 0).length} / DOWN ${a.filter((x) => x.drift < 0).length}; trade side long ${a.filter((x) => x.dir > 0).length} / short ${a.filter((x) => x.dir < 0).length}; side matched the drift ${(100 * a.filter((x) => x.dir * x.drift > 0).length / Math.max(a.length, 1)).toFixed(0)}%`); }
// independent check: the real live rows. They fire at 23:59 for the NEXT trading day's night, so the key is (fired_at + 6h)::date
// (a first run keyed them by the calendar date and matched the previous night: fixed 2026-12-15 before the result was written up).
const q = await pool.query(`select ((fired_at + interval '6 hours')::date)::text d, setup_type, origin_status, actual_pnl::float pnl, resolution from active_setups where setup_type like 'OVERNIGHT_ORDERFLOW_%' and origin_status in ('ACTIVE','SHADOW') and fired_at >= '2026-10-13' and actual_pnl is not null order by fired_at`);
const byD = new Map(N.map((n) => [n.d, n])); let kept = [], skipped = [], unk = 0;
let sideOk = 0, sideN = 0; for (const r of q.rows) { const n = byD.get(r.d); if (!n) { unk++; continue; } sideN++; if ((n.dir > 0) === r.setup_type.endsWith('LONG')) sideOk++; r.legs = `${n.legsA}/${n.legsB}`; (n.B ? kept : skipped).push(r); }
console.log(`\nlive rows matched to a study night: ${sideN}, same side as the study: ${sideOk}`);
const ds = (g) => `n ${g.length} total $${g.reduce((s, x) => s + x.pnl, 0).toFixed(0)} ($${g.length ? (g.reduce((s, x) => s + x.pnl, 0) / g.length).toFixed(0) : 0} a trade), winners ${g.filter((x) => x.pnl > 0).length}, full stops ${g.filter((x) => x.pnl <= -700).length}`;
console.log(`\nREAL live rows since 10-13 (${q.rows.length}, ${unk} not matched to a night): scaled gate KEEPS ${ds(kept)} | SKIPS ${ds(skipped)}`);
console.log('  skipped rows:', skipped.map((r) => `${r.d} ${r.setup_type.replace('OVERNIGHT_ORDERFLOW_', '')} ${r.pnl.toFixed(0)}`).join('; '));
console.log('  kept rows:   ', kept.map((r) => `${r.d} ${r.setup_type.replace('OVERNIGHT_ORDERFLOW_', '')} ${r.pnl.toFixed(0)}`).join('; '));
fs.writeFileSync('scratch/edge_plan/ovn_orderflow_scaled_gate/result.json', JSON.stringify({ res, nights: N }, null, 1));
await pool.end(); process.exit(0);
