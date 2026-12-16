// Descriptive (look ovn_orderflow_shape_20261215, the user 2026-12-15): when does the overnight order-flow trade fire, and
// does its 6-9pm flow strength or the day's range say when it works? Uses the calibration script's own fetchTrades() (hr-022).
// simTrade() below mirrors calibrate_overnight_orderflow_entry.mjs's unexported simTrade() exactly (3 lines): stop if the MAE at
// the exit time reached the stop, else the exit-time close.
import { fetchTrades } from '../calibrate_overnight_orderflow_entry.mjs';
const STOP = 400, EXIT = '14:30';
const sim = (t) => (t.maeAtExitIdx[EXIT] >= STOP ? -STOP : (t.priceAtExit(EXIT) - t.entryPrice) * t.direction);
const { trades, bars } = await fetchTrades();
// RTH sessions per month and each session's RTH range (for the ADR20 known before the night)
const rth = new Map();
for (const b of bars) if (b.timeStr >= '09:30' && b.timeStr < '16:00') { const r = rth.get(b.isoDate) || { hi: -1e9, lo: 1e9, n: 0 }; r.hi = Math.max(r.hi, b.high); r.lo = Math.min(r.lo, b.low); r.n++; rth.set(b.isoDate, r); }
const days = [...rth.entries()].filter(([, r]) => r.n >= 300).sort((a, b) => a[0].localeCompare(b[0]));
const adrBefore = new Map(); for (let i = 0; i < days.length; i++) { const w = days.slice(Math.max(0, i - 20), i); if (w.length >= 15) adrBefore.set(days[i][0], w.reduce((s, [, r]) => s + r.hi - r.lo, 0) / w.length); }
const byMonth = {}; for (const [d] of days) { const m = d.slice(0, 7); (byMonth[m] ||= { sessions: 0, fires: 0, pts: 0, hits: 0, adr: [] }).sessions++; byMonth[m].adr.push(adrBefore.get(d) || NaN); }
const rows = trades.map((t) => ({ d: t.tDay, dir: t.direction, s: Math.abs(t.share9pm - 0.5), pts: sim(t), adr: adrBefore.get(t.tDay), stopped: t.maeAtExitIdx[EXIT] >= STOP }));
for (const r of rows) { const m = byMonth[r.d.slice(0, 7)]; if (m) { m.fires++; m.pts += r.pts; m.hits += r.pts > 0 ? 1 : 0; } }
console.log('month    sessions fires fire% hit%  pts/trade  ADR20');
for (const [m, v] of Object.entries(byMonth).sort()) { const a = v.adr.filter(Number.isFinite); console.log(m, String(v.sessions).padStart(6), String(v.fires).padStart(5), (100 * v.fires / v.sessions).toFixed(0).padStart(5) + '%', v.fires ? (100 * v.hits / v.fires).toFixed(0).padStart(4) + '%' : '    -', v.fires ? (v.pts / v.fires).toFixed(0).padStart(9) : '        -', a.length ? (a.reduce((x, y) => x + y, 0) / a.length).toFixed(0).padStart(6) : ''); }
const terc = (key) => { const v = rows.map((r) => r[key]).filter(Number.isFinite).sort((a, b) => a - b); return [v[Math.floor(v.length / 3)], v[Math.floor(2 * v.length / 3)]]; };
const show = (label, key) => { const [c1, c2] = terc(key); console.log(`\n${label} (cuts ${c1.toFixed(4)} / ${c2.toFixed(4)})`); for (const [nm, f] of [['low', (x) => x < c1], ['mid', (x) => x >= c1 && x < c2], ['high', (x) => x >= c2]]) { const g = rows.filter((r) => Number.isFinite(r[key]) && f(r[key])); const p = g.reduce((s, r) => s + r.pts, 0); console.log(`  ${nm.padEnd(5)} n ${String(g.length).padStart(3)}  hit ${(100 * g.filter((r) => r.pts > 0).length / g.length).toFixed(0)}%  ${(p / g.length).toFixed(0).padStart(5)} pts a trade  stopped ${(100 * g.filter((r) => r.stopped).length / g.length).toFixed(0)}%`); } };
show('6-9pm flow strength |ask share - 0.5|', 's'); show('ADR20 before the night (points)', 'adr');
for (const [nm, f] of [['longs', (r) => r.dir > 0], ['shorts', (r) => r.dir < 0]]) { const g = rows.filter(f); console.log(`${nm}: n ${g.length} hit ${(100 * g.filter((r) => r.pts > 0).length / g.length).toFixed(0)}% ${(g.reduce((s, r) => s + r.pts, 0) / g.length).toFixed(0)} pts a trade`); }
process.exit(0);
