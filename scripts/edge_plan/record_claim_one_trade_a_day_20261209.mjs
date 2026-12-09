// 2026-12-09: register row 426, one planned trade a day from the daily lean (prereg docs/ONE_TRADE_A_DAY_PREREG_20261209.md). Registered at start; reads rewrite it.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'one_trade_a_day_20261209', sourceFile: 'scripts/edge_plan/one_trade_a_day.py',
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 426): NQ, side = prior-night daily lean, entry 10:00, stop 0.35 ADR20, exit 15:55, 1 MNQ; one look 2020-01..2025-05 with a coin-flip placebo; then a visible forward paper log, verdict at 250 days.',
  unblockCondition: res ? res.next : 'Sonnet builds one_trade_a_day.py; one history look; forward log from the next session.' });
console.log('claim recorded'); process.exit(0);
