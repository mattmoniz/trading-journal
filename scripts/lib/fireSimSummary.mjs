// Every-fire tick simulation + hierarchical EB shrinkage leaderboard summary for Learning Monitor (cv-110).
// Reads scratch/fire_sim/leaderboard.json + scratch/fire_sim/live_gap.json (built nightly, non-fatal).
// Display / telemetry only: places NO orders, changes NO stops/sizing/roster. Blind streams show counts only.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const LB_PATH = path.join(ROOT, 'scratch', 'fire_sim', 'leaderboard.json');
const GAP_PATH = path.join(ROOT, 'scratch', 'fire_sim', 'live_gap.json');
const CUM_PNL_PATH = path.join(ROOT, 'scratch', 'fire_sim', 'cum_pnl.json');
const LEVEL_RC_PATH = path.join(ROOT, 'scratch', 'fire_sim', 'level_reportcard.json');

function summarizeBoard(board) {
  if (!board) return null;
  const setups = board.setups || [];
  const levels = board.levels || [];
  const mapSetup = (s) => ({
    family: s.family ?? s.bet_class ?? null,
    setup_type: s.setup_type,
    base_level: s.base_level ?? null,
    n: s.n,
    raw_mean: s.raw_mean,
    shrunk_mean: s.shrunk_mean,
    ci80: s.ci80,
    pooled_gap: s.pooled_gap ?? null,
    friction_adj_mean: s.friction_adj_mean ?? null,
    fast_fill: s.fast_fill ?? null,
    slow_fill: s.slow_fill ?? null,
    approximate: Boolean(s.approximate),
    approximate_reason: s.approximate_reason ?? null,
  });

  const familyTree = (board.families || []).map((f) => {
    const famKey = f.family ?? f.bet_class;
    const fSetups = setups.filter((s) => (s.family ?? s.bet_class) === famKey);
    const fLevels = levels.filter((l) => (l.family ?? l.bet_class) === famKey).slice(0, 6);
    const top = fSetups.slice(0, 5);
    const bottom = fSetups.length > 5 ? fSetups.slice(Math.max(5, fSetups.length - 5)).reverse() : [];
    return {
      family: famKey,
      bet_class: f.bet_class ?? famKey,
      n: f.n,
      days: f.days,
      raw_mean: f.raw_mean,
      raw_day_block_ci: f.raw_day_block_ci ?? null,
      shrunk_mean: f.shrunk_mean,
      post_se: f.post_se ?? null,
      ci80: f.ci80,
      fastFill: f.fast_fill ?? null,
      slowFill: f.slow_fill ?? null,
      approximate: Boolean(f.approximate),
      approximate_reason: f.approximate_reason ?? null,
      parity: f.parity ?? null,
      levels: fLevels.map((l) => ({ base_level: l.base_level, n: l.n, shrunk_mean: l.shrunk_mean, ci80: l.ci80 })),
      top: top.map(mapSetup),
      bottom: bottom.map(mapSetup),
    };
  });

  return {
    hierarchy: board.hierarchy ?? null,
    n_fires: board.n_fires ?? 0,
    n_setups: board.n_setups ?? 0,
    grandMean: board.grand_mean ?? null,
    grandSe: board.grand_se ?? null,
    bands: board.bands ?? null,
    fastFillMean: board.bands?.realistic?.grand_mean ?? null,
    slowFillMean: board.bands?.stress?.grand_mean ?? null,
    tau2: board.tau2 || {},
    familyNote: board.family_shrinkage_note ?? (board.tau2?.family === 0
      ? 'Families are statistically indistinguishable (tau2 = 0); nodes inherit parent SE.'
      : null),
    familyTree,
    top5: setups.slice(0, 5).map(mapSetup),
    bottom5: setups.length > 5 ? setups.slice(Math.max(5, setups.length - 5)).reverse().map(mapSetup) : [],
  };
}

