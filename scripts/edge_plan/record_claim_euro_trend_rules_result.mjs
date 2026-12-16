// Result claim, 2026-12-14: register row 518, ledger look 1418.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'euro_trend_rules_20261214', rigorStatus: 'checked', status: 'REJECTED', sourceDate: '2026-12-14', sourceFile: 'scripts/edge_plan/euro_trend_rules.py',
  unblockCondition: 'None. Parked.',
  claimText: 'NOT SHOWN (look 1418, 6E 2016-10-07..2025-05-16, 2,114 sessions, one full-size 6E after 17.30). Noise band -18.44 dollars a session (t -4.99; about -2.9 before cost), ATR band -0.80 (t -0.22, halves +4.25/-5.67). Uncorrelated with the NQ seats (0.02-0.08) but losing. Closes the prop-list markets with bars on disk for the two published day-trend rules.' });
console.log('claim recorded'); process.exit(0);
