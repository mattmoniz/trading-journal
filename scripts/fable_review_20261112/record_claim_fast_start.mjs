// Claim for prereg A37 (fast-start hold extension for the liquidity pull), 2026-11-12, look 308.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'fable_fast_start_hold_20261112', sampleSize: 1405, evPerTrade: 0.28, rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceFile: 'scripts/fable_review_20261112/fast_start_hold.py', sourceDate: '2026-11-12',
  claimText: 'NOT SHOWN (prereg A37, look 308, explore 2023-04..2025-05-16). User question: when the market shoots up quickly, can the system extend? For liquidity pull fires whose first 4 bars run further than the rolling 80th percentile of the previous 200 (the existing wider-target window), holding 45 bars (30 x the existing 1.5 multiple) instead of 30 adds +0.14 points [-0.66, +0.95] on 1,405 fires, MDE 1.04. Fast starters average +10.53 under the live rule vs -5.39 for the rest, mostly mechanical. The early-cut mirror is the bar-6 exit (row 54, not shown).',
  unblockCondition: 'None planned: hold length for the liquidity pull has now failed by situation (A29), by trail (A32) and by fast start (A37).' });
console.log('claim recorded'); process.exit(0);
