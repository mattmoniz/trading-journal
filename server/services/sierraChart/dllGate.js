// Daily loss limit gate for real entries (added 2026-10-06, NOT yet wired into the entry path).
// Uses the day's realized P&L from BROKER fills (broker_pnl, when present), not the app's model. A trade
// with no broker P&L yet is not counted as zero: it is reported in `unknownCount` so the gate can say so.
//
// FIXED 2026-10-07 (DeepSeek review finding M2): a trade closed today with no broker_pnl recorded yet
// (reconciliation lag/failure) used to be reported in unknownCount but never blocked -- a real loss could
// sit hidden past the limit while reconciliation was behind. unknownCount > 0 now blocks, matching the
// fail-closed intent this function already states for the limit variable itself.
// CHANGED 2026-10-18 (user: no live trades Thu/Fri): "unknownCount > 0 blocks everything" turned ONE
// trade missing broker P&L into a block that lasted ~36h (RTH_VWAP_FADE_SHORT 135660 never got an exit
// row, so its broker_pnl never arrived; 67 real entries were skipped on this reason alone). The fail-
// closed intent -- a hidden loss must not sit past the limit -- is kept, but unknown trades are now
// counted at their WORST CASE (full stop risk, `unknownWorstCaseLoss`, positive dollars) instead of
// blocking outright: known P&L minus that worst case must still be inside the limit. Callers that
// don't pass `unknownWorstCaseLoss` keep the old behavior (any unknown blocks).
import { INSTRUMENTS, LIVE_INSTRUMENT, symbolIsRootSql } from '../../config/instruments.js';
import { cmeSessionStartEt } from '../../lib/dateMath.js';

// CHANGED 2026-11-26 (Claude, J122 finding; user go "finish what's left"): the day used to be the CALENDAR date
// (a.trade_date = CURRENT_DATE). From 18:00 ET the CME session is the NEXT trading day, and this codebase stamps
// Globex fires with that next trade_date, so the evening gate summed the PREVIOUS session (2026-11-16 19:05-23:14:
// known -546 + one unresolved worst case -701 blocked 8 Globex entries) while the new session's own trades were
// not counted until midnight. The window is now the current CME session: entries submitted since 18:00 ET of the
// previous weekday. This matches the B0 / tournament book, which already resets its $1k limit per session (tournament.simulate_book).
// FIXED same evening (Hydrogen J127 review, REPRODUCED): the first version used sim1SwitchGate's holiday-aware session helpers, and
// marketCalendar lists NYSE holidays where CME still trades (Thanksgiving to 13:00, reopening 18:00), so on 2026-11-26 21:05 the window
// started 11-25 18:00 and netted Thanksgiving's +$180 against the 11-27 session (fail-OPEN by $180; a losing holiday would have blocked
// ~46 h). Now cmeSessionStartEt(): weekends only. Also (J127 findings 2-3, fail-closed): a trade ENTERED in the prior session but CLOSED
// in this one counts here (resolved_at in window, entry within 4 days); a partial fill (filled_quantity > 0, status CANCELED /
// PARTIALLY_FILLED) counts as filled; a broker-flat position (entry position_open = FALSE) with no broker_pnl counts as unknown even
// while active_setups.status is still ACTIVE (setup 168474 sat ACTIVE ~39 min after its retireExit on 11-16).
export function dllSessionWindowStart(now = new Date()) {
  return cmeSessionStartEt(now);
}

// The wording of the "cannot compute a worst case" block. brokerAttention.js matches on this exact text to raise the
// ENTRIES_BLOCKED_BY_DATA_GAP banner, so it is one shared constant (DeepSeek review 2026-10-19, finding 4: a wording edit here
// would otherwise silently disable the banner).
export const DLL_DATA_GAP_TEXT = 'cannot confirm the account is within limit';

