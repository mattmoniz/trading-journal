// 2026-12-08: fence day or base-hit day (register row 399, prereg docs/FENCE_DAY_PREREG_20261208.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-08', slug: 'fence_day_20261208', sourceFile: 'scripts/edge_plan/fence_day.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : "REGISTERED, NOT YET RUN (row 399): does a quick one-sided overnight break (first break by 10:00) make a trend day in the break's direction more often than a slow break (10:00-12:00)? NQ 2016-10..2025-05-16; secondary: break and run no-target vs 4R by break time, and five 10:30 readings (Holm).",
  unblockCondition: res ? res.next : 'Run scripts/edge_plan/fence_day.py run.' });
console.log('claim recorded'); process.exit(0);
