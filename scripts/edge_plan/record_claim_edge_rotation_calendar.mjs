// Row 382 REGISTRATION (2026-12-07): docs/EDGE_ROTATION_CALENDAR_PREREG_20261207.md.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'unchecked', status: 'PROVISIONAL', sourceDate: '2026-12-07', slug: 'edge_rotation_calendar_20261207', sourceFile: 'scripts/edge_plan/edge_rotation_calendar.py',
  claimText: "REGISTERED 2026-12-07, NOT RUN (row 382; the user: 'Times of day at times of year'): across row 381's 56 saved rule books (NQ 2016-10..2025-05), does a rule's own earlier record show beforehand when it pays by time of day (TD), time of year (TY, calendar month over earlier years) or time of day at a time of year (TDY, block-and-quarter over earlier years)? Three pooled ON-minus-OFF gaps, two-sided, block bootstrap, Holm 0.10.",
  unblockCondition: 'Run scripts/edge_plan/edge_rotation_calendar.py run (one look), then audit.' });
console.log('claim recorded'); process.exit(0);
