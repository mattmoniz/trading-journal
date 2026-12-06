# The stacked score: do our weak leans add up to a trade? (walk-forward on 2016-2025)

Register row 327. Family / claim `stacked_score_20261205`. Runner `scripts/edge_plan/stacked_score.py`. Drafted 2026-12-05
21:31 ET. User, 2026-12-05 evening: "I here that renaissance technologies uses this in their strategies / What does this mean
and how ca we try and use it?" with a pasted description of adding many weak signals into one forecast, and "Is this actually
something we can work with? Im not sure which signals. You might have to work all night on this one". Sections 1 to 9 are
FROZEN at the commit that adds this file, before any forecast is scored against an outcome. Results go in section 10.

## 1. The question

Each lean we have found is weak. Added into one score, read a few times a day and held for hours, do they pay after costs,
and do they pay MORE than the two edges we already have (the strong open and the cash-hours break trade)? Second use: does
the same score pick the better break trades?

## 2. What has already been seen (disclosed)

- The signals below were chosen knowing the 2016-2025 results of single-signal tests: going with a break paid a little
  (rows 310, 322, 325), fading levels lost (rows 308, 310, 317), the open's push carries (rows 295-309), a quiet night leaned
  the day its way on 2016-2025 and not on 2010-2016 (rows 324, 326), a busy night means a bigger day, not a direction
  (row 324). So a walk-forward on the same years is NOT a clean test of the list. A pass here means "worth one look at years
  it has not seen", not a tested edge.
- The break trades of 2016-2025 used in section 6 are the saved in-sample reference of row 325 (look 939).
- No bar of 2010-03-11..2016-09-08 and no bar after 2025-05-16 is opened for this family.

## 3. Data

NQ full-history stitched 1-minute bars, trade dates 2016-09-09..2025-05-16. ES, same window, is the second market and feeds
one signal (NQ against ES). Sessions: row 322's filter (cash session of at least 385 bars, night of at least 300 bars, one
contract, not thin, an ADR20). Bars are stamped at their start; a decision at clock t uses only bars that started before t.

## 4. The signals (28, all known at the decision time; prices in units of that session's ADR20)

- **Direction leans (9):** `night` 18:00 open to the 09:29 close; `cash` 09:30 open to now; `last30` the last 30 minutes;
  `prev_cash` the prior session's cash move; `prev5` the last five sessions' close-to-close move; `es_rel` NQ's session move
  minus ES's; `flow_cash`, `flow_night`, `flow30` = (volume at the ask minus at the bid) / (their sum) over those spans.
- **Efficiency (1):** `eff_cash` = net cash move / sum of the absolute one-minute moves (the kind of reading the strong open uses).
- **Position (9):** `p_on`, `p_pd`, `p_ib` = where price sits against the overnight range, the prior cash session's range and
  the first-hour range (distance from the middle / width, clipped at 2; `p_ib` is zero before 10:30); `out_on`, `out_pd`,
  `out_ib` = +1 above that range, -1 below, 0 inside; `p_vwap` distance from the cash VWAP; `p_day` position in today's
  cash range so far; `p_pdc` distance from the prior cash close.
- **State (4, unsigned):** `v_night` the night's volume rank against the prior 60 sessions (row 321's reading); `v_cash` the
  cash volume so far, same ranking at the same clock; `r_day` today's cash range so far, same ranking; `r_adr` ADR20 over
  its median of the prior 250 sessions.
- **Combinations (5):** `eff_cash x v_cash`, `night x v_night`, `cash x r_adr`, `out_on x v_night`, `last30 x r_day`.

A missing value is set to the training mean. Each signal is standardized with the training sessions' mean and spread and
clipped at 4.

## 5. Test 1: the score as its own trade (frozen)

- **Decisions.** 09:35, 10:00, 10:30, 12:00, 14:00. Each forecasts the move from that bar's open to the next decision's open
  (the last one to the 15:59 close), divided by that span's training spread.
- **Model.** Ridge regression, one shared set of weights plus a set per decision time penalized 3 times as hard, a mean per
  decision time. The penalty is one of 10, 30, 100, 300, 1000, 3000, 10000, chosen inside each training set (fit on its
  first 70%, lowest squared error on its last 30%, ties to the larger), then refit on all of it.
- **Walk-forward.** `validate.purged_walk_forward`, 9 blocks in time order, each forecast by a model fitted only on the
  sessions before its block (at least 200). The first block is never forecast.
- **Rule.** At each decision: long or short one unit in the forecast's direction when the forecast's size is in the top third
  of the training sessions' fitted sizes for that decision time; otherwise flat. Flat at the 15:59 close.
- **Cost.** 0.5 point for every unit of position change (1 point a round trip), at today's range (ADR20 910.4).
- **Counted.** Dollars a session on one MNQ (2 x 910.4 x the mean of the daily net in ADR units, days with no trade
  included) above zero, one-sided, p = the larger of the day-block and month-block bootstrap (`V.p_one`).
