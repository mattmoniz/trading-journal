// How long NQ 1-minute range stays elevated around scheduled releases (user 2026-11-15: trades minutes before/after an announcement blow up). Descriptive, price-only (no setup
// outcomes), and only outside the sealed window (2025-05-17..2026-06-14). Per event type and minute offset: median of (event-day range / median range at that clock minute on
// non-event days) vs a placebo = same number of random non-event days; an offset is ELEVATED when the event median beats the placebo 95th percentile (derived, not typed).
// The window is the contiguous elevated run around offset 0. Usage: node scripts/event_window_profile.mjs [--write]
import { query } from '../server/db.js';
const WINDOWS = [['2023-03-07', '2025-05-16'], ['2026-06-15', null]], PRE = 45, POST_DEFAULT = 90, POST_FOMC = 150, PLACEBO_RUNS = 2000, TYPES = ['CPI', 'NFP', 'FOMC_DECISION'];
const med = (a) => { const s = [...a].sort((x, y) => x - y); const n = s.length; return n ? (n % 2 ? s[(n - 1) / 2] : (s[n / 2 - 1] + s[n / 2]) / 2) : null; };
const pct = (a, p) => { const s = [...a].sort((x, y) => x - y); return s[Math.min(s.length - 1, Math.floor(p * s.length))]; };
let seed = 12345; const rnd = () => { seed = (seed * 1664525 + 1013904223) % 4294967296; return seed / 4294967296; };
const inWin = (d) => WINDOWS.some(([a, b]) => d >= a && (b == null || d <= b));
export async function profile() {
  const ev = (await query(`SELECT event_date::text d, event_type t, event_time_et tm FROM event_calendar WHERE event_type = ANY($1) AND event_time_et IS NOT NULL AND event_date <= CURRENT_DATE`, [TYPES])).rows.filter((r) => inWin(r.d));
  const evDates = new Set(ev.map((r) => r.d)), out = {};
  for (const type of TYPES) {
    const mine = ev.filter((r) => r.t === type); if (!mine.length) continue;
    const [hh, mm] = mine[0].tm.split(':').map(Number), t0 = hh * 60 + mm, POST = type === 'FOMC_DECISION' ? POST_FOMC : POST_DEFAULT, lo = t0 - PRE, hi = t0 + POST;   // FOMC: the 14:30 press conference and the rest of the session are part of the event
    const bars = new Map();   // date -> offset -> range
    for (const [a, b] of WINDOWS) {
      const r = await query(`SELECT ts::date::text d, (EXTRACT(HOUR FROM ts) * 60 + EXTRACT(MINUTE FROM ts))::int m, (high - low)::float rg FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= $1::timestamp AND ts < $2::timestamp
        AND (EXTRACT(HOUR FROM ts) * 60 + EXTRACT(MINUTE FROM ts)) BETWEEN $3 AND $4 AND EXTRACT(ISODOW FROM ts) < 6`, [a, b ? `${b} 23:59:59` : '2099-01-01', lo, hi]);
      for (const x of r.rows) { if (!bars.has(x.d)) bars.set(x.d, new Map()); bars.get(x.d).set(x.m - t0, x.rg); }
    }
    const evD = mine.map((r) => r.d).filter((d) => bars.has(d)), nonD = [...bars.keys()].filter((d) => !evDates.has(d) && bars.get(d).size >= (PRE + POST) * 0.8);
    const rows = [];
    for (let o = -PRE; o <= POST; o++) {
      const base = med(nonD.map((d) => bars.get(d).get(o)).filter((v) => v != null)); if (!base) continue;
      const ratio = (d) => { const v = bars.get(d).get(o); return v == null ? null : v / base; };
      const er = evD.map(ratio).filter((v) => v != null); if (er.length < 8) continue;
      const nr = nonD.map(ratio).filter((v) => v != null), pl = [];
      for (let k = 0; k < PLACEBO_RUNS; k++) { const s = []; for (let j = 0; j < er.length; j++) s.push(nr[Math.floor(rnd() * nr.length)]); pl.push(med(s)); }
      const m = med(er), p95 = pct(pl, 0.95); rows.push({ offset: o, n: er.length, ratio: +m.toFixed(2), p95: +p95.toFixed(2), elevated: m > p95 && m > 1 });
    }
    const at = (o) => rows.find((r) => r.offset === o)?.elevated; let a = 0, b = 0; while (at(a - 1)) a--; while (at(b + 1)) b++;
    // offset 0 itself must be elevated; otherwise no window can be derived for this type
    out[type] = { time: mine[0].tm, events: evD.length, placeboDays: nonD.length, from: at(0) ? a : null, to: at(0) ? b : null, rows };
  }
  return out;
}
export async function persist(o) {
  await query(`CREATE TABLE IF NOT EXISTS event_window_profile (id bigserial PRIMARY KEY, computed_at timestamptz NOT NULL DEFAULT now(), event_type varchar(16) NOT NULL, event_time_et varchar(5) NOT NULL,
    from_min int, to_min int, events int NOT NULL, placebo_days int NOT NULL, rows jsonb NOT NULL)`);
  for (const [t, v] of Object.entries(o)) await query(`INSERT INTO event_window_profile (event_type, event_time_et, from_min, to_min, events, placebo_days, rows) VALUES ($1,$2,$3,$4,$5,$6,$7)`, [t, v.time, v.from, v.to, v.events, v.placeboDays, JSON.stringify(v.rows)]);
}
if (import.meta.url === `file://${process.argv[1]}`) {
  const o = await profile();
  if (process.argv.includes('--write')) { await persist(o); console.log('event_window_profile written'); }
  for (const [t, v] of Object.entries(o)) {
    console.log(`\n${t} ${v.time} ET: ${v.events} events, ${v.placeboDays} placebo days; elevated window offsets ${v.from} .. ${v.to} min`);
    console.log(v.rows.filter((r) => r.offset % 5 === 0 || Math.abs(r.offset) <= 3).map((r) => `${r.offset}:${r.ratio}x${r.elevated ? '*' : ''}(p95 ${r.p95})`).join('  '));
  }
  process.exit(0);
}
