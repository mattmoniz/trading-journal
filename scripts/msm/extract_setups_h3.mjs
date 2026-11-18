/**
 * Outcome-blind extraction of clean RTH active_setups for MSM Head 3.
 * Imports REAL_TRADE_FILTER / EDGE_ATTRIBUTABLE_TRADE_FILTER from scripts/backtest_setup_status.mjs
 * and getBetClass / resolveDirection from server/config/setupTypes.js.
 *
 * NEVER selects actual_pnl, resolution*, mfe_points, mae_points, or any outcome column.
 * Usage: node scripts/msm/extract_setups_h3.mjs [--from 2026-06-15] [--to 2026-11-17] [--out scratch/msm/head3/setups_rth.parquet]
 */
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import pg from 'pg';
import { REAL_TRADE_FILTER, EDGE_ATTRIBUTABLE_TRADE_FILTER } from '../backtest_setup_status.mjs';
import { getBetClass, resolveDirection } from '../../server/config/setupTypes.js';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..', '..');

function parseArgs(argv) {
  const out = { from: '2026-06-15', to: '2026-11-17', out: path.join(ROOT, 'scratch', 'msm', 'head3', 'setups_rth.parquet') };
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
  'touch_quality_vol_z', 'setup_type', 'origin_status', 'status', 'suppression_reason', 'size_multiplier',
]);

function coarseBetClass(bc) {
  if (bc === 'VALUE_FADE' || bc === 'CONTINUATION_LEGACY') return bc;
  return 'OTHER';
}

function csvEscape(v) {
  if (v === null || v === undefined) return '';
  const s = String(v);
  return s.includes(',') || s.includes('"') || s.includes('\n') ? `"${s.replaceAll('"', '""')}"` : s;
}

