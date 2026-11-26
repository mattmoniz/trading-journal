/**
 * Read-only dry-run backfill preview for vacuum_live_events rows marked order_state = 'SKIPPED_DEMOTED'
 * since 2026-11-24 12:05:00 ET.
 *
 * Prints the SHADOW active_setups rows and resolved counterfactual outcomes ONLY when outcome fields
 * (fwd30, net_stop25, outcome_at) are present. Performs ZERO database writes.
 *
 * Usage:
 *   node scripts/backfill_vacuum_demoted_shadow_dryrun.mjs [--apply]
 *   AFTER --apply (rows dated on already-simulated sessions): re-extract WITH the nightly dates and re-simulate those sessions,
 *   or fire_sim / every model never sees them (simulate_fires.py only scores sessions after its watermark; extract_fires.mjs
 *   defaults --to 2026-11-17 when called bare):
 *     node scripts/fire_sim/extract_fires.mjs --from 2026-06-15 --to <today> --out scratch/fire_sim/fires.parquet
 *     scratch/.venv/bin/python scripts/fire_sim/simulate_fires.py --backfill-from <first backfilled session> --no-log-look
 */
import { query } from '../server/db.js';
import { computeFireTags } from '../server/services/fireTags.js';
import { buildInsert, decideExit } from '../server/services/vacuumLiveOrders.js';
import { etMinOf, guardShadowSql } from '../server/services/strategyOrderCore.js';

const SINCE_ET = '2026-11-24 12:05:00';
// --apply (Claude 2026-11-26): write the SHADOW rows (+ link the event) in ONE transaction; resolution is left to the live
// strategyOrderCore.syncEventExits guardShadow path (same code as new demoted fires). Default stays read-only.
const APPLY = process.argv.includes('--apply');
const { getClient } = await import('../server/db.js');
const client = APPLY ? await getClient() : null;
if (APPLY) await client.query('BEGIN');

const rows = (await query(`
  SELECT v.id, v.trade_date::text AS trade_date, v.track, v.direction, v.taken,
         v.fired_at::text AS fired_at, v.signal_close::float AS signal_close,
         v.entry_open::float AS entry_open, v.etr::float AS etr,
         v.fwd30::float AS fwd30, v.net_nostop::float AS net_nostop,
         v.net_stop25::float AS net_stop25, v.exit_note,
         v.outcome_at::text AS outcome_at, v.order_state, v.active_setup_id,
         a.id AS existing_setup_id, a.origin_status AS existing_origin, a.status AS existing_status
  FROM vacuum_live_events v
  LEFT JOIN active_setups a
    ON a.trade_date = v.trade_date
   AND a.fired_at = v.fired_at
   AND a.setup_type = ('VACUUM_EXP_' || CASE WHEN v.direction = 1 THEN 'LONG' ELSE 'SHORT' END)
  WHERE v.order_state = 'SKIPPED_DEMOTED'
    AND v.fired_at >= $1::timestamp
  ORDER BY v.fired_at, v.id
`, [SINCE_ET])).rows;

let ready = 0;
let missingOutcome = 0;
let alreadyLinked = 0;

console.log(`${APPLY ? 'APPLY' : 'DRY RUN (read-only)'}: vacuum_live_events SKIPPED_DEMOTED since ${SINCE_ET} — found ${rows.length} rows`);

for (const e of rows) {
  const hasOutcomes = e.fwd30 != null && e.net_stop25 != null && e.outcome_at != null;
  if (!hasOutcomes) {
    missingOutcome++;
    console.log(`SKIP event_id=${e.id} fired_at=${e.fired_at} reason=MISSING_OUTCOME_FIELDS (fwd30=${e.fwd30}, net_stop25=${e.net_stop25}, outcome_at=${e.outcome_at})`);
    continue;
  }
  if (e.active_setup_id != null || e.existing_setup_id != null) {
    alreadyLinked++;
    console.log(`SKIP event_id=${e.id} fired_at=${e.fired_at} reason=ALREADY_EXISTS (active_setup_id=${e.active_setup_id ?? e.existing_setup_id}, origin=${e.existing_origin})`);
    continue;
  }
  const fireTags = await computeFireTags(e.trade_date, e.track === 'RTH' ? 'RTH' : 'GLOBEX', etMinOf(e.fired_at));
  const { sql, setupType, expiresAt, stop, t1 } = buildInsert(e, fireTags);
  const shadowSql = guardShadowSql(sql, 'SIM1_DEMOTED');
  if (!shadowSql) throw new Error(`guardShadowSql failed for event_id=${e.id}`);
  const d = decideExit(e, { entryFilled: false, avgFill: null, stopFilled: false, guardShadow: true });
  ready++;
  if (APPLY) {
    const { params } = buildInsert(e, fireTags);
    const ins = await client.query(shadowSql, params);
    const sid = ins.rows[0]?.id;
    if (!sid) { console.log(`SKIP_CONFLICT event_id=${e.id} (idx_as_unique_setup: another open ${setupType} row that day)`); ready--; continue; }
    await client.query(`UPDATE vacuum_live_events SET active_setup_id = $2 WHERE id = $1 AND active_setup_id IS NULL`, [e.id, sid]);
    console.log(`INSERTED event_id=${e.id} -> active_setups.id=${sid}`);
  }
  console.log(
    `WOULD_INSERT event_id=${e.id} setup_type=${setupType} trade_date=${e.trade_date} fired_at="${e.fired_at}" ` +
    `expires_at="${expiresAt}" origin=SHADOW suppression_reason=GUARD_SIM1_DEMOTED ` +
    `entry=${e.signal_close} stop=${stop} t1=${t1} -> resolve ${d.resolution}/${d.method} pnl=${d.pnl} exitPx=${d.exitPx} outcome_at="${e.outcome_at}"`
  );
}

if (APPLY) { await client.query('COMMIT'); client.release(); }
console.log(`${APPLY ? 'APPLIED' : 'DRY'} SUMMARY total=${rows.length} would_backfill=${ready} already_linked=${alreadyLinked} missing_outcome=${missingOutcome}`);
process.exit(0);
