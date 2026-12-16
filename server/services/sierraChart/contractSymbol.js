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
import { etDateOf, etSessionDateOf, sessionDateOfNaiveEt, shiftDays } from '../../lib/dateMath.js';
import { isCrudeApiType, isGoldAuctionType, isMesSetupType, rootOfSetupType } from '../../config/setupTypes.js';

const GOLD_LIVE_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '..', '..', 'scratch', 'gold_crude', 'live');
// The gold auction seat (2026-12-14, docs/GOLD_AUCTION_SIM1_DESIGN_20261214.md) fires at 05:25 ET, before the gold month seat's 07:30 prep file exists, and must NEVER write into GOLD_LIVE_DIR (the month seat's
// maybePrep() treats an existing <date>.json as "prep done" and would then scan with no levels). Its reader (gold_auction_live.py) writes its own <date>.json here: { contract: 'GCG27', ... }.
export const GOLD_AUCTION_LIVE_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '..', '..', 'scratch', 'gold_crude', 'live_auction');

// The crude API seat (2026-12-14, docs/CRUDE_API_SIM1_DESIGN_20261214.md): its reader (crude_api_live.py) writes <WEDNESDAY date>.json here on a FIRE: { contract: 'CLG27', mcl_symbol_month: 'G27', ... }. The row's trade_date is the Wednesday
// session it trades in (design 9.9), so the lookup key is row.trade_date; the reader's own event row keeps the Tuesday.
export const CRUDE_API_LIVE_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '..', '..', 'scratch', 'gold_crude', 'live_crude');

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

  const contracts = [...quarterlyContractsFrom(y - 1)].sort((a, b) => a.expiry - b.expiry);
  const idx = contracts.findIndex((c) => c.expiry >= today);
  if (idx === -1) {
    throw new Error(`resolve${root}FrontMonthSymbol: no unexpired quarterly contract found for ${dateStr} -- should be impossible within the 2-year lookahead window`);
  }
  // FIXED 2026-12-13: isInsideNqRollWeek() is the ROLL WEEK only (2nd Thursday .. the Monday before the 3rd Friday), so on Tue-Fri of expiry week this
  // fell back to the EXPIRING contract (2026-12-15..18 -> MNQZ6 / MESZ6, after Thu-Mon had already sent orders to H7, and Z6 stops trading at 09:30 on
  // 12-18). Liquidity does not move back after the roll: from the roll's first day (3rd Friday - 8 days = the 2nd Thursday) through the expiry day
  // itself, the order goes to the NEXT contract. (SUPERSEDED 2026-12-14 below: the switch day is now the Monday of expiry week, and the
  // isInsideNqRollWeek() term is gone; the 'never back to the expiring contract' property is kept: from the switch through expiry, NEXT.)
  const front = contracts[idx];
  // 2026-12-14 (the user: 'roll according to when the majority of the volume moves over'; claim roll_volume_crossover_monday_20261214):
  // switch on the MONDAY of expiry week (expiry - 4 days), not roll Thursday (expiry - 8). Sierra daily files, 21 rolls 2023-2026 (NQ, MNQ, ES):
  // the next contract out-trades the old one on that Monday in 18, on the Tuesday in 3, never before; on roll Thursday it had about 2-6% of the
  // micro's volume. Callers pass the CME SESSION date (etSessionDateOf / quarterlyContractDateForRow), so orders switch at the Sunday 18:00 open
  // after roll Thursday and the charts move over that weekend. Pure date arithmetic: no getNqRollWeekDates() (its Friday-start-month bug, KNOWN_ISSUES #25).
  const rollStart = new Date(front.expiry); rollStart.setDate(rollStart.getDate() - 4);
  const chosen = today >= rollStart ? contracts[idx + 1] : front;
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
 * of the contract month) -- EXCEPT from the Monday of expiry week (3rd Friday - 4 days; the
 * CME session date, so from the Sunday 18:00 open) through expiry, where the NEXT contract has
 * out-traded the old one (2026-12-14 data, claim roll_volume_crossover_monday_20261214; until
 * 2026-12-14 the switch was roll Thursday, 3rd Friday - 8 days). Total and pure -- always returns a real contract for any valid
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

