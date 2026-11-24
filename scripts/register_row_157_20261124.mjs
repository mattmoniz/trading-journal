// Row 157: bar POC escape, 15m/60m bars, 60/240m holds, SEALED window (prereg docs/POC_ESCAPE_LONG_HOLD_PREREG_20261124.md + amendment 1; looks 509 check, 510 sealed). Every call awaited (hr-060).
import { readFileSync, writeFileSync } from 'node:fs';
import { recordClaim } from './record_claim.mjs';
console.log('claim', (await recordClaim({
  slug: 'poc_escape_long_hold_20261124', sourceFile: 'docs/POC_ESCAPE_LONG_HOLD_PREREG_20261124.md', sourceDate: '2026-11-24', sampleSize: 175 + 192 + 162 + 154, rigorStatus: 'day_blocked',
  claimText: 'NOT SHOWN on the SEALED window 2025-05-17..2026-06-14 (spent, look 510). Score = (C - bar POC) / bar value-area width, rolling not-exhausted gate, pooled rolling tail cutoffs, cost 2 pts. ' +
    'Counted (60m hold, Holm 0.10, all UNDERPOWERED, MDE 11-14 pts): RTH 15m-bar long -0.5 pts (N 175), short -12.0 (N 192); RTH 60m-bar long +7.6 (N 162, p 0.075 unadjusted, halves -5.4 / +20.5), short -5.0 (N 154). ' +
    'Descriptive: Globex 60m-bar 240m long +9.4 (CI 0.05..18.7, N 198) but the open-anchored control is +8.4, i.e. mostly the 2025-26 up-drift (longs beat shorts in almost every cell); RTH 240m cells N 51-78, MDE 35-48 pts. ' +
    'Data caveat: the tick store holds the thin back month (NQU25) on 2025-06-05..06-13; dropping those 7 dates and the 20 sessions whose baselines include them changes no sign or verdict.',
  status: 'PROVISIONAL', unblockCondition: 'POC escape is now NOT SHOWN at 5m/15m/60m bars and 15m/60m/240m holds; only a new mechanism with its own prereg reopens it (any test must control for market drift, e.g. long and short pooled or a drift-matched placebo)',
})).slug ?? 'ok');
const p = 'docs/IMPROVEMENT_REGISTER_20261104.md'; let t = readFileSync(p, 'utf8');
if (!t.includes('| 157 |')) {
  const row = '| 157 | BAR POC ESCAPE, LONGER HOLDS (15m / 60m bars, 60m / 240m holds; prereg `docs/POC_ESCAPE_LONG_HOLD_PREREG_20261124.md` + amendment 1 after Argon review; looks 509-510, SEALED spent; claim `poc_escape_long_hold_20261124`) | NOT SHOWN: no counted cell passes (best RTH 60m-bar long +7.6 pts, p 0.075 unadjusted, unstable halves); all counted cells UNDERPOWERED (MDE 11-14 pts); longs beat shorts almost everywhere = 2025-26 up-drift, matched by the open-anchored control | Whether escape from a bar\'s volume node predicts the next 1-4 hours above the 2-point cost | None scheduled; a new mechanism needs its own prereg with a drift control | Underpowered null: parked, not retired (co-025) | PARKED |\n';
  t = t.replace('Review: when any row', row + '\nReview: when any row'); writeFileSync(p, t);
}
process.exit(0);
