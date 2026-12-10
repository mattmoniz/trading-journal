// 2026-12-10: register row 437, unfinished-high breaks on 5-minute and 1-hour bars (prereg docs/UNFINISHED_BREAK_TIMEFRAMES_PREREG_20261210.md). Registered at start; the run rewrites it.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-10', slug: 'unfinished_break_timeframes_20261210', sourceFile: 'scripts/edge_plan/unfinished_break_timeframes.py',
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 437): row 436 BRK_UNF (break-and-run longs through an unfinished range high) read on 5-minute and 1-hour clock bars instead of 500-volume bars; the label counts bid / ask at the range-high price inside the bar that made it, before the break. Holm 0.10 over 2, plus a three-scale Holm with row 436.',
  unblockCondition: res ? res.next : 'Gemini builds unfinished_break_timeframes.py (selftest + outcome-free dry with power), Claude audits, addendum, one explore look.' });
console.log('claim recorded'); process.exit(0);
