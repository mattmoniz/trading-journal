// Ledger entry for prereg amendment A8 (T7: repeated same-side tell entries vs the first of the day, explore). Run once, before tell_refire.py.
import { logLook } from '../lib/look_ledger.mjs';
const out = await logLook({ family: 'fable_review_tell_refire_20261111', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 1, label: 'A8 T7: first same-side tell of the day vs third-or-later, stored model net', script: 'scripts/fable_review_20261111/tell_refire.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'strategy-review battery, brief v3.1 questions A1/A3 (refire guardrail)' });
console.log(JSON.stringify(out)); process.exit(0);
