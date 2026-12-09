// 2026-12-09: register row 427, Neon's level-absorption reversal L-ABSORB-500V (prereg docs/LEVEL_ABSORB_500V_PREREG_20261209.md). Registered at start; reads rewrite it.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'level_absorb_500v_20261209', sourceFile: 'scripts/edge_plan/level_absorb.py',
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 427): NQ 500V level-absorption reversal (Neon v2.0: 20-bar normalized delta exhaustion then zero-cross at IB / PD / prior-week VA / VWAP / PD mid, sigma = 1m ATR14, 1.75R), 1 MNQ, $4 baseline / $7 stressed cost; build 2016-10..2020-12, one sealed check 2021-01..2025-05-16, then a forward paper log.',
  unblockCondition: res ? res.next : 'Sonnet builds level_absorb.py; Claude audits; build-window run + null harness; one sealed check.' });
console.log('claim recorded'); process.exit(0);
