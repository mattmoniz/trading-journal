// 2026-12-09: breadth question 6 (register row 405, prereg docs/BREADTH_Q6_MODEL_ABLATION_PREREG_20261209.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'breadth_q6_model_ablation_20261209', sourceFile: 'scripts/edge_plan/breadth_features.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 405): Nasdaq breadth (TICK-NQ / TICK-NYSE / TRIN-NQ / NISS-NQ readings, 2016-10..2025-05-16) added as ONE group to the v3 NQ market-state model (no_htf) on cash-session events; E1 hour-cell IC gain vs BASE and vs a different-session PLACEBO, E2 T5A move-size gain; Holm over 2; power stated before the run.',
  unblockCondition: res ? res.next : 'Hydrogen J270 critique, power check (scripts/edge_plan/breadth_q6.py power), freeze, then run.' });
console.log('claim recorded'); process.exit(0);
