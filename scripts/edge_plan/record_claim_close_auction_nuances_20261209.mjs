// 2026-12-09: closing-auction nuances (register row 410, prereg docs/CLOSE_AUCTION_NUANCES_PREREG_20261209.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'close_auction_nuances_20261209', sourceFile: 'scripts/edge_plan/close_auction_nuances.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 410): N1 the 15:50-minute continuation on ES, N2 on the Russell, N3 whether the NYSE TICK jolt size at 15:50 says when NQ own 15:50 move is information. Discovery 2016-10..2020-12, mechanical freeze, ONE confirmation look on 2021-01-01..2025-05-16, Holm 0.05.',
  unblockCondition: res ? res.next : 'close_auction_nuances.py discover, freeze, confirm --dry, confirm --go.' });
console.log('claim recorded'); process.exit(0);
