// Claim at registration (co-023), 2026-12-06: register row 351 (docs/BREAK_AFTER_OWN_RESULT_PREREG_20261206.md). The rule has not been measured yet.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-06', slug: 'break_after_own_result_20261206', sourceFile: 'scripts/edge_plan/break_after_own_result.py',
  claimText: 'REGISTERED, NOT RUN (register row 351). Break and run the session after its own winning day, NQ and ES 2016-11-18..2025-05-16: (1) session P&L after a losing break day minus after a winning one, (2) the gain of taking no break trade the session after a winning day. 4 counted cells, Holm. NQ is the window the lead was found on (look 995, one session against the next -0.111), so it cannot confirm; ES shares the days. The bar for asking the user to open 2010-2016 is frozen in the prereg section 5.',
  unblockCondition: 'Run: break_after_own_result.py run (the look is logged first), then audit.' });
console.log('claim recorded'); process.exit(0);
