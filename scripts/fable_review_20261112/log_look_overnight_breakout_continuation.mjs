// Ledger entry for prereg amendment A33 (T24: go with decisive overnight breaks of weekly / monthly levels, fresh window). Run once, after the count stage.
import { logLook } from '../lib/look_ledger.mjs';
const out = await logLook({ family: 'fable_review_overnight_breakout_continuation_20261112', dataWindow: 'real_window_2026-06-15..2026-11-11', kind: 'EXPLORE', tests: 1, label: 'A33 T24: go WITH the A31 overnight breakout trigger, 45 / 90, fresh window', script: 'scripts/fable_review_20261112/overnight_breakout_continuation.mjs', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'lead from the A31 placebo; count stage 62 fires on 43 nights; a pass is a lead' });
console.log(JSON.stringify(out)); process.exit(0);
