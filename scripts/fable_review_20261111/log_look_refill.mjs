// Ledger entry for prereg amendment A18 (T14: Ratio veto + refill exits on real depth; A18b descriptive). Run once, after the count stage, before vacuum_refill.py run.
import { logLook } from '../lib/look_ledger.mjs';
const out = await logLook({ family: 'fable_review_vacuum_refill_20261111', dataWindow: 'depth_era_explore_2026-06-15..2026-10-09', kind: 'EXPLORE', tests: 3, label: 'A18 T14 Ratio veto + refill exits, real depth', script: 'scripts/fable_review_20261111/vacuum_refill.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'S4 of docs/SONNET_WORK_SPEC_20261111.md, run by Claude 2026-11-12 (user: no Sonnet); count stage: RTH 756 fires on 68 sessions, ELEVATED 343 / LOW 413; a pass is a lead' });
console.log(JSON.stringify(out)); process.exit(0);
