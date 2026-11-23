/**
 * Backfill historical guard-skipped active_setups rows (`trade_date >= '2026-06-15'`,
 * never touches sealed window `2025-05-17..2026-06-14`) from `origin_status='ACTIVE',
 * resolution='NOT_FILLED', actual_pnl=NULL` to `origin_status='SHADOW'` counterfactuals
 * (`suppression_reason = 'GUARD_DLL' | 'GUARD_EVENT'`) and bar-walk / replay their outcomes.
 *
 * Follows docs/DB_MIGRATION_PROTOCOL.md:
 *   - Dry-run by default; pass `--write` to execute.
 *   - Naive `TIMESTAMP WITHOUT TIME ZONE` columns (`fired_at`, `expires_at`, `price_bars_primary.ts`)
 *     are fetched with `::text` and compared as ET-naive strings (never `new Date(str)`).
 *   - Creates backup table `active_setups_guard_skip_shadow_backup_20261123` inside the same
 *     transaction before any UPDATE (documented in docs/DB_BACKUP_CATALOG.md), and refuses
 *     if that backup table already exists.
 *   - Never converts any row that has an `order_placements` `ENTRY` row.
 *
 * Usage:
 *   node scripts/backfill_guard_skipped_shadow.mjs           # dry-run (default)
 *   node scripts/backfill_guard_skipped_shadow.mjs --write   # backup + apply
 */
import pool, { getClient, query } from '../server/db.js';
import { LIVE_INSTRUMENT } from '../server/config/instruments.js';
import { resolveDirection } from '../server/config/setupTypes.js';
import { decideExit as decideTellExit } from '../server/services/amtTellOrders.js';
import { decideExit as decideVacuumExit } from '../server/services/vacuumLiveOrders.js';
import { decideExit as decideTurnExit } from '../server/services/turnSignalOrders.js';
import { SIM_FORWARD_TEST } from '../server/services/setupEligibility.js';

const WRITE = process.argv.includes('--write');
const BACKUP_TABLE = 'active_setups_guard_skip_shadow_backup_20261123';
const MIN_TRADE_DATE = '2026-06-15'; // strictly after sealed window 2025-05-17..2026-06-14
const PNL_PER_POINT = LIVE_INSTRUMENT.dollarsPerPoint;
const COMMISSION = LIVE_INSTRUMENT.commissionPerRoundTrip;

const CANDIDATES_SQL = `
  SELECT DISTINCT ON (a.id)
    a.id,
    a.setup_type,
    a.trade_date::text AS trade_date,
    a.fired_at::text AS fired_at,
    a.expires_at::text AS expires_at,
    a.entry_zone_low::float AS entry_zone_low,
    a.entry_zone_high::float AS entry_zone_high,
    a.stop_level::float AS stop_level,
    a.t1_level::float AS t1_level,
    a.is_cluster_primary,
    a.resolution,
    a.resolution_method,
    CASE
      WHEN g.gate_reason LIKE '%daily loss limit:%' THEN 'GUARD_DLL'
      WHEN g.gate_reason LIKE '%event blackout:%' THEN 'GUARD_EVENT'
    END AS target_reason
  FROM active_setups a
  JOIN gated_candidates g
    ON g.gate_name = 'SIERRA_ENTRY_SKIP'
   AND g.gate_reason LIKE ('setup_id=' || a.id || ' %')
  WHERE a.trade_date >= $1::date
    AND a.origin_status = 'ACTIVE'
    AND a.resolution = 'NOT_FILLED'
    AND (g.gate_reason LIKE '%daily loss limit:%' OR g.gate_reason LIKE '%event blackout:%')
    AND NOT EXISTS (
      SELECT 1 FROM order_placements o WHERE o.setup_id = a.id AND o.purpose = 'ENTRY'
    )
  ORDER BY a.id, g.id ASC
`;

function round2(v) {
  return v == null || !Number.isFinite(v) ? null : Math.round(v * 100) / 100;
}

