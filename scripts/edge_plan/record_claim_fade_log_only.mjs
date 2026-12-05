// Claim at registration (co-023), 2026-12-05: register row 316 (docs/FADE_LOG_ONLY_REPLAY_PREREG_20261205.md). Counts read, no result.
import { recordClaim } from '../record_claim.mjs';
await recordClaim({ rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-05', slug: 'fade_log_only_switch_20261205', sourceFile: 'scripts/fire_sim/fade_log_only_replay.py',
  claimText: 'REGISTERED, NOT RUN (register row 316). Combined-book replay (hr-073) of one change: every _FADE setup outside the 13 SIM_FORWARD_TEST types goes log-only on Sim1. Champion engine with every live gate, run with and without the fade fires stood down at the lowest precedence. Counts: 10,667 fires on 107 sessions 2026-07-09..2026-12-04; 7,204 fade fires across 189 types, of which the champion takes 222. Reading fixed before the result: HELPS or NEUTRAL = switch (the ten-year result decides), HURTS (90 pct day-block interval below zero) = do not switch now.',
  unblockCondition: 'Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/fire_sim/fade_log_only_replay.py run (logs its look first).' });
console.log('claim recorded'); process.exit(0);