/** M2K (micro Russell 2000) order symbol, same CME equity-index quarterly cycle as MNQ / MES (2026-12-15, register row 593); year digits from DTC_SYMBOL_YEAR_DIGITS. UNCONFIRMED on Sim1 (hr-027). */
export function resolveM2kFrontMonthSymbolFromEnv(dateStr) {
  return resolveFrontMonthSymbolFromEnv('M2K', dateStr);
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

/** Every MGC order symbol known for `dateStr`: the gold month seat's prep file and the gold auction seat's own file (either may be missing, or both name the same month). Never throws; [] when neither exists.
 *  Used by the reconciliation / position-sample / warm-up callers, which must know an MGC symbol from 05:25 ET (the auction seat) and not only from 07:30 ET (the month seat's prep). */
export function resolveMgcSymbolsAnyFromEnv(dateStr, opts = {}) {
  const out = [];
  for (const liveDir of [GOLD_LIVE_DIR, GOLD_AUCTION_LIVE_DIR]) {
    try { const r = resolveMgcSymbolFromEnv(dateStr, { ...opts, liveDir }); if (!out.some((x) => x.orderSymbol === r.orderSymbol)) out.push(r); } catch { /* this seat has no file for that date */ }
  }
  return out;
}

/**
 * MCL (micro WTI crude) order symbol for the trade date `dateStr` (the Wednesday session), derived from the CL contract the reader priced (design section 5 / 9.8). Mirrors resolveMgcSymbolFromLiveFile.
 * FAILS CLOSED on a missing file or a contract that is not CL<month letter><2 digits>. All twelve months list (FGHJKMNQUVXZ). The exchange comes from DTC_MCL_EXCHANGE, default 'NYMEX'.
 * UNCONFIRMED (hr-027): nobody has sent an MCL order through this profile; the SecurityDefinition check (crudeApiOrders.js, design 9.8) runs before the first order, and a rejection fails closed.
 * Returns { letter, year, yearDigit, contractCode, orderSymbol, clContract } like the MGC resolver.
 */
export const CRUDE_MONTH_LETTERS = 'FGHJKMNQUVXZ';
export function resolveMclSymbolFromLiveFile(dateStr, yearDigits = 1, { liveDir = CRUDE_API_LIVE_DIR, exchange = process.env.DTC_MCL_EXCHANGE || 'NYMEX' } = {}) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(dateStr))) throw new Error(`resolveMclSymbol: dateStr must be YYYY-MM-DD, got "${dateStr}"`);
  if (yearDigits !== 1 && yearDigits !== 2) throw new Error(`resolveMclSymbol: yearDigits must be 1 or 2, got ${yearDigits}`);
  if (!/^[A-Z0-9]+$/.test(String(exchange))) throw new Error(`resolveMclSymbol: invalid exchange "${exchange}"`);
  let j;
  try { j = JSON.parse(fs.readFileSync(path.join(liveDir, `${dateStr}.json`), 'utf8')); }
  catch (err) { throw new Error(`resolveMclSymbol: no usable crude file for ${dateStr} (${err.code || err.message}); failing closed, no order symbol guessed`); }
  const m = new RegExp(`^CL([${CRUDE_MONTH_LETTERS}])(\\d{2})$`).exec(String(j?.contract ?? ''));
  if (!m) throw new Error(`resolveMclSymbol: crude file ${dateStr} has contract "${j?.contract}", not CL<month letter><2-digit year>; failing closed`);
  const letter = m[1], year = 2000 + Number(m[2]);
  const yearDigit = String(year).slice(yearDigits === 2 ? -2 : -1);
  const contractCode = `${letter}${yearDigit}`;
  return { letter, year, yearDigit, contractCode, orderSymbol: `MCL${contractCode}.${exchange}`, clContract: j.contract };
}
/** Same, reading DTC_SYMBOL_YEAR_DIGITS from the active profile env (the shared behaviour of resolveFrontMonthSymbolFromEnv). */
export function resolveMclSymbolFromEnv(dateStr, opts = {}) {
  return resolveMclSymbolFromLiveFile(dateStr, Number(process.env.DTC_SYMBOL_YEAR_DIGITS) === 2 ? 2 : 1, opts);
}
/** Every MCL order symbol known from the crude files of the given dates (design 9.3: the file is keyed by the Wednesday session, so a Tuesday-evening position needs the SESSION date AND the calendar
 *  date, and a stuck position needs the days before). Never throws; [] when no file exists. `dates` = YYYY-MM-DD strings. */
