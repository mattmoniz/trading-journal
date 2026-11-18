// Every-fire tick simulation + hierarchical EB shrinkage leaderboard summary for Learning Monitor (cv-110).
// Reads scratch/fire_sim/leaderboard.json + scratch/fire_sim/live_gap.json (built nightly, non-fatal).
// Display / telemetry only: places NO orders, changes NO stops/sizing/roster. Blind streams show counts only.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const LB_PATH = path.join(ROOT, 'scratch', 'fire_sim', 'leaderboard.json');
const GAP_PATH = path.join(ROOT, 'scratch', 'fire_sim', 'live_gap.json');

export async function fireSimSummary() {
  if (!fs.existsSync(LB_PATH)) {
    return { state: 'NO_DATA', generatedAt: new Date().toISOString() };
  }
  const lb = JSON.parse(fs.readFileSync(LB_PATH, 'utf8'));
  const gap = fs.existsSync(GAP_PATH) ? JSON.parse(fs.readFileSync(GAP_PATH, 'utf8')) : null;
  const all = lb.all || {};
  const setups = all.setups || [];
  const levels = all.levels || [];

  const familyTree = (all.families || []).map((f) => {
    const fSetups = setups.filter((s) => s.bet_class === f.bet_class);
    const fLevels = levels.filter((l) => l.bet_class === f.bet_class).slice(0, 6);
    const top = fSetups.slice(0, 5);
    const bottom = fSetups.length > 5 ? fSetups.slice(Math.max(5, fSetups.length - 5)).reverse() : [];
    return {
      bet_class: f.bet_class,
      n: f.n,
      days: f.days,
      raw_mean: f.raw_mean,
      raw_day_block_ci: f.raw_day_block_ci ?? null,
      shrunk_mean: f.shrunk_mean,
      ci80: f.ci80,
      levels: fLevels.map((l) => ({ base_level: l.base_level, n: l.n, shrunk_mean: l.shrunk_mean })),
      top: top.map((s) => ({
        setup_type: s.setup_type,
        base_level: s.base_level,
        n: s.n,
        raw_mean: s.raw_mean,
        shrunk_mean: s.shrunk_mean,
        ci80: s.ci80,
        pooled_gap: s.pooled_gap ?? null,
        friction_adj_mean: s.friction_adj_mean ?? null,
      })),
      bottom: bottom.map((s) => ({
        setup_type: s.setup_type,
        base_level: s.base_level,
        n: s.n,
        raw_mean: s.raw_mean,
        shrunk_mean: s.shrunk_mean,
        ci80: s.ci80,
        pooled_gap: s.pooled_gap ?? null,
        friction_adj_mean: s.friction_adj_mean ?? null,
      })),
    };
  });

  return {
    state: 'OK',
    generatedAt: lb.generatedAt || new Date().toISOString(),
    counts: lb.counts || {},
    tau2: all.tau2 || {},
    grandMean: all.grand_mean ?? null,
    familyNote: all.family_shrinkage_note ?? (all.tau2?.family === 0
      ? 'Families are statistically indistinguishable (tau2 = 0), so setups shrink toward their level, then the grand mean.'
      : null),
    simModelNote: 'Simulated with each fire\'s own stop / target / expiry; breakeven moves, trails and timed exits are NOT modeled.',
    familyTree,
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
      'Simulated with each fire\'s own stop / target / expiry; breakeven moves, trails and timed exits are NOT modeled (REALISTIC: 15s delay, 1-tick slip, 1-tick through; MNQ $2/pt, $2 RT; RTH capped at 16:00 ET, Globex at 17:00 ET).',
      'Shrinkage: 3-level normal-normal EB (bet_class -> base_level -> setup_type). Non-simulable timed/placeholder exits are excluded from all statistics; blind SIM_FORWARD_TEST forward fires show counts only.',
    ],
  };
}
