// Claim for prereg A51 (RTH liquidity pull at ROC length 1..9 vs 10), 2026-11-12, look 323.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'fable_rth_roc_length_20261112', sampleSize: 7118, evPerTrade: -2.17, rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceFile: 'scripts/fable_review_20261112/rth_roc_length.py', sourceDate: '2026-11-12',
  claimText: "NOT SHOWN x9, powered (prereg A51, look 323, explore RTH 2023-04..2025-05-16; L 10 reproduces 7,118 onsets). Shorter ROC fires EARLIER (median move in the 10 bars before the trigger +5.2 points at ROC1 vs +21.0 at ROC10) but the move after entry is about zero at every length (30-bar drift -0.67..+0.02): net per trade ROC1..9 -2.65 / -2.28 / -2.29 / -2.16 / -1.96 / -2.14 / -2.29 / -1.97 / -1.97 vs -2.17; best differences +0.20 to +0.22 (L5, L8, L9), all Holm 1.0, MDE 0.45-0.86. Firing earlier does not help: the burst on 500V bars has no average continuation at any point in it. Globex (row 37 counted) -1.82..-2.67 at every length.",
  unblockCondition: "RTH ROC length parked (co-025 count 1); Globex already swept (row 37)." });
console.log('claim recorded'); process.exit(0);
