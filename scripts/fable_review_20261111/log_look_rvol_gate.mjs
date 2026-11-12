// Ledger entry for prereg amendment A11 (T10: liquidity pull split by session relative volume). Run once, before vacuum_rvol_gate.py.
import { logLook } from '../lib/look_ledger.mjs';
const out = await logLook({ family: 'fable_review_vacuum_rvol_gate_20261111', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 6, label: 'A11 T10: liquidity pull by RVOL60 third, RTH and Globex (HIGH minus LOW, HIGH with-thrust, LOW fade), Holm 0.10', script: 'scripts/fable_review_20261111/vacuum_rvol_gate.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'user idea 2026-11-11: gate input for overnight vs low RVOL; explore only; a pass is a lead' });
console.log(JSON.stringify(out)); process.exit(0);