export function dllGateDecision({ realizedBrokerPnl, unknownCount = 0, limit, unknownWorstCaseLoss = null, unknownNote = '' }) {
  if (!Number.isFinite(limit) || limit <= 0) return { blocked: false, reason: 'no limit configured' };
  if (!Number.isFinite(realizedBrokerPnl)) return { blocked: false, reason: 'no broker P&L yet -- cannot evaluate' };
  if (realizedBrokerPnl <= -limit) {
    return { blocked: true, reason: `daily broker loss ${realizedBrokerPnl.toFixed(2)} reached limit -${limit}` };
  }
  if (unknownCount > 0 && Number.isFinite(unknownWorstCaseLoss)) {
    const worst = realizedBrokerPnl - unknownWorstCaseLoss;
    if (worst <= -limit) {
      return { blocked: true, reason: `${unknownCount} trade(s) without broker P&L${unknownNote}; known ${realizedBrokerPnl.toFixed(2)} minus worst-case ${unknownWorstCaseLoss.toFixed(2)} reaches limit -${limit}` };
    }
    return { blocked: false, reason: `within limit counting ${unknownCount} trade(s) without broker P&L at worst case (-${unknownWorstCaseLoss.toFixed(2)})` };
  }
  if (unknownCount > 0) {
    return { blocked: true, reason: `${unknownCount} trade(s) still without broker P&L -- ${DLL_DATA_GAP_TEXT}${unknownNote}` };
  }
  return { blocked: false, reason: 'within limit' };
}

// Entry price used for an unknown trade's worst case: the recorded fill, else (2026-10-19) the entry order's own
// price (a limit fills at or better than it, so the stop distance from it is an upper bound), else the setup's
// entry level. Before this, ONE fill stored without a price (multiplier lookup failed, see priceMultiplier.js) had
// no computable worst case and the gate refused every entry for ~7h. A trade with no stop, or no entry price of
// any kind, still falls back to block-everything -- the fail-closed intent is unchanged.
//
// Per-root $/pt (2026-12-13, gold step 1): MES = 5, MGC = 10, everything else the caller's $2 (LIVE_INSTRUMENT).
// Per-root DLL scoping (2026-12-14): MGC uses its own isolated bucket + limit (DTC_DLL_LIMIT_MGC_USD, falling back to
// DTC_DLL_LIMIT_USD), separate from EQUITY (MNQ + MES sharing DTC_DLL_LIMIT_USD), so one gold stop cannot freeze equity seats.
// MCL (2026-12-14, docs/CRUDE_API_SIM1_DESIGN_20261214.md section 9 item 4): the same isolation, its own bucket + limit (DTC_DLL_LIMIT_MCL_USD, falling back to DTC_DLL_LIMIT_USD), its own slippage pool, $100/pt, excluded from
// EQUITY and from MGC. A crude loss does NOT cost Wednesday's NQ room on Sim1 (decided), and a missing MCL broker_pnl must not block equity entries.
export function dllBucketForRoot(root) {
  if (root == null || root === '') return 'ALL';
  const r = String(root).toUpperCase();
  if (r === 'MGC' || r === 'GC' || r === 'GOLD') return 'MGC';
  if (r === 'MCL' || r === 'CL' || r === 'CRUDE') return 'MCL';
  if (r === 'EQUITY' || r === 'MNQ' || r === 'MES' || r === 'NQ' || r === 'ES' || r === 'M2K' || r === 'RTY') return 'EQUITY';   // M2K / RTY (2026-12-15, register row 593): an index micro shares the equity bucket; an unknown root would fall to the stricter 'ALL' bucket
  return 'ALL';
}

