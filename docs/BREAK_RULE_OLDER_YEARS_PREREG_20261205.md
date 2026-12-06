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

## 8. Result, 2026-12-05 23:16 (look 964; the user's go about 23:12: "Do what you think is best on 1-3. Go!")

2010-03-11..2016-09-08, dollars a trade on one MNQ at ADR20 910.4. The look is spent. Recount of the rule reading from the raw NQ bars: 300 of 300.

### 8.1 The three tests: nothing CONFIRMED

| Test | Side A | Side B | Gap | 90% range | p | Holm | Label |
|---|---|---|---|---|---|---|---|
| T1 the plain rule, NQ | rule-true +26.40 (n 2,256) | rule-false +1.13 (n 729) | **+25.26** | -5.55 to +56.82 | 0.0893 | no | LEANS THE SAME WAY |
| T2 the frozen picker, NQ | TAKEN +17.43 (n 1,458) | SKIPPED +22.51 (n 1,529) | **-5.09** | -34.80 to +24.38 | 0.6056 | no | NOT CONFIRMED |
| T3 speed into the break, NQ + ES | fast (n 2,303), raw +24.90 | slow (n 2,201), raw +8.44 | **+24.27** | +0.53 to +48.46 | 0.0459 | no | LEANS THE SAME WAY |

Holm needed the smallest p at or under 0.0167. Speed's 0.0459 would have passed a test of its own at 0.05; it shared the look with two others.

### 8.2 Described

- **Rule, NQ:** halves +41.2 / +5.1; ahead in 4 of 7 years. Longs +41.1 rule-true against +11.8 rule-false (n 309); shorts +6.5 against -6.7
  (n 420). Bands: beyond the far side +57.6 (n 130), far half -12.3 (n 590), near half +24.2 (n 938), beyond the near side +28.2 (n 1,327).
  The far half lost in both periods (-32.0 in 2016-2025); breaks made beyond yesterday's range on the far side made money in both (+17.4 there).
- **Rule, ES:** +7.29 (n 2,248) against +6.23 (n 743), gap +1.06 (-33.54 to +34.80), p 0.49; halves +8.7 / -8.8; 3 of 7 years. Nothing on ES here.
- **Picker, NQ:** halves -16.0 / +11.8; 4 of 7 years. ES: +16.27 against -1.73, gap +18.00 (-11.89 to +48.93), p 0.17; 5 of 7 years.
- **Speed:** NQ +12.5, ES +36.1; longs +11.6, shorts +42.7; halves +16.3 / +34.0; ahead in 7 of 7 years. The same size and the same shape as on
  2016-2025 in this form (+25.0; shorts +36.6, longs +18.3).
- **NQ in 2010-2016:** all breaks +20.0 (n 2,987); rule-true and fast +29.9 (n 1,140); rule-true and slow +22.9 (n 1,116); rule-false +0.4
  (n 731). The rule-false trades made about nothing, so leaving them out would have kept the same dollars on a quarter fewer trades.

### 8.3 What it means

- **The picker is dropped as a lead.** It failed on other markets (row 329) and on NQ's clean years. Its tag stays on the paper log only so the
  one forward read has the record.
- **The plain rule is a lean, not a tested filter.** Found at +64 on 2016-2025, it came back at +25 on clean years with a range that includes
  zero. Under section 7 it stays a logged tag and Sim1 does not skip far-half breaks.
- **Speed into the break is the more consistent of the two:** +25 and +24 in the two periods, every clean year ahead, strongest on shorts both
  times. Still a lean under this look's bar. It can be rebuilt from the bars for any paper-log trade, so nothing new needs to be stored.
- **The break trade itself carries the money:** +20.0 a trade on clean years with no filter (row 325), and the filters trim the trade count more
  than they add dollars.
- 2010-2016 is now spent for these three readings. What is left for a clean test of any break-trade filter is forward trades and the held-back
  bars after 2025-05-16 (the user's go).

### 8.4 The two Sim1 questions answered with it (the user: "Do what you think is best on 1-3")

- **Skip far-half breaks on Sim1: NOT applied.** The stated condition was a confirmed rule; it leaned.
- **Apply the 09:30-09:34 dead zone to the break trade: NOT applied**, reversing the lean given at 23:05. That lean came from the three-market
  rule-true table. On the trades Sim1 takes (NQ, all breaks, 2016-09 to 2025-05; look 962 audit) entries inside 09:30:00-09:34:59 made +21.5 a
  trade (n 749) against +25.8 for the rest (n 3,314), gap -4.3 (-36.2 to +29.0); in 2023-25 +21.9 (n 234) against +15.3. With the gate the trade
  made +40.16 a session against +47.72 without it (spread 636 against 716): a sixth of the money for a ninth of the spread. The stop is a quarter
  of the range, far wider than opening slippage. What history cannot show is the live fill; Sim1 keeps taking those entries and the weekly review
  reads their entry time and fill gap.
- No server restart was needed or made.