async function resolveTellRow(row) {
  const tQ = await query(`
    SELECT id, order_state, status AS tell_status, exit_reason, net_dollars::float AS net_dollars,
           exit_points::float AS exit_points, entry_price::float AS entry_price, direction,
           exit_bar_start::text AS exit_bar_start
    FROM amt_tell_trades
    WHERE active_setup_id = $1
    LIMIT 1
  `, [row.id]);
  let t = tQ.rows[0];
  if (!t) return null;
  const book = t.order_state === 'LINKED_C' ? 'C' : t.order_state === 'LINKED_B' ? 'B' : 'A';
  if (book === 'A') {
    if (t.tell_status !== 'CLOSED') return null;
  } else {
    const sh = (await query(`
      SELECT status, exit_reason, net_dollars::float AS net_dollars, exit_points::float AS exit_points,
             entry_price::float AS entry_price, direction, updated_at::text AS updated_at
      FROM tell_shadow_trades
      WHERE tell_trade_id = $1 AND book = $2
    `, [t.id, book])).rows[0];
    if (!sh || sh.status !== 'CLOSED') return null;
    t = {
      ...t,
      exit_reason: sh.exit_reason,
      net_dollars: sh.net_dollars,
      exit_points: sh.exit_points,
      entry_price: sh.entry_price,
      direction: sh.direction,
      exit_bar_start: sh.updated_at,
    };
  }
  const d = decideTellExit(t, { entryFilled: false, avgFill: null, stopFilled: false, guardShadow: true });
  const priceAtRes = t.exit_points == null ? null : t.entry_price + Number(t.direction) * t.exit_points;
  return {
    status: 'RESOLVED',
    resolution: d.resolution,
    method: d.method,
    pnl: d.pnl,
    priceAtRes,
    resolvedAt: t.exit_bar_start,
    mae: null,
    mfe: null,
    bars: null,
  };
}

async function resolveVacuumEventRow(row) {
  const isTurn = row.setup_type.startsWith('VACUUM_EXP_TURN_');
  const tbl = isTurn ? 'turn_signal_events' : 'vacuum_live_events';
  const evQ = await query(`
    SELECT id, direction, entry_open::float AS entry_open, fwd30::float AS fwd30,
           net_nostop::float AS net_nostop, net_stop25::float AS net_stop25,
           exit_note, outcome_at::text AS outcome_at
    FROM ${tbl}
    WHERE active_setup_id = $1
    LIMIT 1
  `, [row.id]);
  const ev = evQ.rows[0];
  if (!ev || ev.outcome_at == null) return null;
  const fn = isTurn ? decideTurnExit : decideVacuumExit;
  const d = fn(ev, { entryFilled: false, avgFill: null, stopFilled: false, guardShadow: true });
  return {
    status: 'RESOLVED',
    resolution: d.resolution,
    method: d.method,
    pnl: d.pnl,
    priceAtRes: d.exitPx,
    resolvedAt: ev.outcome_at,
    mae: null,
    mfe: null,
    bars: null,
  };
}

