// Result claim, 2026-12-14: register row 517, ledger look 1417.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'russell_trend_rules_20261214', rigorStatus: 'checked', status: 'REJECTED', sourceDate: '2026-12-14', sourceFile: 'scripts/edge_plan/russell_trend_rules.py',
  unblockCondition: 'None. Parked; no variants on 2017-25 without a new prereg.',
  claimText: 'NOT SHOWN (look 1417, RTY 2017-06-28..2025-05-16, 1,948 sessions, one M2K after 2.00). Noise-band trend rule -3.09 dollars a session (t -2.76, halves -2.60/-3.47, fall 7,232); ATR-band breakout -1.24 (t -0.97). Session correlation with the NQ seats 0.34-0.46; on NQ-seat losing days the Russell seat was positive only 21-25%: no diversification either. The reversed trade is about +1.09 a session gross, under the cost.' });
console.log('claim recorded'); process.exit(0);
