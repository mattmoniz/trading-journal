// Ledger entry for prereg amendment A24 (T18: ES-shared vs NQ-only liquidity pull thrusts). Run once, after the count stage, before es_shared.py run.
import { logLook } from '../lib/look_ledger.mjs';
const out = await logLook({ family: 'fable_review_es_shared_20261112', dataWindow: 'explore_2023-04-04..2025-05-16', kind: 'EXPLORE', tests: 1, label: 'A24 T18: liquidity pull RTH onsets SHARED (ES >= half NQ move in own sigma) vs NQ_ONLY, 30-bar live net in sd units', script: 'scripts/fable_review_20261112/es_shared.py', prereg: 'docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md', notes: 'work plan step 11 (frame 1); count stage RTH SHARED 5,659 / NQ_ONLY 1,383; a pass is a lead' });
console.log(JSON.stringify(out)); process.exit(0);
