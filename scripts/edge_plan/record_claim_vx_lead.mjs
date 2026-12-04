// Claim at registration (co-023), 2026-12-04: VIX futures as a lead for NQ on 10 years (row 287). Prereg frozen, no outcome read.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'vx_lead_10y_20261204', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceFile: 'scripts/edge_plan/vx_lead.py', sourceDate: '2026-12-04',
  claimText: 'REGISTERED AT ITS START, NO RESULT (register row 287, docs/VX_LEAD_10Y_PREREG_20261204.md). V1: row 158 frozen flow recipe at lag 0 on 2016-09..2025-05 (VX front (ask - bid) / (ask + bid) over 15 min -> NQ forward 30-min return in ADR20, controls NQ past + VX change; RTH, Globex). V2: VX 5-min volume surge (top 1 percent, rolling, same clock) -> ride NQ own last 15 min, vs an NQ-only surge control. D: 5-second lead-lag on every 10th RTH session. Two-sided, Holm 0.10, every era, ES sign. Selftest 4/4.',
  unblockCondition: 'Run scripts/edge_plan/vx_lead.py run (logs one EXPLORE look, tests 4).' });
console.log('claim recorded'); process.exit(0);
