// 2026-12-09: closing-auction minute (register row 409, prereg docs/BREADTH_CLOSE_AUCTION_PREREG_20261209.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'breadth_close_auction_20261209', sourceFile: 'scripts/edge_plan/breadth_close_auction.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 409): does the NYSE TICK jolt in the 15:50 ET closing-imbalance minute (H1), or NQ own 15:50-minute return (H2), say which way NQ / ES (H3) go from the 15:51 open to the 15:59 close? Discovery 2016-10-03..2020-12-31, freeze only pre-specified cells with |t| >= 2.5 and both parts agreeing, ONE confirmation look on 2021-01-01..2025-05-16, Holm 0.05.',
  unblockCondition: res ? res.next : 'breadth_close_auction.py discover, freeze, confirm --dry, confirm --go.' });
console.log('claim recorded'); process.exit(0);
