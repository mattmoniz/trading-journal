// Row 380 RESULT (look 1042, 2026-12-07 18:39 ET): docs/AFTERNOON_CARRY_VAULT_PREREG_20261207.md sections 9-10.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'checked', status: 'NOT_SHOWN', sourceDate: '2026-12-07', slug: 'afternoon_carry_switch_20261207', sourceFile: 'scripts/edge_plan/afternoon_carry_switch.py',
  sampleSize: 1124, evPerTrade: -19.68,
  claimText: "RUN 2026-12-07 (look 1042): the afternoon carry-on rule (row 379) traded only while its previous 40 trades are net positive, NQ 2010-04..2025-05, 1,164 saved trades: ON +$36 a trade (739), OFF +$56 (385), gap -$20 (p 0.66 against 5,000 re-orderings); 20 trades -$52, 80 trades -$7; always-on +$43. NOT SHOWN ON THIS RULE (a weak null on one rule). The profit is a few very large afternoons: the best 58 of 1,164 trades made more than the 15-year total.",
  unblockCondition: "The user's go for the many-rules ranking test of the rotating-edge idea (new registration)." });
console.log('claim recorded'); process.exit(0);