export function buildDllRowSql(mesDpp = INSTRUMENTS.MES.dollarsPerPoint, mgcDpp = INSTRUMENTS.MGC.dollarsPerPoint, { scope = 'ALL', mclDpp = INSTRUMENTS.MCL.dollarsPerPoint } = {}) {
  if (!['ALL', 'EQUITY', 'MGC', 'MCL'].includes(scope)) throw new Error(`invalid DLL scope: ${scope}`);
  const mclDppNum = Number(mclDpp);
  if (!Number.isFinite(mclDppNum) || mclDppNum <= 0) throw new Error(`invalid MCL dollarsPerPoint: ${mclDpp}`);
  const mesDppNum = Number(mesDpp);
  if (!Number.isFinite(mesDppNum) || mesDppNum <= 0) throw new Error(`invalid MES dollarsPerPoint: ${mesDpp}`);
  const mgcDppNum = Number(mgcDpp);
  if (!Number.isFinite(mgcDppNum) || mgcDppNum <= 0) throw new Error(`invalid MGC dollarsPerPoint: ${mgcDpp}`);
  const isMgcX = symbolIsRootSql('MGC', 'x.symbol');
  const isMgcE = symbolIsRootSql('MGC', 'e.symbol');
  const isMclX = symbolIsRootSql('MCL', 'x.symbol');
  const isMclE = symbolIsRootSql('MCL', 'e.symbol');
  const scopeFilter = scope === 'MGC' ? `\n      AND ${isMgcE}` : scope === 'MCL' ? `\n      AND ${isMclE}` : scope === 'EQUITY' ? `\n      AND NOT (${isMgcE}) AND NOT (${isMclE})` : '';
  return `
    WITH slip AS (
      -- Rolling adverse-slippage allowance (DeepSeek review 2026-10-19, finding 1): a LIMIT that "market-executes" or a MARKET entry
      -- can fill worse than the price we fall back on. Derived from the account's own last 30 days of priced entries -- the 95th
      -- percentile distance between the setup's entry level and the real fill -- not a hardcoded number.
      SELECT COALESCE(PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY ABS(x.avg_fill_price - s.entry_zone_low)), 0)::float AS p
      FROM order_placements x JOIN active_setups s ON s.id = x.setup_id
      WHERE x.purpose = 'ENTRY' AND x.status = 'FILLED' AND x.avg_fill_price IS NOT NULL AND s.entry_zone_low IS NOT NULL
        AND x.created_at > NOW() - interval '30 days'
        AND NOT (${isMgcX}) AND NOT (${isMclX})   -- MNQ + MES pool exactly as before; gold and crude points are a different scale and never mix into it
    ), slip_gold AS (
      -- Same allowance computed over MGC fills only (2026-12-13): a gold fill's slippage is in gold points, so it must not be pooled with the index roots.
      SELECT COALESCE(PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY ABS(x.avg_fill_price - s.entry_zone_low)), 0)::float AS p
      FROM order_placements x JOIN active_setups s ON s.id = x.setup_id
      WHERE x.purpose = 'ENTRY' AND x.status = 'FILLED' AND x.avg_fill_price IS NOT NULL AND s.entry_zone_low IS NOT NULL
        AND x.created_at > NOW() - interval '30 days'
        AND ${isMgcX}
    ), slip_crude AS (
      -- Same allowance over MCL fills only (2026-12-14): crude points ($100 each, 0.01 tick) are a different scale from index and gold points.
      SELECT COALESCE(PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY ABS(x.avg_fill_price - s.entry_zone_low)), 0)::float AS p
      FROM order_placements x JOIN active_setups s ON s.id = x.setup_id
      WHERE x.purpose = 'ENTRY' AND x.status = 'FILLED' AND x.avg_fill_price IS NOT NULL AND s.entry_zone_low IS NOT NULL
        AND x.created_at > NOW() - interval '30 days'
        AND ${isMclX}
    )
    SELECT COALESCE(SUM(a.broker_pnl), 0)::float AS realized,
           COUNT(*) FILTER (WHERE a.broker_pnl IS NULL AND (a.status <> 'ACTIVE' OR e.position_open = FALSE))::int AS unknown,
           COALESCE(SUM((ABS(COALESCE(e.avg_fill_price, NULLIF(e.price1, 0), a.entry_zone_low) - a.stop_level)
                         + CASE WHEN e.avg_fill_price IS NULL THEN (CASE WHEN ${isMgcE} THEN slip_gold.p WHEN ${isMclE} THEN slip_crude.p ELSE slip.p END) ELSE 0 END)
                        * GREATEST(COALESCE(e.filled_quantity, 0), 1)
                        * CASE WHEN e.symbol LIKE 'MES%' THEN ${mesDppNum} WHEN e.symbol LIKE 'M2K%' THEN ${INSTRUMENTS.M2K.dollarsPerPoint} WHEN ${isMgcE} THEN ${mgcDppNum} WHEN ${isMclE} THEN ${mclDppNum} ELSE $2 END)
             FILTER (WHERE a.broker_pnl IS NULL AND (a.status <> 'ACTIVE' OR e.position_open = FALSE) AND a.stop_level IS NOT NULL
                     AND COALESCE(e.avg_fill_price, NULLIF(e.price1, 0), a.entry_zone_low) IS NOT NULL), 0)::float AS unknown_worst,
           -- A trade with no stop OR no entry price of any kind has no computable worst case (ABS(NULL - x) is NULL and
           -- SUM would silently drop it as $0 risk -- DeepSeek review finding 1), so it falls back to block-everything.
           -- NULLIF(price1, 0): an escalated MARKET entry stores price1 = 0 (reconciliation.js), which is "no price", not price zero.
           COUNT(*) FILTER (WHERE a.broker_pnl IS NULL AND (a.status <> 'ACTIVE' OR e.position_open = FALSE)
                     AND (a.stop_level IS NULL OR COALESCE(e.avg_fill_price, NULLIF(e.price1, 0), a.entry_zone_low) IS NULL))::int AS unknown_no_stop,
           COUNT(*) FILTER (WHERE a.broker_pnl IS NULL AND (a.status <> 'ACTIVE' OR e.position_open = FALSE) AND e.avg_fill_price IS NULL)::int AS unknown_price_estimated,
           COALESCE(ARRAY_AGG(a.id) FILTER (WHERE a.broker_pnl IS NULL AND (a.status <> 'ACTIVE' OR e.position_open = FALSE)), '{}') AS unknown_ids
    FROM active_setups a
    JOIN order_placements e ON e.setup_id = a.id AND e.purpose = 'ENTRY' AND (e.status = 'FILLED' OR e.filled_quantity > 0) AND e.trade_account = $1
    CROSS JOIN slip
    CROSS JOIN slip_gold
    CROSS JOIN slip_crude
    WHERE a.origin_status = 'ACTIVE'
      AND (COALESCE(e.submitted_at, e.created_at) >= $3::timestamp
           OR (a.resolved_at >= $3::timestamp AND COALESCE(e.submitted_at, e.created_at) >= $3::timestamp - interval '4 days'))${scopeFilter}
  `;
}
export const DLL_ROW_SQL = buildDllRowSql();
export const DLL_ROW_SQL_EQUITY = buildDllRowSql(INSTRUMENTS.MES.dollarsPerPoint, INSTRUMENTS.MGC.dollarsPerPoint, { scope: 'EQUITY' });
export const DLL_ROW_SQL_MGC = buildDllRowSql(INSTRUMENTS.MES.dollarsPerPoint, INSTRUMENTS.MGC.dollarsPerPoint, { scope: 'MGC' });
export const DLL_ROW_SQL_MCL = buildDllRowSql(INSTRUMENTS.MES.dollarsPerPoint, INSTRUMENTS.MGC.dollarsPerPoint, { scope: 'MCL' });

