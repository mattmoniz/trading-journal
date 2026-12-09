// 2026-12-09: the burst on the 500-volume tape (register row 415, prereg docs/TAPE_BURST_PREREG_20261209.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'tape_burst_20261209', sourceFile: 'scripts/edge_plan/tape_burst.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 415, the user 2026-12-09 from their 500-volume chart): a burst = 3 fast bars with lopsided uptick / downtick volume; four tests on 2016-10..2020-12 cash hours: initiation bursts continue, capitulation bursts reverse, buying after the burst carries the grind, TRIN confirming helps. Holm 0.05 over four, both parts, placebo, hurdle 0.02 ADR20. A pass = a lead, then one look at 2021-2025.',
  unblockCondition: res ? res.next : 'tape_burst.py run (search half), then confirm --go only for a test that passed.' });
console.log('claim recorded'); process.exit(0);