- **The yardstick ("what we already have").** The same recipe with four signals only: `eff_cash`, `cash`, `out_on`,
  `out_ib`. The increment = the full score's daily net minus the yardstick's, same days.
- **SHOWN** = p under the Holm bar AND dollars above zero in both halves (split 2021-01-01) AND the same recipe on ES above
  zero AND the increment above zero with one-sided p under 0.05.
  **NOTHING NEW** = the first three hold and the increment does not. **NOT SHOWN** = otherwise.

## 6. Test 2: the score as a picker of break trades (frozen)

- **Trades.** Row 325's cash-hours break trades on NQ 2016-2025 (overnight range and first-hour range, with the break, quarter
  stop), each with its saved net after a 1-point cost.
- **Model.** The same 28 signals read at the entry bar, the signed ones multiplied by the trade's side, plus `is_ib`
  (first-hour range or overnight range), `dist` (the range distance over ADR20) and `late` (minutes since 09:30 / 390).
  Plain ridge, same penalty choice, same walk-forward by session.
- **Rule.** A trade is TAKEN when its forecast is at or above the training median of fitted forecasts.
- **Counted.** Dollars a trade of TAKEN minus SKIPPED above zero, one-sided, days (then months) resampled whole with both
  groups together.
- **SHOWN** = p under the Holm bar AND the difference above zero in both halves AND above zero in 2023-25. **NOT SHOWN** =
  otherwise.

Holm across the two tests at 0.05: the smaller p must be under 0.025, the other under 0.05.

## 7. Described, no verdict

Each signal's own rank correlation with the next move; the fitted weights (which signals carry it); each
decision time; each year and 2023-25; always in the market by the forecast's sign; the top tenth of forecast sizes; entry one
minute late; shallow boosted trees in place of the ridge; the whole recipe rerun on labels shuffled by day (200 times);
day-to-day spread and dollars over spread squared (the evaluation measure) for the score, and for TAKEN against all break
trades. Not done here: hidden-state regime models, an overnight twin (rows 321 and 323 found no direction in overnight
shapes; recorded as not tested for the score), other markets, other decision times.

## 8. Power and odds (before the run)

Computed by `stacked_score.py power` from the spread of the segment moves alone (no forecast scored) and added to section 9
before the run. My odds before the run: Test 1 SHOWN about 1 in 4 (most of our leans are one lean, "going with the move",
and the yardstick already holds it); NOTHING NEW about 1 in 3; Test 2 SHOWN about 1 in 6.

### 8a. Figures (look 946, `power`; spreads only, no forecast scored; added before the run)

2,142 sessions (2016-10-07..2025-05-16), 1,904 of them forecast (the first block of 238 only trains). Spread of the five
segment moves: 0.21 / 0.19 / 0.27 / 0.25 / 0.30 of ADR20. In position a third of the time the daily spread is about 580
dollars on one MNQ at ADR20 910.4, so the standard error is about 13.3 dollars a session.

| Test 1: if the true edge is | found at the Holm bar (one-sided 0.025) |
|---|---|
| 10 dollars a session | 11% |
| 20 (the strong open's size) | 32% |
| 30 | 62% |
| 40 (the break book's size) | 85% |

Test 2: 4,063 break trades, about 3,611 forecast, spread 464 dollars a trade, standard error of TAKEN minus SKIPPED about 17
dollars. A gap of 25 dollars a trade is found 31% of the time, 50 dollars 84%. The book pays 25 a trade, so a gap of 50 means
TAKEN holds all of it.

Input check (no outcome): no missing segment move; at most 2.7% of a signal missing. The 28 signals are not 28 different
things: at 10:00 they hold about 6.5 independent directions (5.1 among the direction and position signals), and the first
direction alone holds a third of their spread. Two pairs are the same thing at 10:00 (`last30` = `cash`, `flow30` =
`flow_cash`); the ridge splits the weight.

## 9. Next steps (frozen)

- **Test 1 SHOWN.** Freeze the weights fitted on all of 2016-2025. Then, in order: (1) ask for one look at 2010-2016 with the
  frozen weights, with its power stated; (2) a paper log in Models; (3) Sim1 only by the roster's joining rule.
- **NOTHING NEW.** The strong open and the break trade stay as they are. The score is parked.
- **NOT SHOWN.** Parked with its autopsy in the register. The next form to try is breadth (the same recipe across MES, M2K
  and spreads), not more signals on NQ.
- **Test 2 SHOWN.** A registered size rule for the break trade's paper log (bigger on TAKEN), judged forward. Not a change to
  the trade's rule. **NOT SHOWN.** The break trade is traded unfiltered.
- No weight, signal, cut or decision time is changed after the run under this family. A change is a new family.

