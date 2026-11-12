// Ledger entry for prereg amendment A5 (latency markout on explore tell entries, descriptive). Run once, before latency_markout_tell.py.
import { logLook } from '../lib/look_ledger.mjs';
const out = await logLook({ family: 'fable_review_exec_latency_20261111', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 0, label: 'A5 per-second markout after explore tell entries (cost of entry delay, descriptive)', script: 'scripts/fable_review_20261111/latency_markout_tell.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'strategy-review battery, user request 2026-11-11 (analyse the tick data)' });
console.log(JSON.stringify(out)); process.exit(0);
