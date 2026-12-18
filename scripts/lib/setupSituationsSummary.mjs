// Setup situations scorecard (J108 Part C) for the Models card (user 2026-11-26: "Can we assess or model the best setups and
// situations when setups fire?"). Reads reports/setup_priority_conflicts_latest.json (weekly, scripts/run_weekly_backtests.sh),
// falling back to the 2026-11-26 study file. Blind forward-test fires are already dropped upstream (tournament.compute_blind_mask).
// Compact rows only (N >= 20); tolerates the file being absent (cv-112).
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const FILES = ['reports/setup_priority_conflicts_latest.json', 'reports/setup_priority_conflicts_2026-11-26.json'];
const MIN_N = 20;

const r2 = (v) => (v == null || !Number.isFinite(Number(v)) ? null : Math.round(Number(v) * 100) / 100);
function verdict(row) {
  // consistent = the per-trade CI80 excludes 0 AND all three time-thirds with trades have the same sign
  const ci = Array.isArray(row.ci80_mean) ? row.ci80_mean : null;
  if (ci && ci[0] > 0 && row.thirds_same_sign) return 'CONSISTENT_GAIN';
  if (ci && ci[1] < 0 && row.thirds_same_sign) return 'CONSISTENT_LOSS';
  return 'MIXED';
}
function compact(row, extra = {}) {
  return {
    ...extra,
    n: row.n, days: row.days, net: r2(row.net), perTrade: r2(row.dollars_per_trade), winPct: r2(row.win_pct),
    // 2026-12-17 card audit: filled trades only (fires whose order never filled are $0 and not a trade); absent in pre-12-17 reports (the page falls back)
    nFilled: row.n_filled ?? null, perFilled: r2(row.dollars_per_filled), winFilled: r2(row.win_pct_filled),
    avgWin: r2(row.avg_win), avgLoss: r2(row.avg_loss), payoff: r2(row.payoff_ratio), worst: r2(row.worst_trade),
    p95Loss: r2(row.p95_loss), propRisk: !!row.prop_risk_flag_gt400, maxDD: r2(row.max_drawdown), holdMin: r2(row.avg_hold_min),
    perMin: r2(row.dollars_per_min_held), top5DayShare: r2(row.top5_abs_day_share), ci80: row.ci80_mean || null, verdict: verdict(row),
  };
}

export function setupSituationsSummary() {
  let src = null;
  let raw = null;
  for (const f of FILES) {
    try { raw = JSON.parse(fs.readFileSync(path.join(ROOT, f), 'utf8')); src = f; break; } catch { /* try next */ }
  }
  if (!raw) return { state: 'NO_DATA' };
  const c = raw.part_c_scorecard_by_situation || {};
  const units = (c.unit_dir_scorecard || []).filter((r) => r.n >= MIN_N).map((r) => compact(r, { unit: r.unit_dir }));
  const cells = (c.unit_situation_cells || []).filter((r) => r.n >= MIN_N).map((r) => compact(r, { unit: r.unit_dir, dim: r.dim, value: String(r.value) }));
  const setups = (c.setup_scorecard || []).filter((r) => r.n >= MIN_N).map((r) => compact(r, { setup: r.setup_type, sess: r.sess }));
  // 2026-12-17: both sessions together, for the card's 'All' toggle (each session row stays as above); absent in pre-12-17 reports
  const setupsAll = (c.setup_scorecard_all || []).filter((r) => r.n >= MIN_N).map((r) => compact(r, { setup: r.setup_type, sess: 'ALL' }));
  const unitsAll = (c.unit_dir_scorecard_all || []).filter((r) => r.n >= MIN_N).map((r) => compact(r, { unit: r.unit_dir }));
  return {
    state: 'OK',
    source: src,
    generatedAt: raw.generated_at || null,
    window: raw.window || null,
    thirds: c.thirds_windows || null,
    minN: MIN_N,
    units, cells, setups, setupsAll, unitsAll,
    note: 'Realistic fills (fire_sim LIVE), 1 MNQ, $2 round trip; every fire counted (not only what the model took); trades, $/trade and win % count filled orders only (a fire whose order never filled is $0); All = both sessions together; blind forward-test fires hidden. Steady gain = the per-trade 80% range is above $0 and all three time-thirds made money. 1-in-20 loss = only 1 losing trade in 20 lost more than this (a size, not a chance).',
  };
}

if (process.argv[1] && process.argv[1].endsWith('setupSituationsSummary.mjs')) {
  const s = setupSituationsSummary();
  console.log(JSON.stringify({ state: s.state, source: s.source, units: s.units?.length, cells: s.cells?.length, setups: s.setups?.length, bytes: JSON.stringify(s).length }));
}
