// Calendar month arithmetic that cannot overflow. `Date.setUTCMonth(getUTCMonth() - n)` asks for a day that may not exist in the target month
// (July 31 minus one month = "June 31" = July 1), so the result silently lands in the CURRENT month. Found 2026-10-27: compute_levels.js used it for the
// prior-month levels and the 3-month window start, so 17 trading dates since 2023-03 (every 31st after a 30-day month, plus March 29-31) carried the CURRENT
// month's high/low/value area as "prior month". Always shift by whole months through this helper: the day of month is clamped to the target month's last day.
export function shiftMonthsClamped(dateStr, n) {
  const [y, m, d] = dateStr.slice(0, 10).split('-').map(Number);
  const t = Date.UTC(y, m - 1 + n, 1), ty = new Date(t).getUTCFullYear(), tm = new Date(t).getUTCMonth();
  const last = new Date(Date.UTC(ty, tm + 1, 0)).getUTCDate();
  return new Date(Date.UTC(ty, tm, Math.min(d, last))).toISOString().slice(0, 10);
}

// Trading-day dates (CLAUDE.md cv-073/cv-074, Fable audit F35, 2026-11-10). the ISO-string date slice of `new Date()` is the UTC date, which is TOMORROW's date after 19:00-20:00 ET;
// a Date built from toLocaleString('en-US', {timeZone: 'America/New_York'}) and then toISOString()'d is wrong in the other direction when the process timezone is not UTC. These two
// helpers always answer "what is the date on the New York wall clock at this instant", independent of the process timezone.
export function etDateOf(instant = new Date()) {
  return new Date(instant).toLocaleDateString('en-CA', { timeZone: 'America/New_York' }); // YYYY-MM-DD
}
export const etToday = () => etDateOf(new Date());
/** Calendar-day arithmetic on a YYYY-MM-DD string (UTC noon anchor, so no DST or timezone edge). */
export function shiftDays(dateStr, n) {
  const d = new Date(`${dateStr.slice(0, 10)}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

// Start of the CURRENT CME Globex session as a naive New York wall-clock timestamp 'YYYY-MM-DD 18:00:00' (2026-11-26, J127 finding 1).
// The session opens 18:00 ET on the prior weekday; Friday 18:00 through Sunday 18:00 has no trading, so a weekend instant (and Monday's
// session) maps to Friday 18:00. Deliberately NOT holiday-aware: marketCalendar.js lists NYSE equity holidays, but CME NQ trades a
// shortened session on most of them (Thanksgiving to 13:00, reopening 18:00), so skipping a holiday merged two CME sessions. This is the
// same boundary as the fire_sim eff_session_date / tournament.simulate_book per-session reset.
export function cmeSessionStartEt(instant = new Date()) {
  const hour = Number(new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', hour: '2-digit', hourCycle: 'h23' }).format(new Date(instant)));
  let d = hour >= 18 ? etDateOf(instant) : shiftDays(etDateOf(instant), -1);
  const dow = new Date(`${d}T12:00:00Z`).getUTCDay();
  if (dow === 6) d = shiftDays(d, -1);
  else if (dow === 0) d = shiftDays(d, -2);
  return `${d} 18:00:00`;
}

// CME trade (session) date, 2026-12-14 (roll-week process, docs/ROLL_WEEK_PROCESS.md): the session that opens at 18:00 ET belongs to the NEXT calendar
// day, so 18:00-23:59 ET maps to tomorrow. Used to pick the quarterly order contract so it switches at the 18:00 open on roll eve (when the charts move),
// not at midnight. Weekends need no special case: the order contract only ever changes on a Thursday session.
export function etSessionDateOf(instant = new Date()) {
  const hour = Number(new Intl.DateTimeFormat('en-US', { timeZone: 'America/New_York', hour: '2-digit', hourCycle: 'h23' }).format(new Date(instant)));
  const d = etDateOf(instant);
  return hour >= 18 ? shiftDays(d, 1) : d;
}
/** Same for a naive New York wall-clock string ('YYYY-MM-DD HH:MM[:SS...]', e.g. active_setups.fired_at::text); null if it cannot be read. Pure string work, no time zone. */
export function sessionDateOfNaiveEt(naive) {
  const m = /^(\d{4}-\d{2}-\d{2})[ T](\d{2}):/.exec(String(naive ?? ''));
  if (!m) return null;
  return Number(m[2]) >= 18 ? shiftDays(m[1], 1) : m[1];
}
