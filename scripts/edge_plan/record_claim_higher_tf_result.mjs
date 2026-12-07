// Rows 377 / 378 RESULT (look 1037, 2026-12-07 17:42 ET): docs/HIGHER_TF_PREREG_20261207.md section 5.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'checked', status: 'PROVISIONAL', sourceDate: '2026-12-07', slug: 'higher_tf_20261207', sourceFile: 'scripts/edge_plan/higher_tf.py',
  sampleSize: 667, evPerTrade: 83.85,
  claimText: "RUN 2026-12-07 (look 1037), NQ 2016-09..2025-05, Holm 0.10 over 4: nothing SHOWN. LC1 London close all days NOT SHOWN, powered null (+0.009 ADR20, p 0.20). LC2 strong mornings LEAN (+0.025, p 0.072) but the clock control on 152 clock-gap weeks is negative: a re-cut of rows 300 / 320, parked. RS1 NQ-ES spread LEAN (+0.018, p 0.095), fading by era. RS2 NQ leg LEAN (+0.048 = +$84/trade at ADR 910.4, p 0.087), mostly 2023-25 (both sides beat drift).",
  unblockCondition: "RS1/RS2: the user's go for ONE 2010-2016 look or the held-back year 2025-05-17..2026-06-14 (OPEN_DECISION higher_tf_rs_next_look_20261207)." });
console.log('claim recorded'); process.exit(0);
