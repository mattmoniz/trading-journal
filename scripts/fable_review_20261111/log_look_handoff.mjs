import { logLook } from '../lib/look_ledger.mjs';
const r = await logLook({ family: 'fable_review_session_handoff_20261111', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 4,
  label: 'A10 T9a-d: outgoing session net move vs next session first 60 minutes, four hand-offs, Holm 0.10', script: 'scripts/fable_review_20261111/session_handoff.py',
  prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'work plan step 10; explore only; a pass is a lead' });
console.log('look', JSON.stringify(r)); process.exit(0);