// Wiring (2026-10-07, item 7). The limit comes from DTC_DLL_LIMIT_USD (or DTC_DLL_LIMIT_MGC_USD for MGC), not account_settings: no
// row exists for the Sierra trade accounts, and this gate is real-order-only. Fails CLOSED when
// the variable is unset or not positive, since an unknown limit must not allow a real entry.
// Realized P&L is the sum of broker_pnl for this CME session's filled entries (and trades closed in it) on this trade account.
export async function evaluateDailyLossLimit(tradeAccount, { now = new Date(), queryFn = null, root = null } = {}) {
  const query = queryFn || (await import('../../db.js')).query;
  const scope = dllBucketForRoot(root);
  let limit;
  if (scope === 'MGC') {
    const rawMgc = process.env.DTC_DLL_LIMIT_MGC_USD;
    if (rawMgc !== undefined && String(rawMgc).trim() !== '') {
      limit = Number(rawMgc);
      if (!Number.isFinite(limit) || limit <= 0) {
        return { blocked: true, reason: '[MGC] DTC_DLL_LIMIT_MGC_USD is not set to a positive number -- entries blocked until configured' };
      }
    } else {
      limit = Number(process.env.DTC_DLL_LIMIT_USD);
      if (!Number.isFinite(limit) || limit <= 0) {
        return { blocked: true, reason: '[MGC] DTC_DLL_LIMIT_USD is not set to a positive number -- entries blocked until configured' };
      }
    }
  } else if (scope === 'MCL') {
    const rawMcl = process.env.DTC_DLL_LIMIT_MCL_USD;
    if (rawMcl !== undefined && String(rawMcl).trim() !== '') {
      limit = Number(rawMcl);
      if (!Number.isFinite(limit) || limit <= 0) {
        return { blocked: true, reason: '[MCL] DTC_DLL_LIMIT_MCL_USD is not set to a positive number -- entries blocked until configured' };
      }
    } else {
      limit = Number(process.env.DTC_DLL_LIMIT_USD);
      if (!Number.isFinite(limit) || limit <= 0) {
        return { blocked: true, reason: '[MCL] DTC_DLL_LIMIT_USD is not set to a positive number -- entries blocked until configured' };
      }
    }
  } else {
    limit = Number(process.env.DTC_DLL_LIMIT_USD);
    if (!Number.isFinite(limit) || limit <= 0) {
      const prefix = scope !== 'ALL' ? `[${scope}] ` : '';
      return { blocked: true, reason: `${prefix}DTC_DLL_LIMIT_USD is not set to a positive number -- entries blocked until configured` };
    }
  }
  const sql = scope === 'MGC' ? DLL_ROW_SQL_MGC : scope === 'MCL' ? DLL_ROW_SQL_MCL : scope === 'EQUITY' ? DLL_ROW_SQL_EQUITY : DLL_ROW_SQL;
  const r = await query(sql, [tradeAccount, LIVE_INSTRUMENT.dollarsPerPoint, dllSessionWindowStart(now)]);
  const row = r.rows[0];
  // A trade with no stop on record has no computable worst case -> fall back to the old fail-closed block.
  const worst = row.unknown_no_stop > 0 ? null : row.unknown_worst;
  const estNote = row.unknown_price_estimated > 0 && row.unknown_no_stop === 0 ? ` [entry fill price missing on ${row.unknown_price_estimated} trade(s); worst case uses the order/setup entry price plus a rolling slippage allowance]` : '';
  // Say WHY the P&L is unknown (brokerPnlResolver.js), so this reads as a data problem, not a loss-limit one.
  let unknownNote = '';
  if (row.unknown_ids.length) {
    const c = await query(`
      SELECT DISTINCT ON (sid) sid, gate_reason FROM (
        SELECT (regexp_match(gate_reason, '^setup_id=([0-9]+) '))[1]::int AS sid, gate_reason, evaluated_at
        FROM gated_candidates WHERE gate_name = 'PNL_UNKNOWN_CAUSE' AND evaluated_at >= NOW() - interval '4 days') g
      WHERE sid = ANY($1) ORDER BY sid, evaluated_at DESC`, [row.unknown_ids]);
    unknownNote = c.rows.length
      ? ' [NOT a loss-limit breach; cause: ' + c.rows.map(x => x.gate_reason.replace(/^setup_id=\d+ /, '').split(':')[0]).join(', ') + ']'
      : ' [cause not diagnosed yet]';
  }
  const decision = dllGateDecision({ realizedBrokerPnl: row.realized, unknownCount: row.unknown, limit, unknownWorstCaseLoss: worst, unknownNote: unknownNote + estNote });
  return scope !== 'ALL' ? { ...decision, reason: `[${scope}] ${decision.reason}` } : decision;
}
