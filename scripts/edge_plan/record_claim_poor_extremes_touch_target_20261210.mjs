// 2026-12-10: register row 438, poor session highs / lows: touch-and-extend (H1) and approach-to-target (H2) (prereg docs/POOR_EXTREMES_TOUCH_AND_TARGET_PREREG_20261210.md). Registered at start; the run rewrites it.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'not_checked', status: res ? res.status : 'PROVISIONAL', sourceDate: '2026-12-10', slug: 'poor_extremes_touch_target_20261210', sourceFile: 'scripts/edge_plan/poor_extremes_touch_target.py',
  claimText: res ? res.text : 'REGISTERED, NOT YET RUN (row 438): NQ + ES 2016-10..2020-12 discovery. H1: on the first touch of an unrepaired poor (flat, >= 2 TPO periods) session extreme, price extends 0.15 ADR20 beyond before 0.15 back more than at a clean (tailed) extreme. H2: after an opening-range break toward a prior-day poor extreme, the move reaches it (+0.02 ADR20 through) before an equal stop more than toward a clean one. Holm 0.10 over 2; power gate 0.25 R.',
  unblockCondition: res ? res.next : 'Hydrogen builds poor_extremes_touch_target.py (J288: selftest + outcome-free dry with power), Claude audits, power gate, one explore look.' });
console.log('claim recorded'); process.exit(0);
