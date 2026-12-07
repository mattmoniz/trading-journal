// Row 381 RESULT (look 1043, 2026-12-07 18:48 ET): docs/EDGE_ROTATION_PREREG_20261207.md section 6.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'checked', status: 'PROVISIONAL', sourceDate: '2026-12-07', slug: 'edge_rotation_20261207', sourceFile: 'scripts/edge_plan/edge_rotation.py',
  sampleSize: 127953,
  claimText: "RUN 2026-12-07 (look 1043), 56 saved rule books, 127,953 trades, NQ 2016-10..2025-05, six time scales, two-sided, Holm 0.10: a rule's results COME BACK at one day (gap ON minus OFF -0.049 of its own spread, p 0.0005, Holm 0.003, halves -0.038 / -0.058) and one week (-0.023, Holm 0.010); same day, month, year NOT SHOWN, quarter a lean the same way; nothing carries on. 36 of 54 rules, all three families, every year 2017-2024, every weekday; second method equal. IN-SAMPLE LEAD: row 352 saw the break trade's version shrink to a seventh on 2010-2016.",
  unblockCondition: "The user's go for ONE 2010-2016 look across the library with the frozen 1-day and 1-week switches (OPEN_DECISION edge_rotation_vault_look_20261207); review J239." });
console.log('claim recorded'); process.exit(0);
