// Claim at registration (co-023), 2026-12-13: register row 507 forward paper log. No outcome read.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'month_end_zn_forward_20261213', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-13', sourceFile: 'scripts/edge_plan/month_end_zn_forward.py',
  unblockCondition: 'Nightly: scripts/edge_plan/month_end_zn_forward.py log (blind counts, public/forward_shadow_counts.json key monthEndZnPaper). The ONE read (24 windows or 2028-12-31; NEGATIVE under -15 USD a window per tenth of a ZN) is a separate command: month_end_zn_forward.py read.',
  claimText: 'RUNNING forward paper log from 2026-12-14 (register row 507; frozen section 11 of docs/PUBLISHED_FLOWS_PREREG_20261213.md), no outcome read. The row 492 test M: long ZN from the 15:00 ET mark of the 4th-to-last NYSE session of the month to the mark of the last session, prices through the daily panel only, per tenth of a ZN. WAITING on fresh ZN bars (Sierra stopped writing ZN on 2026-12-03). Blind counts only; no order.' });
console.log('claim recorded'); process.exit(0);
