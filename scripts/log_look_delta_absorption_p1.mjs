// Logs the ONE counted Phase 1 look of docs/DELTA_ABSORPTION_SWEEP_REVERSAL_PREREG_20261124.md BEFORE outcomes are read (hr-023).
import { logLook } from './lib/look_ledger.mjs';
const id = await logLook({ family: 'delta_absorption_sweep_20261124', dataWindow: '2023-03-07..2025-05-16', kind: 'EXPLORE', tests: 1,
  label: 'Phase 1 counted test, C4 fallback P85/P33 (user go 2026-11-24)', script: 'scripts/delta_absorption_p1.py',
  prereg: 'docs/DELTA_ABSORPTION_SWEEP_REVERSAL_PREREG_20261124.md', claimSlug: 'delta_absorption_sweep_p1_20261124', ref: 'delta_absorption_p1_20261124' });
console.log(id); process.exit(0);
