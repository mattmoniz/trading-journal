/**
 * Sim1 Automatic Step-Down (docs/PROMOTION_LADDER_PREREG_20261122.md Tier 4, JOB J16).
 *
 * Scope:
 *   - Evaluates ONLY setup_types trading on Sim1 through MARKET_MECHANICS_SIM1
 *     (setupKind(t) === 'MARKET_MECHANICS' and not in MARKET_MECHANICS_SIM1_EXCLUDED).
 *   - All 12 SIM_FORWARD_TEST (A30*) types are EXCLUDED completely (their Sim1 P&L stays blind
 *     until their own pre-registered read; no SQL query touches them).
 *
 * Criteria:
 *   - (a) ENFORCED: trailing 20 resolved Sim1 broker fills (origin_status='ACTIVE',
 *         is_cluster_primary=true, fired_at >= 2026-11-23, cv-051 excluded, broker truth P&L)
 *         with 90% day-block bootstrap CI upper bound < $0 -> DEMOTED (falls back to SHADOW).
 *         Fewer than 20 fills -> INSUFFICIENT (no decision).
 *   - (b) REPORTED: SETUP_STATUS SUPPRESS (already blocked in orderEligibility.js).
 *   - (c) LOG-ONLY: VAR_VETO ev_non_positive (leaderboard shrunk_mean <= 0 / model_r_shadow.json)
 *         recorded in would_demote_ev; NEVER enforced automatically.
 *   - Sticky demotion: once DEMOTED, never auto-re-promotes until user removes from demoted list.
 *
 * Writes append-only daily rows to performance_audit with signal_type='SIM1_STEPDOWN' (never deletes rows).
 * Usage: node scripts/sim1_stepdown.mjs [--dry-run] [--json]
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import pool, { query as dbQuery } from '../server/db.js';
import { MARKET_MECHANICS_PREFIXES, setupKind } from '../server/config/setupTypes.js';
import {
  MARKET_MECHANICS_SIM1,
  MARKET_MECHANICS_SIM1_EXCLUDED,
  SIM_FORWARD_TEST,
} from '../server/services/setupEligibility.js';
import { dayBlockedBootstrapCI } from '../server/services/rigorDiagnostics.js';
import { brokerPnlFromFills } from '../server/services/sierraChart/brokerPnl.js';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..');
const MAIN_FALLBACK_ROOT = path.resolve(ROOT, '..', 'trading-journal');

export const SIGNAL_TYPE = 'SIM1_STEPDOWN';
export const WINDOW_DAYS = 0;
export const FREEZE_AT = '2026-11-23';
export const TRAILING_N = 20;
export const BOOTSTRAP_ITERS = 10_000;
export const SIM_ACCOUNTS = Object.freeze(['DTC-Live-Simulator', 'Sim1', 'Sim2', 'DTC-Live-Globex']);
const STATIC_MM_CANDIDATES = Object.freeze([
  'AMT_TELL_LONG',
  'AMT_TELL_SHORT',
  'VACUUM_EXP_LONG',
  'VACUUM_EXP_SHORT',
  'VACUUM_EXP_TURN_LONG',
  'VACUUM_EXP_TURN_SHORT',
  'ODTE_ORB_LONG',
  'ODTE_ORB_SHORT',
]);

function round2(v) {
  return v == null || !Number.isFinite(v) ? null : Math.round(v * 100) / 100;
}

function mean(arr) {
  return arr.length ? arr.reduce((s, x) => s + x, 0) / arr.length : null;
}

export function mmFamily(setupType) {
  const t = String(setupType || '');
  const p = MARKET_MECHANICS_PREFIXES.find((x) => t.startsWith(x));
  if (p) return p.slice(0, -1);
  if (t.includes('_SWEEP_REVERSAL_')) return 'SWEEP_REVERSAL_OVERNIGHT';
  return null;
}

export function isMmExemptCandidate(setupType) {
  if (!MARKET_MECHANICS_SIM1.enabled) return false;
  if (!setupType || SIM_FORWARD_TEST.has(setupType)) return false;
  if (setupKind(setupType) !== 'MARKET_MECHANICS') return false;
  if ([...MARKET_MECHANICS_SIM1_EXCLUDED.keys()].some((p) => String(setupType).startsWith(p))) return false;
  return true;
}

function resolveScratchFireSimFile(filename) {
  const primary = path.join(ROOT, 'scratch', 'fire_sim', filename);
  if (fs.existsSync(primary)) return primary;
  const fallback = path.join(MAIN_FALLBACK_ROOT, 'scratch', 'fire_sim', filename);
  if (fs.existsSync(fallback)) return fallback;
  return null;
}

export function loadJsonIfExists(filePath) {
  if (!filePath || !fs.existsSync(filePath)) return null;
  try {
    return JSON.parse(fs.readFileSync(filePath, 'utf8'));
  } catch (_) {
    return null;
  }
}

export async function discoverMmExemptTypes({ queryFn = dbQuery, leaderboard = null } = {}) {
  const excludedA30 = [...SIM_FORWARD_TEST.keys()];
  const [asQ, ssQ, sdQ] = await Promise.all([
    queryFn(
      `SELECT DISTINCT setup_type FROM active_setups WHERE setup_type != ALL($1::text[])`,
      [excludedA30]
    ),
    queryFn(
      `SELECT DISTINCT signal_name AS setup_type FROM performance_audit WHERE signal_type = 'SETUP_STATUS' AND signal_name != ALL($1::text[])`,
      [excludedA30]
    ),
    queryFn(
      `SELECT DISTINCT signal_name AS setup_type FROM performance_audit WHERE signal_type = $1 AND signal_name != ALL($2::text[])`,
      [SIGNAL_TYPE, excludedA30]
    ),
  ]);

  const poolSet = new Set(STATIC_MM_CANDIDATES);
  for (const r of [...(asQ.rows || []), ...(ssQ.rows || []), ...(sdQ.rows || [])]) {
    if (r?.setup_type) poolSet.add(r.setup_type);
  }
  for (const s of leaderboard?.market_mechanics?.setups || []) {
    if (s?.setup_type && !SIM_FORWARD_TEST.has(s.setup_type)) poolSet.add(s.setup_type);
  }

  return [...poolSet].filter((t) => isMmExemptCandidate(t)).sort();
}

export function resolveBrokerFillPnl(row) {
  if (row.broker_pnl != null && Number.isFinite(Number(row.broker_pnl))) {
    return Number(row.broker_pnl);
  }
  if (row.entry_avg != null && row.exit_avg != null) {
    const qty = Math.max(Number(row.filled_quantity) || 1, 1);
    const derived = brokerPnlFromFills({
      entrySide: row.entry_side,
      entryAvg: Number(row.entry_avg),
      exitAvg: Number(row.exit_avg),
      quantity: qty,
    });
    if (derived != null && Number.isFinite(derived)) return derived;
  }
  if (row.actual_pnl != null && Number.isFinite(Number(row.actual_pnl))) {
    return Number(row.actual_pnl);
  }
  return null;
}

export function evaluateCriterionA(fills, setupType, { iters = BOOTSTRAP_ITERS, trailingN = TRAILING_N } = {}) {
  const sorted = [...(fills || [])].sort((a, b) => {
    const fa = String(a.fired_at || '');
    const fb = String(b.fired_at || '');
    if (fa !== fb) return fa < fb ? -1 : 1;
    return Number(a.id || 0) - Number(b.id || 0);
  });
  const totalN = sorted.length;
  const trailing = sorted.slice(-trailingN);
  const n = trailing.length;
  const days = new Set(trailing.map((f) => f.trade_date)).size;
  const m = n ? round2(mean(trailing.map((f) => Number(f.pnl)))) : null;

  if (n < trailingN) {
    return {
      n,
      total_n: totalN,
      days,
      mean: m,
      ci80: null,
      ci90: null,
      demote: false,
      status: 'INSUFFICIENT',
      reason: 'INSUFFICIENT_FILLS',
    };
  }

  const events = trailing.map((f) => ({ date: String(f.trade_date), pnl: Number(f.pnl) }));
  const ci90Raw = dayBlockedBootstrapCI(events, `${setupType}:ci90`, { dateField: 'date', iters, level: 0.90 });
  const ci80Raw = dayBlockedBootstrapCI(events, `${setupType}:ci80`, { dateField: 'date', iters, level: 0.80 });
  const ci90 = [round2(ci90Raw.lo), round2(ci90Raw.hi)];
  const ci80 = [round2(ci80Raw.lo), round2(ci80Raw.hi)];
  const demote = ci90[1] < 0;

  return {
    n,
    total_n: totalN,
    days,
    mean: m,
    ci80,
    ci90,
    demote,
    status: demote ? 'DEMOTED' : 'OK',
    reason: demote ? 'CI90_UPPER_BELOW_ZERO' : 'OK',
  };
}

export function evaluateCriterionC(setupType, { leaderboard = null, modelRShadow = null } = {}) {
  if (SIM_FORWARD_TEST.has(setupType)) {
    throw new Error(`Refusing to evaluate blind A30 setup_type ${setupType}`);
  }
  const board = leaderboard?.market_mechanics || null;
  let shrunkMean = null;
  let shrunkSource = null;

  if (board) {
    const sNode = (board.setups || []).find((r) => r.setup_type === setupType);
    if (sNode && sNode.shrunk_mean != null) {
      shrunkMean = Number(sNode.shrunk_mean);
      shrunkSource = 'setup';
    } else {
      const fam = mmFamily(setupType);
      const fNode = fam ? (board.families || []).find((r) => r.family === fam) : null;
      if (fNode && fNode.shrunk_mean != null) {
        shrunkMean = Number(fNode.shrunk_mean);
        shrunkSource = 'family';
      } else if (board.grand_mean != null) {
        shrunkMean = Number(board.grand_mean);
        shrunkSource = 'grand_mean';
      }
    }
  }

  const modelRVeto = Array.isArray(modelRShadow?.rows)
    ? modelRShadow.rows.some(
      (r) => r.setup_type === setupType && r.decision === 'VAR_VETO' && r.reason === 'ev_non_positive'
    )
    : false;

  const evNonPositive = shrunkMean != null && Number.isFinite(shrunkMean) && shrunkMean <= 0;
  const hasSource = board != null || Array.isArray(modelRShadow?.rows);

  return {
    would_demote_ev: hasSource ? Boolean(evNonPositive || modelRVeto) : null,
    shrunk_mean: round2(shrunkMean),
    shrunk_mean_source: shrunkSource,
    model_r_veto: modelRVeto,
  };
}

export function computeStepdownDecisions({
  types,
  fillsByType,
  prevStepdownMap = new Map(),
  setupStatusMap = new Map(),
  leaderboard = null,
  modelRShadow = null,
  iters = BOOTSTRAP_ITERS,
}) {
  const results = [];
  for (const setupType of types) {
    if (SIM_FORWARD_TEST.has(setupType)) continue;
    const prev = prevStepdownMap.get(setupType) || null;
    const setupStatus = setupStatusMap.get(setupType) || null;
    const critA = evaluateCriterionA(fillsByType.get(setupType) || [], setupType, { iters });
    const critC = evaluateCriterionC(setupType, { leaderboard, modelRShadow });

    const stickyDemoted = prev?.status === 'DEMOTED';
    const status = stickyDemoted ? 'DEMOTED' : critA.status;
    const reason = stickyDemoted ? (prev.reason || 'PRIOR_DEMOTION_STICKY') : critA.reason;

    results.push({
      setup_type: setupType,
      status,
      n: critA.n,
      total_post_freeze_n: critA.total_n,
      days: critA.days,
      mean: critA.mean,
      ci80: critA.ci80,
      ci90: critA.ci90,
      reason,
      sticky_demoted: stickyDemoted,
      setup_status: setupStatus,
      suppressed_by_setup_status: setupStatus === 'SUPPRESS',
      would_demote_ev: critC.would_demote_ev,
      shrunk_mean_source: critC.shrunk_mean_source,
      model_r_veto: critC.model_r_veto,
    });
  }
  return results;
}

export async function runSim1Stepdown({
  queryFn = dbQuery,
  dryRun = false,
  leaderboard = undefined,
  modelRShadow = undefined,
  freezeAt = FREEZE_AT,
  iters = BOOTSTRAP_ITERS,
} = {}) {
  const lb = leaderboard !== undefined
    ? leaderboard
    : loadJsonIfExists(resolveScratchFireSimFile('leaderboard.json'));
  const mrs = modelRShadow !== undefined
    ? modelRShadow
    : loadJsonIfExists(resolveScratchFireSimFile('model_r_shadow.json'));

  const types = await discoverMmExemptTypes({ queryFn, leaderboard: lb });
  if (!types.length) {
    return { types: [], results: [], wouldDemoteEv: [], suppressedBySetupStatus: [], demoted: [], dryRun };
  }

  // Strictly scoped to discovered non-A30 MM-exempt types.
  const [fillsQ, prevQ, ssQ] = await Promise.all([
    queryFn(
      `SELECT a.id, a.setup_type, a.trade_date::text AS trade_date, a.fired_at::text AS fired_at,
              a.broker_pnl::float AS broker_pnl, a.actual_pnl::float AS actual_pnl,
              a.pnl_source, a.resolution,
              e.side AS entry_side, e.avg_fill_price::float AS entry_avg, e.filled_quantity,
              x.avg_fill_price::float AS exit_avg
       FROM active_setups a
       JOIN order_placements e
         ON e.setup_id = a.id AND e.purpose = 'ENTRY' AND e.status = 'FILLED' AND e.filled_quantity > 0
       LEFT JOIN LATERAL (
         SELECT avg_fill_price FROM order_placements o
         WHERE o.setup_id = a.id AND o.purpose IN ('STOP', 'EXIT', 'TARGET') AND o.status = 'FILLED'
         ORDER BY o.id DESC LIMIT 1
       ) x ON true
       WHERE a.setup_type = ANY($1::text[])
         AND a.origin_status = 'ACTIVE'
         AND (a.suppression_reason IS NULL OR a.suppression_reason NOT LIKE 'GUARD\\_%')
         AND a.is_cluster_primary IS TRUE
         AND a.status IN ('RESOLVED', 'EXPIRED')
         AND a.resolution IS NOT NULL
         AND a.resolution <> 'NOT_FILLED'
         AND COALESCE(a.resolution_method, '') NOT IN ('MARK_TO_MARKET', 'RECOVERY_MTM')   -- hr-012 / REAL_TRADE_FILTER (Hydrogen J24 QA finding 5b)
         AND a.fired_at >= $2::timestamp
         AND NOT (a.fired_at::date BETWEEN '2026-07-09' AND '2026-09-16' AND a.fired_at::time >= '16:00' AND a.fired_at::time < '18:00')
         AND (e.trade_account = ANY($3::text[]) OR e.trade_account ILIKE '%sim%')
       ORDER BY a.fired_at ASC, a.id ASC`,
      [types, freezeAt, SIM_ACCOUNTS]
    ),
    queryFn(
      `SELECT DISTINCT ON (signal_name) signal_name, recommendation, notes
       FROM performance_audit
       WHERE signal_type = $1 AND signal_name = ANY($2::text[])
       ORDER BY signal_name, run_date DESC, id DESC`,
      [SIGNAL_TYPE, types]
    ),
    queryFn(
      `SELECT DISTINCT ON (signal_name) signal_name, recommendation
       FROM performance_audit
       WHERE signal_type = 'SETUP_STATUS' AND signal_name = ANY($1::text[])
       ORDER BY signal_name, run_date DESC, id DESC`,
      [types]
    ),
  ]);

  const fillsByType = new Map();
  for (const row of fillsQ.rows || []) {
    if (SIM_FORWARD_TEST.has(row.setup_type)) continue;
    const pnl = resolveBrokerFillPnl(row);
    if (pnl == null) continue;
    if (!fillsByType.has(row.setup_type)) fillsByType.set(row.setup_type, []);
    fillsByType.get(row.setup_type).push({
      id: row.id,
      trade_date: row.trade_date,
      fired_at: row.fired_at,
      pnl,
    });
  }

  const prevStepdownMap = new Map();
  for (const r of prevQ.rows || []) {
    let notesObj = {};
    try {
      notesObj = typeof r.notes === 'string' ? JSON.parse(r.notes) : (r.notes || {});
    } catch (_) {}
    prevStepdownMap.set(r.signal_name, {
      status: r.recommendation,
      reason: notesObj?.reason || null,
    });
  }

  const setupStatusMap = new Map((ssQ.rows || []).map((r) => [r.signal_name, r.recommendation]));

  const results = computeStepdownDecisions({
    types,
    fillsByType,
    prevStepdownMap,
    setupStatusMap,
    leaderboard: lb,
    modelRShadow: mrs,
    iters,
  });

  if (!dryRun) {
    for (const r of results) {
      const notes = {
        status: r.status,
        n: r.n,
        total_post_freeze_n: r.total_post_freeze_n,
        days: r.days,
        ci80: r.ci80,
        ci90: r.ci90,
        reason: r.reason,
        would_demote_ev: r.would_demote_ev,
        shrunk_mean_source: r.shrunk_mean_source,
        model_r_veto: r.model_r_veto,
        setup_status: r.setup_status,
        suppressed_by_setup_status: r.suppressed_by_setup_status,
        sticky_demoted: r.sticky_demoted,
        frozen_at: freezeAt,
        source: 'scripts/sim1_stepdown.mjs',
      };
      await queryFn(
        `INSERT INTO performance_audit (run_date, window_days, signal_type, signal_name, sample_size, ev_per_trade, recommendation, notes)
         VALUES (CURRENT_DATE, $1, $2, $3, $4, $5, $6, $7)
         ON CONFLICT (run_date, window_days, signal_type, signal_name)
         DO UPDATE SET
           sample_size = EXCLUDED.sample_size,
           ev_per_trade = EXCLUDED.ev_per_trade,
           recommendation = EXCLUDED.recommendation,
           notes = EXCLUDED.notes`,
        [WINDOW_DAYS, SIGNAL_TYPE, r.setup_type, r.n, r.mean, r.status, JSON.stringify(notes)]
      );
    }
  }

  return {
    types,
    results,
    demoted: results.filter((r) => r.status === 'DEMOTED').map((r) => r.setup_type),
    suppressedBySetupStatus: results.filter((r) => r.suppressed_by_setup_status).map((r) => r.setup_type),
    wouldDemoteEv: results.filter((r) => r.would_demote_ev === true).map((r) => r.setup_type),
    dryRun,
  };
}

async function main() {
  if (process.argv.includes('--help') || process.argv.includes('-h')) { console.log('usage: node scripts/sim1_stepdown.mjs [--dry-run] [--json]   (no flag = WRITES today\'s SIM1_STEPDOWN rows)'); return; }
  const dryRun = process.argv.includes('--dry-run');
  const jsonOut = process.argv.includes('--json');
  const out = await runSim1Stepdown({ dryRun });

  if (jsonOut) {
    console.log(JSON.stringify(out, null, 2));
    return;
  }

  console.log(`SIM1_STEPDOWN (${out.dryRun ? 'DRY RUN' : 'WRITTEN'}): ${out.results.length} MM-exempt types evaluated (12 A30* streams excluded)`);
  console.log(`  DEMOTED (criterion a): ${out.demoted.length ? out.demoted.join(', ') : 'none'}`);
  console.log(`  SUPPRESS (criterion b, orderEligibility): ${out.suppressedBySetupStatus.length ? out.suppressedBySetupStatus.join(', ') : 'none'}`);
  console.log(`  WOULD_DEMOTE_EV (criterion c, LOG-ONLY): ${out.wouldDemoteEv.length ? out.wouldDemoteEv.join(', ') : 'none'}`);
  for (const r of out.results) {
    const ci90s = r.ci90 ? `[${r.ci90[0]}, ${r.ci90[1]}]` : 'n/a';
    console.log(`  ${r.setup_type.padEnd(42)} status=${r.status.padEnd(12)} n=${String(r.n).padStart(2)} ci90=${ci90s.padEnd(18)} setup_status=${String(r.setup_status || 'NONE').padEnd(8)} would_demote_ev=${r.would_demote_ev}`);
  }
}

if (import.meta.url === `file://${process.argv[1]}`) {
  main()
    .then(async () => { await pool.end(); process.exit(0); })
    .catch(async (err) => { console.error(err); await pool.end().catch(() => {}); process.exit(1); });
}
