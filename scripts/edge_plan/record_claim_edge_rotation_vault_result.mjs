// Row 383 RESULT (look 1047, 2026-12-07 19:23 ET): docs/EDGE_ROTATION_VAULT_PREREG_20261207.md section 7.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'checked', status: 'NOT_SHOWN', sourceDate: '2026-12-07', slug: 'edge_rotation_vault_20261207', sourceFile: 'scripts/edge_plan/edge_rotation_vault.py',
  sampleSize: 95561,
  claimText: "RUN ONCE 2026-12-07 (look 1047; check look 1046, parity look 1044; review J240 safe to spend): row 381's two frozen switches on NQ 2010-03-11..2016-09-08, 54 rule books rebuilt from bars, 95,561 trades, 1,610 days. NOT SHOWN: 1 day +0.001 of a rule's own spread (se 0.010, one-sided p 0.47; 2016-2025 was -0.049), 1 week +0.023 (the other way; 2016-2025 was -0.023). Powered: 5 standard errors from the 2016-2025 size at one day, 2.6 from half. The two periods differ by 4 standard errors at both scales. Second count equal. By year the one-day effect is below zero in every year 2017-2025 and mixed before.",
  unblockCondition: 'Parked as 2016-2025 only. Not to be re-cut on 2010-2016. Whether it is alive after 2025-05 can only be judged on the held-back year (the user\'s go) or forward (the on/off journal, row 177).' });
await recordClaim({ rigorStatus: 'checked', status: 'PROVISIONAL', sourceDate: '2026-12-07', slug: 'edge_rotation_20261207', sourceFile: 'scripts/edge_plan/edge_rotation.py',
  sampleSize: 127953,
  claimText: "2016-2025 ONLY (look 1043; review J239: stands on 2016-2025): across 56 saved rule books a rule's results COME BACK at one day (gap -0.049 of its own spread, Holm 0.006 with the corrected p floor) and one week (-0.023, Holm 0.010); nothing carries on. The same switches on 2010-2016 (row 383, look 1047): NOT SHOWN (+0.001 and +0.023). Present in every year 2017-2025, absent before.",
  unblockCondition: 'Parked as 2016-2025 only (row 383). Alive-now can only be judged on data after 2025-05: the held-back year on the user\'s go, or the forward on/off journal (row 177).' });
console.log('claims recorded'); process.exit(0);