export function resolveMclSymbolsForDates(dates, opts = {}) {
  const out = [];
  for (const d of [...new Set(dates.filter(Boolean))]) {
    try { const r = resolveMclSymbolFromEnv(d, opts); if (!out.some((x) => x.orderSymbol === r.orderSymbol)) out.push(r); } catch { /* no crude file that day */ }
  }
  return out;
}
/** The dates whose crude files can name a symbol that is (or may still be) open at `instant`: the calendar date, the session date (an 18:05 Tuesday fill is a Wednesday-session row) and the 5 days before the later of them. */
export function mclFileDatesAt(instant = new Date()) {
  const cal = etDateOf(instant), sess = etSessionDateOf(instant), top = sess > cal ? sess : cal, out = [cal, sess];
  for (let i = 1; i <= 5; i++) out.push(shiftDays(top, -i));
  return out;
}
/** Every MCL order symbol known at `instant` from the crude files (see mclFileDatesAt). */
export function resolveMclSymbolsAnyFromEnv(instant = new Date(), opts = {}) { return resolveMclSymbolsForDates(mclFileDatesAt(instant), opts); }

/** Root-aware symbol for a setup type. THROWS on a root it does not know (design 9.1: the old fall-through to MNQ is how a new instrument silently became MNQ). */
export function contractSymbolForSetupType(setupType, dateStr) {
  // Crude API (2026-12-14): the month comes from ITS OWN reader's file (scratch/gold_crude/live_crude/<Wednesday date>.json); fails closed the same way. dateStr must be the row's trade_date.
  if (isCrudeApiType(setupType)) return resolveMclSymbolFromEnv(dateStr);
  // Gold auction (2026-12-14): the month comes from ITS OWN reader's file (scratch/gold_crude/live_auction/<date>.json), never from the month seat's prep file (which does not exist yet at 05:25 ET); fails closed the same way.
  if (isGoldAuctionType(setupType)) return resolveMgcSymbolFromEnv(dateStr, { liveDir: GOLD_AUCTION_LIVE_DIR });
  // Gold (2026-12-13, step 2 of 3): the month comes from the signal's own GC contract (the prep file), never a calendar rule; throws (fails closed) with no prep file.
  if (rootOfSetupType(setupType) === 'MGC') return resolveMgcSymbolFromEnv(dateStr);
  const root = rootOfSetupType(setupType);
  if (root === 'MES' || root === 'MNQ') return isMesSetupType(setupType) ? resolveMesFrontMonthSymbolFromEnv(dateStr) : resolveMnqFrontMonthSymbolFromEnv(dateStr);
  if (root === 'M2K') return resolveM2kFrontMonthSymbolFromEnv(dateStr);   // 2026-12-15 (register row 593): the Russell micro shares the CME equity-index quarterly cycle; the symbol form (M2KH7.CME) is UNCONFIRMED on Sim1 (hr-027): the first order confirms it
  throw new Error(`contractSymbolForSetupType: no contract resolver for root ${JSON.stringify(root)} (setup type ${setupType}); failing closed`);
}

