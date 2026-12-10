// 2026-12-10: register row 82, TPO poor highs / lows as unfinished business. The 2026-11-24 Phase 0/1 run (Gemini, report reports/tpo_poor_extremes_phase0_1_2026-11-24.md) was never recorded; recorded here after the fact.
import { recordClaim } from '../record_claim.mjs';
const res = process.argv[2] ? JSON.parse(process.argv[2]) : null;
await recordClaim({ rigorStatus: res ? res.rigor : 'explore_only', status: res ? res.status : 'NOT_SHOWN', sourceDate: '2026-11-24', slug: 'tpo_poor_extremes_20261124', sourceFile: 'scratch/tpo_poor_extremes_20261124/tpo_poor_extremes.py',
  claimText: res ? res.text : 'NOT SHOWN, UNDERPOWERED (row 82, run 2026-11-24, recorded 2026-12-10): NQ RTH 2023-04..2025-05-16. A poor high / low (>= 2 thirty-minute TPO periods at the extreme, no single-print tail) is revisited next session 63-69% vs 51% for a clean extreme RAW, but the poor extreme sits much closer to the next open (0.27-0.30 vs 0.47 ADR20); at matched distance the gap is -2 to -8 points (Sierra-row definition -2.34 pp, CI -14.5..+9.6, n 50 poor). Detectable gap only 16-23 points (2 years). No ledger look was logged at the time (Gemini ran read-only).',
  unblockCondition: res ? res.next : 'A larger test on 2016-2022 (never read for this idea), distance-matched, as a target; Neon critique of the plan first (user 2026-12-10).' });
console.log('claim recorded'); process.exit(0);
