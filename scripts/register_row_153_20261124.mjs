// Row 153: B2 RTH short signal traded as a fade, sealed + forward, ONE counted test (prereg docs/BAR_DELTA_B2_RTH_FADE_PREREG_20261124.md; looks 503 check, 504 sealed spent, 505 forward). Every call awaited (hr-060).
import { readFileSync, writeFileSync } from 'node:fs';
import { recordClaim } from './record_claim.mjs';
console.log('claim', (await recordClaim({
  slug: 'bar_delta_b2_rth_fade_20261124', sourceFile: 'docs/BAR_DELTA_B2_RTH_FADE_PREREG_20261124.md', sourceDate: '2026-11-24', sampleSize: 39, rigorStatus: 'day_blocked',
  claimText: 'NOT SHOWN. B2 RTH short signal traded as a fade (long at next open, exit 15 bars, cost 2.0 pts), sealed 2025-05-17..2026-06-14 + forward 2026-06-15..2026-11-23, one counted test. ' +
    'POOLED N 39 on 33 days: net -0.353 ATR (-3.38 pts, -$6.77/trade), gross -1.38 pts, day-block CI [-0.921, 0.216] ATR, one-sided p 0.896, MDE 9.8 pts (UNDERPOWERED). ' +
    'Sealed N 30: net +0.81 pts but -0.122 ATR (the two units disagree), gross +2.81; forward N 9: net -17.4 pts, gross -15.4. Ex-3-best-days -0.746 ATR; placebo95 +0.316. ' +
    'The explore gross of +6.64 pts (N 55) did not hold: the pooled gross is -1.38, so the explore cell was selection (winner curse). Cost 3.0 sensitivity -0.455 ATR. Underpowered null: PARKED, not retired.',
  status: 'PROVISIONAL', unblockCondition: 'no further B2 RTH reads before about 2027-06 (about 30 new signals); retire only after two powered pre-registered nulls (co-025), which B2 RTH cannot reach in under years',
})).slug ?? 'ok');
const p = 'docs/IMPROVEMENT_REGISTER_20261104.md'; let t = readFileSync(p, 'utf8');
if (!t.includes('| 153 |')) {
  const row = '| 153 | B2 RTH SHORT SIGNAL TRADED AS A FADE (follow-up to row 152, user "go for it" 2026-11-24; prereg `docs/BAR_DELTA_B2_RTH_FADE_PREREG_20261124.md`; looks 503 explore check, 504 sealed spent, 505 forward; claim `bar_delta_b2_rth_fade_20261124`) | NOT SHOWN: pooled N 39 net -0.35 ATR (-3.4 pts), gross -1.38 pts, CI [-0.92, +0.22], p 0.90, UNDERPOWERED (MDE 9.8 pts); sealed N 30 gross +2.8, forward N 9 gross -15.4; the explore +6.64 gross was selection | Whether the one explore cell with a favourable fade gross held on untouched data | None scheduled; a re-read of B2 RTH needs about a year of new signals (~2027-06) | An underpowered null cannot retire; retire only after two powered pre-registered nulls (co-025) | PARKED |\n';
  t = t.replace("Review: when any row", row + "\nReview: when any row"); writeFileSync(p, t);
}
process.exit(0);
