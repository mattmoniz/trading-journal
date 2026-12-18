# OOB ORB with a stop that fits the $200 cap: register row 684 (FROZEN 2026-12-17 21:16 ET, before any outcome is read)

Family `oob_orb_tight_stop_20261217`. Script `scripts/statbook/oob_tight_stop.py`. EXPLORE only.

## Why

The user (12-17): "im not sure about oob Orb. Can we improve how it fires and its results".
The live seat stops at the full 30-minute opening range (OR). It must fit the $200 cap on 1 MNQ, which means an OR of 100 pts or less. Today the NQ OR is usually 200 to 400 pts: only 6 of 144 sessions since June fit.
The saved book (row 508) shows the problem:
- With the cap at today's range, 3 trades in 9 years.
- Uncapped, 544 trades (already opened, in-sample).
So the seat is a ghost. The question is whether a SMALLER stop, one that always fits the cap, keeps a positive trade.
That is a different trade from the tested rule, so it gets its own test.

## The rule held fixed (the live scanner's, reused through `lean_test2.oob_day`)

- **OOB day:** the RTH open is above the prior RTH high or below the prior RTH low, on the same contract.
- **Opening range:** 09:30-09:59.
- **Entry:** the next bar's open after the first 1-minute close outside the OR, between 10:00 and 11:29.
- **Exit:** 15:54 bar close at the latest. Stop first when stop and target hit in the same bar. A stop gapped through fills at the bar open (cv-030); a target fills at its level.

One change to the walker: the historical `rng * 2 > 200` raw-point filter is switched off (keyword `width_cap=False`). Every OOB break day is used, because each version below sizes its own stop.

## Versions (4 tested, Holm across the 4)

Units: A = the cash-hours ADR20. That is the 20-session mean of the 09:30-16:00 high-low, from earlier sessions only, the same formula as `noise_band_stop.rth_adr_next()`. Today that formula reads about 650 pts, so the $200 cap on 1 MNQ (100 pts) is about 0.15 A.

| id | stop | target | fires when |
|---|---|---|---|
| V1 | OR midpoint (the stop sits at (ORH+ORL)/2) | 2R | stop distance x today's scale <= 100 pts |
| V2 | 0.14 A from the fill | 2R (0.28 A) | always |
| V3 | 0.14 A from the fill | none, hold to 15:54 | always |
| V4 | 0.10 A from the fill | 2R (0.20 A) | always |

The reference (not tested, printed beside the versions) is the full-OR stop with a 2R target, uncapped. That is the book's version on all break days.

## Money

Today's dollars, 1 MNQ:
- usd = 2 x (pts / A_day x A_now) − 2 x 0.5 slippage − $2 commission.
- Before-cost R is printed beside every dollar figure (cv-147).

## Stats

- **Primary, per version:** mean today's $/trade > 0. One-sided centred stationary bootstrap p (`validate.stationary_boot_p`, 4000 reps). There is at most one trade a day, so a trade is a day.
- **Holm** across V1-V4.
- **Placebo, per version:** the same days, entry minute and bracket with a random side (2,000 draws). p = the share of placebo means >= the real mean (cv-029).
- **Halves:** 2016-10-07..2022-12-31 and 2023-01-01..2025-05-16.

## Verdicts

- **PASS (explore):** Holm p < 0.05, both halves > 0 and placebo p < 0.05.
- **LEAN:** raw p < 0.10 with both halves > 0. It goes on a forward paper log only.
- **NOT SHOWN:** anything else.

A PASS is still EXPLORE: this window was opened before for this setup (rows 479, 480, 508), so it cannot confirm. Nothing switches the seat. A PASS or LEAN goes to the user with a forward paper log. The seat change is the user's call, and decision `oob_orb_starved_by_stop_cap_20261217` stays open.

## Printed beside every result (described only, not tested)

