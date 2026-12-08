// Row 390 RESULT (registration claim recorded 2026-12-08 07:21, replaced by this) (2026-12-08): docs/LONG_BREAKS_PROFILE_PREREG_20261208.md.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'unchecked', status: 'PROVISIONAL', sourceDate: '2026-12-08', slug: 'long_breaks_profile_20261208', sourceFile: 'scripts/edge_plan/long_breaks_profile.py',
  claimText: "DESCRIBED (row 390, look 1055, NQ 2016-10..2025-05, 0 counted tests; the user's question): break and run's 2,217 LONG breaks earn +33.76 dollars a trade; the top tenth makes 3.05x the side's profit. Both halves agree on: broken high in the lowest third against the prior close -6.48 vs +48.64 / +59.11; after an up day +48.19 vs +15.77; trade-date delta top third +60.85 vs bottom -3.21; wide range +45.12 vs narrow +20.15; Expand top bucket +17.35 vs middle three +48.48. Relative volume, dealer gamma, prior five days, which range: no pattern. About 45 groups: leads only.",
  unblockCondition: "Only on the user's go: ONE registered look at 2011-2016 long breaks by the broken high against the prior close." });
console.log('claim recorded'); process.exit(0);
