// Per-symbol DisplayPriceMultiplier cache -- the factor broker-originated fill-price
// fields (ORDER_UPDATE's AverageFillPrice/LastFillPrice) need multiplying by to get the
// real float price. Confirmed live 2026-09-29: MNQZ6.CME real fills arrived as e.g.
// `3043725`; a live SECURITY_DEFINITION_FOR_SYMBOL_REQUEST for that exact symbol returned
// DisplayPriceMultiplier=0.00999999776482582, and `3043725 * that = 30437.24...`,
// rounding to the real `30437.25`. `Price1`/`Price2` this app sets when SUBMITTING an
// order are NOT affected by this -- only fields the broker reports back.
//
// Deliberately keyed by the exact symbol string (e.g. "MNQZ6.CME"), not a generic root --
// a contract roll (MNQZ6 -> MNQH7) is a different symbol string and gets its own fresh
// fetch, so this cache is automatically roll-safe without any explicit invalidation logic.
// Successful answers are cached for the process lifetime (one request per distinct contract this
// process ever trades). Failed lookups are only remembered briefly -- see FAILED_LOOKUP_RETRY_MS.

const cache = new Map(); // symbol -> multiplier (number), only ever a REAL answer
// A failed/timed-out lookup is NOT cached for the process lifetime (it used to be, 2026-10-19 incident: one
// 4s timeout on the new front-month MNQZ26.CME poisoned that symbol until the next restart, so every fill on it
// was stored with no price and the daily-loss gate refused all entries for ~7h). It is remembered only briefly so
// a burst of fill updates doesn't fire a request each; the next call after the window retries.
export const FAILED_LOOKUP_RETRY_MS = 15000;
const failedAt = new Map(); // symbol -> epoch ms of the last failed lookup
const inFlight = new Map(); // symbol -> Promise of the lookup currently running (concurrent callers share it)

/**
 * Returns the real DisplayPriceMultiplier for `symbol`, fetching and caching it via a
 * live DTC request if not already known. Returns null (never guesses/defaults) if the
 * client isn't connected or no response arrives in time -- callers must treat null as
 * "cannot convert this price safely right now," not as "multiplier is 1."
 */
export async function getPriceMultiplier(dtcClient, symbol, now = Date.now) {
  if (cache.has(symbol)) return cache.get(symbol);
  if (inFlight.has(symbol)) return inFlight.get(symbol);
  const lastFail = failedAt.get(symbol);
  if (lastFail != null && now() - lastFail < FAILED_LOOKUP_RETRY_MS) return null;
  if (!dtcClient || !dtcClient.isLoggedOn) return null;

  const requestedAt = now();
  const p = new Promise((resolve) => {
    let resolved = false;
    const onSecurityDefinition = (msg) => {
      if (msg.Symbol !== symbol || resolved) return;
      resolved = true;
      dtcClient.off('securityDefinition', onSecurityDefinition);
      resolve(Number.isFinite(msg.DisplayPriceMultiplier) ? msg.DisplayPriceMultiplier : null);
    };
    dtcClient.on('securityDefinition', onSecurityDefinition);
    try { dtcClient.requestSecurityDefinition(symbol); }
    catch { dtcClient.off('securityDefinition', onSecurityDefinition); resolve(null); return; }
    setTimeout(() => {
      if (resolved) return;
      resolved = true;
      dtcClient.off('securityDefinition', onSecurityDefinition);
      resolve(null);
    }, 4000);
  }).then((multiplier) => {
    inFlight.delete(symbol);
    if (multiplier != null) { cache.set(symbol, multiplier); failedAt.delete(symbol); }
    else failedAt.set(symbol, requestedAt);
    return multiplier;
  });
  inFlight.set(symbol, p);
  return p;
}

/** Test helper: forget everything this module remembers. */
export function _resetPriceMultiplierCacheForTests() { cache.clear(); failedAt.clear(); inFlight.clear(); }

/** Apply a symbol's real multiplier to a broker-reported price field. Returns null if the
 * multiplier isn't known -- callers must not silently store a possibly-wrong raw value. */
export function applyPriceMultiplier(rawValue, multiplier) {
  if (!Number.isFinite(rawValue) || !Number.isFinite(multiplier)) return null;
  return rawValue * multiplier;
}

