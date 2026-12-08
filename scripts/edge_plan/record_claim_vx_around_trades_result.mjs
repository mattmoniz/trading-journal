// Row 385 RESULT (2026-12-07, look 1051): docs/VX_AROUND_TRADES_PREREG_20261207.md section 6.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'checked', status: 'PROVISIONAL', sourceDate: '2026-12-07', slug: 'vx_around_trades_20261207', sourceFile: 'scripts/edge_plan/vx_around_trades.py',
  claimText: "DESCRIBED (row 385, look 1051, NQ 2016-10..2025-05, 127,953 saved-book trades, VX front month): beyond NQ's own move, VIX futures look the same before winning and losing trades (all trades +0.000 VIX points, 90% -0.003..+0.004; breaks the same) and lag NQ during winning breaks (visible only after entry). LEAD only (about 40 cuts, five ranges excluding zero, four expected): breaks where VIX had already moved their way beyond NQ in the 5 minutes before entry ran less far (all break books +1.91 vs +24.09 dollars a trade, top vs bottom third, gap -0.050 rule spread, 90% -0.097..-0.005; Sim1's two cells +13.21 vs +43.29); win rates equal.",
  unblockCondition: "Only on the user's go: one registered look on 2010-2016 break books for the 5-minute 'VIX already moved' cut (odds about 1 in 5)." });
console.log('claim recorded'); process.exit(0);
