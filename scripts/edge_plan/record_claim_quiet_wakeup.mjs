// Claim at registration (co-023), 2026-12-04: quiet market wakes up (row 284). Prereg frozen, outcome-blind counts only.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'quiet_wakeup_20261204', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceFile: 'scripts/edge_plan/quiet_wakeup.py', sourceDate: '2026-12-04',
  claimText: 'REGISTERED AT ITS START, NO RESULT (register row 284, docs/QUIET_WAKEUP_PREREG_20261204.md). Wake-up = 15-min move in units of the current noise at/above its 99th percentile and straightness at/above its 90th (prior 20 sessions, same part); origin QUIET / BUSY by noise vs the same clock. Ride the burst: +-0.25 ADR20 first passage in 120 min. T1 QUIET ride > 0, T2 QUIET minus BUSY > 0, RTH / Globex, Holm 0.10. Counts NQ explore: RTH 1,325 (595 QUIET), Globex 569 (262 QUIET).',
  unblockCondition: 'Run scripts/edge_plan/quiet_wakeup.py run (logs one EXPLORE look). LEAD -> sealed year once on the user go.' });
console.log('claim recorded'); process.exit(0);
