// Every MCL (micro crude) order symbol the app must keep under reconciliation, the position sample and the price-multiplier warm-up (design docs/CRUDE_API_SIM1_DESIGN_20261214.md section 9 item 3).
// The crude seat's contract file is keyed by the WEDNESDAY session, so on Tuesday evening (calendar date Tuesday, session date Wednesday) a list built from today's date alone misses the symbol, and
// an overnight MCL position would look like an unknown broker position (hr-069) and halt the switch. So the list is the union of:
//   (a) the crude files of the calendar date, the session date and the 5 days before (contractSymbol.mclFileDatesAt), and
//   (b) the symbol of every MCL order_placements row that holds a position or was created in the last 3 days (a row outlives its file).
// Never throws (a DB error falls back to the files); [] when nothing is known.
import { query } from '../../db.js';
import { resolveMclSymbolsAnyFromEnv } from './contractSymbol.js';

export async function knownMclSymbols({ instant = new Date(), q = query, filesFn = resolveMclSymbolsAnyFromEnv } = {}) {
  const out = filesFn(instant).map((r) => r.orderSymbol);
  try {
    const r = await q(`SELECT DISTINCT symbol FROM order_placements WHERE symbol LIKE 'MCL%' AND (position_open = TRUE OR created_at > NOW() - interval '3 days')`);
    for (const row of r.rows) if (row.symbol && !out.includes(row.symbol)) out.push(row.symbol);
  } catch { /* the files are still a usable list */ }
  return out;
}

/** Pure: broker position messages with a non-zero quantity in a symbol NOT in `knownSymbols` (compared bare and combined, like extractPositionForSymbol). The "unlisted broker position" alarm input (design 9.3). */
export function unlistedPositions(positionMessages, knownSymbols, tradeAccount = null) {
  const bare = (s) => String(s ?? '').split('.')[0];
  const known = new Set(knownSymbols.flatMap((s) => [s, bare(s)]));
  const last = new Map();   // the LAST message per symbol is the settled reading (a trailing NoPositions is a real flat)
  for (const p of positionMessages || []) {
    if (!p || !p.Symbol) continue;
    if (tradeAccount && p.TradeAccount && p.TradeAccount !== tradeAccount) continue;
    last.set(p.Symbol, p);
  }
  const out = [];
  for (const [symbol, p] of last) {
    if (p.NoPositions || !Number(p.Quantity)) continue;
    if (!known.has(symbol) && !known.has(bare(symbol))) out.push({ symbol, quantity: Number(p.Quantity) });
  }
  return out;
}
