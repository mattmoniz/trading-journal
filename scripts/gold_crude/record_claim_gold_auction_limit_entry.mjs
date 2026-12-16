// Claim at registration (co-023), 2026-12-14: register row 516 (docs/GOLD_AUCTION_LIMIT_ENTRY_PREREG_20261214.md). No fill simulated yet.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'gold_auction_limit_entry_20261214', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-14', sourceFile: 'scripts/gold_crude/gold_auction_limit_entry.py',
  unblockCondition: 'Build + self-test, freeze, ONE EXPLORE look on gold ticks 2019-01-01..2025-05-16 (row 513 years); result into prereg, register row 516, this claim, tracker.',
  claimText: 'REGISTERED, NOT RUN (register row 516). Execution study for row 514 (gold falls in the 5 minutes before the 10:30 London auction; about break-even after a market round trip): does a SELL LIMIT resting at the ask at 10:25 London (filled only on a trade through it by 10:28, exit at the 10:30 ask, 1.60 commission per MGC) make it pay once adverse selection is counted? Bar: per-fill mean > 0 (p <= 0.10), beyond the same arm at 12:25->12:30 London, both halves > 0, fill rate >= 20%. Years already read; does not re-prove the step.' });
console.log('claim recorded'); process.exit(0);
