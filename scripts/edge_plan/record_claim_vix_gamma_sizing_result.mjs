// Row 384 RESULT (2026-12-07, look 1050): docs/VIX_GAMMA_SIZING_PREREG_20261207.md section 6.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'checked', status: 'NOT_SHOWN', sourceDate: '2026-12-07', slug: 'vix_gamma_sizing_20261207', sourceFile: 'scripts/edge_plan/vix_gamma_sizing.py',
  claimText: "NOT SHOWN (row 384, look 1050, NQ 2016-10..2025-05, 56 saved rule books, powered): the prior-close VIX big-day gauge (VIX9D / VIX, 60-day percentile) and dealer gamma (SqueezeMetrics GEX) do not say when the library's trades pay more. Top third minus bottom third: with the move +4.1 / -7.7 dollars a trade (p 0.57 / 0.25), overnight +0.3 / +5.8, cash +3.5 / +4.2; Holm 1.00 for all six; standard errors 4 to 8 dollars. VIX1D / VIX 2022-05..2025-05 at zero. Parked; the gauges stay risk information only.",
  unblockCondition: 'None: parked. A new go would need a different input (not another cut of these gauges on 2016-2025).' });
console.log('claim recorded'); process.exit(0);
