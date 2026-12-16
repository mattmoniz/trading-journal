/**
 * instruments.js — single source of truth for contract $/pt and commission.
 *
 * WHY THIS EXISTS: this exact mistake (a wrong $/pt constant) has now been found
 * independently FOUR times in this codebase: scripts/archive/backfill_level_fades.js
 * hardcoded PT=5/COMM=5 and got silently copied into 6 more repair scripts before being
 * caught (see CLAUDE.md's "P&L Formula" hard rule); a frontend modal hardcoded * 5 for
 * risk/reward labels while the same setup card's real resolved P&L sat right next to it
 * using the correct $2/pt (found 2026-07-16); TRT_LONG's hardcoded trade-brief text
 * in acd.js separately claimed "$5/pt" in its target description (found same session);
 * and scripts/update_optimal_stops.mjs's DEFAULT_DPP=5 fallback (found 2026-07-17),
 * defended by a comment claiming a "verified bimodal $5/$2 split" that turned out to be
 * false on direct re-check against every setup_type -- the most dangerous variant so
 * far, since it looked audited when it wasn't. 25 live setup_types had OPTIMAL_STOP
 * rows computed with the wrong fallback before the fix.
 * User request 2026-07-16, verbatim: "Can we have a product table that these views
 * reference so that they are not stale."
 *
 * This journal trades MNQ live — MNQ is the default/only instrument any live resolution
 * path should use. NQ is included only for reference (e.g. RiskView.jsx's sizing
 * calculator lets a user model NQ hypothetically) — never use NQ's numbers in a live
 * setup's actual_pnl calculation.
 */
import { rootOfSetupType } from './setupTypes.js';

export const INSTRUMENTS = {
  // commissionPerRoundTrip corrected 2026-08-11 (user-confirmed, direct correction): $1 per
  // transaction per contract (entry + exit = $2 round-trip for 1 MNQ), not $1 total -- the
  // prior value was wrong despite an earlier note claiming broker-statement verification.
  MNQ: { symbol: 'MNQ', label: 'MNQ ($2/pt)', dollarsPerPoint: 2, tick: 0.25, commissionPerRoundTrip: 2 },
  // NQ's commissionPerRoundTrip is user-recalled ("I think the commission might be $2
  // for nq", 2026-07-16), not independently verified against a broker statement/receipt
  // the way MNQ's $1 is -- treat as provisional, correct if a real statement contradicts
  // it. Real NQ contracts (NQH5/M5/U5/Z4/Z5) DO appear in trades history (verified
  // 2026-07-16: their per-contract P&L runs ~9.2x MNQ's for the same contract period,
  // matching the real $20-vs-$2 ratio almost exactly -- genuine NQ trading, not
  // mislabeled MNQ data). The live ACD setup-detection engine's own simulated P&L
  // (resolveSetupsByPrice, etc.) always models MNQ regardless of what's in real trades
  // history -- a deliberate, separate modeling choice, not a claim about what the user
  // has or hasn't traded.
  NQ:  { symbol: 'NQ',  label: 'NQ ($20/pt)',  dollarsPerPoint: 20, tick: 0.25, commissionPerRoundTrip: 2 },
  // MES (2026-12-08, VOL_CONTROL_CLOSE_MES_*, register row 400): $5/pt. commissionPerRoundTrip
  // copies MNQ's $2/contract RT figure provisionally (hr-005) -- not yet independently verified
  // against a broker statement for MES; update if a real statement contradicts it.
  MES: { symbol: 'MES', label: 'MES ($5/pt)', dollarsPerPoint: 5, tick: 0.25, commissionPerRoundTrip: 2 },
  // MGC (2026-12-13, docs/GOLD_MONTH_LEVEL_SIM1_DESIGN_20261213.md step 1): micro gold, COMEX, $10/pt (10 oz), 0.10 tick.
  // commissionPerRoundTrip is ASSUMED equal to MES ($2) -- confirm against the first Sim1 MGC fill before trusting it (hr-005).
  MGC: { symbol: 'MGC', label: 'MGC ($10/pt)', dollarsPerPoint: 10, tick: 0.10, commissionPerRoundTrip: 2 },
  // MCL (2026-12-14, docs/CRUDE_API_SIM1_DESIGN_20261214.md section 9 item 1): micro WTI crude, NYMEX, $100/pt (100 barrels), 0.01 tick. commissionPerRoundTrip = 2 x
  // scripts/quant/contract_specs.json prop_lucid.approved_micros_outside_panel.MCL (0.50 per side) = 1.00, COMMISSION ONLY (the research's $3.00 cost adds 2 ticks of slippage on top; hr-005).
  MCL: { symbol: 'MCL', label: 'MCL ($100/pt)', dollarsPerPoint: 100, tick: 0.01, commissionPerRoundTrip: 1 },
  // M2K (2026-12-15, register row 593, PAYROLLS_AM_M2K_*): micro Russell 2000, CME, $5/pt, 0.10 tick (scripts/quant/contract_specs.json roots.RTY.micro: usd_per_point 5, tick 0.10). commissionPerRoundTrip
  // copies MES's $2 PROVISIONALLY (release_grid.py SPECS RTY comm=2.0 'PROVISIONAL'); confirm against the first Sim1 M2K fill before trusting it (hr-005).
  M2K: { symbol: 'M2K', label: 'M2K ($5/pt)', dollarsPerPoint: 5, tick: 0.10, commissionPerRoundTrip: 2 },
};

