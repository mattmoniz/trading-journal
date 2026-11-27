/**
 * Causal submit-lag distribution (order_placements.submitted_at - active_setups.fired_at)
 * for MARKET entry fills since 2026-10-18.
 *
 * Excludes lags > ENTRY_LOOKBACK_MINUTES * 60 (180 s) and reports how many were excluded.
 * Families with n < 10 fall back to their source's distribution (sidecar vs acd).
 * Timing only — NEVER queries or writes P&L, outcome, or resolution columns.
 *
 * Usage:
 *   node scripts/fire_sim/live_lag.mjs [--from 2026-10-18] [--as-of YYYY-MM-DD] [--out scratch/fire_sim/live_lag.json]
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { query } from '../../server/db.js';
import { ENTRY_LOOKBACK_MINUTES } from '../../server/services/sierraChart/orderSweep.js';
import { classifyLagSetup, classifyLagSource } from './lag_classify.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..', '..');

export const DEFAULT_START_DATE = '2026-10-18';
export const MAX_LAG_SECONDS = ENTRY_LOOKBACK_MINUTES * 60;
export const MIN_FAMILY_N = 10;

function parseArgs(argv) {
  const out = {
    from: DEFAULT_START_DATE,
    asOf: null,
    minN: MIN_FAMILY_N,
    out: path.join(ROOT, 'scratch', 'fire_sim', 'live_lag.json'),
  };
  for (let i = 2; i < argv.length; i++) {
    if (argv[i] === '--from') out.from = argv[++i];
    else if (argv[i] === '--as-of') out.asOf = argv[++i];
    else if (argv[i] === '--min-n') out.minN = Number(argv[++i]);
    else if (argv[i] === '--out') out.out = path.resolve(ROOT, argv[++i]);
  }
  return out;
}

function round2(v) {
  return v == null || !Number.isFinite(v) ? null : Math.round(v * 100) / 100;
}

export function quantile(sortedArr, q) {
  if (!sortedArr.length) return null;
  const pos = (sortedArr.length - 1) * q;
  const lo = Math.floor(pos);
  const hi = Math.ceil(pos);
  const val = sortedArr[lo] + (sortedArr[hi] - sortedArr[lo]) * (pos - lo);
  return round2(val);
}

export function summarizeLags(lags) {
  if (!lags.length) return { n: 0, p25: null, p50: null, p75: null };
  const s = [...lags].sort((a, b) => a - b);
  return {
    n: s.length,
    p25: quantile(s, 0.25),
    p50: quantile(s, 0.50),
    p75: quantile(s, 0.75),
  };
}

export function buildLiveLag(rows, { startDate = DEFAULT_START_DATE, asOf = null, minFamilyN = MIN_FAMILY_N, maxLagSeconds = MAX_LAG_SECONDS } = {}) {
  let excludedGtLookback = 0;
  let excludedLtZero = 0;
  let excludedInvalid = 0;
  let excludedEscalationM = 0;

  const bySourceLags = { sidecar: [], now_stamped: [], acd: [] };
  const byFamilyMeta = new Map();

  for (const r of rows) {
    if (String(r.client_order_id || '').endsWith('M')) {
      excludedEscalationM++;
      continue;
    }
    const lag = Number(r.lag_s);
    if (!Number.isFinite(lag)) {
      excludedInvalid++;
      continue;
    }
    if (lag < 0) {
      excludedLtZero++;
      continue;
    }
    if (lag > maxLagSeconds) {
      excludedGtLookback++;
      continue;
    }

    const clsOpts = r.is_now_stamped == null ? {} : { isNowStamped: Boolean(r.is_now_stamped) };
    const { family, source } = classifyLagSetup(r.setup_type, clsOpts);
    const canonSource = classifyLagSource(r.setup_type);

    bySourceLags[source].push(lag);
    if (source === canonSource) {
      if (!byFamilyMeta.has(family)) {
        byFamilyMeta.set(family, { source: canonSource, lags: [] });
      }
      byFamilyMeta.get(family).lags.push(lag);
    }
  }

  const bySource = {
    sidecar: summarizeLags(bySourceLags.sidecar),
    now_stamped: summarizeLags(bySourceLags.now_stamped),
    acd: summarizeLags(bySourceLags.acd),
  };

  const families = {};
  for (const family of [...byFamilyMeta.keys()].sort()) {
    const { source, lags } = byFamilyMeta.get(family);
    const raw = summarizeLags(lags);
    const fallback = raw.n < minFamilyN;
    const eff = fallback ? bySource[source] : raw;
    families[family] = {
      n: raw.n,
      p25: eff.p25,
      p50: eff.p50,
      p75: eff.p75,
      source,
      fallback,
      raw,
    };
  }

  return {
    generatedAt: new Date().toISOString(),
    startDate,
    asOf,
    lookbackMinutes: ENTRY_LOOKBACK_MINUTES,
    lookbackSeconds: maxLagSeconds,
    minFamilyN,
    counts: {
      total_market_entries: rows.length,
      kept: bySourceLags.sidecar.length + bySourceLags.now_stamped.length + bySourceLags.acd.length,
      excluded_gt_lookback: excludedGtLookback,
      excluded_lt_zero: excludedLtZero,
      excluded_invalid: excludedInvalid,
      excluded_escalation_m: excludedEscalationM,
    },
    by_source: bySource,
    families,
  };
}

async function main() {
  const args = parseArgs(process.argv);

  // Timing-only SELECT: never reads P&L, outcome, or resolution columns.
  // Excludes limit-timeout escalations (client_order_id LIKE '%M') inside buildLiveLag() so counts.excluded_escalation_m is reported.
  const sql = `
    SELECT
      o.id AS order_id,
      o.setup_id,
      o.client_order_id,
      a.setup_type,
      (ABS(EXTRACT(EPOCH FROM (a.created_at - a.fired_at))) < 0.01) AS is_now_stamped,
      EXTRACT(EPOCH FROM (o.submitted_at - a.fired_at))::float AS lag_s
    FROM order_placements o
    JOIN active_setups a ON a.id = o.setup_id
    WHERE o.purpose = 'ENTRY'
      AND (o.order_type = 'MARKET' OR o.client_order_id LIKE 'E%C')   -- J131 collared market entries are LIMIT orders marked E<id>C (J133)
      AND o.filled_quantity > 0
      AND o.submitted_at >= $1::timestamp
      AND ($2::timestamp IS NULL OR o.submitted_at < $2::timestamp)
    ORDER BY o.submitted_at, o.id
  `;

  const { rows } = await query(sql, [args.from, args.asOf]);

  const out = buildLiveLag(rows, {
    startDate: args.from,
    asOf: args.asOf,
    minFamilyN: args.minN,
    maxLagSeconds: MAX_LAG_SECONDS,
  });

  fs.mkdirSync(path.dirname(args.out), { recursive: true });
  fs.writeFileSync(args.out + '.tmp', JSON.stringify(out, null, 2));
  fs.renameSync(args.out + '.tmp', args.out);
  console.log(JSON.stringify(out, null, 2));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().then(() => process.exit(0)).catch((err) => {
    console.error(err);
    process.exit(1);
  });
}
