// Row 389 REGISTRATION (2026-12-08): docs/ROTATION_DELTA_WATCH_PREREG_20261208.md.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'unchecked', status: 'PROVISIONAL', sourceDate: '2026-12-08', slug: 'rotation_delta_watch_20261208', sourceFile: 'scripts/edge_plan/rotation_delta_forward.py',
  claimText: "RUNNING from 2026-12-08 (row 389; the user: 'wire it in where successful'): a paper watch log tagging break and run's breaks with row 388's delta readings (overnight-range shorts by rotation delta, longs by trade-date delta; thirds against the 40 same-kind breaks before). No orders; not evidence; no result yet.",
  unblockCondition: 'Six-week check 2027-01-19 (counts and tag mix); dollars by tag after break and run\'s read 2027-01-18.' });
console.log('claim recorded'); process.exit(0);
