// Ledger entry for prereg amendment A15 (T13: liquidity pull pullback entry + first-in-run). Run once, after `count` and before `run` of vacuum_pullback.py.
import { logLook } from '../lib/look_ledger.mjs';
const out = await logLook({ family: 'fable_review_vacuum_pullback_20261111', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 3, label: 'A15 T13 pullback entry + first-in-run', script: 'scripts/fable_review_20261111/vacuum_pullback.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'Argon fix 4 relayed by the user 2026-11-11; explore only; a pass is a lead; Holm 0.10 over 3 counted tests; written by Sonnet per docs/SONNET_WORK_SPEC_20261111.md S3' });
console.log(JSON.stringify(out)); process.exit(0);
