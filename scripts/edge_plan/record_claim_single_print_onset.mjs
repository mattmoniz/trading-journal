// Claim at registration (co-023), 2026-12-07: register row 373 (plan docs/SINGLE_PRINT_ONSET_PREREG_20261207.md). Describe only; not run on real prices.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-07', slug: 'single_print_onset_20261207', sourceFile: 'scripts/edge_plan/single_print_onset.py',
  claimText: 'REGISTERED 2026-12-07 15:07, NOT RUN on real prices (register row 373; describe only, 0 counted tests; family single_print_20261207; NQ all hours 2016-09-09..2025-05-16). Once it has started: a LEAVE = a one-minute close at or beyond the last 240 minutes\' range by 0.05 of ADR20 (fresh, 60 minutes since the last); STAYED OUT = no trade back to the old edge in the next 60 minutes. Yardstick on 20 random walks: stayed out 19.7 in 100 whatever the pullback or the range; the with-the-leave trade -7 dollars after costs.',
  unblockCondition: 'The describe-only run. A stayed-out rate clearly above the walks\' with a trade figure clear of -7 becomes one registered test on days it was not found on.' });
console.log('claim recorded'); process.exit(0);
