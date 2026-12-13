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

import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import { isInsideNqRollWeek } from '../acdShared.js';
import { isMesSetupType, rootOfSetupType } from '../../config/setupTypes.js';

const GOLD_LIVE_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '..', '..', 'scratch', 'gold_crude', 'live');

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
  // FIXED 2026-12-13: isInsideNqRollWeek() is the ROLL WEEK only (2nd Thursday .. the Monday before the 3rd Friday), so on Tue-Fri of expiry week this
  // fell back to the EXPIRING contract (2026-12-15..18 -> MNQZ6 / MESZ6, after Thu-Mon had already sent orders to H7, and Z6 stops trading at 09:30 on
  // 12-18). Liquidity does not move back after the roll: from the roll's first day (3rd Friday - 8 days = the 2nd Thursday) through the expiry day
  // itself, the order goes to the NEXT contract. The isInsideNqRollWeek() term is kept so this can never roll LATER than before.
  const front = contracts[idx];
  const rollStart = new Date(front.expiry); rollStart.setDate(rollStart.getDate() - 8);
  const chosen = (rollingEarly || today >= rollStart) ? contracts[idx + 1] : front;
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

/**
 * MGC (micro gold) order symbol for `dateStr` (YYYY-MM-DD, ET), derived from the GC contract the gold signal itself used (2026-12-13, docs/GOLD_MONTH_LEVEL_SIM1_DESIGN_20261213.md
 * section 11: the order month comes from the signal's roll-latched contract, never from a calendar rule here). scripts/gold_crude/gold_month_live.py `prep` writes
 * scratch/gold_crude/live/<date>.json with `contract` (e.g. "GCG27"); gold's listed months are G J M Q V Z, so the same letter + year is the MGC contract (MGCG27).
 *
 * FAILS CLOSED: a missing / unreadable file or a contract that is not GC<G|J|M|Q|V|Z><2 digits> throws, so no order can go out on a guessed month. orderSweep's caller catches the
 * throw per row (the entry is skipped and logged, never sent).
 *
 * UNCONFIRMED (hr-027): the exchange suffix. The code reads DTC_MGC_EXCHANGE and defaults to 'COMEX'; nobody has sent an MGC order through this Sim1 profile yet, so the
 * FIRST Sim1 MGC order confirms (or corrects) the symbol / exchange pair, and it may also need 1 vs 2 year digits per DTC_SYMBOL_YEAR_DIGITS exactly like MNQ / MES (cv-106).
 * Returns { letter, year, yearDigit, contractCode, orderSymbol, gcContract } like the quarterly resolver.
 */
export const GOLD_MONTH_LETTERS = 'FGJMQVZ';   // GC lists G J M Q V Z; F is accepted because the pattern in the brief names it, the live reader only ever writes the six
export function resolveMgcSymbolFromLiveFile(dateStr, yearDigits = 1, { liveDir = GOLD_LIVE_DIR, exchange = process.env.DTC_MGC_EXCHANGE || 'COMEX' } = {}) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(dateStr))) throw new Error(`resolveMgcSymbol: dateStr must be YYYY-MM-DD, got "${dateStr}"`);
  if (yearDigits !== 1 && yearDigits !== 2) throw new Error(`resolveMgcSymbol: yearDigits must be 1 or 2, got ${yearDigits}`);
  if (!/^[A-Z0-9]+$/.test(String(exchange))) throw new Error(`resolveMgcSymbol: invalid exchange "${exchange}"`);
  let j;
  try { j = JSON.parse(fs.readFileSync(path.join(liveDir, `${dateStr}.json`), 'utf8')); }
  catch (err) { throw new Error(`resolveMgcSymbol: no usable gold prep file for ${dateStr} (${err.code || err.message}); failing closed, no order symbol guessed`); }
  const m = /^GC([FGJMQVZ])(\d{2})$/.exec(String(j?.contract ?? ''));
  if (!m) throw new Error(`resolveMgcSymbol: prep file ${dateStr} has contract "${j?.contract}", not GC<month letter><2-digit year>; failing closed`);
  const letter = m[1], year = 2000 + Number(m[2]);
  const yearDigit = String(year).slice(yearDigits === 2 ? -2 : -1);
  const contractCode = `${letter}${yearDigit}`;
  return { letter, year, yearDigit, contractCode, orderSymbol: `MGC${contractCode}.${exchange}`, gcContract: j.contract };
}
/** Same, reading DTC_SYMBOL_YEAR_DIGITS from the active profile env (the shared behaviour of resolveFrontMonthSymbolFromEnv). */
export function resolveMgcSymbolFromEnv(dateStr, opts = {}) {
  return resolveMgcSymbolFromLiveFile(dateStr, Number(process.env.DTC_SYMBOL_YEAR_DIGITS) === 2 ? 2 : 1, opts);
}

export function contractSymbolForSetupType(setupType, dateStr) {
  // Gold (2026-12-13, step 2 of 3): the month comes from the signal's own GC contract (the prep file), never a calendar rule; throws (fails closed) with no prep file.
  if (rootOfSetupType(setupType) === 'MGC') return resolveMgcSymbolFromEnv(dateStr);
  return isMesSetupType(setupType)
    ? resolveMesFrontMonthSymbolFromEnv(dateStr)
    : resolveMnqFrontMonthSymbolFromEnv(dateStr);
}
