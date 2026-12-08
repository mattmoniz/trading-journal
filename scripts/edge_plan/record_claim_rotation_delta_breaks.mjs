// Row 388 RESULT (registration claim recorded 2026-12-08 07:10, replaced by this) (2026-12-08): docs/ROTATION_DELTA_SHORT_BREAKS_PREREG_20261208.md.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'unchecked', status: 'NOT_SHOWN', sourceDate: '2026-12-08', slug: 'rotation_delta_short_breaks_20261208', sourceFile: 'scripts/edge_plan/rotation_delta_breaks.py',
  claimText: "NOT SHOWN (row 388, look 1054, NQ 2016-10..2025-05; the user's idea): break and run's SHORT breaks, top third against bottom third of the cumulative delta share of the rotation into the break: +28.60 dollars a trade (90% -21.57..+78.94, p 0.37; thirds +42.75 / -12.74 / +14.15; 613 trades a third). Described, one of eight cuts: overnight-range short breaks +88.81 (p 0.04, halves +123.77 / +95.00; +59.86 against -28.96); first-hour-range shorts +0.05; longs by trade-date flow +64.06 (p 0.015). Parked; a lead at most.",
  unblockCondition: "Only on the user's go: ONE registered look at 2011-2016 overnight-range short breaks for the same cut." });
console.log('claim recorded'); process.exit(0);
