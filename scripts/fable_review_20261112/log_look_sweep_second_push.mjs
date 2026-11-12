// Ledger entry for prereg amendment A28 (T20: merged sweep rule, arm 2 second reclaim vs arm 1 first reclaim, explore). Run once, after the count stage.
import { logLook } from '../lib/look_ledger.mjs';
const out = await logLook({ family: 'fable_review_sweep_second_push_20261112', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 1, label: 'A28 T20: merged sweep fires, arm 2 (second reclaim) minus arm 1 (first reclaim), dollars per trade, control arm', script: 'scripts/fable_review_20261112/sweep_second_push.mjs', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'blueprint C; count stage 726 fires on 423 days; a pass is a lead' });
console.log(JSON.stringify(out)); process.exit(0);
