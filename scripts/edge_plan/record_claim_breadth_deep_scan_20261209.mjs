// 2026-12-09: breadth deep scan (register row 407, prereg docs/BREADTH_DEEP_SCAN_PREREG_20261209.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: (res && res.slug) || 'breadth_deep_scan_20261209', sourceFile: 'scripts/edge_plan/breadth_scan.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 407): every breadth reading (TICK-NQ / TICK-NYSE / TRIN-NQ / TRIN-NYSE / NISS-NQ / NISS-NASDAQ, features v3) against NQ direction, move size and one-wayness over 5 min to next day, slope after removing NQ own state; searched on 2016-10-03..2020-12-31 only, K <= 8 cells frozen mechanically, ONE confirmation look on 2021-01-01..2025-05-16, Holm 0.05.',
  unblockCondition: res ? res.next : 'breadth_scan.py discover, freeze candidates, Hydrogen review, confirm --dry, confirm --user-go.' });
console.log('claim recorded'); process.exit(0);
