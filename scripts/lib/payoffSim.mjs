// Shared payoff-evaluation helpers (extracted 2026-11-16 from scripts/payoff_shape_eval.mjs for the setup screen, cv-079): a flipped / original direction trade simulator on 1-minute bars with the SAME entry,
// stop distance, target distance and clock window as a recorded row, and a day-blocked bootstrap of a mean with a +1-smoothed two-sided p. Rows need: fired_at, expires_at, entry, sd, td, d (trade date).
import { query } from '../../server/db.js';
export const BOOT = 3000;
let seed = 20261116; export const rnd = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; };
export const mean = (a) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : NaN);
export async function simulate(row, dir) {   // flipped / original direction with the SAME entry, stop distance, target distance and clock window; pnl in dollars (points x 2 - 2)
  if (!row.expires_at) return null; const end = row.expires_at, bars = (await query(`SELECT open::float o, high::float h, low::float l, close::float c FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= date_trunc('minute', $1::timestamp) + interval '1 minute' AND ts < $2::timestamp ORDER BY ts`, [row.fired_at, end])).rows;
  if (!bars.length) return null; const e = row.entry, sPx = e - dir * row.sd, tPx = e + dir * row.td;
  for (const b of bars) { if (dir > 0 ? b.l <= sPx : b.h >= sPx) { const fill = dir > 0 ? Math.min(sPx, b.o) : Math.max(sPx, b.o); return dir * (fill - e) * 2 - 2; } if (dir > 0 ? b.h >= tPx : b.l <= tPx) return row.td * 2 - 2; }
  return dir * (bars[bars.length - 1].c - e) * 2 - 2;
}
export function dayBoot(rows, valFn, boot = BOOT) {   // day-blocked bootstrap of the mean; +1-smoothed two-sided p
  const by = new Map(); for (const r of rows) { if (!by.has(r.d)) by.set(r.d, []); by.get(r.d).push(valFn(r)); } const days = [...by.values()], xs = [];
  for (let i = 0; i < boot; i++) { let s = 0, n = 0; for (let k = 0; k < days.length; k++) { const g = days[Math.floor(rnd() * days.length)]; for (const v of g) { s += v; n++; } } xs.push(s / n); }
  xs.sort((a, b) => a - b); const le = xs.filter((x) => x <= 0).length, ge = xs.filter((x) => x >= 0).length; return { lo: xs[Math.floor(xs.length * 0.025)], hi: xs[Math.floor(xs.length * 0.975)], p: Math.min(1, 2 * (Math.min(le, ge) + 1) / (xs.length + 1)), p1: (le + 1) / (xs.length + 1), days: days.length };   // p1 = one-sided p for 'mean > 0'
}
