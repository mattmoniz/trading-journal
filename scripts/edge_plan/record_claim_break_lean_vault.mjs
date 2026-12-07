// Register row 375 (docs/BREAK_LEAN_VAULT_PREREG_20261207.md), 2026-12-07: the 'with the break' lean of rows 366 / 83 / 369 on the 2010-2016 vault, ONE look (user go 15:12 "Do the look").
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-07', slug: 'break_lean_vault_20261207', sourceFile: 'scripts/edge_plan/break_lean_vault.py',
  claimText: "REGISTERED 2026-12-07 17:00, NOT RUN. One counted test on 2010-03-11..2016-09-08 (NQ): the pooled 'with the break' trade (the same entry as the fade of a tested edge, taken the other way; 0.15 ADR20 first passage each way) of row 366 (4th test on, +$19.85 on 1,207 in 2016-25), row 83 (after the other edge held, +$24.94 on 868) and row 369 (far side beside a single print, +$21.04 on 1,484); one entry bar and side once. HELD = mean > 0, p <= 0.05, both halves > 0.",
  unblockCondition: 'Run the check stage (reproduce the three saved 2016-25 sets), an outside review, then the one vault look on the user\'s go (given 15:12).' });
console.log('claim recorded'); process.exit(0);
