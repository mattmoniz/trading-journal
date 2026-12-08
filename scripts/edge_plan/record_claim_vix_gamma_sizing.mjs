// Row 384 REGISTRATION (2026-12-07): docs/VIX_GAMMA_SIZING_PREREG_20261207.md.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'unchecked', status: 'PROVISIONAL', sourceDate: '2026-12-07', slug: 'vix_gamma_sizing_20261207', sourceFile: 'scripts/edge_plan/vix_gamma_sizing.py',
  claimText: "REGISTERED 2026-12-07, NOT RUN (row 384; the user: 'use the Vicks against those trades to put on more size or better trades ... and use that vix gamma thing'): across row 381's 56 saved rule books (NQ 2016-10..2025-05) in row 383's three families, do the VIX big-day gauge (VIX9D / VIX) or dealer gamma (SqueezeMetrics GEX), as a 60-day percentile at the prior close, say when the trades pay more? Top third minus bottom third, six gaps, two-sided, day-block bootstrap, Holm 0.10.",
  unblockCondition: 'Run scripts/edge_plan/vix_gamma_sizing.py run (one look), then audit.' });
console.log('claim recorded'); process.exit(0);
