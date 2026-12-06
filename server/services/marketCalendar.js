// NYSE / CME NQ market calendar — holidays and early closes.
// Covers 2024–2027. Add future years as needed.

// Full closures (no RTH cash session, CME Globex closed during the day).
const FULL_CLOSED_HOLIDAYS = new Set([
  // 2024
  '2024-01-01', // New Year's Day
  '2024-03-29', // Good Friday
  '2024-12-25', // Christmas

  // 2025
  '2025-01-01', // New Year's Day
  '2025-01-09', // National Day of Mourning (Jimmy Carter)
  '2025-04-18', // Good Friday
  '2025-12-25', // Christmas

  // 2026
  '2026-01-01', // New Year's Day
  '2026-04-03', // Good Friday
  '2026-12-25', // Christmas

  // 2027 -- UNVERIFIED (CME holiday-calendar fetch timed out 2026-11-27; decision early_close_calendar_2027_unverified, hr-027)
  '2027-01-01', // New Year's Day
  '2027-03-26', // Good Friday
  '2027-12-24', // Christmas (observed — Dec 25 is Saturday)
]);

// CME holiday half-days: NYSE cash is closed all day (rthCloseEtMin = null),
// while CME Globex equity index futures trade overnight and halt at 13:00 ET (780).
const CME_HOLIDAY_HALTS = new Set([
  // 2024
  '2024-01-15', // MLK Day
  '2024-02-19', // Presidents' Day
  '2024-05-27', // Memorial Day
  '2024-06-19', // Juneteenth
  '2024-07-04', // Independence Day
  '2024-09-02', // Labor Day
  '2024-11-28', // Thanksgiving

  // 2025
  '2025-01-20', // MLK Day
  '2025-02-17', // Presidents' Day
  '2025-05-26', // Memorial Day
  '2025-06-19', // Juneteenth
  '2025-07-04', // Independence Day
  '2025-09-01', // Labor Day
  '2025-11-27', // Thanksgiving

  // 2026
  '2026-01-19', // MLK Day
  '2026-02-16', // Presidents' Day
  '2026-05-25', // Memorial Day
  '2026-06-19', // Juneteenth
  '2026-07-03', // Independence Day (observed — Jul 4 is Saturday)
  '2026-09-07', // Labor Day
  '2026-11-26', // Thanksgiving

  // 2027 -- UNVERIFIED (CME holiday-calendar fetch timed out 2026-11-27; decision early_close_calendar_2027_unverified, hr-027)
  '2027-01-18', // MLK Day
  '2027-02-15', // Presidents' Day
  '2027-05-31', // Memorial Day
  '2027-06-18', // Juneteenth (observed — Jun 19 is Saturday)
  '2027-07-05', // Independence Day (observed — Jul 4 is Sunday)
  '2027-09-06', // Labor Day
  '2027-11-25', // Thanksgiving
]);

const HOLIDAYS = new Set([...FULL_CLOSED_HOLIDAYS, ...CME_HOLIDAY_HALTS]);

// Equity early close: NYSE cash closes 13:00 ET (780), CME NQ closes 13:15 ET (795).
// Note: 2026-07-02 removed (NQ traded a full 1,380-bar day; 2026-07-03 is the holiday halt).
const EARLY_CLOSES = new Map([
  // 2024
  ['2024-07-03', 'July 4th eve'],
  ['2024-11-29', 'day after Thanksgiving'],
  ['2024-12-24', 'Christmas Eve'],

  // 2025
  ['2025-07-03', 'July 4th eve'],
  ['2025-11-28', 'day after Thanksgiving'],
  ['2025-12-24', 'Christmas Eve'],

  // 2026
  ['2026-11-27', 'day after Thanksgiving'],
  ['2026-12-24', 'Christmas Eve'],

  // 2027 -- UNVERIFIED (CME holiday-calendar fetch timed out 2026-11-27; decision early_close_calendar_2027_unverified, hr-027)
  ['2027-11-26', 'day after Thanksgiving'],
]);

const HOLIDAY_NAMES = new Map([
  ['01-01', "New Year's Day"],
  ['01-09', 'National Day of Mourning'],
  ['01-15', 'MLK Day'], ['01-18', 'MLK Day'], ['01-19', 'MLK Day'], ['01-20', 'MLK Day'],
  ['02-15', "Presidents' Day"], ['02-16', "Presidents' Day"], ['02-17', "Presidents' Day"], ['02-19', "Presidents' Day"],
  ['03-26', 'Good Friday'], ['03-29', 'Good Friday'], ['04-03', 'Good Friday'], ['04-18', 'Good Friday'],
  ['05-25', 'Memorial Day'], ['05-26', 'Memorial Day'], ['05-27', 'Memorial Day'], ['05-31', 'Memorial Day'],
  ['06-18', 'Juneteenth (observed)'], ['06-19', 'Juneteenth'],
  ['07-03', 'Independence Day (observed)'], ['07-04', 'Independence Day'], ['07-05', 'Independence Day (observed)'],
  ['09-01', 'Labor Day'], ['09-02', 'Labor Day'], ['09-06', 'Labor Day'], ['09-07', 'Labor Day'],
  ['11-25', 'Thanksgiving'], ['11-26', 'Thanksgiving'], ['11-27', 'Thanksgiving'], ['11-28', 'Thanksgiving'],
  ['12-24', 'Christmas (observed)'], ['12-25', 'Christmas'],
]);

