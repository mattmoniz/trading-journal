// 2026-12-09: the burst on the 500-volume tape (register row 417, prereg docs/TAPE_BURST_PREREG_20261209.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'tape_burst_four_trades_20261209', sourceFile: 'scripts/edge_plan/tape_burst.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 417, the user 2026-12-09): four trades around the 500-volume burst: hold to the close, hold to 12:00, a buy limit and a sell limit either side at 0.5 / 1 / 2 burst heights, and a retest entry after a run-on; six tests, Holm 0.05, search half 2016-10..2020-12.',
  unblockCondition: res ? res.next : 'tape_burst.py runideas.' });
console.log('claim recorded'); process.exit(0);
