// Ledger entry for prereg amendment A23 (T17a-e: 30-minute excursions of the real RTH rows vs random minutes, one test per A2 family). Run once, before excursion_random.py run.
import { logLook } from '../lib/look_ledger.mjs';
const out = await logLook({ family: 'fable_review_excursion_random_20261112', dataWindow: 'real_rows_2026-06-15..2026-10-11', kind: 'EXPLORE', tests: 5, label: 'A23 T17a-e: favourable 30-min move vs random same-day same-side same-vol-third minutes, per A2 family, Holm 0.10', script: 'scripts/fable_review_20261112/excursion_random.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'work plan step 8 (query Q6); real rows only, ACTIVE+SHADOW cluster primaries; a pass is a lead' });
console.log(JSON.stringify(out)); process.exit(0);
