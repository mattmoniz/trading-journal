// Centralized early-close entry cutoff & pre-flatten (JOB J157, Amendment 1 of docs/EARLY_CLOSE_FLATTEN_DESIGN_20261127.md).
// Shipped OFF behind env EARLY_CLOSE_FLATTEN (default false; when off, behaviour is byte-identical to main).
import { query, getClient } from '../db.js';
import { entryCutoffEtMin, flattenEtMin } from './marketCalendar.js';
import { isExpiryTradeType, isGapReversalType, isNoiseBandType, isPayrollsAmType, isRetailEveType, resolveDirection, rootOfSetupType } from '../config/setupTypes.js';
import { LIVE_INSTRUMENT } from '../config/instruments.js';
import { dropToTimeline } from './acdShared.js';

// Globex reopens at 18:00 ET on the same calendar date after a weekday CME holiday halt (e.g. MLK Day 13:00 halt,
// 18:00 reopen for the next session) and after a weekday equity early close (e.g. 2024-07-03). Every early-close
// window (entry cutoff, pre-flatten, OVN lock freeze) therefore ENDS at the reopen: the evening session is a new
// session and trades normally (Claude audit of J157, 2026-11-27).
export const GLOBEX_REOPEN_ET_MIN = 18 * 60;
function inEarlyCloseWindow(etMin, startMin) {
  return startMin != null && etMin >= startMin && etMin < GLOBEX_REOPEN_ET_MIN;
}

export function isEarlyCloseFlattenEnabled() {
  return process.env.EARLY_CLOSE_FLATTEN === 'true';
}

const ET_DATE_FMT = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'America/New_York',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
});

const ET_TIME_FMT = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/New_York',
  hour12: false,
  hour: '2-digit',
  minute: '2-digit',
});

export function etDateAndMin(now = new Date()) {
  const d = now instanceof Date ? now : new Date(now);
  const dateStr = ET_DATE_FMT.format(d);
  const parts = ET_TIME_FMT.formatToParts(d);
  const h = Number(parts.find((p) => p.type === 'hour')?.value ?? 0) % 24;
  const m = Number(parts.find((p) => p.type === 'minute')?.value ?? 0);
  return { dateStr, etMin: h * 60 + m };
}

/**
 * Shared entry-cutoff gate (hr-073) for orderSweep.sweepEntries, sim1SwitchGate, and strategyOrderCore.
 * Returns { blocked, reason, cutoffMin, dateStr, etMin }.
 */
export function isEarlyCloseEntryBlocked(now = new Date()) {
  if (!isEarlyCloseFlattenEnabled()) {
    return { blocked: false, reason: null, cutoffMin: null, dateStr: null, etMin: null };
  }
  const { dateStr, etMin } = etDateAndMin(now);
  const cutoffMin = entryCutoffEtMin(dateStr);
  if (inEarlyCloseWindow(etMin, cutoffMin)) {
    return { blocked: true, reason: 'EARLY_CLOSE_ENTRY_CUTOFF', cutoffMin, dateStr, etMin };
  }
  return { blocked: false, reason: null, cutoffMin, dateStr, etMin };
}

/**
 * Freeze new OVN profit-lock stop moves from flattenEtMin - 2 on early-close / CME-halt days.
 */
export function isOvnLockFrozenForEarlyClose(now = new Date()) {
  if (!isEarlyCloseFlattenEnabled()) return false;
  const { dateStr, etMin } = etDateAndMin(now);
  const flatMin = flattenEtMin(dateStr);
  return flatMin != null && inEarlyCloseWindow(etMin, flatMin - 2);
}

/**
 * Central wall-clock pre-flatten (resolverPhase.js, right before sweepRealOrders):
 * When EARLY_CLOSE_FLATTEN=true and etMin >= flattenEtMin(today):
 *   - Filled ACTIVE Sim1 row (its own ENTRY position_open=TRUE, filled_quantity>0; cluster siblings included)
 *     -> RESOLVED / TIME_EXPIRED / EARLY_CLOSE_FLAT with real actual_pnl in the same transaction (cv-069).
 *   - Unfilled ACTIVE Sim1 row or unfilled cluster sibling
 *     -> EXPIRED / NOT_FILLED / EARLY_CLOSE_UNFILLED with actual_pnl = NULL; sweepExits() cancels resting entry.
 * Idempotent across polls through the weekend.
 */
