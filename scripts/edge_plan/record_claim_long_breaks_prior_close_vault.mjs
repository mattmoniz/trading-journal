// Row 391 RESULT (registration claim recorded 2026-12-08 08:05, replaced by this) (2026-12-08): docs/LONG_BREAKS_PRIOR_CLOSE_VAULT_PREREG_20261208.md.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'checked', status: 'CONFIRMED', sourceDate: '2026-12-08', slug: 'long_breaks_prior_close_vault_20261208', sourceFile: 'scripts/edge_plan/long_breaks_prior_close_vault.py',
  claimText: "CONFIRMED (row 391, look 1058, NQ 2010-03-11..2016-09-08; the user's go, an approved exception to row 325's no-gate rule): break and run's LONG breaks whose broken high is at most 0.168 ADR above yesterday's close (cut-off frozen from 2016-2025) earn -24.05 dollars a trade (547) against +66.49 for the rest (1,062): gap +90.54, 90% +54.83..+126.72, one-sided p 0.0005, halves +95.73 / +84.39; both ranges; ES +52.41 (p 0.024). 2016-2025: -6.48 vs +53.87. Independent recount equal. Not checked after 2025-05-16.",
  unblockCondition: "A Sim1 filter only on the user's word (build, harness, flat restart). Forward evidence: row 389 paper tags (place)." });
console.log('claim recorded'); process.exit(0);
