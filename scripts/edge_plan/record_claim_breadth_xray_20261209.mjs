// 2026-12-09: breadth X-ray (register row 406, prereg docs/BREADTH_XRAY_DECISION_POINTS_PREREG_20261209.md). Registered at start; the result rewrites this claim.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-09', slug: 'breadth_xray_20261209', sourceFile: 'scripts/edge_plan/breadth_features.py', sampleSize: res ? res.n : null,
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 406): breadth at decision points on raw NQ 2016-10..2025-05-16 cash session: breaks of a held session high / low classed BROAD / HOLLOW / CLIMAX, far pushes classed FUEL GONE / ON; T1 BROAD minus HOLLOW run rate, T2 CLIMAX 60-min move, T3 FUEL GONE 60-min move; Holm over 3; different-session placebo + NQ-state strata.',
  unblockCondition: res ? res.next : 'Hydrogen J271 critique, label-free count + power (scripts/edge_plan/breadth_xray.py count), freeze, then run.' });
console.log('claim recorded'); process.exit(0);
