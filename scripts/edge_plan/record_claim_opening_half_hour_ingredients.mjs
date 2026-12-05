// Claim at registration (co-023), 2026-12-05: register row 305, which ingredient carries the 09:59 opening rule. No outcome read yet.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ slug: 'opening_half_hour_ingredients_20261205', rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceFile: 'scripts/edge_plan/opening_half_hour_ingredients.py', sourceDate: '2026-12-05',
  claimText: 'REGISTERED, NOT RUN (register row 305, docs/OPENING_HALF_HOUR_INGREDIENTS_PREREG_20261205.md). The 09:59 opening rule reads er = travel minus flow. Three tests on 2016-09..2025-05 (in-sample; travel / flow / price change already seen descriptively in rows 295 / 296): H1 flow alone (cumulative aggressor flow) rides with an edge (one-sided, MDE ~0.08); H2 ratio vs travel per session (they share the position on 95.6 percent of sessions); H3 among travel events, flow with vs against (103 against days, MDE ~0.26). Holm 0.05 over three; ES as a check.',
  unblockCondition: 'Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_ingredients.py run (logs the look first).' });
console.log('claim recorded'); process.exit(0);