// ---- Session-date contract choice (2026-12-14, roll-week process, docs/ROLL_WEEK_PROCESS.md; the user's go 12-14 'Do it') ----
// The quarterly order contract is chosen by the CME SESSION date (18:00 ET opens the next day's session), so on roll eve orders switch at the
// 18:00 open, the same moment the Sierra charts are moved in the 17:00-18:00 break. Before this, callers passed the calendar date (CURRENT_DATE)
// and orders switched at midnight, six hours after the bars could.

/** Date to resolve a quarterly (MNQ / MES) row's contract from: the later of its trade_date and the session date of its own fired_at
 *  (some Globex detectors write trade_date = the calendar day for 18:00-23:59 fires). Gold is not quarterly: callers keep row.trade_date. */
export function quarterlyContractDateForRow(row) {
  const td = row?.trade_date == null ? null : String(row.trade_date instanceof Date ? etDateOf(row.trade_date) : row.trade_date).slice(0, 10);
  const sd = sessionDateOfNaiveEt(row?.fired_at);
  if (td && sd) return sd > td ? sd : td;
  return td || sd;
}

/** The MNQ / MES order symbols live at `instant`: the session's contracts first, then any other contract that was the order contract on the
 *  calendar day or in the 7 days before the session (review fix 2026-12-14): for a week after a switch the OLD contract stays under
 *  reconciliation and position sampling, so a position opened in it before the switch (held over the weekend) is never invisible.
 *  `mnqAll` = every MNQ symbol in `all` (the position sampler sums them into the MNQ broker_net). */
export function liveQuarterlyOrderSymbols(instant = new Date()) {
  const sess = etSessionDateOf(instant), cal = etDateOf(instant), wk = shiftDays(sess, -7);
  const mnq = resolveMnqFrontMonthSymbolFromEnv(sess).orderSymbol, mes = resolveMesFrontMonthSymbolFromEnv(sess).orderSymbol;
  const all = [mnq, mes];
  for (const d of [cal, wk]) for (const s of [resolveMnqFrontMonthSymbolFromEnv(d).orderSymbol, resolveMesFrontMonthSymbolFromEnv(d).orderSymbol]) if (!all.includes(s)) all.push(s);
  return { sessionDate: sess, calendarDate: cal, mnq, mes, all, mnqAll: all.filter((x) => x.startsWith('MNQ')) };
}

/** The M2K order symbols live at `instant` (same window as liveQuarterlyOrderSymbols: the session's contract, the calendar day's and the one a week before the session, so an old-contract position stays
 *  reconciled for a week after a switch). Kept OUT of liveQuarterlyOrderSymbols().all on purpose: its callers (and test_contract_symbol.mjs) read `all` as the MNQ / MES list; the M2K callers (connectionManager,
 *  routes/sierraChart.js) add this list beside it. Always-on list, like MNQ / MES: an M2K position must never look like an unknown broker position (hr-069). */
export function liveM2kOrderSymbols(instant = new Date()) {
  const sess = etSessionDateOf(instant), cal = etDateOf(instant), wk = shiftDays(sess, -7);
  const out = [];
  for (const d of [sess, cal, wk]) { const sym = resolveM2kFrontMonthSymbolFromEnv(d).orderSymbol; if (!out.includes(sym)) out.push(sym); }
  return out;
}

/** The Sierra .scid code of the quarterly order contract for an ET date (session date in the evening), e.g. 'NQH27' / 'ESH27': what the
 *  tick readers are pinned to so a seat's direction is read off the contract its order goes to (review 2026-12-14; on the switch Monday the
 *  old contract can still lead the morning's tick count). One copy (cv-079): oobOrbOrders / expiryWeekOrders / noiseBandOrders. */
export function scidContractCode(root, dateStr = etSessionDateOf(new Date())) {
  return `${root}${resolveQuarterlyFrontMonthSymbol(root, dateStr, 2).contractCode}`;
}
