// Claim at registration (co-023), 2026-12-13: register row 507 forward paper log. No outcome read.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'month_end_fx_fix_forward_20261213', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-13', sourceFile: 'scripts/edge_plan/month_end_fx_fix_forward.py',
  unblockCondition: 'Nightly: scripts/edge_plan/month_end_fx_fix_forward.py log (blind counts, public/forward_shadow_counts.json key monthEndEuroPaper). The ONE read (24 monthly paper trades or 2028-12-31; NEGATIVE under -40 USD a trade) is a separate command: month_end_fx_fix_forward.py read.',
  claimText: 'RUNNING forward paper log from 2026-12-14 (register row 507; frozen section 7 of docs/MONTH_END_FX_FIX_PREREG_20261213.md), no outcome read. The row 498 P2 on one full-size 6E: against the sign of the ES month so far, 16:00 to 18:00 London on the last weekday of the month, 2.768 ticks cost. WAITING on fresh 6E bars (Sierra stopped writing 6E on 2026-12-03). Blind counts only; no order.' });
console.log('claim recorded'); process.exit(0);
