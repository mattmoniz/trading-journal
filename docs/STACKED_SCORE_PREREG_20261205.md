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

## 10. RESULT (look 947, run 2026-12-05 21:40 ET after commits 95e93e18 and 5f9bc368): Test 1 NOTHING NEW; Test 2 SHOWN, narrowly

One scoring, the frozen recipe, nothing changed. A dry run on labels shuffled by day came first (the real-data code path, no
real forecast scored). Recounts after the run (look 948): 1,950 of 1,950 signals on 150 trades equal a plain recount from the
raw bars, 2,142 of 2,142 daily nets equal a plain loop, 200 of 200 first-segment moves equal the raw bars.

### Test 1: the score as its own trade (1,904 sessions, 2017-09-21..2025-05-16, one MNQ at ADR20 910.4)

| | $ a session | 90% interval | one-sided p | halves | 2023-25 | spread a day |
|---|---|---|---|---|---|---|
| **NQ, the full score (28 signals)** | **+28.56** | +7.41, +49.96 | **0.0129** | +22.60 / +32.99 | +44.02 | 564 |
| NQ, the yardstick (4 signals we already trade on) | +22.56 | +0.69, +44.76 | 0.0449 | -5.38 / +43.38 | +46.36 | 578 |
| **NQ, the increment (full minus yardstick)** | **+6.00** | -13.27, +25.26 | **0.3071** | +27.98 / -10.39 | -2.33 | 506 |
| ES, the full score | +7.01 | -16.31, +30.58 | 0.3109 | -15.96 / +24.12 | +43.04 | 621 |
| ES, the yardstick | +27.28 | +4.48, +50.64 | 0.0249 | +23.30 / +30.24 | +21.12 | 603 |
| ES, the increment | -20.27 | -44.58, +3.11 | 0.92 | -39.26 / -6.12 | +21.92 | 626 |

**Verdict by the frozen rule: NOTHING NEW.** The score pays, and it is not noise: on labels shuffled by day 200 times the
same recipe reads -6.39 on average (spread 11.94) and reached +28.56 once in 200. But a score of four signals pays about the
same. The other 24 added 6 dollars a session on NQ (p 0.31) and took 20 away on ES.

- Traded on 74% of days, 1.55 segments a day, about one round trip a day. Always in the market by the forecast's sign:
  +40.34 on twice the spread (1,037). The top tenth of forecast sizes: +2.75.
- By decision time (gross dollars a session, wins, rank correlation of forecast and move): 09:35 +17.5, 55.8%, 0.060;
  10:00 +4.6, 51.7%, 0.012; 10:30 +10.9, 58.4%, 0.068; 12:00 -2.5, 51.6%, -0.010; 14:00 -0.1, 51.6%, 0.014. The money is in
  the first hour; from noon the score has nothing. ES shows the same 10:30 decision (+13.5, 58.2%, 0.072) and little else.
- By year: 2017 -2.0, 2018 +17.3, 2019 +71.1, 2020 -14.2, 2021 +36.6, 2022 +3.3, 2023 +21.8, 2024 +42.2, 2025 +108.3.
- The penalty chosen was the heaviest on the grid in 6 of 8 blocks: the fit kept asking to trust the weights less.
- Largest shared weights: NQ against ES (with), efficiency of the cash move (with), yesterday's cash move (against), the
  cash move (with), the night's move on a busy night (with), order flow since the open (with). Largest single-signal rank
  correlations: efficiency 0.046, cash move 0.046, NQ against ES 0.037, outside the overnight range 0.034, flow 0.032.
  All "go with the move". The 28 signals hold about 6.5 independent directions.
- One minute late on every entry: +23.64 (p 0.037). Shallow boosted trees in place of the ridge: +26.60 (p 0.035), no
  better.

### Test 2: the score as a picker of break trades (3,611 trades, 2017-09-25..2025-05-16)

| | N | $ a trade | targets / stops / time | risk $ | $ per $ risked |
|---|---|---|---|---|---|
| **TAKEN** (forecast at or above the training median) | 1,775 | **+39.80** | 14.1% / 66.2% / 19.7% | 272 | 0.146 |
| **SKIPPED** | 1,836 | **+6.29** | 16.2% / 74.5% / 9.3% | 201 | 0.031 |
| **TAKEN minus SKIPPED** | | **+33.50** [+6.42, +60.41], one-sided p **0.0234** | | | |

**Verdict by the frozen rule: SHOWN.** Halves +36.90 / +30.71, 2023-25 +30.55. The Holm bar was 0.025, so it passed
narrowly. Shuffled labels 200 times: the gap reads +0.33 on average (spread 15.5) and reached +33.50 three times in 200.

Audit (looks 948, 950; post hoc descriptions, no verdict):

- **Not a bet-size effect.** TAKEN trades are bigger (wider ranges, so wider stops), which is why the forecast's rank
  correlation with the result is negative (-0.099): the many stopped trades lose more. With every trade scaled to the same
  risk the gap is the same: +33.33 [+7.62, +58.48], two-sided p 0.035.
- **By forecast fifth, low to high:** +3.45, +12.68, +24.66, +19.14, +53.91 a trade.
- **Both ranges, both sides:** first hour +41.17 against +5.28; overnight range +38.60 against +7.47; longs +46.92 against
  +14.46; shorts +29.48 against -1.77. TAKEN is ahead in 6 of 9 years (behind in 2017, 2020, about level in 2024).
- **What TAKEN is:** breaks that carry price outside yesterday's cash range and away from yesterday's close, in the night's
  direction (position against yesterday's range +0.82 against +0.04; against yesterday's close +0.57 against +0.07; the
  night's move +0.26 against -0.09; the break bar closing outside the overnight range 70% against 37%). SKIPPED is a break
  inside yesterday's range, against the night.
- **Evaluation race (+3,000 before a 2,000 trailing limit, one MNQ):** the whole book passes 38.3% (strict 29.8%); TAKEN
  only passes 45.5% (36.7%); on 2023-25, 37.8% (28.2%) against 49.2% (42.3%). TAKEN makes +37 a session of the book's +43 on
  a spread of 554 instead of 711. Better, and still under the strong open alone (54.9%).

### What it is and is not

The signals were chosen knowing these years, so this is a walk-forward on years already seen, passed at 0.023 against a
bar of 0.025. It is a lead with a mechanism, not a tested edge.

### Next steps (by the frozen section 9)

- **Test 1 NOTHING NEW:** the score as its own trade is parked. The strong open and the break trade stay as they are.
- **Test 2 SHOWN:** the weights are frozen (`scripts/edge_plan/stacked_picker.py`, `stacked_picker_frozen.json`, fitted
  once on all 4,063 trades of 2016-2025, look 951). Each trade of the break trade's paper log gets TAKEN or SKIPPED from
  them (row 328). It is logged, not used for size: six weeks of trades cannot judge a gap of 33 dollars.
- **The one timely test left, on the user's go only:** the frozen weights on the 2,987 break trades of 2010-2016. That
  window was read once for the break trade itself (look 941) and row 325 said no variant would be read there under that
  go, so this needs a new go and is counted as a second look at those trades. Power: a gap of the seen size is found about
  57% of the time, half of it 23%, nothing 5%. My odds: about 1 in 3.
