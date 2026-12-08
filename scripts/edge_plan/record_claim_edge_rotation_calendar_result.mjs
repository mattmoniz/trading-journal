// Row 382 RESULT (look 1045, 2026-12-07 19:02 ET): docs/EDGE_ROTATION_CALENDAR_PREREG_20261207.md section 6.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'checked', status: 'NOT_SHOWN', sourceDate: '2026-12-07', slug: 'edge_rotation_calendar_20261207', sourceFile: 'scripts/edge_plan/edge_rotation_calendar.py',
  sampleSize: 127953,
  claimText: "RUN 2026-12-07 (look 1045), 56 saved rule books, 127,953 trades, NQ 2016-10..2025-05, two-sided, Holm 0.10 over three: a rule's own earlier record does NOT show beforehand when it pays on the calendar. Time of day (a block's past against the rule's own) -0.002 of its own spread (p 0.62); time of year (a calendar month over earlier years) -0.004 (p 0.58); time of day at a time of year (block-and-quarter over earlier years) -0.006 (p 0.26). Second method equal; scrambled-calendar control 0.000. Powered: would have found 0.019 to 0.027 of own spread (0.004 to 0.005 of ADR20, about 7 to 10 dollars a trade). First powered null for each.",
  unblockCondition: 'Parked. Not to be re-cut on 2016-2025 (other blocks, week of month, day of week). A second pre-registered null at this power would retire it (co-025).' });
console.log('claim recorded'); process.exit(0);