/** Dates with NO CME Globex session at all (sorted). Shared source for the Python switch-decision producer (half-day policy 2026-11-27). */
export function fullClosedDates() {
  return [...FULL_CLOSED_HOLIDAYS].sort();
}

export const ENTRY_CUTOFF_BEFORE_CME_CLOSE_MIN = 15;
export const PRE_FLATTEN_BEFORE_CME_CLOSE_MIN = 5;

function toDateStr(date) {
  if (!date) return '';
  if (typeof date === 'string') return date.slice(0, 10);
  if (date instanceof Date && !Number.isNaN(date.getTime())) {
    return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York' }).format(date);
  }
  return String(date).slice(0, 10);
}

/**
 * Returns { rthCloseEtMin, cmeCloseEtMin, kind } for a session date:
 *   - 'EQUITY_EARLY':     { rthCloseEtMin: 780,  cmeCloseEtMin: 795,  kind: 'EQUITY_EARLY' }
 *   - 'CME_HOLIDAY_HALT': { rthCloseEtMin: null, cmeCloseEtMin: 780,  kind: 'CME_HOLIDAY_HALT' }
 *   - 'FULL_CLOSED':      { rthCloseEtMin: null, cmeCloseEtMin: null, kind: 'FULL_CLOSED' }
 *   - 'NORMAL':           { rthCloseEtMin: 960,  cmeCloseEtMin: 1020, kind: 'NORMAL' }
 */
export function getSessionCloseInfo(date) {
  const dateStr = toDateStr(date);
  if (EARLY_CLOSES.has(dateStr)) {
    return { rthCloseEtMin: 780, cmeCloseEtMin: 795, kind: 'EQUITY_EARLY' };
  }
  if (CME_HOLIDAY_HALTS.has(dateStr)) {
    return { rthCloseEtMin: null, cmeCloseEtMin: 780, kind: 'CME_HOLIDAY_HALT' };
  }
  if (FULL_CLOSED_HOLIDAYS.has(dateStr)) {
    return { rthCloseEtMin: null, cmeCloseEtMin: null, kind: 'FULL_CLOSED' };
  }
  return { rthCloseEtMin: 960, cmeCloseEtMin: 1020, kind: 'NORMAL' };
}

/**
 * ET minute-of-day after which new entries are blocked on early-close / CME-halt days;
 * null on NORMAL or FULL_CLOSED days.
 */
export function entryCutoffEtMin(date) {
  const info = getSessionCloseInfo(date);
  if (info.kind !== 'EQUITY_EARLY' && info.kind !== 'CME_HOLIDAY_HALT') return null;
  return info.cmeCloseEtMin - ENTRY_CUTOFF_BEFORE_CME_CLOSE_MIN;
}

/** A holiday or half day on the app's market calendar (an early entry cutoff exists). Strategy services that were tested on full cash sessions record these days and do not
 * trade them (breakRunOrders.js, grindUpShadow.js). */
export const isShortSession = (dateStr) => entryCutoffEtMin(dateStr) != null;

/**
 * ET minute-of-day at which open Sim1 positions and resting entries are flattened/canceled
 * on early-close / CME-halt days; null on NORMAL or FULL_CLOSED days.
 */
export function flattenEtMin(date) {
  const info = getSessionCloseInfo(date);
  if (info.kind !== 'EQUITY_EARLY' && info.kind !== 'CME_HOLIDAY_HALT') return null;
  return info.cmeCloseEtMin - PRE_FLATTEN_BEFORE_CME_CLOSE_MIN;
}

/**
 * Returns null if normal trading day, or an object describing the special status:
 *   { type: 'HOLIDAY', name: 'Independence Day' }
 *   { type: 'EARLY_CLOSE', name: 'July 4th eve', rthCloseEtMin: 780 }
 */
export function getMarketStatus(dateStr) {
  if (HOLIDAYS.has(dateStr)) {
    const mmdd = dateStr.slice(5);
    const name = HOLIDAY_NAMES.get(mmdd) || 'Market Holiday';
    return { type: 'HOLIDAY', name };
  }
  const earlyCloseLabel = EARLY_CLOSES.get(dateStr);
  if (earlyCloseLabel) {
    return { type: 'EARLY_CLOSE', name: earlyCloseLabel, rthCloseEtMin: 780 }; // 1:00 PM ET
  }
  return null;
}

// isHoliday() removed 2026-07-16 (dead-ends audit) -- exported, zero callers anywhere
// in the repo (grep-verified). HOLIDAYS itself is still used by getMarketStatus() above.
// git history has it if ever needed again.

export function getEarlyCloseMinute(dateStr) {
  return EARLY_CLOSES.has(dateStr) ? 780 : null; // 780 = 1:00 PM ET; null = normal 4 PM close
}
