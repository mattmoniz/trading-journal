// Claim registering the falling-knife gate at its start (co-023), 2026-12-04: prereg frozen, outcome-blind counts only.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'falling_knife_20261204', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceFile: 'scripts/edge_plan/falling_knife.py', sourceDate: '2026-12-04',
  claimText: 'REGISTERED AT ITS START, NO RESULT (register row 282, docs/FALLING_KNIFE_PREREG_20261204.md). Skip a fire when the last complete 15-minute move ran AGAINST it at or above the 90th percentile of the prior 20 sessions (same session part). Outcome-blind counts on the B0 context 2026-07-09..12-03: RTH 1,132 of 7,902 fires flagged, Globex 321 of 2,375. ONE history look (T1 RTH, T2 Globex, timing placebo, Holm 0.10), then a forward read from 2026-12-07 at 150 flagged fires per part.',
  unblockCondition: 'History: run scripts/edge_plan/falling_knife.py run (logs one look). Forward: 150 flagged fires on >= 15 days per part from 2026-12-07 (scratch/edge_plan/falling_knife/forward_counts.json), or 2027-06-01.' });
console.log('claim recorded'); process.exit(0);
