// Row 379 RESULT (look 1041, 2026-12-07 18:08 ET): docs/AFTERNOON_CARRY_VAULT_PREREG_20261207.md section 8.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'checked', status: 'NOT_SHOWN', sourceDate: '2026-12-07', slug: 'afternoon_carry_20261207', sourceFile: 'scripts/edge_plan/afternoon_carry_vault.py',
  sampleSize: 487, evPerTrade: -5.69,
  claimText: "RUN 2026-12-07 (look 1041, the 2010-2016 vault, one look, the user's go): NOT SHOWN. On days whose |09:30 open to 13:29 close| is in the top third of the prior 250 sessions, trading that direction 13:30 to 15:55 made -0.004 of ADR20 after cost on 487 trades (90% -0.034 to +0.024, one-sided p 0.60, halves +0.003 / -0.011, 2 of 7 years positive), against +0.052 on the 677 trades of 2016-2025 it was found on. Every day rebuilt a second way, exact. Parked as 2016-2025 only; not a powered null (finds 0.049).",
  unblockCondition: "Only the user's go for the held-back year (about 90 trades; a clear pass about 1 in 3 at best), not recommended." });
console.log('claim recorded'); process.exit(0);
