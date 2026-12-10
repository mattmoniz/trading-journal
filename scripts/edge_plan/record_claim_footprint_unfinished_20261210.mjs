// 2026-12-10: register row 435, footprint unfinished auction (prereg docs/FOOTPRINT_UNFINISHED_AUCTION_PREREG_20261210.md). Registered at start; the run rewrites it.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-10', slug: 'footprint_unfinished_auction_20261210', sourceFile: 'scripts/edge_plan/footprint_unfinished.py',
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 435): NQ 500-volume bars from ticks, 2016-10..2020-12 explore. A swing high / low whose extreme price traded on BOTH bid and ask (Sierra Numbers Bars: nonzero bid and ask volume at the high / low, an unfinished auction) against one that did not: is the extreme traded through more often before an equal move the other way? 2 counted tests (RTH, Globex), Holm 0.10, distance-matched, day-block bootstrap.',
  unblockCondition: res ? res.next : 'Gemini builds footprint_unfinished.py (selftest + outcome-free dry counts and power), Claude audits, addendum with the builder calls, then one explore look.' });
console.log('claim recorded'); process.exit(0);
