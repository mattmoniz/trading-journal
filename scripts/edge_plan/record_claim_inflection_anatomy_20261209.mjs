// 2026-12-09: turning-point anatomy (register row 412, prereg docs/INFLECTION_ANATOMY_PREREG_20261209.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'inflection_anatomy_20261209', sourceFile: 'scripts/edge_plan/inflection_anatomy.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 412, the user idea 2026-12-09): where NQ makes a fresh 60-minute extreme after a run of 0.25 ADR20, do the stock-market statistics (TICK, advance-decline, TRIN) and NQ own bid / ask volume look different before a turn than before a continuation. Three tests on the 60-minute move against the run (the stocks confirm, NQ net buying confirms, their interaction), two-sided, Holm 0.05, search half 2016-10..2020-12; a money hurdle (a third of events turning 55 percent or more, or 45 or less) before anything is frozen; a pass on 2021-2025 earns a paper log only.',
  unblockCondition: res ? res.next : 'inflection_anatomy.py build, anatomy; freeze only by the prereg rule.' });
console.log('claim recorded'); process.exit(0);
