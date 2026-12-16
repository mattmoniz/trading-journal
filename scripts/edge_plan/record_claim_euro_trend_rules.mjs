// Claim at registration (co-023), 2026-12-14: register row 518 (docs/EURO_TREND_RULES_PREREG_20261214.md). No signed outcome read.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'euro_trend_rules_20261214', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-14', sourceFile: 'scripts/edge_plan/euro_trend_rules.py',
  unblockCondition: 'ONE EXPLORE look on 6E 2016-09-16..2025-05-16; result into prereg, register row 518, this claim, tracker.',
  claimText: 'REGISTERED, NOT RUN (register row 518). Noise-band and ATR-band day-trend rules (rows 500 / 503), unchanged, on one full-size 6E (17.30 a round trip; the prop firm lists 6E full size only): mean net dollars a session, 2 one-sided tests, Holm 0.10, both halves. 2,114 sessions; finds about 10 dollars a session at 80% power. Low prior (cost).' });
console.log('claim recorded'); process.exit(0);
