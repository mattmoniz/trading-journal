// Claims at registration (co-023), 2026-12-04: drop anticipation registered; the fires-based falling knife withdrawn before any look.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'drop_anticipation_20261204', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceFile: 'scripts/edge_plan/drop_anticipation.py', sourceDate: '2026-12-04',
  claimText: 'REGISTERED AT ITS START, NO RESULT (register row 283, docs/DROP_ANTICIPATION_PREREG_20261204.md). At the T5A forecast events (NQ, ES replication; explore 2019-12-16..2025-05-16): do a high size forecast (V1), a clock-adjusted volume surge (V2) or a fast 15-min drop (V3, the falling knife) anticipate more -0.25 ADR20 drops than +0.25 rallies in the next 120 min? 6 counted tests, Holm 0.10, floor +0.05. Outcome-blind counts: NQ RTH 33,824 / Globex 23,384 events.',
  unblockCondition: 'Run scripts/edge_plan/drop_anticipation.py run (logs one EXPLORE look). LEAD -> sealed year once on the user go.' });
await recordClaim({ slug: 'falling_knife_20261204', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceFile: 'scripts/edge_plan/falling_knife.py', sourceDate: '2026-12-04',
  claimText: 'WITHDRAWN BEFORE ANY LOOK (register row 282). The user: do not run it off the level fades. No look logged, no outcome read; the idea moved to the market as V3 of drop_anticipation_20261204 (row 283).',
  unblockCondition: 'None (withdrawn); see drop_anticipation_20261204.' });
console.log('claims recorded'); process.exit(0);