export async function preFlattenForEarlyClose(io, opts = {}) {
  if (!isEarlyCloseFlattenEnabled()) return { skipped: 'disabled' };
  const {
    now = new Date(),
    queryFn = query,
    getClientFn = getClient,
    dropToTimelineFn = dropToTimeline,
    currentPrice: overridePrice = null,
  } = opts;

  const { dateStr, etMin } = etDateAndMin(now);
  const flatMin = flattenEtMin(dateStr);
  // Entry-cutoff window (J158 should-fix 2): a row inserted after the cutoff never gets an ENTRY order (sweepEntries skips it),
  // so close it here as EARLY_CLOSE_UNFILLED instead of letting autoResolveMissingOrders() raise a false SERVER_ERROR 3 min later.
  // Rows whose entry was already sent before the cutoff are left for the flatten step below.
  const cutMin = entryCutoffEtMin(dateStr);
  if (inEarlyCloseWindow(etMin, cutMin) && !inEarlyCloseWindow(etMin, flatMin)) {
    const r = await queryFn(`
      UPDATE active_setups a
      SET status = 'EXPIRED', resolution = 'NOT_FILLED', resolution_method = 'EARLY_CLOSE_UNFILLED',
          actual_pnl = NULL, resolved_at = NOW()::timestamp, updated_at = NOW()
      WHERE a.origin_status = 'ACTIVE' AND a.status = 'ACTIVE' AND a.resolved_at IS NULL
        AND (a.trade_date IS NULL OR a.trade_date <= $1::date)
        AND NOT EXISTS (SELECT 1 FROM order_placements e WHERE e.setup_id = a.id AND e.purpose = 'ENTRY')
      RETURNING a.id, a.setup_type
    `, [dateStr]);
    for (const row of r.rows) console.log(`[earlyCloseFlatten] setup_id=${row.id} (${row.setup_type}) inserted after the entry cutoff -> EXPIRED NOT_FILLED/EARLY_CLOSE_UNFILLED`);
    return { skipped: 'cutoff_window', expiredNoOrder: r.rows.length, dateStr, etMin, flatMin };
  }
  if (!inEarlyCloseWindow(etMin, flatMin)) {
    return { skipped: 'not_flatten_window', dateStr, etMin, flatMin };
  }

  const candidates = await queryFn(`
    SELECT id, setup_type, trade_date::text AS trade_date,
           entry_zone_low::float AS entry_zone_low, entry_zone_high::float AS entry_zone_high,
           is_cluster_primary
    FROM active_setups
    WHERE origin_status = 'ACTIVE'
      AND status = 'ACTIVE'
      AND resolved_at IS NULL
      AND (trade_date IS NULL OR trade_date <= $1::date)
    ORDER BY id ASC
  `, [dateStr]);

  if (candidates.rows.length === 0) {
    return { checked: 0, flattened: 0, canceled: 0, dateStr, etMin, flatMin };
  }

  let currentPrice = overridePrice;
  if (currentPrice == null) {
    // Fresh, bounded read (hr-014, cv-009; same window as strategyOrderCore.lastNqClose): no fresh bar -> actual_pnl NULL,
    // filled later from broker_pnl by reconciliation's EXIT-fill sync (never a fabricated entry-price P&L).
    const pq = await queryFn(`SELECT close::float AS close FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= NOW()::timestamp - interval '10 minutes' AND ts <= NOW()::timestamp ORDER BY ts DESC LIMIT 1`).catch(() => ({ rows: [] }));
    currentPrice = pq.rows[0]?.close ?? null;
  }

  let flattened = 0;
  let canceled = 0;
  for (const row of candidates.rows) {
    const client = await getClientFn();
    try {
      await client.query('BEGIN');
      const lockQ = await client.query(`
        SELECT id, setup_type, entry_zone_low::float AS entry_zone_low, entry_zone_high::float AS entry_zone_high, is_cluster_primary
        FROM active_setups
        WHERE id = $1 AND status = 'ACTIVE' AND resolved_at IS NULL
        FOR UPDATE
      `, [row.id]);
      if (lockQ.rows.length === 0) {
        await client.query('ROLLBACK');
        continue;
      }
      const locked = lockQ.rows[0];
      const entryQ = await client.query(`
        SELECT id, status, filled_quantity, position_open, avg_fill_price::float AS avg_fill_price, side
        FROM order_placements
        WHERE setup_id = $1 AND purpose = 'ENTRY'
        ORDER BY id DESC LIMIT 1
      `, [locked.id]);
      const entryRow = entryQ.rows[0] || null;
      const isFilled = Boolean(
        entryRow
        && Number(entryRow.filled_quantity) > 0
        && entryRow.position_open === true
      );   // a cluster sibling whose OWN entry filled is a real position (cv-042): flatten it with a real actual_pnl (cv-069)

      if (isFilled) {
        const direction = resolveDirection(locked) || (entryRow.side === 'BUY' ? 'LONG' : 'SHORT');
        const isLong = direction === 'LONG';
        const entryPx = Number.isFinite(entryRow.avg_fill_price) && entryRow.avg_fill_price > 0
          ? entryRow.avg_fill_price
          : (locked.entry_zone_high ?? locked.entry_zone_low);
        const isMes = rootOfSetupType(locked.setup_type) !== 'MNQ' || isExpiryTradeType(locked.setup_type) || isNoiseBandType(locked.setup_type) || isGapReversalType(locked.setup_type) || isPayrollsAmType(locked.setup_type) || isRetailEveType(locked.setup_type);   // PAYROLLS_AM_ (2026-12-15): the NQ seat is never priced off the NQ close either;   // GAP_REVERSAL_ (2026-12-14) likewise. NOISE_BAND_ (2026-12-13) likewise.   // any non-MNQ root (MES, MGC) is never priced off the NQ close; nor is an EXPIRY_ row (2026-12-13, MNQ seats included)
        const exitPx = isMes ? null : (currentPrice ?? null);
        const pnl = (!isMes && entryPx != null && exitPx != null)
          ? Math.round(((isLong ? (exitPx - entryPx) : (entryPx - exitPx))
            * LIVE_INSTRUMENT.dollarsPerPoint - LIVE_INSTRUMENT.commissionPerRoundTrip) * 100) / 100
          : null;
        const upd = await client.query(`
          UPDATE active_setups
          SET status = 'RESOLVED',
              resolution = 'TIME_EXPIRED',
              resolution_method = 'EARLY_CLOSE_FLAT',
              actual_pnl = $2,
              price_at_resolution = $3,
              resolved_at = NOW()::timestamp,
              updated_at = NOW()
          WHERE id = $1 AND status = 'ACTIVE' AND resolved_at IS NULL
          RETURNING *
        `, [locked.id, pnl, exitPx]);
        await client.query('COMMIT');
        if (upd.rows.length > 0) {
          flattened++;
          try { await dropToTimelineFn(upd.rows[0]); } catch { /* timeline is display only */ }
          if (io) {
            try { io.emit('setup_resolved', upd.rows[0]); } catch { /* ignore */ }
          }
          console.log(`[earlyCloseFlatten] setup_id=${locked.id} (${locked.setup_type}) -> RESOLVED TIME_EXPIRED/EARLY_CLOSE_FLAT pnl=${pnl} exitPx=${exitPx}`);
        }
      } else {
        const upd = await client.query(`
          UPDATE active_setups
          SET status = 'EXPIRED',
              resolution = 'NOT_FILLED',
              resolution_method = 'EARLY_CLOSE_UNFILLED',
              actual_pnl = NULL,
              resolved_at = NOW()::timestamp,
              updated_at = NOW()
          WHERE id = $1 AND status = 'ACTIVE' AND resolved_at IS NULL
          RETURNING *
        `, [locked.id]);
        await client.query('COMMIT');
        if (upd.rows.length > 0) {
          canceled++;
          console.log(`[earlyCloseFlatten] setup_id=${locked.id} (${locked.setup_type}) -> EXPIRED NOT_FILLED/EARLY_CLOSE_UNFILLED`);
        }
      }
    } catch (err) {
      await client.query('ROLLBACK').catch(() => {});
      console.error(`[earlyCloseFlatten] setup_id=${row.id} failed:`, err.message);
    } finally {
      client.release();
    }
  }

  return { checked: candidates.rows.length, flattened, canceled, dateStr, etMin, flatMin };
}
