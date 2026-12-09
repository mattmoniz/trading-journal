// 2026-12-09: register row 425, TICK bracket and TICK reward (prereg docs/TICK_BRACKET_REWARD_PREREG_20261209.md). Registered at start; reads rewrite it.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'tick_bracket_reward_20261209', sourceFile: 'scripts/edge_plan/tick_bracket_reward.py',
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 425): on 2016-10..2020-12 cash, T1 a TICK-triggered bracket vs a count-matched NQ-own bracket, T2 a rolling price-per-TICK residual followed for 30 min; Holm over 2; a pass = forward paper log only.',
  unblockCondition: res ? res.next : 'Sonnet builds tick_bracket_reward.py to the frozen prereg; one look; Claude audits.' });
console.log('claim recorded'); process.exit(0);
