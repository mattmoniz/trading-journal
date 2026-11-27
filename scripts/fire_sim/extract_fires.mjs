/**
 * Outcome-blind extraction of ACTIVE + SHADOW fires from active_setups for fire_sim.
 * Reuses REAL_TRADE_FILTER / MTM_CLAUSE (scripts/backtest_setup_status.mjs),
 * getBetClass / inferStrategyFamily / resolveDirection (server/config/setupTypes.js),
 * stripToBaseLevel (server/config/setupDefinitions.js), and SIM_FORWARD_TEST (server/services/setupEligibility.js).
 *
 * NEVER selects actual_pnl, resolution*, mfe_points, mae_points, or any outcome column.
 * NEVER touches sealed window 2025-05-17..2026-06-14 (backfill starts 2026-06-15).
 *
 * Usage: node scripts/fire_sim/extract_fires.mjs [--from 2026-06-15] [--to 2026-11-17] [--out scratch/fire_sim/fires.parquet]
 */
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import pg from 'pg';
import { REAL_TRADE_FILTER, MTM_CLAUSE } from '../backtest_setup_status.mjs';
import { getBetClass, inferStrategyFamily, resolveDirection, setupKind } from '../../server/config/setupTypes.js';
import { stripToBaseLevel } from '../../server/config/setupDefinitions.js';
import { SIM_FORWARD_TEST } from '../../server/services/setupEligibility.js';
// 2026-11-26 sim-fidelity fix (J128 + user 'fix the simulator'): which fires live sends at MARKET comes from the REAL function (hr-022), not a copied list.
import { wantsMarketEntry } from '../../server/services/sierraChart/orderSweep.js';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..', '..');

const SEALED_START = '2025-05-17';
const SEALED_END = '2026-06-14';
const BACKFILL_MIN = '2026-06-15';

function parseArgs(argv) {
  const out = { from: BACKFILL_MIN, to: '2026-11-17', out: path.join(ROOT, 'scratch', 'fire_sim', 'fires.parquet') };
  for (let i = 2; i < argv.length; i++) {
    if (argv[i] === '--from') out.from = argv[++i];
    else if (argv[i] === '--to') out.to = argv[++i];
    else if (argv[i] === '--out') out.out = path.resolve(ROOT, argv[++i]);
  }
  return out;
}

const FORBIDDEN_OUTPUT_COLS = new Set([
  'actual_pnl', 'actual_outcome', 'resolution', 'resolution_method', 'resolved_at',
  'resolution_bar_time', 'replay_resolution', 'price_at_resolution',
  'mae_points', 'mfe_points', 'bars_to_resolution', 'broker_pnl', 'pnl_source',
  'touch_quality_vol_z',
]);

function sessionDateFromFiredAt(firedAtText) {
  // firedAtText is 'YYYY-MM-DD HH:MM:SS[.ffffff]' in America/New_York (naive DB timestamp)
  const datePart = firedAtText.slice(0, 10);
  const hour = Number(firedAtText.slice(11, 13));
  if (hour >= 18) {
    const [y, m, d] = datePart.split('-').map(Number);
    const dt = new Date(Date.UTC(y, m - 1, d + 1));
    return dt.toISOString().slice(0, 10);
  }
  return datePart;
}

function sessionKindFromFiredAt(firedAtText) {
  // RTH = [09:30:00, 16:00:00) ET, else GLOBEX
  const hm = Number(firedAtText.slice(11, 13)) * 60 + Number(firedAtText.slice(14, 16));
  return hm >= 570 && hm < 960 ? 'RTH' : 'GLOBEX';
}

function entryKindFromRow(r) {
  if (r.price_at_detection == null || !Number.isFinite(r.price_at_detection)) return 'NULL';
  if (r.entry_zone_low == null || r.entry_zone_high == null) return 'NULL';
  return r.price_at_detection >= r.entry_zone_low && r.price_at_detection <= r.entry_zone_high ? 'INSIDE' : 'OUTSIDE';
}