- Trades a year and $/session.
- Worst day and the biggest drop.
- Exit mix (stop / target / time).
- Context splits (user rule 12-14), from prior-close values:
  - VIX9D/VIX above its trailing-250 median (`context_pass.vix_flags`);
  - VXN above its trailing-250 median;
  - relative volume: the 09:30-09:59 volume vs the median of the 20 prior sessions' same window, above 1 or not.

## Power, stated before the run

- Outcome-blind fire counts are printed first (stage `counts`).
- A fixed-bracket trade with stop k and target 2k has an SD of about 1.4k. At k = 0.15 A that is about $270 a trade in today's dollars.
- With about 700 trades, the SE is about $10. The 80% MDE at Holm's 0.0125 is about $32 a trade.
- The uncapped book made about $55 a trade at a full-OR stop. If the edge scales with stop size in A units, a 0.15 A stop would be worth roughly $20-30. That is under the MDE, so LEAN or NOT SHOWN is the likely outcome even if the trade is real.

## Not done here

- No 2010-16 vault look and no sealed window.
- No other entry times or targets beyond the four versions.
- No ES / MES version.

## Amendment (2026-12-17 21:25 ET, after the outcome-blind counts, before any outcome)

The counts stage showed that today's cash-hours ADR20 is 668.5, so 0.15 A = 100.3 pts. That is just over the 100-pt cap, and V2 / V3 fit on only 183 of 840 days because of the rounding.
V2 / V3 move to 0.14 A (about 94 pts today), so they always fit, as the prereg intended ("always").
Nothing else changes.
Outcome-blind counts: 2,218 sessions, 840 OOB break days. V1 fits on 130 days (15/yr). V4 fits on all 840 (98/yr). The reference full-OR stop fits on 19.

## Result (look 1801, 2026-12-17)

Today's cash-hours ADR20 is 668.5. All dollars are today's dollars on 1 MNQ, after $3 cost. 2,218 sessions, 840 OOB break days.

| version | trades | $/trade | p (Holm) | placebo p | halves | verdict |
|---|---|---|---|---|---|---|
| V1 OR-mid stop, 2R | 130 (15/yr) | +11.4 | 0.26 (0.52) | not defined | +11 / +12 | NOT SHOWN |
| V2 0.14 A, 2R | 840 (98/yr) | +9.9 | 0.14 (0.41) | 0.13 | +10 / +9 | NOT SHOWN |
| V3 0.14 A, hold to 15:54 | 840 (98/yr) | +22.2 | 0.077 (0.31) | 0.13 | +24 / +19 | LEAN |
| V4 0.10 A, 2R | 840 (98/yr) | −3.6 | 0.70 (0.70) | 0.27 | −6 / +4 | NOT SHOWN |
| reference: full-OR stop, 2R, uncapped | 840 | +40.7 | 0.03 (not tested) | | +23 / +89 | worst day −$1,633 |

- **V3 detail:** it stops out 607 of 840 times (72%). Worst day −$195, biggest drop $7,472. Trading against the break with the same bracket made −$3.8 a trade.
- **Context, described only:** V3 made +$42.5 on VIX9D/VIX stress days (n 408) vs +$3.0 otherwise (n 432).
- **Audit by a second method:**
  - The reference walk matched the live rule's own walker (oob_day) on 598 of 598 width-capped days.
  - A plain bar loop gave V3 +$22.19 a trade, with halves +23.52 / +18.54.

## Forward (paper only, no orders), frozen 2026-12-17

- `scripts/statbook/oob_tight_stop_forward.py log` runs nightly after build_minutes. It logs V3 from the 2026-12-18 session onward, with blind counts in `public/forward_shadow_counts.json` key `oobTightStopPaper`.
- One read, at 60 trades or 2027-09-30 (FORWARD look first): mean real $/trade > 0 with a one-sided p <= 0.05 = CONFIRMED; positive = SAME SIGN; otherwise BROKEN.
- Power: about $110 a trade at 80%. This read can catch a broken trade; it cannot confirm a ~$20 edge.
