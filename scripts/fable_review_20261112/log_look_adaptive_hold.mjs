// Ledger entry for prereg amendment A29 (T21a-b: walk-forward adaptive hold for the liquidity pull, rule arm and LightGBM arm, vs fixed 30 bars). Run once, after the count stage.
import { logLook } from '../lib/look_ledger.mjs';
const out = await logLook({ family: 'fable_review_adaptive_hold_20261112', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 2, label: 'A29 T21a-b: liquidity pull hold chosen per situation walk-forward (rule arm, LightGBM arm) minus fixed 30 bars, Holm 0.10', script: 'scripts/fable_review_20261112/adaptive_hold.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'user 2026-11-12: run a test of a calibrated hold; does ML help; a pass is a lead' });
console.log(JSON.stringify(out)); process.exit(0);
