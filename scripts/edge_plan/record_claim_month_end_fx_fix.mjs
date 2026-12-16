// Claim at registration (co-023), 2026-12-13: register row 498 (docs/MONTH_END_FX_FIX_PREREG_20261213.md). No signed outcome read yet.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'month_end_fx_fix_20261213', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-13', sourceFile: 'scripts/edge_plan/month_end_fx_fix.py',
  unblockCondition: 'Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/month_end_fx_fix.py run; then update this claim with the result.',
  claimText: 'REGISTERED, NOT RUN (register row 498; frozen prereg docs/MONTH_END_FX_FIX_PREREG_20261213.md). The month-end currency fix on the euro future (6E): with the sign of the ES month-to-date return (through the prior close), 11:00 to 16:00 London on the last weekday of the month; against it 16:00 to 18:00 London. Two counted one-sided tests after costs, Holm 0.10, 2016-09-16..2025-05-16. Unsigned counts: 100 usable month-ends (71 up, 29 down); the test finds about 19 ticks (0.127 ADR20) for the first leg; cost 2.768 ticks.' });
console.log('claim recorded'); process.exit(0);
