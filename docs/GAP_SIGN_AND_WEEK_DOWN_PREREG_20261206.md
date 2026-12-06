# Two follow-ups on 10 years of bars, written before any result (register rows 343 and 344)

Written 2026-12-06, after 09:06 ET. User, 2026-12-06 after row 342's report ("My next test: whether 'last week was down' improves the
move-size forecast" and "the opening-gap sign for shorts on 10 years is not started"): "Do both".

Families `gap_sign_level_shorts_10y_20261206` (row 343) and `week_down_size_forecast_20261206` (row 344). Scripts
`scripts/edge_plan/gap_sign_level_shorts.py` and `scripts/edge_plan/week_down_size_forecast.py`. Data for both: NQ stitched 1-minute
bars to 2025-05-16 only (the held-back year, the months after it and 2010-2016 are not loaded), NYSE sessions, the day-shape function
of row 341 (`big_days_anatomy.day_table`; hr-022). Sessions on a contract roll are dropped where yesterday's prices are used.

## Correction recorded first (found while registering)

The opening-gap lead of row 341 is not new. Row 89 (2026-11-12) saw it on 85 days of the same account ("gap-down opens +75 a day vs
-383 gap up") and has a forward log (`scripts/day_regime_log.py`, table `day_regime_log`, nightly since 2026-11-13, read once at 60
forward days). Row 341 read mostly the same days, so it is the same lead seen again, not a confirmation. Row 341's sums also covered
the 15 forward days 2026-11-13..2026-12-04 of row 89's log (inside larger groups only: by month, and after 2026-10-12). Row 89's clean
forward window therefore starts 2026-12-07 (noted on row 89). No new live tag is needed: the log already records the gap at 09:30.

## Part 1 (row 343): does the opening gap say whether shorts at prior-day and pivot levels pay?

### 1.1 Question
Row 341 / row 89, five months of the paper account: cash-hours short fires earned after a lower open and lost after a higher open;
long fires showed nothing. Is that a fact about the market, visible on 10 years with a plain stand-in rule?

### 1.2 The stand-in rule (frozen; it is not the live detector, hr-057)
- Levels known before 09:30: yesterday's cash high, low and close, and the floor pivots from them (PP, R1, R2, S1, S2). Eight levels.
- SHORT at a level: the first minute bar from 09:35 to 15:29 ET whose high trades at least one tick through the level while the bar
  before was wholly below it. Sold at the level. One short per level per session. LONG is the mirror (first touch from above).
- Bracket: stop and target both 0.05 of ADR20 from the level (same distance, so the win rate carries no built-in tilt); a stop
  reached in the entry bar counts, a target in the entry bar does not; stop before target inside one bar; a bar that opens beyond the
  stop fills at its open; otherwise out at the close of the 15:54 bar. Cost 1.0 point a round trip. Result in ADR20 units; today's
  dollars = one MNQ at ADR20 910.4.
- Opening gap = 09:30 open minus yesterday's cash close, over ADR20. LOWER below -0.26, HIGHER above +0.31 (row 341's cut points,
  frozen), FLAT between.

