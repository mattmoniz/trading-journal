// Ledger entry for prereg amendment A9 (T8: opening-drive continuation on explore). Run once, before opening_drive.py.
import { logLook } from '../lib/look_ledger.mjs';
const out = await logLook({ family: 'fable_review_opening_drive_20261111', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 1, label: 'A9 T8: opening-drive continuation, band break 09:35-10:30 with pace, stop at the open, out 11:00', script: 'scripts/fable_review_20261111/opening_drive.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'strategy-review work plan step 4, user go 2026-11-11' });
console.log(JSON.stringify(out)); process.exit(0);
