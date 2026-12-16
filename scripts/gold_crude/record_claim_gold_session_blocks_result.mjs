// Result claim, 2026-12-13: register row 499 (docs/GOLD_SESSION_BLOCKS_PREREG_20261213.md section 6), look 1384.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'gold_session_blocks_20261213', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-13', sourceFile: 'scripts/gold_crude/gold_session_blocks.py', sampleSize: 2006,
  unblockCondition: 'Parked. Reopen only on forward gold bars or, on the user go, the held-back months 2025-05-17 onward; 2019..2025-05-16 is barred by the gold study plan.',
  claimText: 'NOT SHOWN (register row 499, look 1384, gold discovery years 2011-03..2018-12, about 2,000 days a block, not re-derived). Gold signed drift by time-of-day block: Asia 18:02 to 03:00 New York plus 0.0058 ADR20 (t 0.9; plus 1.48 USD a day on one micro before costs, minus 2.12 after); Europe 03:00 to 08:20 minus 0.0128 (t minus 2.0, Holm 0.25, all in 2011-14); pit minus 0.0060; after the pit plus 0.0014; between the London auctions minus 0.0085 (t minus 1.0). No block passes Holm 0.10 or agrees across halves at a tradable size.' });
console.log('claim recorded'); process.exit(0);