// The instrument actually traded live — every live resolution path (resolveSetupsByPrice
// in server/routes/acd.js, and any future one) should use this, not a redeclared literal.
export const LIVE_INSTRUMENT = INSTRUMENTS.MNQ;

// Root lookups (2026-12-13, cv-079): ONE place that answers "which instrument is this?". Before this the code asked "is it MES?" in ~20 places and treated
// everything else as MNQ, which would have called an MGC row MNQ. The default stays MNQ for any string that is neither MES nor MGC, exactly as before.
const SYMBOL_ROOT_PREFIXES = ['MES', 'MGC', 'MCL', 'M2K'];   // every non-default root; a symbol with none of these is MNQ (the live instrument). MCL added 2026-12-14 (design section 9 item 1): a new root must be listed here or it silently becomes MNQ
/** 'MES' | 'MGC' | 'MCL' | 'M2K' | 'MNQ' (default) for a broker symbol such as MESH27, MGCG27.COMEX, MCLF27.NYMEX, M2KH7.CME, MNQZ6.CME. M2K added 2026-12-15 (register row 593): a new root must be listed in SYMBOL_ROOT_PREFIXES or it silently becomes MNQ. */
export const rootOfSymbol = (symbol) => {
  if (typeof symbol !== 'string') return 'MNQ';
  for (const r of SYMBOL_ROOT_PREFIXES) if (symbol.startsWith(r)) return r;
  return 'MNQ';
};
/** Tick size for a root ('MGC') or a symbol ('MGCG27.COMEX'); a missing / unknown input is the MNQ tick, the old default. */
export const tickFor = (symbolOrRoot) => (Object.hasOwn(INSTRUMENTS, symbolOrRoot) ? INSTRUMENTS[symbolOrRoot] : INSTRUMENTS[rootOfSymbol(symbolOrRoot)]).tick;
export const instrumentForSymbol = (symbol) => INSTRUMENTS[rootOfSymbol(symbol)];
export const instrumentForSetupType = (setupType) => INSTRUMENTS[rootOfSetupType(setupType)];   // setupTypes.js owns the setup-type -> root mapping
/** SQL predicate: `col` holds a symbol of root `root` ('MNQ' = every symbol that is not MES, MGC or MCL, i.e. today's "NOT LIKE 'MES%'" meaning). root is checked against the table, never interpolated raw. */
export const symbolIsRootSql = (root, col = 'symbol') => {
  if (!Object.hasOwn(INSTRUMENTS, root) || !/^[a-z_.]+$/i.test(col)) throw new Error(`symbolIsRootSql: bad root/col ${root}/${col}`);
  return root === 'MNQ' ? `(${SYMBOL_ROOT_PREFIXES.map((r) => `${col} NOT LIKE '${r}%'`).join(' AND ')})` : `${col} LIKE '${root}%'`;
};
/** SQL predicate: `col` is the same root as the symbol bound at `paramRef` (e.g. '$4'). Replaces `CASE WHEN $4 LIKE 'MES%' THEN symbol LIKE 'MES%' ELSE symbol NOT LIKE 'MES%' END`. */
export const sameRootAsSymbolSql = (paramRef, col = 'symbol') => {
  if (!/^\$\d+$/.test(paramRef)) throw new Error(`sameRootAsSymbolSql: bad param ref ${paramRef}`);
  return `(CASE ${SYMBOL_ROOT_PREFIXES.map((r) => `WHEN ${paramRef} LIKE '${r}%' THEN ${symbolIsRootSql(r, col)}`).join(' ')} ELSE ${symbolIsRootSql('MNQ', col)} END)`;
};
