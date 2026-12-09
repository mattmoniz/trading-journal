// 2026-12-09: register row 424, forward paper log of cash standout bursts (prereg docs/TAPE_BURST_PREREG_20261209.md, section Row 424). Registered at start; reads rewrite it.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'tape_burst_forward_20261209', sourceFile: 'scripts/edge_plan/tape_burst_forward.py',
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 424): from 2026-12-10, paper log of cash standout bursts; A = with the burst to the 15:59 close (row 422 lean), B = against a burst that runs into an earlier level (the user\'s stop-sweep read); duration tags descriptive. Counts only until 40 / 80 / 160 A events; verdict at 160 (Holm over 2, one-sided 0.05, net > 0). Power: about 0.067 ADR20 detectable at 160.',
  unblockCondition: res ? res.next : 'Run tape_burst_forward.py log after each close; first read at 40 trade-A events.' });
console.log('claim recorded'); process.exit(0);
