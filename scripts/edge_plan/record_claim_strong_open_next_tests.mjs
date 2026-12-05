// Claims at registration (co-023), 2026-12-05: register rows 306 / 307 / 308 (docs/STRONG_OPEN_NEXT_TESTS_PREREG_20261205.md). No outcome read yet.
import { recordClaim } from '../record_claim.mjs';
const base = { rigorStatus: 'not_checked', status: 'PROVISIONAL', sourceDate: '2026-12-05' };
await recordClaim({ ...base, slug: 'opening_half_hour_tight_vault_20261205', sourceFile: 'scripts/edge_plan/opening_half_hour_tight_vault.py',
  claimText: 'REGISTERED, NOT RUN (register row 306, spec section 3). The 09:59 opening rule with the stop and target at 0.10 x ADR20: one look at 2011-02..2016-09-08 (minute bars), the family bar (one-sided p under 0.05, at least +0.05, both halves, ES, dollars at ADR20 910, placebo). Not independent of look 865 (same events and entry). User go 2026-12-05: Yes yes, go tight.',
  unblockCondition: 'Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_tight_vault.py run --user-go "<words>" (check stage first, as a separate command).' });
await recordClaim({ ...base, slug: 'clock_times_20261205', sourceFile: 'scripts/edge_plan/clock_times.py',
  claimText: 'REGISTERED, NOT RUN (register row 307, spec section 4). The strong-open recipe (travel over the 29 one-minute bars after a clock event, top / bottom fifth of the prior 60 sessions, enter 29 minutes after, +-0.25 ADR20, 120 minutes) at four clocks: European cash open, the 08:30 pre-open, the last cash hour, the Tokyo open. Screen 2016-2025 NQ, 4 two-sided tests, Holm 0.10; survivors get one look at 2011-2016.',
  unblockCondition: 'Build scripts/edge_plan/clock_times.py (selftest, describe, screen, confirm); the screen logs its look first.' });
await recordClaim({ ...base, slug: 'level_touches_20261205', sourceFile: 'scripts/edge_plan/level_touches.py',
  claimText: 'REGISTERED, NOT RUN (register row 308, spec section 5). First cash-session touches of prior-day high / low / close, overnight high / low, initial-balance high / low and the running VWAP, faded at the next bar open (+-0.25 ADR20, 120 minutes), on 2016-2025 NQ: 9 cells two-sided Holm 0.10, plus one registered split on 09:59-event days (fades on the open side minus against it). Survivors get one look at 2011-2016. A raw-bar test of the level idea, not a replay of the live detectors.',
  unblockCondition: 'Build scripts/edge_plan/level_touches.py (selftest, outcome-free counts into the spec, screen, confirm).' });
console.log('claims recorded'); process.exit(0);
