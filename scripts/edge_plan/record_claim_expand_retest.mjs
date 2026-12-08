// Row 386 REGISTRATION (2026-12-07): docs/EXPAND_RETEST_PREREG_20261207.md.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'unchecked', status: 'PROVISIONAL', sourceDate: '2026-12-07', slug: 'expand_retest_20261207', sourceFile: 'scripts/edge_plan/expand_retest.py',
  claimText: "REGISTERED 2026-12-07, NOT RUN (row 386; the user: 'The expand gauge is interesting ... combine it with vwap mean reversion ... wait for a break and retest'): on NQ 2017-01..2025-05 with the phone's Expand gauge rebuilt by the live function, T1 break and run entered on a retest of the broken edge against its market entry (dollars a day), T2 break and run at HIGH on an active base against the rest, T3 the 26 saved cash fade books at quiet / normal against elevated / high. Two-sided, Holm 0.10.",
  unblockCondition: 'Run scripts/edge_plan/expand_retest.py run (one look).' });
console.log('claim recorded'); process.exit(0);