async function main() {
  const args = parseArgs(process.argv);
  const pool = new pg.Pool({
    host: process.env.PGHOST || 'localhost',
    port: Number(process.env.PGPORT || 5432),
    database: process.env.PGDATABASE || 'trading_journal',
    user: process.env.PGUSER || 'gemini_readonly',
    password: process.env.PGPASSWORD || 'gemini_ro_2026',
  });

  // Outcome-blind SELECT: only geometry, timing, and boolean filter flags.
  const sql = `
    SELECT
      id,
      trade_date::text AS date,
      setup_type,
      origin_status,
      fired_at::text AS fired_at,
      expires_at::text AS expires_at,
      EXTRACT(EPOCH FROM (created_at - fired_at)) / 60.0 AS create_lag_min,
      EXTRACT(EPOCH FROM (expires_at - fired_at)) / 60.0 AS max_hold_min,
      entry_zone_low::float AS entry_zone_low,
      entry_zone_high::float AS entry_zone_high,
      stop_level::float AS stop_level,
      t1_level::float AS t1_level,
      price_at_detection::float AS price_at_detection,
      (${REAL_TRADE_FILTER}) AS pass_real,
      (${EDGE_ATTRIBUTABLE_TRADE_FILTER}) AS is_edge_attributable
    FROM active_setups
    WHERE trade_date BETWEEN $1 AND $2
      AND origin_status IN ('ACTIVE', 'SHADOW')
      AND is_cluster_primary IS TRUE
      AND fired_at::time BETWEEN '09:35:00' AND '15:00:00'
    ORDER BY fired_at, id
  `;

  const { rows } = await pool.query(sql, [args.from, args.to]);
  await pool.end();

  let failReal = 0;
  let failGeom = 0;
  let failT1000 = 0;
  let failLate = 0;
  const clean = [];

  for (const r of rows) {
    if (!r.pass_real) { failReal++; continue; }
    const dir = resolveDirection(r);
    if (
      r.entry_zone_low == null || r.entry_zone_high == null ||
      r.stop_level == null || r.t1_level == null || r.expires_at == null || !dir
    ) {
      failGeom++;
      continue;
    }
    const entryMid = (r.entry_zone_low + r.entry_zone_high) / 2.0;
    const targetDist = Math.abs(r.t1_level - entryMid);
    const stopDist = Math.abs(r.stop_level - entryMid);
    if (targetDist >= 1000 || !(stopDist > 0)) { failT1000++; continue; }
    // Job 32 MUST 4 (Claude 2026-11-18): drop rows created > 5 min after fired_at (hr-013 restart/catch-up inserts a live take/skip could not have acted on); NULL lag kept
    const lagMin = r.create_lag_min == null ? null : Number(r.create_lag_min);
    if (lagMin != null && lagMin > 5) { failLate++; continue; }

    const bc = getBetClass(r.setup_type);
    clean.push({
      id: r.id,
      date: r.date,
      fired_at: r.fired_at,
      expires_at: r.expires_at,
      create_lag_min: r.create_lag_min == null ? null : Number(r.create_lag_min),
      entry_zone_low: r.entry_zone_low,
      entry_zone_high: r.entry_zone_high,
      entry_mid: entryMid,
      stop_level: r.stop_level,
      t1_level: r.t1_level,
      price_at_detection: r.price_at_detection,
      direction: dir,
      is_long: dir === 'LONG' ? 1 : 0,
      bet_class: bc,
      bet_class_coarse: coarseBetClass(bc),
      is_active: r.origin_status === 'ACTIVE',
      is_edge_attributable: Boolean(r.is_edge_attributable),
      target_dist: targetDist,
      stop_dist: stopDist,
      rr_ratio: targetDist / stopDist,
      max_hold_min: r.max_hold_min == null ? null : Number(r.max_hold_min),
    });
  }

  const cols = clean.length ? Object.keys(clean[0]) : [
    'id', 'date', 'fired_at', 'expires_at', 'create_lag_min', 'entry_zone_low', 'entry_zone_high',
    'entry_mid', 'stop_level', 't1_level', 'price_at_detection', 'direction', 'is_long',
    'bet_class', 'bet_class_coarse', 'is_active', 'is_edge_attributable',
    'target_dist', 'stop_dist', 'rr_ratio', 'max_hold_min',
  ];

  for (const c of cols) {
    if (FORBIDDEN_OUTPUT_COLS.has(c)) {
      throw new Error(`Forbidden column present in extract output: ${c}`);
    }
  }

  fs.mkdirSync(path.dirname(args.out), { recursive: true });
  const tmpCsv = args.out.replace(/\.parquet$/, '') + '.tmp.csv';
  const lines = [cols.join(',')];
  for (const row of clean) {
    lines.push(cols.map(c => csvEscape(row[c])).join(','));
  }
  fs.writeFileSync(tmpCsv, lines.join('\n') + '\n', 'utf8');

  const pyBin = path.join(ROOT, 'scratch', '.venv', 'bin', 'python');
  execFileSync(pyBin, [
    '-c',
    `import sys, pandas as pd; df = pd.read_csv(sys.argv[1]); df.to_parquet(sys.argv[2], index=False)`,
    tmpCsv,
    args.out,
  ]);
  fs.unlinkSync(tmpCsv);

  // Outcome-blind inventory summary
  const days = new Set(clean.map(x => x.date)).size;
  const activeN = clean.filter(x => x.is_active).length;
  const shadowN = clean.length - activeN;
  const byBc = {};
  let lagGt5 = 0;
  let nextDayExp = 0;
  for (const x of clean) {
    byBc[x.bet_class] = (byBc[x.bet_class] || 0) + 1;
    if (x.create_lag_min != null && x.create_lag_min > 5) lagGt5++;
    if (x.expires_at.slice(0, 10) > x.date) nextDayExp++;
  }
  console.log(JSON.stringify({
    window: [args.from, args.to],
    total_rth_cluster_primary: rows.length,
    excluded_real_trade_filter: failReal,
    excluded_null_geometry: failGeom,
    excluded_target_ge_1000: failT1000,
    excluded_create_lag_gt_5min: failLate,
    clean: clean.length,
    days,
    active: activeN,
    shadow: shadowN,
    by_bet_class: byBc,
    create_lag_gt_5min: lagGt5,
    expires_next_day: nextDayExp,
    out: args.out,
  }, null, 2));
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
