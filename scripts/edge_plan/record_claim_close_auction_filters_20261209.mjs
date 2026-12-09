// 2026-12-09: closing-minute filters + the hold (register row 411, prereg docs/CLOSE_AUCTION_FILTERS_PREREG_20261209.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'close_auction_filters_20261209', sourceFile: 'scripts/edge_plan/close_auction_filters.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 411): which days to take the closing-auction minute (row 409) and whether to hold past the close. F1 heavy NQ volume in the 15:50 bar, F2 the NYSE TICK jolt agrees in sign, F3 the 15:50 move is with the day (each an interaction with NQ own 15:50 z, one-sided), F4 the reading against the 15:59 close to 16:14 close move (two-sided). Discovery 2016-10..2020-12, mechanical freeze (t >= 2.0, both parts), ONE confirmation look on 2021-01-01..2025-05-16, Holm 0.05, placebo.',
  unblockCondition: res ? res.next : 'close_auction_filters.py discover, freeze, confirm --dry, confirm --go.' });
console.log('claim recorded'); process.exit(0);
