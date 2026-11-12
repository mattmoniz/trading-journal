// Ledger entry for prereg amendment A27 (T19a-b: fade liquidity pull thrusts ES did not join, window 2026-06-15..2026-10-09). Run once, after the count stage.
import { logLook } from '../lib/look_ledger.mjs';
const out = await logLook({ family: 'fable_review_nq_only_fade_20261112', dataWindow: 'depth_era_explore_2026-06-15..2026-10-09', kind: 'EXPLORE', tests: 2, label: 'A27 T19a-b: flipped live rule on NQ_ONLY RTH thrusts (all; NQ_z <= 1.4785), Holm 0.10', script: 'scripts/fable_review_20261112/nq_only_fade.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'idea found as the A24 placebo on explore; this window is fresh for it; count stage NQ_ONLY 212 RTH on 74 days, 106 small; a pass is a lead' });
console.log(JSON.stringify(out)); process.exit(0);
