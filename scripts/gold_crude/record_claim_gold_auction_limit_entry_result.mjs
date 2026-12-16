// Result claim, 2026-12-14: register row 516, ledger look 1416 (docs/GOLD_AUCTION_LIMIT_ENTRY_PREREG_20261214.md section 9).
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'gold_auction_limit_entry_20261214', rigorStatus: 'checked', status: 'REJECTED', sourceDate: '2026-12-14', sourceFile: 'scripts/gold_crude/gold_auction_limit_entry.py',
  unblockCondition: 'None: the resting-order lever for row 514 is tried. Row 514 stays a paper lead measured at today\'s range by its forward log.',
  claimText: 'NOT SHOWN / FAILS (look 1416, GC ticks 2019-01-02..2025-05-16, 1,640 days). A sell limit resting at the 10:25 London ask (filled only on a strictly higher trade by 10:28, exit at the 10:30 ask) makes -1.83 dollars per MGC fill after 1.60 commission (1,258 fills, 77%; halves -0.81/-2.83), WORSE than the market entry (-1.50): adverse selection costs more than the spread saved. The auction step is real at tick level (+1.43 vs the 12:25 control, p 0.0005) but no entry makes it pay at 2019-25 ranges; touch-fill -0.93, one tick above -1.92; every range third negative.' });
console.log('claim recorded'); process.exit(0);
