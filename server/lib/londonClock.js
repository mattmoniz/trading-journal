// London wall-clock helpers for the gold auction seat (2026-12-14, docs/GOLD_AUCTION_SIM1_DESIGN_20261214.md). The rule is the LONDON clock (10:25:00 / 10:29:55 Europe/London): 05:25 ET for most of
// the year, 06:25 ET in the weeks the US and UK change their clocks on different dates (2026-03-08..03-28, 2026-10-25..10-31). Nothing here assumes a fixed offset: every conversion goes through
// the IANA zones (Intl), and a London wall time is turned into an instant with the guess-then-correct pattern (cv-074), never by adding a fixed number of hours.

/** Pure: a zone's wall clock of a Date as { date: 'YYYY-MM-DD', sec: seconds since the zone's midnight, dow: 0 (Sunday) .. 6 }. */
function zoneClock(now, timeZone) {
  const s = now.toLocaleString('sv-SE', { timeZone });   // 'YYYY-MM-DD HH:MM:SS'
  const [h, m, x] = s.slice(11, 19).split(':').map(Number);
  return { date: s.slice(0, 10), sec: h * 3600 + m * 60 + x, dow: new Date(`${s.slice(0, 10)}T12:00:00Z`).getUTCDay() };
}
export const londonClock = (now = new Date()) => zoneClock(now, 'Europe/London');

/** Pure: the UTC instant (ms) at which London's wall clock reads `sec` seconds after midnight on `dateStr` ('YYYY-MM-DD'). Guess the instant as if London were UTC, measure London's offset at the guess,
 *  correct, and re-measure once (the offset can differ across a changeover). A wall time that does not exist (spring-forward gap) or is ambiguous (autumn) is not a concern at 10:25 London. */
export function londonWallToUtcMs(dateStr, sec) {
  const [y, mo, d] = dateStr.split('-').map(Number);
  const want = Date.UTC(y, mo - 1, d) + sec * 1000;   // the wall time as if London were UTC
  let utc = want;
  for (let i = 0; i < 2; i++) {
    const c = londonClock(new Date(utc));
    const [cy, cm, cd] = c.date.split('-').map(Number);
    utc += want - (Date.UTC(cy, cm - 1, cd) + c.sec * 1000);   // minus what London's clock reads at `utc`, as if it were UTC
  }
  return utc;
}

/** Pure: the naive ET timestamp string 'YYYY-MM-DD HH:MM:SS' (the DB's convention for fired_at / expires_at) of a UTC instant (ms). */
export const etNaiveOfUtcMs = (ms) => new Date(ms).toLocaleString('sv-SE', { timeZone: 'America/New_York' });

/** Pure: the naive ET timestamp of `sec` seconds after London midnight on `dateStr`. 10:25:00 London on a normal day -> '<date> 05:25:00'; in a US-summer-time / UK-winter-time week -> '<date> 06:25:00'. */
export const londonSecToEtNaive = (dateStr, sec) => etNaiveOfUtcMs(londonWallToUtcMs(dateStr, sec));

export const hmsToSec = (h, m, s = 0) => h * 3600 + m * 60 + s;
