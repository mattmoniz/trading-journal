// Ledger entries for docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md (hr-023). Run once, before the analysis scripts.
import { logLook } from '../lib/look_ledger.mjs';
const prereg = 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md';
const rows = [
  { family: 'fable_review_eod_continuation_20261111', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 2, label: 'T1+T2 end-of-day continuation (15:30 to 15:55)', script: 'scripts/fable_review_20261111/bar_tests.py' },
  { family: 'fable_review_open_displacement_20261111', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 1, label: 'T3 displacement from the open, rolling band', script: 'scripts/fable_review_20261111/bar_tests.py' },
  { family: 'fable_review_library_selection_20261111', dataWindow: 'real_2026-06-15..2026-10-11', kind: 'EXPLORE', tests: 1, label: 'T4 library direction selection vs market drift', script: 'scripts/fable_review_20261111/library_selection.py' },
  { family: 'fable_review_descriptive_20261111', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 0, label: 'D-b variance ratios, D-c release days (descriptive, uncounted)', script: 'scripts/fable_review_20261111/bar_tests.py' },
  { family: 'fable_review_exec_latency_20261111', dataWindow: 'live_orders_2026-10-13..2026-11-11', kind: 'FORWARD', tests: 0, label: 'D-a execution latency and fill gap (plumbing measurement, no edge test)', script: 'scripts/fable_review_20261111/exec_latency.mjs' },
];
for (const r of rows) { const out = await logLook({ ...r, prereg, notes: 'strategy-review battery, user request 2026-11-11' }); console.log(r.family, JSON.stringify(out)); }
process.exit(0);
