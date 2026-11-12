// Ledger entry for prereg amendment A6 (T5, T6: early-window split of the vacuum and the tell on explore). Run once, before time_split.py.
import { logLook } from '../lib/look_ledger.mjs';
const out = await logLook({ family: 'fable_review_time_split_20261111', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 2, label: 'A6 T5+T6: vacuum and tell model result, 09:35-11:00 vs later (suggested by the variance-ratio map)', script: 'scripts/fable_review_20261111/time_split.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'strategy-review battery, user request 2026-11-11' });
console.log(JSON.stringify(out)); process.exit(0);