function classifySimExitModel(r) {
  const st = String(r.setup_type);
  if (st.startsWith('POC_ROTATION_JOIN') || st.startsWith('IB_LOW_PNR') || st.startsWith('OVERNIGHT_ORDERFLOW_') || st.startsWith('ODTE_ORB_')) {
    return 'TIMED_STOP_EXPIRY';
  }
  if (st.startsWith('AMT_TELL_')) {
    // 2026-11-26: was TIMED_STOP_120M (a flat 120-min exit), which is not the live rule: the tell exits on its detector's own decision
    // (fade after the break / 120-min NO-BREAK timeout / 15:55 flatten), held to the close after a break. TELL_DETECTOR_EXIT exits at
    // tell_exit_at (the decision bar of the book the live order followed, amtTellOrders.syncExits parity), stop from the tick path.
    return 'TELL_DETECTOR_EXIT';
  }
  if (st.startsWith('VACUUM_EXP_')) {
    return 'TIMED_VOLBAR_30';
  }
  const entryRef = (r.price_at_detection != null && Number.isFinite(r.price_at_detection))
    ? r.price_at_detection
    : (r.entry_zone_low != null && r.entry_zone_high != null && Number.isFinite(r.entry_zone_low) && Number.isFinite(r.entry_zone_high))
      ? (r.entry_zone_low + r.entry_zone_high) / 2.0
      : null;
  if (r.t1_level != null && Number.isFinite(r.t1_level) && entryRef != null && Math.abs(r.t1_level - entryRef) >= 1000) {
    return 'PLACEHOLDER_TARGET';
  }
  return 'STOP_TARGET_EXPIRY';
}

function csvEscape(v) {
  if (v === null || v === undefined) return '';
  const s = String(v);
  return s.includes(',') || s.includes('"') || s.includes('\n') ? `"${s.replaceAll('"', '""')}"` : s;
}

