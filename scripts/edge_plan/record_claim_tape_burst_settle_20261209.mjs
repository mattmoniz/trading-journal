// 2026-12-09: the burst on the 500-volume tape (register row 423, prereg docs/TAPE_BURST_PREREG_20261209.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'tape_burst_settle_20261209', sourceFile: 'scripts/edge_plan/tape_burst_settle.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 423, the user 2026-12-09): standout burst, wait until the bar pace is back to normal, then 20 bars of at-ask minus at-bid volume and VWAP anchored there; trade the delta side to the close; three tests (delta side, with VWAP agreement, delta against price), Holm 0.05, one pass 2016-10..2025-05-16; a pass = a paper log only.',
  unblockCondition: res ? res.next : 'Hydrogen J280 builds and runs tape_burst_settle.py; Claude audits.' });
console.log('claim recorded'); process.exit(0);
