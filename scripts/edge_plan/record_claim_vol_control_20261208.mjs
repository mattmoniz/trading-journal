// 2026-12-08: forced-trader Idea A, volatility-control selling (register row 400, prereg docs/VOL_CONTROL_PREREG_20261208.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-08', slug: 'vol_control_selling_20261208', sourceFile: 'scripts/edge_plan/vol_control_selling.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 400): do volatility-control funds forced to cut after an ES vol jump leave a weaker NQ close? Design 1: short NQ 15:00-16:00 on the 3 sessions after a top-5 pct ES vol-jump day vs other days; design 2: forced cut size vs the NQ 15:50-15:59 return over the next 3 sessions, all days. NQ 2016-10..2025-05-16, Holm over 2.',
  unblockCondition: res ? res.next : 'Run scripts/edge_plan/vol_control_selling.py run.' });
console.log('claim recorded'); process.exit(0);
