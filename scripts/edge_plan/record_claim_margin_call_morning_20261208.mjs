// 2026-12-08: forced-trader Idea B (register row 403, prereg docs/MARGIN_CALL_MORNING_PREREG_20261208.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-08', slug: 'margin_call_morning_20261208', sourceFile: 'scripts/edge_plan/margin_call_morning.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 403): after a big down NQ close near the low, does 09:30-10:30 next morning fall more than ordinary days (margin-call selling)? NQ 2016-10..2025-05-16, two designs, Holm over 2.',
  unblockCondition: res ? res.next : 'Run scripts/edge_plan/margin_call_morning.py run.' });
console.log('claim recorded'); process.exit(0);
