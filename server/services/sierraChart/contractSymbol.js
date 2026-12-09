// Deterministic MNQ front-month contract symbol resolution for real order placement.
//
// DELIBERATELY DOES NOT read price_bars_contract_calendar. That table is (1) NQ-scoped,
// not MNQ (this app's detection/pricing walks NQ bars while modeling MNQ $/pt -- see
// server/config/instruments.js), (2) ranked by SUM(volume), a backtest-continuity
// heuristic that LAGS the real roll -- it only flips once the new contract's ingested bar
// volume exceeds the old, which during the roll-week overlap can point at the expiring,
// illiquid contract for hours, exactly the wrong target for a brand-new real order, and
// (3) only as fresh as the last ingest -- a missing/stale "today" row would otherwise
// need a silent fallback, which a real-order system must never do. Flagged by DeepSeek
// design review, 2026-09-29 (docs/OPEN_THREADS.md's 2026-09-28 Sierra Chart entry).
//
// Instead: a pure, total, date-derived function. MNQ and NQ share the exact same CME
// quarterly (Mar/Jun/Sep/Dec, letters H/M/U/Z) cycle and expiration dates, so this needs
// no live data at all and can never be stale.

import { isInsideNqRollWeek } from '../acdShared.js';
import { isVolControlCloseMesType } from '../../config/setupTypes.js';

const QUARTERLY_MONTHS = [
  { letter: 'H', month: 2 },  // March
  { letter: 'M', month: 5 },  // June
  { letter: 'U', month: 8 },  // September
  { letter: 'Z', month: 11 }, // December
];

function thirdFridayOfMonth(year, month) {
  const d = new Date(year, month, 1);
  let count = 0;
  while (d.getMonth() === month) {
    if (d.getDay() === 5) { count++; if (count === 3) return d; }
    d.setDate(d.getDate() + 1);
  }
  /* istanbul ignore next -- every calendar month structurally has 3+ Fridays */
  throw new Error(`resolveQuarterlyFrontMonthSymbol: no 3rd Friday found for ${year}-${month} -- should be impossible`);
}

function* quarterlyContractsFrom(startYear) {
  // startYear .. startYear + 2 (FIXED 2026-11-22): the caller passes (year - 1), so +1 stopped at the CURRENT year and every date in the
  // December roll week and after the December expiry threw (no next contract: March of next year was never generated).
  for (let y = startYear; y <= startYear + 2; y++) {
    for (const q of QUARTERLY_MONTHS) yield { letter: q.letter, year: y, expiry: thirdFridayOfMonth(y, q.month) };
  }
}

/** Shared CME quarterly equity-index front-month resolver (MNQ and MES share the Mar/Jun/Sep/Dec 3rd-Friday cycle and CME roll week). */
export function resolveQuarterlyFrontMonthSymbol(root, dateStr, yearDigits = 1) {
  if (!/^[A-Z0-9]+$/.test(String(root || ''))) {
    throw new Error(`resolveQuarterlyFrontMonthSymbol: invalid root "${root}"`);
  }
  if (!/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) {
    throw new Error(`resolve${root}FrontMonthSymbol: dateStr must be YYYY-MM-DD, got "${dateStr}"`);
  }
  if (yearDigits !== 1 && yearDigits !== 2) {
    throw new Error(`resolve${root}FrontMonthSymbol: yearDigits must be 1 or 2, got ${yearDigits}`);
  }
  const [y, m, d] = dateStr.split('-').map(Number);
  const today = new Date(y, m - 1, d);
  const rollingEarly = isInsideNqRollWeek(dateStr);

  const contracts = [...quarterlyContractsFrom(y - 1)].sort((a, b) => a.expiry - b.expiry);
  const idx = contracts.findIndex((c) => c.expiry >= today);
  if (idx === -1) {
    throw new Error(`resolve${root}FrontMonthSymbol: no unexpired quarterly contract found for ${dateStr} -- should be impossible within the 2-year lookahead window`);
  }
  const chosen = rollingEarly ? contracts[idx + 1] : contracts[idx];
  const yearDigit = String(chosen.year).slice(yearDigits === 2 ? -2 : -1);
  const contractCode = `${chosen.letter}${yearDigit}`;
  return {
    letter: chosen.letter,
    year: chosen.year,
    yearDigit,
    contractCode,
    orderSymbol: `${root}${contractCode}.CME`,
  };
}

/**
 * Front-month MNQ contract for `dateStr` (YYYY-MM-DD, ET calendar date -- caller's
 * responsibility to pass the real ET "today," matching this codebase's own
 * CURRENT_DATE-not-toISOString convention).
 * ...
 */
export function resolveMnqFrontMonthSymbol(dateStr, yearDigits = 1) {
  return resolveQuarterlyFrontMonthSymbol('MNQ', dateStr, yearDigits);
}

/** Front-month MES contract for `dateStr` (YYYY-MM-DD, ET calendar date). Shares the CME equity-index quarterly cycle with MNQ. */
export function resolveMesFrontMonthSymbol(dateStr, yearDigits = 1) {
  return resolveQuarterlyFrontMonthSymbol('MES', dateStr, yearDigits);
}

export function resolveFrontMonthSymbolFromEnv(root, dateStr) {
  const raw = Number(process.env.DTC_SYMBOL_YEAR_DIGITS);
  const yearDigits = raw === 2 ? 2 : 1;
  return resolveQuarterlyFrontMonthSymbol(root, dateStr, yearDigits);
}

/**
 * Same as resolveMnqFrontMonthSymbol(), but reads yearDigits from DTC_SYMBOL_YEAR_DIGITS
 * (set per-account by config/dtc-accounts/*.env via switch_dtc_account.mjs) instead of taking
 * it as an explicit argument -- the one, shared place every real call site should read this
 * from, so the env-var name and its 1/1-is-the-safe-default behavior aren't duplicated at each
 * call site. Unset or malformed -> defaults to 1 (Rithmic/Sim1's convention), never throws on
 * a bad env value -- a bad/missing value should fail the way the OLD, pre-fix code always
 * behaved (1 digit), not in some new, undiscovered way.
 */
export function resolveMnqFrontMonthSymbolFromEnv(dateStr) {
  return resolveFrontMonthSymbolFromEnv('MNQ', dateStr);
}

/** Same as resolveMesFrontMonthSymbol(), reading DTC_SYMBOL_YEAR_DIGITS from the active profile env. */
export function resolveMesFrontMonthSymbolFromEnv(dateStr) {
  return resolveFrontMonthSymbolFromEnv('MES', dateStr);
}

export function contractSymbolForSetupType(setupType, dateStr) {
  return isVolControlCloseMesType(setupType)
    ? resolveMesFrontMonthSymbolFromEnv(dateStr)
    : resolveMnqFrontMonthSymbolFromEnv(dateStr);
}
