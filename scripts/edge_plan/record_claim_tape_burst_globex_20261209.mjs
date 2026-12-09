// 2026-12-09: the burst on the 500-volume tape (register row 421, prereg docs/TAPE_BURST_PREREG_20261209.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'tape_burst_globex_20261209', sourceFile: 'scripts/edge_plan/tape_burst_globex.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 421, the user 2026-12-09): the 500-volume burst overnight (20:00-09:00): at yesterday cash high / low, by overnight window to 09:30, by relative volume, and the sharpest half; nine tests, Holm 0.05, one pass 2016-10..2025-05-16; a pass = a paper log only.',
  unblockCondition: res ? res.next : 'Hydrogen J276 builds and runs tape_burst_globex.py; Claude audits.' });
console.log('claim recorded'); process.exit(0);
