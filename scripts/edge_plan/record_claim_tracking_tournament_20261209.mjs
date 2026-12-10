// 2026-12-09: register row 431, the tracking tournament v1 (prereg docs/TRACKING_TOURNAMENT_PREREG_20261209.md). Registered at start; reads rewrite it.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'tracking_tournament_20261209', sourceFile: 'scripts/edge_plan/tracking_tournament.py',
  claimText: res ? res.text : 'REGISTERED, FORWARD FROM 2026-12-10 (row 431): tracking tournament v1, paper only, NQ 1 MNQ $4: T1 squeeze 1h, T2 squeeze 4h, T3 CVD divergence at levels, T4 delta flip at levels, T5 sequence net 4h (frozen fold-2020). Reads at max(60 trades, 13 weeks) / 26 weeks; nothing automatic.',
  unblockCondition: res ? res.next : 'Build tracking_tournament.py + the Models-tab section; run log after each close; reads on their dates.' });
console.log('claim recorded'); process.exit(0);
