// Claim at registration (co-023), 2026-12-06: register row 356 (docs/FORECAST_IN_TRADES_PREREG_20261206.md). No outcome read yet.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-06', slug: 'forecast_in_trades_20261206', sourceFile: 'scripts/edge_plan/forecast_in_trades.py',
  claimText: 'REGISTERED, NOT RUN (register row 356). User 2026-12-06: "Ok do we use the forecasting element? We should!" Two counted tests on NQ 2019-12-16..2025-05-16 (EXPLORE, Holm): T1 the strong open with stop and target set from the move-size forecast (0.25 x ADR20 x today-over-usual, held to 0.5-2.0) against the trade as it is, per unit of risk; T2 break and run, dollars a trade with the forecast at entry HIGH against LOW for that time of day. Odds stated before the run: T1 SHOWN about 1 in 8, T2 about 1 in 10. No older-years check is possible (the forecast does not exist there).',
  unblockCondition: 'Run the look after the self-test and the counts-only step; write the result into the prereg; SHOWN leads go to a paper arm only on the user word.' });
console.log('claim recorded'); process.exit(0);
