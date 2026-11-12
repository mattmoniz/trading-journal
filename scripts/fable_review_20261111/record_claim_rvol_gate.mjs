import { recordClaim } from '../record_claim.mjs';
await recordClaim({
  slug: 'fable_vacuum_rvol_gate_20261111',
  sampleSize: 8983, evPerTrade: -4.3, rigorStatus: 'not_checked', status: 'PROVISIONAL',
  sourceFile: 'scripts/fable_review_20261111/vacuum_rvol_gate.py', sourceDate: '2026-11-11',
  claimText: 'NOT SHOWN x6 (prereg amendment A11, look 289, explore 2023-04..2025-05-16; liquidity pull = live 500V ROC10 expansion rule, 7,043 RTH and 1,940 Globex taken onsets with a relative-volume reading, 507 days each; Holm 0.10). Session relative volume (RVOL60 = last 60 minutes of volume over the 20-day median of the same clock window) does not separate good fires from bad. RTH net points by third LOW / MID / HIGH: -2.48 / -1.79 / -2.16; HIGH minus LOW +0.32 [-0.91, +1.57] p 0.67 (MDE 1.6). Globex: -1.14 / -2.26 / -3.34; HIGH minus LOW -2.20 [-5.69, +1.34] p 0.30 (MDE 4.5). HIGH-third with-thrust net is negative on both tracks; the LOW-third fade is also negative (RTH -1.97, Globex -1.70). Pre-cost result is within about 1 point of zero in every third, so going with the thrust and fading it both lose roughly the 2-point cost. 15-minute and 240-minute windows give the same picture. Descriptive only: Globex 02:00-08:00 low-RVOL fires +0.96 net (N 258). PARKED, not retired.',
  unblockCondition: 'A gate on conditions at or after the ROC10 band break has now been tried on bar speed, relative volume, clock window, location and bar size with no separation; the untested input is the real resting-depth Ratio used as an EARLIER trigger (work plan steps 12 and 15).',
});
console.log('claim recorded');
