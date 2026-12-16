// Claim at registration (co-023), 2026-12-13: register row 507 forward paper log. No outcome read.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'weekly_vol_reset_forward_20261213', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-13', sourceFile: 'scripts/edge_plan/weekly_vol_reset_forward.py',
  unblockCondition: 'Nightly: scripts/edge_plan/weekly_vol_reset_forward.py log (blind counts, public/forward_shadow_counts.json key weeklyVolResetPaper). The ONE read (40 NQ paper trades or 2029-03-31; NEGATIVE under -50 USD a trade) is a separate command: weekly_vol_reset_forward.py read.',
  claimText: 'RUNNING forward paper log from 2026-12-14 (register row 507; frozen section 12 of docs/WEEKLY_VOL_RESET_PREREG_20261213.md), no outcome read. The row 494 trade rule on NQ: the weekly bank volatility-target index reset, one MNQ with the dose side, 15:50 to 16:00 ET on the last session of each week, only resets of at least typical size, 3 USD a round trip. UNARMED until about 2027-06 (dose warm-up cannot read the sealed window). Blind counts only; no order.' });
console.log('claim recorded'); process.exit(0);