async function resolveByPriceWalk(row) {
  const direction = resolveDirection(row);
  const entry = row.entry_zone_high ?? row.entry_zone_low;
  const stop = row.stop_level;
  const t1 = row.t1_level;
  if (!direction || entry == null || stop == null) {
    return {
      status: 'EXPIRED',
      resolution: 'TIME_EXPIRED',
      method: 'NO_PRICE_DATA',
      pnl: null,
      priceAtRes: null,
      resolvedAt: null,
      mae: null,
      mfe: null,
      bars: null,
    };
  }
  const long = direction === 'LONG';
  const isSibling = row.is_cluster_primary === false;
  const isTimedStopOnly =
    row.setup_type.startsWith('POC_ROTATION_JOIN') ||
    row.setup_type.startsWith('IB_LOW_PNR') ||
    row.setup_type.startsWith('AMT_TELL_') ||
    row.setup_type.startsWith('VACUUM_EXP_') ||
    row.setup_type.startsWith('OVERNIGHT_ORDERFLOW_');

  const startTs = isSibling ? `${row.fired_at.slice(0, 16)}:00` : row.fired_at;
  const barsQ = await query(`
    SELECT ts::text AS ts, high::float AS high, low::float AS low, close::float AS close
    FROM price_bars_primary
    WHERE symbol = 'NQ'
      AND ${isSibling ? 'ts >= $1::timestamp' : 'ts > $1::timestamp'}
      AND ts <= COALESCE($2::timestamp, ($1::timestamp::date + INTERVAL '1 day' + INTERVAL '16 hours'))
    ORDER BY ts ASC
  `, [startTs, row.expires_at]);

  let bars = barsQ.rows;
  if (isSibling) {
    const fillIdx = bars.findIndex((b) => (long ? b.low <= entry : b.high >= entry));
    if (fillIdx < 0) {
      return {
        status: 'EXPIRED',
        resolution: 'NOT_FILLED',
        method: 'SIBLING_UNFILLED',
        pnl: null,
        priceAtRes: null,
        resolvedAt: row.expires_at,
        mae: null,
        mfe: null,
        bars: null,
      };
    }
    if (fillIdx > 0) bars = bars.slice(fillIdx);
  }

  if (!bars.length) {
    return {
      status: 'EXPIRED',
      resolution: 'TIME_EXPIRED',
      method: 'NO_PRICE_DATA',
      pnl: null,
      priceAtRes: null,
      resolvedAt: row.expires_at,
      mae: null,
      mfe: null,
      bars: 0,
    };
  }

  let resolution = null;
  let method = null;
  let priceAtRes = null;
  let resolvedAt = null;
  let runMfe = 0;
  let runMae = 0;
  let barCount = 0;

  for (const bar of bars) {
    barCount++;
    const favorable = long ? bar.high - entry : entry - bar.low;
    const adverse = long ? entry - bar.low : bar.high - entry;
    runMfe = Math.max(runMfe, favorable);
    runMae = Math.max(runMae, adverse);

    const stopHit = long ? bar.low <= stop : bar.high >= stop;
    const t1Hit = !isTimedStopOnly && t1 != null && (long ? bar.high >= t1 : bar.low <= t1);
    if (t1Hit && stopHit) {
      resolution = 'STOP_HIT';
      method = 'SAME_BAR_STOP_FIRST';
      priceAtRes = stop;
      resolvedAt = bar.ts;
      break;
    }
    if (t1Hit) {
      resolution = 'TARGET_HIT';
      method = 'PRICE_CLEAN';
      priceAtRes = t1;
      resolvedAt = bar.ts;
      break;
    }
    if (stopHit) {
      resolution = 'STOP_HIT';
      method = 'PRICE_CLEAN';
      priceAtRes = stop;
      resolvedAt = bar.ts;
      break;
    }
  }

  if (!resolution) {
    const last = bars[bars.length - 1];
    resolution = 'TIME_EXPIRED';
    method = isTimedStopOnly ? 'TIMEOUT_EXIT' : 'MARK_TO_MARKET';
    priceAtRes = last.close;
    resolvedAt = last.ts;
  }

  const pnl = round2((long ? priceAtRes - entry : entry - priceAtRes) * PNL_PER_POINT - COMMISSION);
  return {
    status: resolution === 'TIME_EXPIRED' ? 'EXPIRED' : 'RESOLVED',
    resolution,
    method,
    pnl,
    priceAtRes,
    resolvedAt,
    mae: round2(runMae),
    mfe: round2(runMfe),
    bars: barCount,
  };
}

