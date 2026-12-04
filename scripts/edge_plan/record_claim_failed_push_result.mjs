// Result claim (hr-024), 2026-12-04: row 286 look 846.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'failed_push_20261204', rigorStatus: 'checked', status: 'NOT_CONFIRMED', sourceFile: 'scripts/edge_plan/failed_push.py', sourceDate: '2026-12-04',
  claimText: 'Look 846. NOT SHOWN: fading a large 30-minute aggressive push with bottom-decile price impact (Kyle lambda) loses in every era. T1 RTH -0.037 ride [90% -0.061, -0.012], N 1,669, -$7.00 per MNQ trade; T1 Globex -0.019 [-0.029, -0.009], N 4,526, -$3.67; ES same sign; T2 vs same-flow ordinary-impact control -0.028 (RTH) / -0.002 (Globex). Powered null #1 for the fade (MDE 0.037 / 0.015 ride = 0.009 / 0.004 ADR20-equivalent). Observation outside the one-sided test: the pushed side wins a little, mostly after heavy RTH selling (fade -0.087, N 618), ~0 in 2023-25; not a lead.',
  unblockCondition: 'Parked. Next: row 288 (seconds-scale stalled push, frozen before this result was opened), then the order-book version. A second powered null retires the trade-level failed-push fade (co-025).' });
console.log('claim recorded'); process.exit(0);
