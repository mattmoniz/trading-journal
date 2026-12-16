// Writes a trade's broker-derived P&L (added 2026-10-06, NOT yet wired into the live close path).
// Only writes when BOTH the entry fill and the exit (stop, target, or market exit) fill are present in
// the broker record. Otherwise it writes nothing, so a gap is never turned into a number. Sets
// pnl_source = 'BROKER'. TARGET added 2026-10-07 (OCO build) alongside the existing STOP/EXIT purposes.
import { query } from '../../db.js';
import { isCrudeApiType, isExpiryTradeType, isGapReversalType, isGoldAuctionType, isGoldMonthType, isNoiseBandType, isOobOrbMesType, isPayrollsAmType, isRetailEveType, isVolControlCloseMesType } from '../../config/setupTypes.js';
import { brokerPnlFromFills } from './brokerPnl.js';

export async function recordBrokerPnlForSetup(setupId, db = { query }) {
  const r = await db.query(`
    SELECT e.side AS entry_side, e.symbol, e.filled_quantity, e.avg_fill_price::float AS entry_avg,
      a.setup_type,
      (SELECT x.avg_fill_price::float FROM order_placements x
        WHERE x.setup_id = $1 AND x.purpose IN ('STOP','EXIT','TARGET') AND x.status = 'FILLED'
        ORDER BY x.id DESC LIMIT 1) AS exit_avg,
      (SELECT x.purpose FROM order_placements x
        WHERE x.setup_id = $1 AND x.purpose IN ('STOP','EXIT','TARGET') AND x.status = 'FILLED'
        ORDER BY x.id DESC LIMIT 1) AS exit_purpose
    FROM order_placements e
    LEFT JOIN active_setups a ON a.id = e.setup_id
    WHERE e.setup_id = $1 AND e.purpose = 'ENTRY' AND e.status = 'FILLED'
    ORDER BY e.id DESC LIMIT 1`, [setupId]);
  const row = r.rows[0];
  if (!row) return { written: false, reason: 'no filled entry' };
  const qty = Math.max(Number(row.filled_quantity) || 1, 1);
  const pnl = brokerPnlFromFills({ entrySide: row.entry_side, entryAvg: row.entry_avg, exitAvg: row.exit_avg, quantity: qty, symbol: row.symbol });
  if (pnl == null) return { written: false, reason: 'missing entry or exit fill price' };
  const roundedPnl = Math.round(pnl * 100) / 100;
  // GOLD_MONTH_ (2026-12-13, MGC) closes exactly like MES: broker P&L only (MGC dollars a point from instruments.js via instrumentForSymbol / brokerPnlFromFills), never priced off NQ.
  // EXPIRY_ (2026-12-13, register row 487): all four seats (MNQ too) close on the broker's number only; $/pt from the fill's own symbol (MNQ $2, MES $5).
  // NOISE_BAND_ (2026-12-13): the same, 1 MNQ at $2 a point from the fill's own symbol. A rule exit has its resolution_method (RULE_EXIT) written by the service, so the COALESCE below keeps it; only an exit nobody labelled gets the clock label.
  if (isVolControlCloseMesType(row.setup_type) || isOobOrbMesType(row.setup_type) || isGoldMonthType(row.setup_type) || isExpiryTradeType(row.setup_type) || isNoiseBandType(row.setup_type) || isGapReversalType(row.setup_type) || isGoldAuctionType(row.setup_type) || isCrudeApiType(row.setup_type) || isPayrollsAmType(row.setup_type) || isRetailEveType(row.setup_type)) {   // PAYROLLS_AM_ (2026-12-15, register row 593): 1 MNQ / MES / M2K, broker P&L only ($/pt from the fill's own symbol via instrumentForSymbol), like GAP_REVERSAL_.  CRUDE_API_ (2026-12-14, register row 542, design 9.10): 1 MCL, broker P&L only ($100 a point, $1 round-trip commission from the fill's own symbol); the same close as the gold seats
   // GOLD_AUCTION_ (2026-12-14, registers 514 / 536): 1 MGC, broker P&L only, like GOLD_MONTH_   // GAP_REVERSAL_ (2026-12-14, registers 519 / 521): 1 MNQ, broker P&L only, like NOISE_BAND_
    const res = row.exit_purpose === 'STOP' ? 'STOP_HIT' : 'TIME_EXPIRED';
    const method = row.exit_purpose === 'STOP' ? 'PRICE_CLEAN' : 'TIMEOUT_EXIT';
    await db.query(
      `UPDATE active_setups
       SET broker_pnl = $2, pnl_source = 'BROKER',
           status = 'RESOLVED',
           resolution = COALESCE(resolution, $3),
           resolution_method = COALESCE(resolution_method, $4),
           actual_outcome = COALESCE(actual_outcome, $3),
           actual_pnl = $2,
           price_at_resolution = COALESCE(price_at_resolution, $5),
           resolved_at = COALESCE(resolved_at, NOW()::timestamp),
           updated_at = NOW()
       WHERE id = $1`,
      [setupId, roundedPnl, res, method, row.exit_avg]
    );
    return { written: true, pnl: roundedPnl, closedMes: true };
  }
  await db.query(`UPDATE active_setups SET broker_pnl = $2, pnl_source = 'BROKER' WHERE id = $1`, [setupId, roundedPnl]);
  return { written: true, pnl: roundedPnl };
}
