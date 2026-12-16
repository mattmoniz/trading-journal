// Claim at registration (co-023), 2026-12-13: register row 505 (docs/NOISE_BAND_MOMENTUM_PREREG_20261213.md section 11). No stop result read yet.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'noise_band_stop_20261213', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-13', sourceFile: 'scripts/edge_plan/noise_band_stop.py',
  unblockCondition: 'Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/noise_band_stop.py run; then update this claim with the result.',
  claimText: 'REGISTERED, NOT RUN (register row 505; frozen prereg docs/NOISE_BAND_MOMENTUM_PREREG_20261213.md section 11). The noise-band whole-day trend rule (row 500) with a resting stop worth 200 dollars on one micro NQ at the current 20-day range (a fixed share of ADR20, applied to every past session), 2016-09..2025-05-16. One counted one-sided test on mean net dollars a session; a ladder of other stops described. In-sample variant: the held-back months are not reread.' });
console.log('claim recorded'); process.exit(0);
