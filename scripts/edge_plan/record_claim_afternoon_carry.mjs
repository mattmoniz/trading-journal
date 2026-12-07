// Register row 379 (docs/AFTERNOON_CARRY_VAULT_PREREG_20261207.md), 2026-12-07: the afternoon carry-on, one look at 2010-2016.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-07', slug: 'afternoon_carry_20261207', sourceFile: 'scripts/edge_plan/afternoon_carry_vault.py',
  claimText: "REGISTERED 2026-12-07 18:10, NOT RUN. One counted test on NQ 2010-03-11..2016-09-08 (vault, the user's go 'Yes test it'): on days whose |09:30 open to 13:29 close| is in the top third of the prior 250 sessions, trade that direction from the 13:30 open to the 15:55 open; mean after today's cost above zero, one-sided, p <= 0.05 and both halves positive = HELD.",
  unblockCondition: 'Check stage on 2016-2025, outside review, then the one vault look.' });
console.log('claim recorded'); process.exit(0);
