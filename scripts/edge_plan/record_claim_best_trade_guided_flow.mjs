// Claims at registration (co-023), 2026-12-06: register rows 337 / 338 (docs/BEST_TRADE_AND_GUIDED_FLOW_PREREG_20261206.md). No outcome read yet.
import { recordClaim } from '../record_claim.mjs';
const base = { rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-06' };
await recordClaim({ ...base, slug: 'roster_priority_20261206', sourceFile: 'scripts/edge_plan/roster_priority.py',
  claimText: 'REGISTERED, NOT RUN (register row 337, prereg section 1). When two Sim1 roster trades disagree (strong open, break and run on the overnight and first-hour ranges, the grind-up trial), does closing the earlier trade and taking the later one beat first-in-wins? NQ minute bars 2016-11-18..2025-05-16, saved books with exit times rebuilt and parity-checked. A pair switches only with 30 or more collision sessions, Holm p under 0.10 and a positive 2023-2025 mean; otherwise first in stays.',
  unblockCondition: 'Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/roster_priority.py run (the look is logged first).' });
await recordClaim({ ...base, slug: 'guided_orderflow_20261206', sourceFile: 'scripts/edge_plan/guided_orderflow.py',
  claimText: 'REGISTERED, NOT RUN (register row 338, prereg section 2). While a strong open or a break and run trade is open, does a liquidity pull or tell fire in that trade\'s direction make money over the next 30 minutes (net of one round trip), and more than a random minute inside the same open trade? Row 248\'s rebuilt fires 2017-01..2025-05-16, NQ. 4 tests (pull / tell x strong open / break and run), Holm 0.10; a cell passes only with a positive 2023-2025 mean and a positive excess over its placebo.',
  unblockCondition: 'Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/guided_orderflow.py run (the look is logged first; roster_priority.py run must have written its trades first).' });
console.log('claims recorded'); process.exit(0);
