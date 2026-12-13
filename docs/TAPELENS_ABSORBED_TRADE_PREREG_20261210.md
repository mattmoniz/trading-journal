# TapeLens absorbed bars as a trade: pre-registration (FROZEN 2026-12-10, before any scoring)

Register row 439. Family / claim slug `tapelens_absorbed_trade_20261210`. Script `scripts/tape_state/absorbed_trade.py`.

## Why

The user asked how to read the TapeLens Sierra studies in a trade, then pointed out that the evidence was "12 days and no stop".
The only lean so far (claim `tape_lens_absorbed_rth_lean_20261210`, looks 1184/1185, 12 explore days 2026-11-23..12-09) is a 10-bar close-to-close
drift: after an RTH ABSORBED bar, price went the defender's way (+15.6 ticks, 10 of 12 days). That is not a trade: there was no stop, no costs, and
overlapping events counted many times. This test turns it into one trade rule and runs it on days never read for this family.

Mechanism: an absorbed bar is busy, heavily one-sided trading that did not move price. Someone with size is taking the other side at that price and
refilling. If they stay, the aggressors who could not move price are trapped and must exit through the defender (a forced trade), so price moves the defender's way.
The defender's own wrong price is the bar's far extreme: trading beyond it means the wall broke.

## Data

NQ 500-volume bars rebuilt from the tick store and the recorded Sierra order book (`scripts/tape_state/replay_tape_state.py`), classified with the
exact TapeLens rules (`scripts/tape_state/states.py`, mirrored in `TapeLens.cpp`; parity-reviewed 2026-12-10).
- TEST window (verdict): trade dates 2026-07-24 .. 2026-11-20 (about 84 trading days). Never read for any outcome of this family.
  2026-07-10 .. 07-23 build the time-of-day baselines only and are not scored.
- EXPLORE window (already read, reported separately, no say in the verdict): 2026-11-23 .. 2026-12-09.

## The trade (primary arm A, RTH defender)

- Event: a 500-volume bar classified BUYERS ABSORBED (state 3) or SELLERS ABSORBED (state -3) whose START is between 09:35 and 15:45 ET.
- Side: the defender's. State 3 (buyers absorbed) -> SHORT; state -3 (sellers absorbed) -> LONG.
- Entry: market at the first trade after the absorbed bar closes (the next bar's open), filled 1 tick worse.
- Stop: 1 tick beyond the absorbed bar's far extreme (short: bar high + 1 tick; long: bar low - 1 tick). Checked on every trade (tick data).
  Filled 1 tick worse than the stop price, or at the trade price if a trade prints beyond the stop by more than that (cv-030).
  If the entry price is already at or beyond the stop, no trade.
- Exit: the last trade of the 10th bar after the absorbed bar (time exit), or the stop, or 15:59:59 ET, whichever is first. No target.
- One position at a time: events while a position is open are ignored.
- Money: MNQ, $2 per point, $2 commission round trip (server/config/instruments.js, hr-005). Slippage as above.

## Verdict (arm A, TEST window only)

Daily net P&L series over all TEST days (0 on days without a trade). PASS requires all three:
1. mean net $ per trade > 0;
2. the 90% stationary block-bootstrap CI of the mean DAILY net P&L (`scripts/quant/validate.py` block_ci) is above 0;
3. placebo: the same entries, exits and stop distance with the side drawn at random (1,000 draws, seed 0); the real mean per trade beats >= 90% of draws (cv-029).
Otherwise NOT SHOWN. A pass makes it a WATCH-bar lean (paper forward test), never a money trade on its own.

## Reported alongside (no verdict)

- B: the same rule on the comparison group: heavy one-sided RTH bars that were NOT big moves and NOT classified absorbed (does the absorbed label add anything?).
- C: arm A with a 20-bar time exit.
- D: arm A split by `refilled` (defender's side added size back) yes / no.
- E (Globex, aggressor side, hr-039): heavy one-sided non-big bars 18:00-09:25 ET, side = the aggressor's, stop 1 tick beyond the bar's opposite extreme, 10-bar exit.
- The same numbers on the EXPLORE window.

## Power, stated before the run

From the explore window: about 18 absorbed RTH bars a day, fewer as non-overlapping trades (guess 6-8). The 10-bar gross drift was about 3.9 points
per event, very likely inflated (12 days, chosen after looking). Day-to-day spread of the per-trade mean was about 9 points, so over about 84 days the
standard error of the mean per trade is about 1 point and the smallest effect this can show (90% CI, 80% power) is about 2.5 points GROSS.
Costs are about 1.5 points per trade (1 point commission at $2 per point, 2 ticks of slippage). The explore estimate net of costs is about 2.4 points,
right at the detectable size, and a stop cuts some winners. Chance of a PASS if the explore lean is real at half its size: about 1 in 3.
Claude's prior that this passes: about 1 in 4.

## Next-step tree

- PASS -> paper forward test (WATCH bar) on new days from 2026-12-10, judged at 40 trades; Sierra alert on absorbed bars at the user's levels.
- NOT SHOWN with B also near zero -> the absorbed label carries no trade by itself; keep it as a reading aid only; autopsy: was it the stop (compare the stop-free 10-bar drift on TEST), the costs, or no drift at all?
- NOT SHOWN but the stop-free drift is positive on TEST -> the read is real but the far-extreme stop is wrong for it; one new pre-registered stop variant, not a grid.
- Retire only under co-025 (two pre-registered nulls each with MDE <= 0.015 ADR20); this test's MDE (~2.5 points) qualifies as one.
