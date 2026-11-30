// Row 226: Statistical Edge Model (spec docs/NQ_TRADING_SPEC.md, Phase 0 audit docs/NQ_STAT_MODEL_PHASE0_AUDIT_20261130.md). Registered at START (co-023): nothing read yet, no look spent. Every call awaited (hr-060).
import { readFileSync, writeFileSync } from 'node:fs';
import { recordClaim } from './record_claim.mjs';
console.log('claim', (await recordClaim({
  slug: 'stat_edge_model_registered_20261130', sourceFile: 'docs/NQ_STAT_MODEL_PHASE0_AUDIT_20261130.md', sourceDate: '2026-11-30', sampleSize: 0, rigorStatus: 'not_checked',
  claimText: 'REGISTERED, NOTHING READ. Statistical Edge Model build started on the user\'s go (2026-11-30, "start the build plan"). Split: discovery + walk-forward ~2016 to 2022-12-13 (never mined); 2022-12-14 to freeze = SEEN second check; blind hold-out = forward sessions after the freeze. ' +
    'Acceptance (spec 4.4): t >= 3, BH-FDR q < 0.10, Romano-Wolf / SPA, PBO < 0.20, OOS >= 50% of IS, lower 95% CI > 0, then the forward hold-out. RTH and Globex judged separately; gate-only sizing, max 1 MNQ; shadow challenger to B0.',
  status: 'PROVISIONAL', unblockCondition: 'Phase 2 edge report (hypothesis log frozen first, one look per run) replaces this with per-hypothesis verdicts',
})).slug ?? 'ok');
const p = 'docs/IMPROVEMENT_REGISTER_20261104.md'; let t = readFileSync(p, 'utf8');
if (!t.includes('| 226 |')) {
  const row = '| 226 | STATISTICAL EDGE MODEL (user 2026-11-30: "build this model that Opus High designed", "start the build plan"; spec `docs/NQ_TRADING_SPEC.md`; Phase 0 audit + plan `docs/NQ_STAT_MODEL_PHASE0_AUDIT_20261130.md`; code `scripts/stat_model/`; claim `stat_edge_model_registered_20261130`) | REGISTERED 2026-11-30, nothing read. Data: Sierra 10y tick history NQ + ES (Z16..Z25) + VX downloading 2026-11-30 | Every decision statistical: which setups exist, when they may fire, how they are traded, and take / skip / shadow at each fire (hierarchical Beta-Binomial buckets, P(edge>0) gate) | Step 0 Opus xhigh design critique; Phase 1a ingest + DST test + overlap check vs price_bars_primary; Phase 2 hypothesis log frozen before the first discovery run | Per hypothesis, not the model: a hypothesis failing spec 4.4 on discovery is PARKED with a next step (co-025); the model is judged vs B0 on the forward hold-out | REGISTERED |\n';
  t = t.replace('Review: when any row', row + '\nReview: when any row'); writeFileSync(p, t);
}
process.exit(0);
