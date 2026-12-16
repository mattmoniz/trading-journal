// Claim at registration (co-023), 2026-12-13: register row 493 (docs/EURO_BUSINESS_HOURS_PREREG_20261213.md). No signed outcome read yet.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'euro_business_hours_20261213', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-13',
  sourceFile: 'scripts/edge_plan/euro_business_hours.py',
  unblockCondition: 'Run: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/euro_business_hours.py run (logs its own look); then update this claim with the result.',
  claimText: 'REGISTERED, NOT RUN (register row 493; frozen prereg docs/EURO_BUSINESS_HOURS_PREREG_20261213.md). The euro business-hours pattern on 6E: short 03:00 to 11:00 New York, long 11:00 to 16:00 New York, every usable session 2016-09-16..2025-05-16 (2,185 and 2,142 trades), raw move as a share of ADR20, cost 2.768 ticks a round trip (1.85 pct of ADR20). Two counted tests after costs, Holm 0.10, verdict in the order of row 360 (excess over the clock baseline, both halves). Published size about 0.025 of ADR20 a leg before costs, about 0.007 after. Odds said before the look: visible before costs about 45 pct, LEAN after costs about 12 pct, PASS about 6 pct. No result yet.' });
console.log('claim recorded'); process.exit(0);
