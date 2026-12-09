// 2026-12-09: the kind of day (register row 414, prereg docs/BREADTH_DAY_TYPE_PREREG_20261209.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'breadth_day_type_20261209', sourceFile: 'scripts/edge_plan/breadth_day_type.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 414, the user 2026-12-09 full-day question; Neon J273 test 1): at 10:30 a frozen broad-first-hour score (NYSE TICK on the side of the move, all-Nasdaq advance-decline, TRIN, the Russell, each ranked against its own prior 252 sessions) against the rest of the day: size, follow-through, one-wayness, beyond NQ own first hour and the VIX. One pass 2016-10..2025-05, Holm 0.05 over three, both halves, placebo, a usefulness hurdle (1 percent of the remaining variance; 0.03 ADR20 a trade for follow-through).',
  unblockCondition: res ? res.next : 'breadth_day_type.py build, run (one pass).' });
console.log('claim recorded'); process.exit(0);
