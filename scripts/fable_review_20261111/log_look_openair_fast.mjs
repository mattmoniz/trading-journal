// Ledger entry for prereg amendment A19 (T15: liquidity pull open air + VWAP side + fast tape). Run once, after `count` and before `run` of vacuum_openair_fast.py.
import { logLook } from '../lib/look_ledger.mjs';
const out = await logLook({ family: 'fable_review_vacuum_openair_fast_20261111', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 2, label: 'A19 T15 open air + VWAP side + fast tape', script: 'scripts/fable_review_20261111/vacuum_openair_fast.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'outside reviewer note (Argon) relayed by the user 2026-11-11; explore only; a pass is a lead; Holm 0.10 over 2 counted tests; written by Sonnet per docs/SONNET_WORK_SPEC_20261111.md S5' });
console.log(JSON.stringify(out)); process.exit(0);
