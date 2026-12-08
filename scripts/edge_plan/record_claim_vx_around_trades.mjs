// Row 385 REGISTRATION (2026-12-07): docs/VX_AROUND_TRADES_PREREG_20261207.md.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'unchecked', status: 'PROVISIONAL', sourceDate: '2026-12-07', slug: 'vx_around_trades_20261207', sourceFile: 'scripts/edge_plan/vx_around_trades.py',
  claimText: "REGISTERED 2026-12-07, NOT RUN (row 385, described only; the user: 'What does it look like before during and after a winning set-up ... Does it come ahead? Is it late to the party?'): VIX futures (front month) before, during and after the winning and losing trades of row 381's 56 saved books (NQ 2016-10..2025-05), raw and beyond NQ's own move, by family and time of day.",
  unblockCondition: 'Run scripts/edge_plan/vx_around_trades.py cache, then run (one look).' });
console.log('claim recorded'); process.exit(0);