async function main() {
  const candidates = (await query(CANDIDATES_SQL, [MIN_TRADE_DATE])).rows;
  console.log(`Found ${candidates.length} historical guard-skipped NOT_FILLED rows (>= ${MIN_TRADE_DATE})${WRITE ? '' : ' [DRY RUN]'}`);

  const updates = [];
  const summary = new Map();
  for (const row of candidates) {
    let outcome = null;
    if (row.setup_type.startsWith('AMT_TELL_')) outcome = await resolveTellRow(row);
    else if (row.setup_type.startsWith('VACUUM_EXP_')) outcome = await resolveVacuumEventRow(row);
    if (!outcome) outcome = await resolveByPriceWalk(row);

    const key = `${row.target_reason}|${outcome.resolution}|${outcome.method}`;
    const cur = summary.get(key) || { bucket: key, n: 0, nonBlindPnl: 0, nonBlindN: 0, blindN: 0 };
    cur.n++;
    const isBlind = SIM_FORWARD_TEST.has(row.setup_type) && row.trade_date >= SIM_FORWARD_TEST.get(row.setup_type).addedDate;
    if (isBlind) cur.blindN++;
    else if (outcome.pnl != null) { cur.nonBlindN++; cur.nonBlindPnl += outcome.pnl; }
    summary.set(key, cur);

    updates.push({ id: row.id, targetReason: row.target_reason, ...outcome });
  }

  console.table([...summary.values()].map((s) => ({
    bucket: s.bucket,
    n: s.n,
    blind_masked_n: s.blindN,
    non_blind_scored_n: s.nonBlindN,
    non_blind_total_pnl: round2(s.nonBlindPnl),
  })));

  if (!WRITE) {
    console.log('Dry run only — nothing written. Re-run with --write to back up and apply.');
    return;
  }

  const exists = (await query(`SELECT to_regclass($1) AS t`, [BACKUP_TABLE])).rows[0].t;
  if (exists) {
    throw new Error(`Backup table ${BACKUP_TABLE} already exists -- refusing to overwrite`);
  }

  const client = await getClient();
  try {
    await client.query('BEGIN');
    const ids = updates.map((u) => u.id);
    await client.query(`CREATE TABLE ${BACKUP_TABLE} AS SELECT * FROM active_setups WHERE id = ANY($1::int[])`, [ids]);
    const bCount = (await client.query(`SELECT COUNT(*)::int AS n FROM ${BACKUP_TABLE}`)).rows[0].n;
    if (bCount !== updates.length) {
      throw new Error(`Backup row count ${bCount} != target count ${updates.length}`);
    }
    for (const u of updates) {
      await client.query(`
        UPDATE active_setups
        SET origin_status = 'SHADOW',
            suppression_reason = $2,
            status = $3,
            resolution = $4,
            resolution_method = $5,
            actual_outcome = $4,
            actual_pnl = $6,
            price_at_resolution = $7,
            resolved_at = COALESCE($8::timestamp, resolved_at),
            resolution_bar_time = $8::timestamp,
            mae_points = COALESCE($9, mae_points),
            mfe_points = COALESCE($10, mfe_points),
            bars_to_resolution = COALESCE($11, bars_to_resolution),
            updated_at = NOW()
        WHERE id = $1
          AND origin_status = 'ACTIVE'
          AND resolution = 'NOT_FILLED'
          AND NOT EXISTS (SELECT 1 FROM order_placements o WHERE o.setup_id = active_setups.id AND o.purpose = 'ENTRY')
      `, [u.id, u.targetReason, u.status, u.resolution, u.method, u.pnl, u.priceAtRes, u.resolvedAt, u.mae, u.mfe, u.bars]);
    }
    await client.query('COMMIT');
    console.log(`COMMIT ok: backed up ${bCount} rows to ${BACKUP_TABLE}, updated ${updates.length} rows.`);
  } catch (err) {
    await client.query('ROLLBACK');
    throw err;
  } finally {
    client.release();
  }
}

main()
  .then(async () => { await pool.end(); process.exit(0); })
  .catch(async (err) => { console.error(err); await pool.end().catch(() => {}); process.exit(1); });
