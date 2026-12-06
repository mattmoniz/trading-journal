// Claim at registration (co-023), 2026-12-06: register row 339 (docs/BEST_TRADE_AND_GUIDED_FLOW_PREREG_20261206.md section 3). No outcome of this test read yet.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-06', slug: 'brk_underwater_flush_20261206', sourceFile: 'scripts/edge_plan/brk_underwater_flush.py',
  claimText: 'REGISTERED, NOT RUN (register row 339, prereg section 3). A lead from the audit of look 977 (same data, so not a confirmation): while an open break and run trade is under water, does one MNQ in the trade\'s direction at the first pull fire earn more than zero over 30 minutes, and more than matched under-water minutes without a pull? Plus a bars-only twin (top-tenth 5-minute range, rolling). NQ 2017-01..2025-05-16, 3 tests, Holm 0.10.',
  unblockCondition: 'Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/brk_underwater_flush.py run (the look is logged first).' });
console.log('claim recorded'); process.exit(0);
