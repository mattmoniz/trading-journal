import { recordClaim } from '../record_claim.mjs';
await recordClaim({
  slug: 'fable_opening_drive_20261111',
  sampleSize: 343, evPerTrade: 1.67, rigorStatus: 'not_checked', status: 'PROVISIONAL',
  sourceFile: 'scripts/fable_review_20261111/opening_drive.py', sourceDate: '2026-11-11',
  claimText: 'NOT SHOWN (prereg amendment A9, look 287, explore 2023-04..2025-05-16, 343 trades on 426 days): opening-drive continuation (first 1-minute close outside open +/- 20-session average distance, 09:35-10:29, 5-minute volume at or above its 20-session median; enter next open; stop at the 09:30 open; out 10:59 close; cost 2 pt) nets +0.84 pt/trade (+1.67 USD), 90% day-bootstrap interval [-5.64, +7.47], one-sided p 0.42, MDE about 8.5 pt. Halves +0.11 / +1.55. Max drawdown 974 pt (limit 500). Stopped at the open on 50% of trades, win rate 40%. Coin-flip placebo gross +0.01 (sd 3.51); observed gross +2.84 is beaten by 22% of placebo draws. Without the 5 best days -2.53. Descriptive only: no pace condition +2.74 [-3.23, +8.90]; same entries held to 12:00 +3.65, to 15:55 +5.91; shorts +3.51 (N 195), longs -2.68 (N 148); 2023 -0.3, 2024 +3.3, 2025 -4.0. PARKED by the pre-set rule (net below +4.0); not retired (MDE far above the co-025 bar).',
  unblockCondition: 'Forward only: the hold-to-close variant was seen on this explore window, so it can be judged only on days after it is registered (Q1 2027 queue candidate). No further explore re-cuts of this rule.',
});
console.log('claim recorded');
