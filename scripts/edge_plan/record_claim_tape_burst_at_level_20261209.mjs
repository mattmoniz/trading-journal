// 2026-12-09: the burst on the 500-volume tape (register row 418, prereg docs/TAPE_BURST_PREREG_20261209.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'tape_burst_at_level_20261209', sourceFile: 'scripts/edge_plan/tape_burst_levels.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 418, the user 2026-12-09): the 500-volume burst at a level the day already marked (overnight high / low, yesterday cash high / low): a burst that breaks the level continues, a burst that bounces off it continues; next 20 bars; two tests, Holm 0.05, search half 2016-10..2020-12; must beat bursts away from any level.',
  unblockCondition: res ? res.next : 'Hydrogen J274 builds and runs tape_burst_levels.py; Claude audits.' });
console.log('claim recorded'); process.exit(0);
