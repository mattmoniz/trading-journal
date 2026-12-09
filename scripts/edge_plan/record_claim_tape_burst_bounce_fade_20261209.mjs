// 2026-12-09: the burst on the 500-volume tape (register row 419, prereg docs/TAPE_BURST_PREREG_20261209.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'tape_burst_bounce_fade_20261209', sourceFile: 'scripts/edge_plan/tape_burst_levels_confirm.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 419): fade the bounce burst at a level (the opposite-sign reading of row 418, 200 events, t about -2.4 on 2016-2020), frozen; one look at 2021-01..2025-05-16; one-sided, both parts, placebo, hurdle 0.012 ADR20.',
  unblockCondition: res ? res.next : 'tape_burst_levels_confirm.py --go (one look).' });
console.log('claim recorded'); process.exit(0);
