// Row 152 registration + result: B1/B2 bar-delta directional test (prereg docs/BAR_DELTA_B1_B2_PREREG_20261124.md). The run look (tests=8) was logged by the run itself. Every call awaited (hr-060).
import { readFileSync, writeFileSync } from 'node:fs';
import { recordClaim } from './record_claim.mjs';

const src = 'docs/BAR_DELTA_B1_B2_PREREG_20261124.md';
const common = 'EXPLORE 2023-04-10..2025-05-16, NQ 1-minute bars, MNQ cost 2.0 points round trip, day-block bootstrap 10,000, Holm 0.10 over 8 cells (look logged by the run). NO cell reached a lead. ';
console.log('claim B1', (await recordClaim({
  slug: 'bar_delta_b1_20261124', sourceFile: src, sourceDate: '2026-11-24', sampleSize: 303 + 144 + 519 + 235, rigorStatus: 'day_blocked',
  claimText: 'B1 compressed breakout + same-time-of-day delta z, directional test h=10 bars. ' + common +
    'Net per signal: RTH long -0.063 ATR (-1.45 pts, N 303, CI [-0.303,0.161]); RTH short -0.329 ATR (N 144, CI [-0.694,0.028]); Globex long -0.614 ATR (N 519, CI [-0.813,-0.419]); Globex short -0.658 ATR (N 235). ' +
    'GROSS before cost: RTH long +0.55 pts, RTH short -0.23, Globex long -0.54, Globex short +0.26, so Globex net is cost-dominated (ATR is small there), not evidence that fading works. NOT SHOWN, parked (one powered null; the fade sign is NOT tested here).',
  status: 'PROVISIONAL', unblockCondition: 'a separately pre-registered fade or a rolling-distribution re-spec on untouched data; otherwise a second powered null retires it (co-025)',
})).slug ?? 'ok');
console.log('claim B2', (await recordClaim({
  slug: 'bar_delta_b2_20261124', sourceFile: src, sourceDate: '2026-11-24', sampleSize: 65 + 55 + 266 + 270, rigorStatus: 'day_blocked',
  claimText: 'B2 absorption reversal at a VWAP extreme, directional test h=15 bars. ' + common +
    'RTH long: N 65, net +0.035 ATR (+1.24 pts, gross +3.24), CI [-0.580,0.631], UNDERPOWERED (MDE 9.2 pts). RTH short: N 55, net -1.017 ATR (-8.64 pts, gross -6.64), CI [-1.636,-0.437], UNDERPOWERED (MDE 7.1 pts); ' +
    'the only cell whose GROSS is clearly negative, i.e. the only lead for a SEPARATE fade prereg (N 55, 1 of 8 cells, post hoc, not a finding). Globex long N 266 net -0.512 ATR (gross +0.14 pts); Globex short N 270 net -0.552 ATR (gross +0.18). ' +
    'The feedback claim that B2 shows real positive expectancy is NOT supported on explore. Sensitivities (cost 3.0 pts, volume-flagged sessions removed) change no verdict.',
  status: 'PROVISIONAL', unblockCondition: 'B2 RTH short-fade as ONE pre-registered cell on untouched data (needs the user go); B2 RTH needs about 1 signal per 4 days so a forward read takes months',
})).slug ?? 'ok');

const p = 'docs/IMPROVEMENT_REGISTER_20261104.md';
let t = readFileSync(p, 'utf8');
if (!t.includes('| 152 |')) {
  const row = '| 152 | BAR-DELTA MODELS B1 / B2 (outside review of the liquidity pull, user 2026-11-24 "write the preregistration" / "run it"; prereg `docs/BAR_DELTA_B1_B2_PREREG_20261124.md`; claims `bar_delta_b1_20261124`, `bar_delta_b2_20261124`; 8 cells, explore only) | NOT SHOWN, no lead at Holm 0.10: B1 net -0.06..-0.66 ATR; B2 RTH long +0.04 (N 65), RTH short -1.02 (N 55, gross -6.6 pts), Globex both -0.5; Globex nets are cost-dominated (gross about 0). Both RTH B2 cells UNDERPOWERED | Whether bar-level delta plus a VWAP-extreme trap has any direction at MNQ friction | Optional: ONE pre-registered B2 RTH short-fade cell on untouched data (user go); otherwise none | One powered null parks; retire only after two pre-registered nulls with MDE <= 0.015 ADR20 (co-025); B2 RTH cannot reach that power on 2 years of data | PARKED |\n';
  t = t.replace("Review: when any row", row + "\nReview: when any row");
  writeFileSync(p, t);
}
process.exit(0);
