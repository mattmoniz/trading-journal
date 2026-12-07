// Register rows 377 / 378 (docs/HIGHER_TF_PREREG_20261207.md), 2026-12-07: the London close and NQ against ES in the first hour.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-07', slug: 'higher_tf_20261207', sourceFile: 'scripts/edge_plan/higher_tf.py',
  claimText: "REGISTERED 2026-12-07 17:39, NOT RUN. Four counted tests on NQ (+ ES) 2016-09-09..2025-05-16, two-sided, Holm 0.10: LC1 / LC2 the morning move at the London close (16:30 London) held 120 minutes, all / strong mornings; RS1 / RS2 NQ against ES 09:30-10:29 relative strength, 10:30 to 15:55, the spread / the NQ leg, strong days.",
  unblockCondition: 'Run the one look (higher_tf.py run) after the outside review.' });
console.log('claim recorded'); process.exit(0);