### 1.3 Tests (ledger tests = 2)
- PRIMARY, one-sided: short fires after a LOWER open earn more a fire than short fires after a HIGHER open, 2016-10-03..2025-05-16,
  sessions as the unit (sessions resampled in blocks, the kit's stationary index).
- PASS needs: p < 0.05; the difference above zero in both periods (2016-2022, 2023-2025); and the slid-calendar placebo (the gap of
  the session 20 sessions earlier) showing less than half the real difference.
- USEFUL (second test): shorts after a LOWER open are above zero after cost (one-sided p < 0.05 on session sums) and above zero in
  2023-2025.
- Reported, not gating: longs by gap type; each level; the gap in fifths; by year; brackets of 0.03 and 0.10; the result with no
  bracket (marked 30 and 60 minutes after the entry and at the close); the same rule at the first-5-minute and first-hour range
  highs and lows; the share of the total from the best 5 sessions.

### 1.4 Power and odds, said before the read
About 2,150 sessions and roughly 1,000 short fires in each outer gap group: the difference is resolved to about 0.003 of ADR20
(about $5 a fire today). The five-month lead was about $14 a fire. If the stand-in rule behaves like the account's fires, a real
effect of half that size would show. My odds: PASS about 1 in 3; USEFUL about 1 in 6.

### 1.5 What each outcome means
- PASS and USEFUL: put to the user as a candidate rule ("shorts at resistance only after a lower open") for a forward paper log on the
  account's own fires, judged with the other trade-prevention gates (hr-073). No Sim1 change before that.
- PASS only: the gap sorts shorts but none of the groups pays. It becomes a "skip shorts after a higher open" test on the paper
  account, same family of gates.
- NOT SHOWN: the five-month lead is not a 10-year market fact for this plain rule. Row 89's forward log still gets its one read; the
  write-up says what size of effect the data could have seen. Parked, not retired (co-025).

## Part 2 (row 344): does "last week was down" add to the move-size forecast?

### 2.1 Question
Row 342 Part C: after a down week NQ's days are more one-way and the open-to-close move is about a quarter larger (10 of 10 years).
Does the existing move-size forecast (T5A: the next 2 hours' range over ADR20, LightGBM on the 149 market-state inputs, walk-forward)
already know this, or does the flag explain part of what it misses?

### 2.2 Data and flag
- The forecast's own saved out-of-sample predictions (`scratch/stat_model/v3/t5a_preds_NQ.parquet`), rows dated after 2025-05-16
  dropped before anything is read. Folds 2020 to 2025. Primary population as T5A's own: day-session events that were never in the
  older model's population. Reported: all hours; the plain baseline's predictions; ES with NQ's week flag.
- Flag (row 342's definition): the prior calendar week (at least 4 sessions) closed lower (sum of the daily close-to-close changes,
  roll-day gaps left out). Known before the week starts.

### 2.3 Tests (ledger tests = 3)
- T1, one-sided: the forecast's miss (actual minus predicted, log units) is larger after a down week than after an up week; weeks as
  the unit.
- T2, walk-forward: for each fold from 2021, the miss is regressed on the flag using earlier folds only, and the prediction is shifted
  by that amount. Compared, in the same pass, with a shift that uses no flag (the earlier folds' average miss). Diebold-Mariano on the
  squared errors (HAC, lag 20, as T5A).
- T3, day level (2016-10..2025-05-16, test years 2018 on): the day's cash range over ADR20 (log) forecast from yesterday's size and
  the 5-day mean, with and without the flag, refit each calendar year on earlier years only; Diebold-Mariano on the squared errors.
- ADDS (pass): T1 p < 0.05, and T2 p < 0.05 with a lower error in both halves (2021-2022, 2023-2025). USEFUL: T2's error falls by 1
  percent or more. T3 is read by itself: p < 0.05 and lower error in both periods.

### 2.4 Power and odds, said before the read
About 270 weeks carry the T5A events; the weekly average miss is resolved to about 0.02 log units. The forecast already has slow
volatility inputs, so most of the effect is probably known to it. My odds: T1 about 1 in 4; ADDS about 1 in 6; USEFUL about 1 in 12;
T3 (plain day forecast) about 1 in 2.

### 2.5 What each outcome means
- USEFUL: the flag is proposed as input 150 of the next T5A refit (a model change: logged in `docs/MODEL_CHANGELOG.md`, the user's
  go, the weekly refit path; nothing live before that).
- ADDS but small, or T3 only: recorded as a known small input; shown on the day-forecast explain text only if the user wants it.
- Nothing: the forecast already knows it. Row 342's fact stays a description. Parked.

## Amendment log

- 2026-12-06, after 09:06 ET, counts-only steps (no result read). Row 343: 2,134 sessions (487 lower, 1,076 flat, 571 higher open);
  short fires 1,252 / 3,192 / 1,251, long fires 1,162 / 3,246 / 1,401. The bracket's median over the sample is 8.8 points, because
  ADR20 was near 50 points in 2016; a fixed 1-point cost would be 2% of ADR20 then and 0.1% today. The cost is therefore charged as
  1 point at today's ADR20 (0.0011 of ADR20 a round trip) in every year, which is what "today's dollars" means. A column-name clash
  that zeroed the first count was fixed before the look. Row 344: 57,122 forecast events to 2025-05-16 carry the flag (33,748
  day-session), 283 weeks; 905 sessions after a down week, 1,268 after an up week. Nothing else changes.

## Result, Part 1 (row 343; look 986, 2026-12-06 about 09:12 ET; `scratch/edge_plan/gap_sign_level_shorts/result.json`, `audit.json`)

NOT SHOWN. On 10 years the opening gap makes no difference to the plain short-at-a-level rule.

| Short fires, today's dollars a fire | After a lower open | Flat open | After a higher open |
|---|---|---|---|
| Fires (sessions) | 1,252 (442) | 3,192 (1,053) | 1,251 (512) |
| Result a fire | -$10.90 | -$11.24 | -$11.75 |
| Share that reached the target first | 45.1% | 44.9% | 44.7% |
| Long fires, result a fire | -$10.91 | -$12.85 | -$11.03 |

- Primary: lower minus higher +$0.85 a fire (p 0.40; 90% band -$5.5 to +$7.3). 2016-2022 +$1.8 (p 0.42); 2023-2025 $0.0 (p 0.50).
  The slid calendar shows the same +$1.8, so even the small plus is not the day's own gap. Longs: $0.0 (p 0.46).
- Shorts after a lower open against zero: -$28 a session (90% band -$39 to -$17); 2023-2025 -$8.35 a fire. Not useful.
- By year, lower minus higher is above zero in 5 of 10 years. The gap in fifths: -11.5, -10.5, -10.8, -13.6, -9.8 (flat).
- Other brackets: 0.03 of ADR20 -$3.6, 0.10 -$5.5 (both the wrong way). No bracket: 30 minutes after the entry +0.006 against +0.003
  of ADR20; held to the close -0.040 against -0.010 (shorts held to the close do worse after a lower open). First-5-minute range
  -$1.8; first-hour range +$3.6 (p 0.24). By sign of the gap only: -$11.86 after a gap down, -$10.73 after a gap up.
- Audit: a plain bar-by-bar rewrite gives the same trade on 866 of 866 checked. A stop inside the entry bar is 7% to 9% of trades;
  with that assumption removed the three groups are -$12.3, -$11.6, -$10.3 (difference -$1.8, p 0.70).
- The plain rule loses about $11 a fire in every group (ADR20 ran from 43 points in 2017 to 368 in 2025, so the bracket is a few
  points in the early years). It is not the account's setups; the comparison across gap types is fair because the rule is the same
  in each.

What could not be shown, and what the data could have seen: a difference of about $7 a fire would have shown; the five-month lead was
about $14. Not ruled out: the account's own fires (more kinds of level, tuned stops and targets, gates) behave differently from the
plain rule. The check that separates "a feature of those five months" from "the plain rule is not a fair stand-in" is the same plain
rule on the bars of 2026-07-09..2026-12-04, which needs the user's go to read those bars for outcomes. It is a calibration check, not
an edge test.

Next (parked, not retired): row 89's forward log gets its one read, with the sessions from 2026-12-07 reported apart. Nothing is
built and nothing on Sim1 changes.

## Result, Part 2 (row 344; look 987, 2026-12-06 about 09:14 ET; `scratch/edge_plan/week_down_size_forecast/result.json`, `audit.json`)

NOT ADDS: the fact is real and the forecast already has it.

| NQ day-session events (33,748; 125 down weeks, 158 up weeks) | After a down week | After an up week |
|---|---|---|
| Actual next-2-hour range over ADR20 (log) | -0.735 | -0.860 |
| What the forecast predicted | -0.748 | -0.895 |
| The miss (actual minus predicted) | +0.013 | +0.035 |

- The range is about 13% larger after a down week, and the forecast expected about 16% larger.
- T1: the miss is not larger after a down week (difference -0.022, p 0.92, 90% band -0.049 to +0.005).
- T2: shifting the prediction by the flag, learned on earlier folds only, makes the squared error 0.47% WORSE (p 0.94; 2021-2022
  -0.72%, 2023-2025 -0.25%). On the plain baseline's predictions -0.27%. All hours -0.12%. ES -0.29% (day session).
- T3, day level (1,854 test sessions, 2018 on): the cash range is 1.11 of ADR20 after a down week against 0.98 after an up week, and
  the open-to-close move 0.61 against 0.49. With yesterday's size and the 5-day mean already in the forecast, the flag changes the
  error by -0.10% (p 0.85; 2018-2022 -0.20%, 2023-2025 +0.11%).
- Audit: the flag rebuilt by a second path agrees on 2,128 of 2,173 sessions and gives the same miss (+0.013 against +0.034). By fold
  the difference has no steady sign (2020 -0.10, 2021 -0.00, 2022 +0.00, 2023 -0.02, 2024 0.00, 2025 +0.04).

Meaning: "after a down week days are bigger" is the recent-size effect seen from another side; the forecast's own inputs carry it.
No input is added. What row 342 found that no model forecasts is the SHAPE (more one-way after a down week, 0.514 against 0.461);
a size forecast does not use shape. Parked; a possible next test is whether the break trade (which needs a one-way day) earns more
after a down week, on its own history to 2025-05-16.
