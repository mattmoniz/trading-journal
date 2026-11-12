// Ledger entry for prereg amendment A4 (latency markout on explore vacuum onsets, descriptive). Run once, before latency_markout.py.
import { logLook } from '../lib/look_ledger.mjs';
const out = await logLook({ family: 'fable_review_exec_latency_20261111', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 0, label: 'A4 per-second markout after explore RTH vacuum onsets (cost of entry delay, descriptive)', script: 'scripts/fable_review_20261111/latency_markout.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'strategy-review battery, user request 2026-11-11 (analyse the tick data)' });
console.log(JSON.stringify(out)); process.exit(0);
