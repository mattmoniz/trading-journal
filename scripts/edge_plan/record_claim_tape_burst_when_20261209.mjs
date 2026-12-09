// 2026-12-09: the burst on the 500-volume tape (register row 420, prereg docs/TAPE_BURST_PREREG_20261209.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'tape_burst_when_20261209', sourceFile: 'scripts/edge_plan/tape_burst_when.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 420, the user 2026-12-09): the 500-volume burst by time of day (does it hold to the close, four windows) and by relative volume (high against low days, 20 bars and the close); six tests, Holm 0.05, one pass 2016-10..2025-05-16; a pass = a paper log only.',
  unblockCondition: res ? res.next : 'Hydrogen J275 builds and runs tape_burst_when.py; Claude audits.' });
console.log('claim recorded'); process.exit(0);
