# One look at the 2010-2016 break trades: the plain rule, the frozen picker, speed into the break (register row 332)

**PREPARED 2026-12-05 23:09 ET. NOT RUN. The look needs the user's own go, which has not been given.**
Family / claim `break_rule_older_years_20261205`. Script `scripts/edge_plan/break_rule_older_years.py`.

## 1. Why

2010-2016 is the one period of bars the break-trade filters have never been set against. Three leads now wait for it, all found on 2016-09 to
2025-05:

- the plain rule (row 329): take the break only when the break bar closes in the half of yesterday's cash range on the break's side;
- the frozen 31-weight picker (row 327);
- speed into the break (row 331): how far price moved toward the break over the 5 bars before the break bar.

Testing them in ONE look, under one error budget, spends the period once. It is a second look at those trades: row 325 spent the first on the
break trade itself (confirmed). None of the three readings below has been computed on those years.

## 2. Data

`opening_half_hour_vault.WINDOWS['vault']` = 2010-03-11..2016-09-08, NQ and ES stitched minutes (RTY has no such history). Row 325's break trades
are rebuilt by the same book function from the same bars; row 327's inputs by `stacked_score`'s own functions; `run5` by `signal_bench_b2`'s.
Outcomes in ADR20 units after cost, shown as dollars a trade on one MNQ at ADR20 910.4. No bar after 2025-05-16 is opened.

## 3. The three tests (frozen), Holm 0.05 across them

| Test | Trades | Statistic (above zero, one-sided) |
|---|---|---|
| T1 the plain rule | NQ | mean outcome of rule-true minus rule-false trades |
| T2 the frozen picker | NQ | TAKEN minus SKIPPED by `scripts/edge_plan/stacked_picker_frozen.json` (weights and median as frozen in row 327) |
| T3 speed into the break | NQ + ES, rule-true only | trades with `run5` above 0.05 ADR minus the rest, after each market-and-side cell's mean outcome is taken out |

- `run5` = (close of the bar before the break bar minus the close 5 bars earlier) / ADR20, turned to the trade's side. The 0.05 cut was frozen in
  row 331's result (23:04) and is the 2016-2025 median.
- T3 is pooled over NQ and ES for power and takes cell means out because 60% of shorts and 43% of longs sit above the cut.
- p from `overnight_busy_quiet.diff_test` (days, then months, resampled whole).
- Labels per test: **CONFIRMED** (passes Holm), **LEANS THE SAME WAY** (gap above zero, does not pass), **NOT CONFIRMED** (gap at or below zero).

## 4. Described beside them (no verdicts)

ES for T1 and T2; halves (split at 2013-11-30) and years; longs and shorts; the four bands of the rule; speed by market and by side; the NQ table
rule-true fast / rule-true slow / rule-false.

## 5. Guards

- `check` runs the whole code path on 2016-2025 and must rebuild row 329's rule figures (NQ and ES) and row 331's `run5` and rule reading on
  every trade exactly. It stores a hash over the seven files the look depends on.
- `vault` refuses without `--user-go "<the user's words>"`, refuses if the hash differs from the checked one, logs the look first, and refuses a
  second run. `recount` afterwards compares the stored rule reading with a plain recount from the raw bars.
- `stacked_score.py` is not edited (the paper log pins its hash); its loader is repeated here with the period as an argument, and the check proves
  the copy gives identical inputs.

## 6. Power and odds

### 6a. From the check stage, 2026-12-05 23:10 (look 963; 2016-2025 only, years already read)

**Check: PASS.** The look's code path rebuilds row 329's rule figures exactly on NQ (+41.59 on 3,010 rule-true against -22.29 on 1,053) and on ES
(+22.16 on 3,001 against -13.25 on 1,025), and row 331's `run5` and rule reading on all 8,089 NQ + ES trades with zero difference.

What the three readings look like on 2016-2025 in the exact form the look will use (not evidence: these are the years they were found in):

| Reading | 2016-2025 | Note |
|---|---|---|
| T1 rule, NQ | gap +63.88 (+36.88 to +89.50) | as row 329 |
| T2 frozen picker, NQ | gap +59.70 | the weights were fitted on these same trades, so this flatters it; walk-forward it was +33.5 |
| T3 speed, NQ + ES | gap +25.01 (+3.27 to +46.98), p 0.029 | NQ +26.2, ES +23.9; longs +18.3, shorts +36.6; halves +41.0 / +10.7; ahead in 6 of 10 years |

In the plain yes / no form the speed gap is +25, smaller than the +32 the walk-forward model gave in row 331, and its second half is +10.7.
NQ in dollars a trade: rule-true and fast +52.9 (n 1,487), rule-true and slow +30.5 (n 1,523), rule-false -22.3 (n 1,053), all trades +25.0.

Expected standard error of each gap in 2010-2016 (same trade rate, 0.75 of the days): rule 18.5, picker 18.1, speed 15.4.

| If the true gap is | Found at 0.05 | Found at the strictest Holm bar |
|---|---|---|
| Rule 64 (what NQ showed) | 97% | 91% |
| Rule 32 (what ES and RTY showed) | 53% | 35% |
| Picker 33 (walk-forward size) | 57% | 38% |
| Picker 17 | 24% | 12% |
| Speed 32 | 67% | 48% |
| Speed 25 (the plain-cut size) | 49% | 31% |

My odds before any go: rule CONFIRMED a little under 1 in 2; picker about 1 in 4; speed about 1 in 4; at least one of the three a little over
1 in 2. A real effect of the smaller sizes would more likely come back as LEANS than as CONFIRMED, so LEANS would not kill a lead.

## 7. What each outcome means

- **Rule CONFIRMED:** the first tested filter on the break trade. Proposal to the user: Sim1 skips far-half breaks (their word and a flat restart;
  skipped breaks still written as SHADOW twins).
- **Rule LEANS:** it stays a logged tag on the paper log; no Sim1 change; the forward log goes on.
- **Rule NOT CONFIRMED:** dropped as a filter. The break trade itself stays (row 325 confirmed it without any filter).
- **Picker / speed CONFIRMED:** logged beside each paper-log trade; a candidate for size or for a filter on the user's word.
- **Picker / speed not confirmed:** dropped as leads.

Retire rule: after this look no variant of the three is read on 2010-2016 without a new explicit go.
