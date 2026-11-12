import { recordClaim } from '../record_claim.mjs';
await recordClaim({
  slug: 'fable_vacuum_side_lock_20261111',
  sampleSize: 5232, evPerTrade: -4.76, rigorStatus: 'not_checked', status: 'PROVISIONAL',
  sourceFile: 'scripts/fable_review_20261111/vacuum_side_lock.py', sourceDate: '2026-11-11',
  claimText: 'NOT SHOWN x2, CORRECTED (prereg amendment A14, looks 292 and 293, explore 2023-04..2025-05-16, 509 days; liquidity pull RTH fires with the signal bar after 10:30 ET, N 5,232, 30-bar exit). The first run (16:12 ET) passed the joined previous + current session arrays to the level function without the session start index, so its IB and VWAP spanned two days; this row replaces it. Source: Argon note relayed by the user, veto short triggers while price holds above the IB high and session VWAP. Class at the signal close: ABOVE the IB high and VWAP, BELOW the IB low and VWAP, else MIDDLE. Net points: WITH the side -1.56 (N 1,189), COUNTER -2.26 (N 1,504), MIDDLE -2.83 (N 2,539). WITH minus COUNTER +0.70 [-1.20, +2.63] p 0.29, halves -0.30 / +1.71, MDE 2.5; kept minus vetoed -0.17 [-1.56, +1.23] p 0.59. The exact veto set (short while ABOVE): N 798, -2.04, better than the all-fires mean -2.38; mirror (long while BELOW): N 706, -2.50. Every class loses. evPerTrade is USD per trade at 2 USD per point for all fires. PARKED.',
  unblockCondition: 'Forward shadow column side_class on live liquidity pull rows; re-read when 20 or more COUNTER rows exist. A veto cannot make a rule with a negative best class profitable; the entry timing (real-depth Ratio earlier trigger) comes first.',
});
console.log('claim recorded');
