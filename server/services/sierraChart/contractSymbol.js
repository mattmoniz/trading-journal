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
  // Confirmed live 2026-10-07: the Trading Evaluator / Simulated Futures Trading Service backend
  // (SierraChart-DTC instance, port 11199) rejects the 1-digit year code Rithmic/Sim1 accepts
  // ("MNQZ6" -> "Order is not allowed based on the symbol") and requires 2 digits ("MNQZ26")
  // instead -- confirmed by a controlled test, same account, same price, only the digit count
  // changed. This is a genuinely different venue convention, not a bug in either direction.
  // yearDigits is driven by DTC_SYMBOL_YEAR_DIGITS in whichever config/dtc-accounts/*.env
  // profile is active -- see switch_dtc_account.mjs.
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
 * (2026-12-08 J267: now a thin wrapper over resolveQuarterlyFrontMonthSymbol('MNQ', ...); everything below still applies to MNQ and MES alike.)
 * Front-month contract for `dateStr` (YYYY-MM-DD, ET calendar date -- caller's
 * responsibility to pass the real ET "today," matching this codebase's own
 * CURRENT_DATE-not-toISOString convention).
 *
 * `yearDigits` (1 or 2, default 1) selects how many digits of the contract year to embed in
 * `contractCode`/`orderSymbol` -- this is a real, confirmed-live venue difference, not a
 * cosmetic choice: Rithmic/Sim1 wants 1 digit ("MNQZ6"), the Trading Evaluator / Simulated
 * Futures Trading Service backend wants 2 ("MNQZ26") and rejects the 1-digit form outright.
 * Callers should read this from `DTC_SYMBOL_YEAR_DIGITS` (set per-account in
 * config/dtc-accounts/*.env, applied via switch_dtc_account.mjs), never hardcode it.
 *
 * Rule: the nearest quarterly contract not yet past its own CME expiration (3rd Friday
 * of the contract month) -- EXCEPT once inside that contract's own roll week
 * (isInsideNqRollWeek(): 2nd Thursday through the Monday before 3rd Friday), where real
 * market liquidity has already migrated to the NEXT quarterly contract, so this function
 * rolls early to match. Total and pure -- always returns a real contract for any valid
 * date, never guesses/defaults on ambiguity (throws on a malformed dateStr instead).
 *
 * Returns { letter, year, yearDigit, contractCode, orderSymbol } where `orderSymbol` is
 * this codebase's one canonical symbol string (e.g. "MNQZ6.CME") -- confirmed 2026-09-28
 * against real resting orders returned by a live OPEN_ORDERS_REQUEST, and used everywhere
 * EXCEPT the actual DTC wire submission: `order_placements.symbol`, broker position/fill
 * matching (extractPositionForSymbol(), checkPositionInvariant()), and all logging/display
 * depend on this exact combined string being the single identity key throughout the app --
 * do not split it before passing it to any of those.
 *
 * CORRECTED 2026-10-07 (previously claimed Sierra Chart's DTC server "embeds the exchange
 * directly into the Symbol field" as a venue convention -- false, confirmed by a live A/B
 * test on one unchanged account: sending this combined string as `Symbol` with `Exchange:
 * ''` does NOT mean "exchange embedded in symbol" -- it means the server fell back to some
 * default/guessed exchange resolution, which silently filled every order at market
 * instantly regardless of price on Sim1, and was rejected outright ("not allowed based on
 * the symbol") on the Trading Evaluator). The real DTC wire protocol wants `Symbol` and
 * `Exchange` as two genuinely separate fields. dtcClient.js's submitOrder()/submitOcoOrder()
 * now split this combined string into the two wire fields automatically, right before
 * sending -- callers keep passing `{ symbol: contract.orderSymbol, exchange: '' }` exactly
 * as before; nothing above the wire-serialization layer needs to change.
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
