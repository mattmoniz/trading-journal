// Claim for prereg A33 (overnight breakout continuation, fresh window), 2026-11-12, look 305.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'fable_overnight_breakout_continuation_20261112', sampleSize: 62, evPerTrade: -22.02, rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceFile: 'scripts/fable_review_20261112/overnight_breakout_continuation.mjs', sourceDate: '2026-11-12',
  claimText: 'NOT SHOWN, AND THE SIGN FLIPS BETWEEN ERAS (prereg A33, look 305, fresh window 2026-06-15..2026-11-11). Going WITH a decisive overnight break of a weekly / monthly level (the A31 trigger, 45 / 90): -22.02 dollars a trade on 62 fires / 43 nights, both halves negative, win share 0.29, after +15 on explore. The fade side is positive on this window (monthly +25.11, weekly +14.67) after -14 to -17 on explore. Neither direction is stable across eras.',
  unblockCondition: 'No further test of either direction on these windows. The live overnight sweep-reversal (fade) types keep logging in SHADOW; any future use needs a forward read on rows after 2026-11-12 that is stable in sign across two halves.' });
console.log('claim recorded'); process.exit(0);