async function main() {
  const args = parseArgs(process.argv);
  if (args.from < BACKFILL_MIN || (args.from <= SEALED_END && args.to >= SEALED_START)) {
    throw new Error(`Refusing sealed/pre-backfill window [${args.from}, ${args.to}]; must be >= ${BACKFILL_MIN}`);
  }

  const pool = new pg.Pool({
    host: process.env.PGHOST || 'localhost',
    port: Number(process.env.PGPORT || 5432),
    database: process.env.PGDATABASE || 'trading_journal',
    user: process.env.PGUSER || 'gemini_readonly',
    password: process.env.PGPASSWORD || 'gemini_ro_2026',
  });

  // Outcome-blind SELECT: only geometry, timing, classification, and boolean filter flags.
  const sql = `
    SELECT
      id,
      trade_date::text AS trade_date,
      fired_at::text AS fired_at,
      expires_at::text AS expires_at,
      EXTRACT(EPOCH FROM (created_at - fired_at)) / 60.0 AS create_lag_min,
      setup_type,
      origin_status,
      COALESCE(is_cluster_primary, false) AS is_cluster_primary,
      (${REAL_TRADE_FILTER}) AS pass_real,
      (${MTM_CLAUSE}) AS pass_mtm,
      COALESCE(ib_window_stale_basis, false) AS ib_window_stale_basis,
      COALESCE(stale_entry_price_basis, false) AS stale_entry_price_basis,
      COALESCE(late_fill_past_expiry_basis, false) AS late_fill_past_expiry_basis,
      COALESCE(bad_bars_basis, false) AS bad_bars_basis,
      COALESCE(stale_levels_basis, false) AS stale_levels_basis,
      entry_zone_low::float AS entry_zone_low,
      entry_zone_high::float AS entry_zone_high,
      stop_level::float AS stop_level,
      t1_level::float AS t1_level,
      price_at_detection::float AS price_at_detection,
      is_rth
    FROM active_setups
    WHERE trade_date BETWEEN $1 AND $2
      AND origin_status IN ('ACTIVE', 'SHADOW')
    ORDER BY fired_at, id
  `;

  const { rows } = await pool.query(sql, [args.from, args.to]);
  // Tell exit DECISION time (a rule output like expires_at, no P&L), from the book the live order followed (amtTellOrders.syncExits):
  // LINKED_C / LINKED_B -> that shadow book's close time (updated_at, as live uses), else the V1 trade's exit bar start.
  // Fail-soft: if this role cannot read the tell tables, tell rows keep the old TIMED_STOP_120M model (no regression) and we say so.
  const tellExit = new Map();
  let tellExitAvailable = true;
  try {
    const t = await pool.query(`
      SELECT t.active_setup_id AS id,
             (CASE WHEN t.order_state IN ('LINKED_C', 'LINKED_B')
                   THEN (SELECT sh.updated_at FROM tell_shadow_trades sh WHERE sh.tell_trade_id = t.id AND sh.book = RIGHT(t.order_state, 1) AND sh.status = 'CLOSED')
                   WHEN t.status = 'CLOSED' THEN t.exit_bar_start END)::text AS tell_exit_at
      FROM amt_tell_trades t WHERE t.active_setup_id IS NOT NULL AND t.trade_date BETWEEN $1 AND $2`, [args.from, args.to]);
    for (const x of t.rows) tellExit.set(Number(x.id), x.tell_exit_at);
  } catch (e) {
    tellExitAvailable = false;
    console.error(`[extract_fires] WARNING: cannot read tell exit decisions (${e.message}); AMT_TELL rows keep TIMED_STOP_120M. Fix: GRANT SELECT ON public.amt_tell_trades, public.tell_shadow_trades TO gemini_readonly`);
  }
  await pool.end();

  const outRows = [];
  for (const r of rows) {
    const dir = resolveDirection(r);
    const sft = SIM_FORWARD_TEST.get(r.setup_type);
    outRows.push({
      id: r.id,
      trade_date: r.trade_date,
      session_date: sessionDateFromFiredAt(r.fired_at),
      fired_at: r.fired_at,
      create_lag_min: r.create_lag_min == null ? null : Number(r.create_lag_min),
      expires_at: r.expires_at,
      setup_type: r.setup_type,
      origin_status: r.origin_status,
      is_cluster_primary: Boolean(r.is_cluster_primary),
      pass_real: Boolean(r.pass_real),
      pass_mtm: Boolean(r.pass_mtm),
      ib_window_stale_basis: Boolean(r.ib_window_stale_basis),
      stale_entry_price_basis: Boolean(r.stale_entry_price_basis),
      late_fill_past_expiry_basis: Boolean(r.late_fill_past_expiry_basis),
      bad_bars_basis: Boolean(r.bad_bars_basis),
      stale_levels_basis: Boolean(r.stale_levels_basis),
      bet_class: getBetClass(r.setup_type),
      strategy_family: inferStrategyFamily(r.setup_type) ?? 'UNCLASSIFIED',
      base_level: stripToBaseLevel(r.setup_type),
      kind: setupKind(r.setup_type),
      direction: dir,
      is_long: dir === 'LONG' ? 1 : dir === 'SHORT' ? 0 : null,
      entry_zone_low: r.entry_zone_low,
      entry_zone_high: r.entry_zone_high,
      stop_level: r.stop_level,
      t1_level: r.t1_level,
      price_at_detection: r.price_at_detection,
      session: sessionKindFromFiredAt(r.fired_at),
      entry_kind: entryKindFromRow(r),
      is_sim_forward: Boolean(sft),
      sim_forward_added_date: sft ? sft.addedDate : null,
      sim_forward_read_at: sft ? sft.readAt : null,
      sim_forward_prereg: sft ? sft.prereg : null,
      sim_exit_model: (String(r.setup_type).startsWith('AMT_TELL_') && !tellExitAvailable) ? 'TIMED_STOP_120M' : classifySimExitModel(r),
      wants_market_entry: wantsMarketEntry({ setup_type: r.setup_type, is_rth: r.is_rth }) ? 1 : 0,
      tell_exit_at: tellExit.get(Number(r.id)) ?? null,
    });
  }

  const cols = outRows.length ? Object.keys(outRows[0]) : [
    'id', 'trade_date', 'session_date', 'fired_at', 'create_lag_min', 'expires_at',
    'setup_type', 'origin_status', 'is_cluster_primary', 'pass_real', 'pass_mtm',
    'ib_window_stale_basis', 'stale_entry_price_basis', 'late_fill_past_expiry_basis',
    'bad_bars_basis', 'stale_levels_basis', 'bet_class', 'strategy_family', 'base_level', 'kind',
    'direction', 'is_long', 'entry_zone_low', 'entry_zone_high', 'stop_level', 't1_level',
    'price_at_detection', 'session', 'entry_kind', 'is_sim_forward',
    'sim_forward_added_date', 'sim_forward_read_at', 'sim_forward_prereg', 'sim_exit_model',
    'wants_market_entry', 'tell_exit_at',
  ];

  for (const c of cols) {
    if (FORBIDDEN_OUTPUT_COLS.has(c)) {
      throw new Error(`Forbidden column present in extract output: ${c}`);
    }
  }

  fs.mkdirSync(path.dirname(args.out), { recursive: true });
  const tmpCsv = args.out.replace(/\.parquet$/, '') + '.tmp.csv';
  const lines = [cols.join(',')];
  for (const row of outRows) {
    lines.push(cols.map((c) => csvEscape(row[c])).join(','));
  }
  fs.writeFileSync(tmpCsv, lines.join('\n') + '\n', 'utf8');

  const pyBin = path.join(ROOT, 'scratch', '.venv', 'bin', 'python');
  execFileSync(pyBin, [
    '-c',
    `import os, sys, pandas as pd
df = pd.read_csv(sys.argv[1], dtype={'trade_date': str, 'session_date': str, 'fired_at': str, 'expires_at': str, 'sim_forward_added_date': str, 'sim_forward_prereg': str, 'tell_exit_at': str})
tmp = sys.argv[2] + '.tmp'
df.to_parquet(tmp, index=False)
os.replace(tmp, sys.argv[2])`,
    tmpCsv,
    args.out,
  ]);
  fs.unlinkSync(tmpCsv);

  const bySession = { RTH: 0, GLOBEX: 0 };
  const byOrigin = { ACTIVE: 0, SHADOW: 0 };
  const bySimExitModel = {};
  const byKind = {};
  let passRealN = 0;
  let primaryN = 0;
  for (const x of outRows) {
    bySession[x.session] = (bySession[x.session] || 0) + 1;
    byOrigin[x.origin_status] = (byOrigin[x.origin_status] || 0) + 1;
    bySimExitModel[x.sim_exit_model] = (bySimExitModel[x.sim_exit_model] || 0) + 1;
    byKind[x.kind] = (byKind[x.kind] || 0) + 1;
    if (x.pass_real) passRealN++;
    if (x.is_cluster_primary) primaryN++;
  }
  console.log(JSON.stringify({
    window: [args.from, args.to],
    total: outRows.length,
    by_session: bySession,
    by_origin: byOrigin,
    by_sim_exit_model: bySimExitModel,
    by_kind: byKind,
    pass_real: passRealN,
    is_cluster_primary: primaryN,
    out: args.out,
  }, null, 2));
}

main().then(() => process.exit(0)).catch((err) => {   // explicit exit: the wantsMarketEntry import loads server modules that may hold handles
  console.error(err);
  process.exit(1);
});
