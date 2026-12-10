// 2026-12-09: register row 433, three VWAP ideas tested separately (prereg docs/VWAP_THREE_IDEAS_PREREG_20261209.md). Registered at start; reads rewrite it.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'vwap_three_ideas_20261209', sourceFile: 'scripts/edge_plan/vwap_three_ideas.py',
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 433): NQ minute bars 2011-2020, three VWAP ideas separately: V1 trend-day pullback to VWAP (with the trend), V2 stretch from VWAP beyond its rolling 95th percentile (fade), V3 anchored VWAP touches (week open; prior-session RTH high / low); 1 x 15m ATR symmetric exits, $4; RTH and Globex separate; 6 tests, Holm 0.10.',
  unblockCondition: res ? res.next : 'Build vwap_three_ideas.py on the time-ordered cache; one explore look; each idea enters the tracking tournament (T7-T9) regardless.' });
console.log('claim recorded'); process.exit(0);
