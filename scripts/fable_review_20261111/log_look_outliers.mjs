// Ledger entry for prereg amendment A7 (descriptive breakdown of the four positive families named in brief question A2). Run once, before outliers.py.
import { logLook } from '../lib/look_ledger.mjs';
const out = await logLook({ family: 'fable_review_library_selection_20261111', dataWindow: 'real_2026-06-15..2026-10-11', kind: 'EXPLORE', tests: 0, label: 'A7 four positive families: day concentration, month split, side vs day direction (descriptive)', script: 'scripts/fable_review_20261111/outliers.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'strategy-review battery, brief v3.1 question A2' });
console.log(JSON.stringify(out)); process.exit(0);
