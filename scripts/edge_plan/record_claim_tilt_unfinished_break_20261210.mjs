// 2026-12-10: register row 436, 4h-model size tilt + break-and-run through an unfinished high (prereg docs/MODEL_TILT_AND_UNFINISHED_BREAK_PREREG_20261210.md). Registered at start; the run rewrites it.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-10', slug: 'model_tilt_unfinished_break_20261210', sourceFile: 'scripts/edge_plan/tilt_unfinished_break.py',
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 436): on the research replays of break and run and strong open, (1) do trades the 4-hour sequence model agrees with (fold-year out of sample, 2017-2020) do better than those it disagrees with (a size tilt, no trade lost); (2) do break-and-run longs through an unfinished range high (bid and ask both traded at the high, 500V footprint) do better than through a finished one (2016-10..2020-12)? Holm 0.10 over 2, day-block bootstrap.',
  unblockCondition: res ? res.next : 'Gemini builds tilt_unfinished_break.py (selftest + outcome-free dry with power), Claude audits, addendum, one explore look.' });
console.log('claim recorded'); process.exit(0);