/**
 * Structural sanity check on a converted broker fill price (added 2026-10-05). Returns
 * { ok: true } or { ok: false, reason }. Checks only what must hold by order-type rules,
 * never a price threshold:
 *   LIMIT BUY  fills at or below its limit;   LIMIT SELL fills at or above its limit.
 *   STOP  BUY  fills at or above its trigger; STOP  SELL fills at or below its trigger.
 *   MARKET     no price constraint.
 * A violation means the conversion or the attribution is wrong, not that the market moved.
 * Caught live 2026-10-05: a SELL limit at 31352.75 "filled" at 313.57 (wrong multiplier),
 * and a BUY stop at 31389.75 "filled" at 31357.50 (below its trigger).
 */
export function fillPriceSanity({ orderType, side, price1, fillPrice }) {
  if (!Number.isFinite(fillPrice)) return { ok: false, reason: 'fill price is not a finite number' };
  if (orderType === 'MARKET' || !Number.isFinite(price1)) return { ok: true };
  const EPS = 1e-6;
  const isBuy = side === 'BUY';
  if (orderType === 'LIMIT') {
    if (isBuy && fillPrice > price1 + EPS) return { ok: false, reason: `BUY limit ${price1} filled above its limit at ${fillPrice}` };
    if (!isBuy && fillPrice < price1 - EPS) return { ok: false, reason: `SELL limit ${price1} filled below its limit at ${fillPrice}` };
  } else if (orderType === 'STOP') {
    if (isBuy && fillPrice < price1 - EPS) return { ok: false, reason: `BUY stop ${price1} filled below its trigger at ${fillPrice}` };
    if (!isBuy && fillPrice > price1 + EPS) return { ok: false, reason: `SELL stop ${price1} filled above its trigger at ${fillPrice}` };
  }
  return { ok: true };
}

/**
 * Parses the bid/ask the Sierra simulator writes into a fill's InfoText, e.g.
 * "Trade simulation fill. Bid: 31564.75 Ask: 31565.00 Last: 31564.75". Returns { bid, ask } or null.
 */
export function parseBidAskFromInfo(infoText) {
  if (typeof infoText !== 'string') return null;
  const m = infoText.match(/Bid:\s*([\d.]+)\s+Ask:\s*([\d.]+)/);
  if (!m) return null;
  return { bid: Number(m[1]), ask: Number(m[2]) };
}

/**
 * Classifies a converted fill (2026-10-06). Replaces the plain pass/refuse decision for cases where the
 * fill breaks its order's limit/stop rule:
 *   OK               -- fill obeys the order-type rule.
 *   MARKET_EXECUTION -- breaks the rule, BUT equals the bid (sell) or ask (buy) the broker reported at the
 *                       moment of the fill. Sierra's simulator fills resting orders at market this way, so the
 *                       price is real and is kept, flagged.
 *   REFUSED          -- breaks the rule and matches no reported bid/ask. Likely a conversion or attribution error.
 * Uses only the broker's own quote, so there is no hand-set threshold.
 */
export function classifyFill({ orderType, side, price1, fillPrice, infoText }) {
  const base = fillPriceSanity({ orderType, side, price1, fillPrice });
  if (base.ok) return { status: 'OK', reason: null };
  const quote = parseBidAskFromInfo(infoText);
  const EPS = 1e-6;
  const atQuote = quote && (side === 'SELL' ? Math.abs(fillPrice - quote.bid) < EPS : Math.abs(fillPrice - quote.ask) < EPS);
  if (atQuote) return { status: 'MARKET_EXECUTION', reason: `${base.reason}; fill equals the broker's ${side === 'SELL' ? 'bid' : 'ask'} at fill time` };
  return { status: 'REFUSED', reason: base.reason };
}

// MNQ and MES minimum price increment (both 0.25 index points; MGC's 0.10 lives in config/instruments.js, read it with tickFor(symbol)). Converted broker prices are rounded to it (2026-10-06): the broker's
// DisplayPriceMultiplier (0.00999999776...) lands a fraction of a cent off the real tick (raw 3135700 -> 31356.993),
// which matches Sierra's own quoted prices exactly once rounded to the tick. Source: CME MNQ/MES contract tick size.
export const MNQ_TICK = 0.25;
export const MES_TICK = 0.25;
export function toTickPrice(value, tick = MNQ_TICK) {
  if (!Number.isFinite(value)) return null;
  // toFixed(10) strips float dust for ticks that are not a binary fraction (MGC 0.10: 27001 * 0.1 = 2700.1000000000004). A multiple of 0.25 is exact in binary, so MNQ/MES results are unchanged.
  return Number((Math.round(value / tick) * tick).toFixed(10));
}