export async function fireSimSummary() {
  if (!fs.existsSync(LB_PATH)) {
    return { state: 'NO_DATA', generatedAt: new Date().toISOString() };
  }
  const lb = JSON.parse(fs.readFileSync(LB_PATH, 'utf8'));
  const gap = fs.existsSync(GAP_PATH) ? JSON.parse(fs.readFileSync(GAP_PATH, 'utf8')) : null;
  let cumPnl = null;
  try {
    if (fs.existsSync(CUM_PNL_PATH)) cumPnl = JSON.parse(fs.readFileSync(CUM_PNL_PATH, 'utf8'));
  } catch (e) {
    cumPnl = null;
  }
  let levelConviction = null;
  try {
    if (fs.existsSync(LEVEL_RC_PATH)) {
      const rc = JSON.parse(fs.readFileSync(LEVEL_RC_PATH, 'utf8'));
      const mapRow = (r) => ({
        family: r.family,
        approximate: Boolean(r.approximate),
        overall: r.overall,
        proximity: r.proximity,
        confluence: r.confluence,
        level_fade_agree: r.level_fade_agree,
      });
      levelConviction = {
        generatedAt: rc.generatedAt || null,
        label: rc.label || 'history: hypotheses only, judged forward',
        window: rc.window || null,
        counts: rc.counts || {},
        pooled: rc.pooled ? mapRow(rc.pooled) : null,
        families: (rc.families || []).map(mapRow),
        hypotheses: (rc.hypotheses || []).slice(0, 3),
      };
    }
  } catch (e) {
    levelConviction = null;
  }
  const allSum = summarizeBoard(lb.all || {});
  const mmSum = summarizeBoard(lb.market_mechanics);
  const levelSum = summarizeBoard(lb.level);
  const structureSum = summarizeBoard(lb.structure);
  const otherSum = summarizeBoard(lb.other);

  return {
    state: 'OK',
    generatedAt: lb.generatedAt || new Date().toISOString(),
    headlineBand: lb.headline_band || 'STRESS (LIVE missing)',
    headlineFallback: lb.headline_fallback ?? null,
    counts: lb.counts || {},
    byKindCounts: lb.by_kind_counts || {},
    approximateFamilies: lb.approximate_families || [],
    otherTypes: lb.other_types || [],
    tau2: allSum.tau2,
    grandMean: allSum.grandMean,
    fastFillMean: allSum.fastFillMean,
    slowFillMean: allSum.slowFillMean,
    familyNote: allSum.familyNote,
    simModelNote: 'Headline band is LIVE (measured family/source p50 submit lag from live_lag.json, 1-tick slip/through); fast fill = REALISTIC (15s, 1-tick), slow fill = STRESS (90s, 3/4-tick). Simulated with each fire\'s own stop / target / expiry; timed-exit market families (POC_ROTATION_JOIN [approximate], IB_LOW_PNR, OVERNIGHT_ORDERFLOW_, AMT_TELL_ 120m, VACUUM_EXP_ 30x500V) use their live stop + time/bar rules; breakeven moves, trails and placeholder-target setups are NOT modeled.',
    familyTree: allSum.familyTree,
    marketMechanics: mmSum,
    level: levelSum,
    structure: structureSum,
    other: otherSum,
    cumPnl,
    levelConviction,
    excludedNonSimulable: lb.excluded_non_simulable || [],
    rthCount: lb.rth?.n_fires ?? 0,
    globexCount: lb.globex?.n_fires ?? 0,
    liveGap: gap ? {
      start: gap.start,
      overall: gap.overall,
      rth: gap.by_session?.RTH ?? null,
      globex: gap.by_session?.GLOBEX ?? null,
      marketLike: gap.by_entry_kind?.['market-like'] ?? null,
      limitLike: gap.by_entry_kind?.['limit-like'] ?? null,
      fillAgreement: gap.fill_agreement ?? null,
    } : null,
    blindStreams: lb.blind_streams || [],
    next: {
      review: 'Watch only; promotion to orders needs a pre-registered rule (co-022).',
      ifConfirmed: 'A setup or base level with positive shrunk 80% lower bound and N>=20 gets a written prospective pre-registration before any live/Sim1 change.',
      ifFailed: 'Stays watch-only; thin setups stay shrunk toward their base level and family prior.',
    },
    notes: [
      'Market-mechanics setups are primary; level and structure setups are secondary context; OTHER types are pending user classification. Headline LIVE band uses measured live submit lag (live_lag.json) with 1-tick slip/through; REALISTIC (fast fill: 15s, 1-tick) and STRESS (slow fill: 90s, 3/4-tick) are shown as secondary columns; MNQ $2/pt, $2 RT; RTH capped at 16:00 ET, Globex at 17:00 ET.',
      'Shrinkage: MARKET_MECHANICS uses kind -> setup_family -> setup_type; LEVEL/STRUCTURE/OTHER use bet_class -> base_level -> setup_type. Posterior variance propagates parent SE (tau2 = 0 inherits parent uncertainty). Blind SIM_FORWARD_TEST forward fires show counts only.',
    ],
  };
}
