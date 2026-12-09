// 2026-12-09: the burst on the 500-volume tape (register row 416, prereg docs/TAPE_BURST_PREREG_20261209.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'tape_burst_bar_scale_20261209', sourceFile: 'scripts/edge_plan/tape_burst.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 416, the user 2026-12-09): row 415 bursts scored on the chart scale: the signed move over the next 10 and 20 bars of 500 volume (not 30 minutes); initiation continues, capitulation reverses; Holm 0.05 over four, both parts, placebo, hurdle 0.012 ADR20; search half 2016-10..2020-12.',
  unblockCondition: res ? res.next : 'tape_burst.py runbars.' });
console.log('claim recorded'); process.exit(0);
