// Ledger entry for prereg amendment A14 (T12: liquidity pull fires with vs against the day's IB / VWAP side). Run once, before vacuum_side_lock.py.
import { logLook } from '../lib/look_ledger.mjs';
const out = await logLook({ family: 'fable_review_vacuum_side_lock_20261111', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 2, label: 'A14 T12: liquidity pull RTH fires after 10:30, WITH vs COUNTER to the IB extreme + session VWAP side (Argon fix 3: veto counter-structure triggers), Holm 0.10', script: 'scripts/fable_review_20261111/vacuum_side_lock.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'Argon note relayed by the user 2026-11-11; explore only; a pass is a lead' });
console.log(JSON.stringify(out)); process.exit(0);
