/**
 * Pooled live-vs-sim execution gap on ACTIVE fires with FILLED broker entries (2026-10-12+, hr-061 boundary).
 * Reuses broker fill pairing from scripts/lib/virtualEvalAccount.mjs (LIVE_FILLS_SQL, tradeDollars).
 * Convention: gap = broker_dollars - sim_dollars_R (so reality ~ sim + gap).
 * Outputs ONLY pooled summaries (overall, session, entry_kind, exit_kind, BE/trail/dynamic-exit mechanism,
 * sim_exit_model) and fill-rate agreement — NEVER per-type P&L.
 *
 * Usage: node scripts/fire_sim/live_gap.mjs [--sim scratch/fire_sim/fire_sim_outcomes.parquet] [--out scratch/fire_sim/live_gap.json]
 */
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { query } from '../../server/db.js';
import { DESIGNED_TIMEOUT_EXIT_PREFIXES } from '../../server/config/setupTypes.js';
import { LIVE_FILLS_SQL, START, tradeDollars } from '../lib/virtualEvalAccount.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..', '..');

function parseArgs(argv) {
  const out = {
    sim: path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'),
    out: path.join(ROOT, 'scratch', 'fire_sim', 'live_gap.json'),
  };
  for (let i = 2; i < argv.length; i++) {
    if (argv[i] === '--sim') out.sim = path.resolve(ROOT, argv[++i]);
    else if (argv[i] === '--out') out.out = path.resolve(ROOT, argv[++i]);
  }
  return out;
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a |= 0;
    a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function round2(v) {
  return v == null || !Number.isFinite(v) ? null : Math.round(v * 100) / 100;
}

function mean(arr) {
  if (!arr.length) return null;
  return arr.reduce((s, x) => s + x, 0) / arr.length;
}

function median(arr) {
  if (!arr.length) return null;
  const s = [...arr].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

function trimmedMean(arr, trim = 0.10) {
  if (!arr.length) return null;
  const s = [...arr].sort((a, b) => a - b);
  const k = Math.floor(trim * s.length);
  const slice = s.length - 2 * k > 0 ? s.slice(k, s.length - k) : s;
  return mean(slice);
}

function dayBlockCI(rows, valFn, statFn = mean, reps = 2000, seed = 20261118) {
  if (!rows.length) return null;
  const byDay = new Map();
  for (const r of rows) {
    if (!byDay.has(r.d)) byDay.set(r.d, []);
    byDay.get(r.d).push(valFn(r));
  }
  const dayArrays = [...byDay.values()];
  const G = dayArrays.length;
  if (G < 2) return null;
  const rng = mulberry32(seed);
  const stats = [];
  for (let b = 0; b < reps; b++) {
    const boot = [];
    for (let i = 0; i < G; i++) {
      const day = dayArrays[Math.floor(rng() * G)];
      for (let j = 0; j < day.length; j++) boot.push(day[j]);
    }
    stats.push(statFn(boot));
  }
  stats.sort((a, b) => a - b);
  const loIdx = Math.floor(0.025 * reps);
  const hiIdx = Math.min(reps - 1, Math.floor(0.975 * reps));
  return [round2(stats[loIdx]), round2(stats[hiIdx])];
}

function summarizeGroup(rows) {
  if (!rows.length) {
    return {
      n: 0, days: 0,
      median_gap: null, median_day_block_ci: null,
      trimmed_mean_gap: null, trimmed_day_block_ci: null,
      mean_gap: null, day_block_ci: null,
      mean_broker: null, mean_sim: null,
      median_broker: null, median_sim: null,
    };
  }
  const gaps = rows.map((r) => r.gap);
  const brokers = rows.map((r) => r.broker);
  const sims = rows.map((r) => r.sim);
  return {
    n: rows.length,
    days: new Set(rows.map((r) => r.d)).size,
    median_gap: round2(median(gaps)),
    median_day_block_ci: dayBlockCI(rows, (r) => r.gap, median),
    trimmed_mean_gap: round2(trimmedMean(gaps, 0.10)),
    trimmed_day_block_ci: dayBlockCI(rows, (r) => r.gap, (arr) => trimmedMean(arr, 0.10)),
    mean_gap: round2(mean(gaps)),
    day_block_ci: dayBlockCI(rows, (r) => r.gap, mean),
    mean_broker: round2(mean(brokers)),
    mean_sim: round2(mean(sims)),
    median_broker: round2(median(brokers)),
    median_sim: round2(median(sims)),
  };
}

function classifySimExitModelRow(r) {
  if (DESIGNED_TIMEOUT_EXIT_PREFIXES.some((p) => String(r.setup_type).startsWith(p))) {
    return 'TIMEOUT_DESIGNED';
  }
  const entryRef = r.price_at_detection != null && Number.isFinite(r.price_at_detection)
    ? r.price_at_detection
    : (r.entry_zone_low != null && r.entry_zone_high != null && Number.isFinite(r.entry_zone_low) && Number.isFinite(r.entry_zone_high))
      ? (r.entry_zone_low + r.entry_zone_high) / 2.0
      : null;
  if (r.t1_level != null && Number.isFinite(r.t1_level) && entryRef != null && Math.abs(r.t1_level - entryRef) >= 1000) {
    return 'PLACEHOLDER_TARGET';
  }
  return 'STOP_TARGET_EXPIRY';
}

function entryKindLabel(ek) {
  if (ek === 'INSIDE') return 'market-like';
  if (ek === 'OUTSIDE') return 'limit-like';
  return 'null';
}

async function main() {
  const args = parseArgs(process.argv);
  const pyBin = path.join(ROOT, 'scratch', '.venv', 'bin', 'python');
  const rawSim = execFileSync(pyBin, [
    '-c',
    `import sys, pandas as pd
df = pd.read_parquet(sys.argv[1])
sub = df[(df['origin_status'] == 'ACTIVE') & (df['trade_date'] >= sys.argv[2])][['id', 'trade_date', 'session', 'entry_kind', 'filled_R', 'outcome_R', 'dollars_R']]
print(sub.to_json(orient='records'))`,
    args.sim,
    START,
  ], { maxBuffer: 50 * 1024 * 1024, encoding: 'utf8' });

  const simRows = JSON.parse(rawSim);
  const simById = new Map(simRows.map((r) => [Number(r.id), r]));

  // Paired broker fills (entry + first exit) using the canonical LIVE_FILLS_SQL, joined to active_setups
  // for mechanism flags (breakeven_stop_eligible, breakeven_stop_live, breakeven_armed_at,
  // runner_trail_width, runner_trail_price, wider_target_mult, extend_target_level) and sim_exit_model.
  const pairedRes = await query(`
    WITH paired AS (${LIVE_FILLS_SQL})
    SELECT p.id, p.d, p.side, p.entry_px, p.exit_px, p.exit_kind,
      a.setup_type,
      a.t1_level::float AS t1_level,
      a.entry_zone_low::float AS entry_zone_low,
      a.entry_zone_high::float AS entry_zone_high,
      a.price_at_detection::float AS price_at_detection,
      COALESCE(a.breakeven_stop_eligible, false) AS breakeven_stop_eligible,
      (a.breakeven_stop_live IS NOT NULL) AS has_be_live,
      (a.breakeven_armed_at IS NOT NULL) AS has_be_armed,
      (a.runner_trail_width IS NOT NULL) AS has_trail_width,
      (a.runner_trail_price IS NOT NULL) AS has_trail_price,
      (a.wider_target_mult IS NOT NULL) AS has_wider_target,
      (a.extend_target_level IS NOT NULL) AS has_extend_target
    FROM paired p
    JOIN active_setups a ON a.id = p.id
  `);

  // All ACTIVE setups >= START that had a FILLED ENTRY order (for fill-rate agreement)
  const entryRes = await query(`
    SELECT DISTINCT o.setup_id::int AS id
    FROM order_placements o
    JOIN active_setups a ON a.id = o.setup_id
    WHERE a.trade_date >= $1
      AND a.origin_status = 'ACTIVE'
      AND o.purpose = 'ENTRY'
      AND o.status = 'FILLED'
      AND o.filled_quantity > 0
  `, [START]);

  const brokerFilledIds = new Set(entryRes.rows.map((r) => r.id));

  // Pooled per-fire gap rows (NO setup_type stored in output to prevent per-type P&L leakage)
  const paired = [];
  for (const r of pairedRes.rows) {
    const sim = simById.get(Number(r.id));
    if (!sim) continue;
    const broker = tradeDollars(r.side, r.entry_px, r.exit_px);
    const simDol = Number(sim.dollars_R);
    const exitKindRaw = String(r.exit_kind || '').toUpperCase();
    const exitKind = (exitKindRaw === 'STOP' || exitKindRaw === 'TARGET' || exitKindRaw === 'EXIT') ? exitKindRaw : 'other';
    const hasTrailAny = Boolean(r.has_trail_width || r.has_trail_price || r.has_be_armed);
    const hasTrailArmed = Boolean(r.has_trail_price || r.has_be_armed);
    const hasBeElig = Boolean(r.breakeven_stop_eligible);
    const hasBeLive = Boolean(r.has_be_live);
    const hasWiderTarget = Boolean(r.has_wider_target);
    const hasExtendTarget = Boolean(r.has_extend_target);
    paired.push({
      id: Number(r.id),
      d: r.d,
      session: sim.session,
      entry_kind: entryKindLabel(sim.entry_kind),
      exit_kind: exitKind,
      sim_exit_model: classifySimExitModelRow(r),
      be_elig: hasBeElig,
      be_live: hasBeLive,
      trail_any: hasTrailAny,
      trail_armed: hasTrailArmed,
      wider_target: hasWiderTarget,
      extend_target: hasExtendTarget,
      any_be_or_trail: hasBeElig || hasBeLive || hasTrailAny,
      any_dynamic_exit: hasBeLive || hasTrailAny || hasWiderTarget || hasExtendTarget,
      broker,
      sim: simDol,
      gap: Math.round((broker - simDol) * 100) / 100,
      sim_filled: Boolean(sim.filled_R),
    });
  }

  // Fill-rate agreement across all simulated ACTIVE fires >= START
  let bothFilled = 0;
  let simOnly = 0;
  let brokerOnly = 0;
  let neitherFilled = 0;
  for (const s of simRows) {
    const sf = Boolean(s.filled_R);
    const bf = brokerFilledIds.has(Number(s.id));
    if (sf && bf) bothFilled++;
    else if (sf && !bf) simOnly++;
    else if (!sf && bf) brokerOnly++;
    else neitherFilled++;
  }
  const nActive = simRows.length;
  const fillAgreement = {
    n_active: nActive,
    both_filled: bothFilled,
    sim_only: simOnly,
    broker_only: brokerOnly,
    neither_filled: neitherFilled,
    agreement_rate: nActive ? Math.round(((bothFilled + neitherFilled) / nActive) * 1000) / 1000 : null,
    sim_fill_rate: nActive ? Math.round(((bothFilled + simOnly) / nActive) * 1000) / 1000 : null,
    broker_fill_rate: nActive ? Math.round(((bothFilled + brokerOnly) / nActive) * 1000) / 1000 : null,
  };

  const out = {
    generatedAt: new Date().toISOString(),
    start: START,
    note: 'Gap = broker_dollars - sim_dollars_R (live minus simulated, per trade; so reality ~ sim + gap). Pooled only — no per-type P&L.',
    decomposition_sources: {
      exit_kind: 'order_placements.purpose (STOP / TARGET / EXIT / other) from LIVE_FILLS_SQL',
      breakeven_flags: ['active_setups.breakeven_stop_eligible', 'active_setups.breakeven_stop_live'],
      trail_flags: ['active_setups.runner_trail_width', 'active_setups.runner_trail_price', 'active_setups.breakeven_armed_at'],
      other_dynamic_exit_flags: ['active_setups.wider_target_mult', 'active_setups.extend_target_level'],
      sim_exit_model: 'DESIGNED_TIMEOUT_EXIT_PREFIXES (TIMEOUT_DESIGNED) / |t1 - entry_ref| >= 1000 (PLACEHOLDER_TARGET) / STOP_TARGET_EXPIRY',
    },
    overall: summarizeGroup(paired),
    by_session: {
      RTH: summarizeGroup(paired.filter((r) => r.session === 'RTH')),
      GLOBEX: summarizeGroup(paired.filter((r) => r.session === 'GLOBEX')),
    },
    by_entry_kind: {
      'market-like': summarizeGroup(paired.filter((r) => r.entry_kind === 'market-like')),
      'limit-like': summarizeGroup(paired.filter((r) => r.entry_kind === 'limit-like')),
      null: summarizeGroup(paired.filter((r) => r.entry_kind === 'null')),
    },
    by_session_entry_kind: {
      'RTH|market-like': summarizeGroup(paired.filter((r) => r.session === 'RTH' && r.entry_kind === 'market-like')),
      'RTH|limit-like': summarizeGroup(paired.filter((r) => r.session === 'RTH' && r.entry_kind === 'limit-like')),
      'GLOBEX|market-like': summarizeGroup(paired.filter((r) => r.session === 'GLOBEX' && r.entry_kind === 'market-like')),
      'GLOBEX|limit-like': summarizeGroup(paired.filter((r) => r.session === 'GLOBEX' && r.entry_kind === 'limit-like')),
    },
    by_exit_kind: {
      STOP: summarizeGroup(paired.filter((r) => r.exit_kind === 'STOP')),
      TARGET: summarizeGroup(paired.filter((r) => r.exit_kind === 'TARGET')),
      EXIT: summarizeGroup(paired.filter((r) => r.exit_kind === 'EXIT')),
      other: summarizeGroup(paired.filter((r) => r.exit_kind === 'other')),
    },
    by_mechanism: {
      breakeven_stop_eligible_true: summarizeGroup(paired.filter((r) => r.be_elig)),
      breakeven_stop_eligible_false: summarizeGroup(paired.filter((r) => !r.be_elig)),
      breakeven_stop_live_present: summarizeGroup(paired.filter((r) => r.be_live)),
      breakeven_stop_live_null: summarizeGroup(paired.filter((r) => !r.be_live)),
      trail_any: summarizeGroup(paired.filter((r) => r.trail_any)),
      no_trail: summarizeGroup(paired.filter((r) => !r.trail_any)),
      trail_armed: summarizeGroup(paired.filter((r) => r.trail_armed)),
      wider_target_mult_present: summarizeGroup(paired.filter((r) => r.wider_target)),
      extend_target_level_present: summarizeGroup(paired.filter((r) => r.extend_target)),
      any_be_or_trail: summarizeGroup(paired.filter((r) => r.any_be_or_trail)),
      no_be_or_trail: summarizeGroup(paired.filter((r) => !r.any_be_or_trail)),
      any_dynamic_exit: summarizeGroup(paired.filter((r) => r.any_dynamic_exit)),
      plain_fixed_only: summarizeGroup(paired.filter((r) => !r.any_dynamic_exit)),
    },
    by_sim_exit_model: {
      STOP_TARGET_EXPIRY: summarizeGroup(paired.filter((r) => r.sim_exit_model === 'STOP_TARGET_EXPIRY')),
      TIMEOUT_DESIGNED: summarizeGroup(paired.filter((r) => r.sim_exit_model === 'TIMEOUT_DESIGNED')),
      PLACEHOLDER_TARGET: summarizeGroup(paired.filter((r) => r.sim_exit_model === 'PLACEHOLDER_TARGET')),
    },
    fill_agreement: fillAgreement,
  };

  fs.mkdirSync(path.dirname(args.out), { recursive: true });
  fs.writeFileSync(args.out + '.tmp', JSON.stringify(out, null, 2));
  fs.renameSync(args.out + '.tmp', args.out);
  console.log(JSON.stringify(out, null, 2));
}

main().then(() => process.exit(0)).catch((err) => {
  console.error(err);
  process.exit(1);
});
