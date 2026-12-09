// 2026-12-09: the burst on the 500-volume tape (register row 422, prereg docs/TAPE_BURST_PREREG_20261209.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'tape_burst_standout_20261209', sourceFile: 'scripts/edge_plan/tape_burst_standout.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 422, the user 2026-12-09): standout bursts only (speed in the top 1 percent and tick tilt in the top 5 percent of all bars of the previous 5 sessions); cash hours 20 bars and to the close, overnight 20 bars and to 09:30; four tests, Holm 0.05, one pass 2016-10..2025-05-16; a pass = a paper log only.',
  unblockCondition: res ? res.next : 'Hydrogen J277 builds and runs tape_burst_standout.py; Claude audits.' });
console.log('claim recorded'); process.exit(0);
