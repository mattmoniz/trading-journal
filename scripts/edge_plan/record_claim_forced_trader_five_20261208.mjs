// 2026-12-08: five forced-trader ideas (register row 404, prereg docs/FORCED_TRADER_FIVE_PREREG_20261208.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-08', slug: 'forced_trader_five_20261208', sourceFile: 'scripts/edge_plan/forced_trader_five.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 404): five forced-trader ideas on NQ 2016-10..2025-05-16: vol-control buy-back 20 sessions after an ES shock (long 15:00 hour), trend-fund score flips (3 sessions in the new direction), buyback-blackout calendar (weaker RTH days), Treasury 10y/30y auction days (13:00 hour minus 12:00 hour); Holm over 4. Idea 5 (bounce after a big down close) needs fresh data: forward log or the vault on a go.',
  unblockCondition: res ? res.next : 'Run scripts/edge_plan/forced_trader_five.py run.' });
console.log('claim recorded'); process.exit(0);
