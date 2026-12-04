// Claim at registration (co-023), 2026-12-04: failed push at the trade level (row 286). Prereg frozen, no outcome read.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'failed_push_20261204', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceFile: 'scripts/edge_plan/failed_push.py', sourceDate: '2026-12-04',
  claimText: 'REGISTERED AT ITS START, NO RESULT (register row 286, docs/FAILED_PUSH_PREREG_20261204.md). Trade-level readings over 30 min from every NQ / ES trade (net aggressor flow; Kyle lambda from 10-second buckets), each vs its same-clock median; failed push = top-decile flow with bottom-decile price impact (prior 20 sessions, same part); fade the pushed side, +-0.25 ADR20 / 120 min. T1 fade > 0, T2 vs same-flow ordinary-impact control, RTH / Globex, Holm 0.10, every era, ES, money. Selftest 4/4.',
  unblockCondition: 'Run scripts/edge_plan/failed_push.py run (logs one EXPLORE look, tests 4) after the buckets cache is built. LEAD -> live SHADOW logger, forward only.' });
console.log('claim recorded'); process.exit(0);
