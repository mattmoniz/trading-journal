# The opening half hour: why it is fast, the tradeable form, and one look at 2010-2016

Register row 296. Family `opening_half_hour_20261204` (the same idea as row 295), claim `opening_half_hour_vault_20261204`.
Runners `scripts/edge_plan/opening_half_hour_why.py` (exploration, look 863) and `scripts/edge_plan/opening_half_hour_vault.py`
(the test; rules in `scripts/edge_plan/opening_half_hour_vault_rules.json`). Drafted 2026-12-04 21:45 ET; sections 1-6 FROZEN at the
commit that adds this file, before the calibration or the 2010-2016 history is read.

The user (2026-12-04, about 21:20 ET, after row 295's report): "Need to polish those weakspots and findnout why" / "Do it" /
"This lead is real" / "Be open minded... dig in". "Do it" answers "Say go on 1 and I'll set it up" (1 = test the opening rule on
2010-2016): it is the user's go for this one look at that history.

## 1. What row 295 left open, and what the exploration found (look 863; 2016-2025, already read by rows 290-295)

Row 295: when the opening half hour is one-sided by the user's ratio (top / bottom fifth of the prior 60 openings), riding its
side from 10:00 scored +0.085 (targets minus stops, N 813 unseen days). Weak spots: a late entry loses most of it; 2020 lost; ES
half the size; small in dollars; history only.

The exploration measured the weak spots on all 927 event days (seen and unseen) from the raw trades:

- **Why it is fast.** In the first second after 10:00:00 the price moves the opening's way: +0.62% of ADR20 on average (90%
  interval +0.51 to +0.73), with the opening on 66% of event days, against on 28%, flat 6%. Every era (+0.38 / +0.79 / +0.72%),
  ES the same (+0.53%). The next two minutes add +0.45% (+0.04 to +0.84); 10:02 to 10:35 adds +1.2% (+0.12 to +2.23). Held with
  no stop or target the move is +3.1% of ADR20 by noon and +4.7% by the close.
- **It is NOT the scheduled reports** (row 295's audit said it was; that was wrong). On the ISM report days (first and third
  session of a month, N 206) the first second went the way of the opening's price change 53% of the time; on the other 1,943
  days 64%. Smaller pops of the same kind sit at 09:45:00, 10:15:00 and 10:30:00 and at no other minute. So it is something
  that fires on the clock every day (orders timed to the half-hour mark is the likely reading; not proven). The "burst of trades
  at 10:00:00" marker used in the logs is partly the pop itself and is not a report marker.
- **Entry time, exact trade-level rides (row 284's barriers, all event days):** 1 second before 10:00:00 +0.097 ($11.93);
  1 second after +0.074; 5 to 60 seconds after +0.06 (about $8); 2 minutes after +0.030; 5 to 15 minutes after about +0.015;
  at 10:30:00 +0.055. 2023-25 alone: +0.125 ($22.46) before, +0.10 ($18 to $21) up to 30 seconds after, +0.078 at one minute.
- **A rule that is in before 10:00 and needs no hindsight:** read at 09:59:00 on the bars 09:30-09:58, enter at the first trade
  of 09:59. Exact rides: +0.077, $10.43 a trade (N 936); eras +0.090 / +0.062 / +0.080 ($1.48 / $14.17 / $17.08). Its own 09:59
  minute moves +0.01% of ADR20 (nothing is paid for being a minute early). Stops slip 0.13 point on average (largest 0.94).
- **Read-time curve** (same rule read since 09:30 at other times, entry at the next bar): 09:40 +0.032, 09:45 +0.053, 09:50
  +0.071, 09:55 +0.044, **09:59 +0.077, 10:00 +0.098, 10:01 +0.063**, 10:02 +0.031, 10:05 +0.004, 10:10 +0.017, 10:15 +0.001,
  10:30 +0.077.
- **2020:** the loss is the first quarter (24 trades, -0.25); the other three quarters +0.05. More generally the third of events
  with the largest daily range relative to its own past year scored +0.04 (NQ) / -0.03 (ES) against +0.10 to +0.17 otherwise.
- **How one-sided:** the most one-sided third of events +0.19, the middle third +0.09, the least +0.03. Larger opening ranges
  also score higher (+0.06 / +0.09 / +0.14 by thirds). Gap and overnight direction with the trade: +0.12 against +0.07 on NQ,
  not on ES. Weekday pattern (Wednesday high) is not on ES.
- **ES:** the first-second pop is as large as NQ's; the two-hour ride after it is weaker (+0.07; 2023-25 +0.035).

These are in-sample readings of history already used; they choose the form below and are not evidence for it.

## 2. Data

- Full-history stitched one-minute bars `scratch/quant/roll/stitched_1m_<ROOT>.parquet` (2010-03-11 on; bid and ask volume per
  minute; thin-front sessions dropped from the roll calendar). No trades exist before 2016-09.
- **Calibration window 2016-09-09..2025-05-16** (read before, NQ + ES; RTY a first read, descriptive).
- **Test window 2010-03-11..2016-09-08** (never read for this idea). Outcome-free check (volume columns only): bid / ask volume is
  missing in 2010 (2% of opening bars) and complete from 2011 (99.8%+). The ratio therefore has readings from 2011-01; with the
  60-opening reference the events run from about 2011-02 to 2016-09 (about 560 expected). Travel alone (no volume) covers 2010 too
  and is reported, not tested.
- The sealed year 2025-05-17..2026-06-14 is never loaded (asserted).

## 3. The rule from one-minute bars (data up to the decision only; selftest S2)

- Up / down movement = the sum of the rises / falls of the one-minute closes over the bars from 09:30 to the last closed bar (the
  09:30 bar's change is from the 09:29 close). Contracts at the ask / bid = the bars' ask / bid volume.
- **er** = log((up movement / ask volume) / (down movement / bid volume)); mv = log(up / down movement) (travel).
- Percentile among the prior 60 sessions' readings at the same time (at least 30; hr-003). **Event** = top fifth (long) or bottom
  fifth (short).
- Ride = row 284's: entry at a bar's open, first passage of +-0.25 ADR20 within 120 minutes (`drop_anticipation.first_passage`,
  unchanged). Effect = targets minus stops as a share of events. Dollars at today's size = points / ADR20 x 637.9 (median NQ ADR20
  2026-06-15..2026-12-03) x $2, less 1.0 point.

## 4. Tests

**Calibration first (2016-2025, a logged look, no verdict).** The 2010-2016 history is opened only if, on 2016-2025, the minute-bar
IN_BEFORE rule scores at least +0.04 and at least 70% of the trade-level events are also minute-bar events on the same side.
Otherwise the minute-bar rule is not the same rule and the look is not spent.

**The 2010-2016 look (ONE look, tests = 2, one-sided, fixed sequence):**

1. **IN_BEFORE**: decision 09:59:00 on the bars 09:30-09:58; enter at the open of the 09:59 bar. A position on before 10:00:00.
2. **AFTER**: decision 10:00:00 on the bars 09:30-09:59; enter at the open of the 10:01 bar. A full minute after 10:00:00. Tested
   only if IN_BEFORE passes (its adjusted p is the larger of the two).

p = the larger of the day-block and the month-block bootstrap (10,000), one-sided for an effect above zero.
**CONFIRMED** = adjusted p < 0.05 AND effect >= +0.05 AND both halves positive (split 2013-11-30) AND ES positive AND dollars at
today's size positive. **SAME DIRECTION, UNDER THE BAR** = effect above zero without all of that. **NOT SUPPORTED** = effect at
or below zero.

Reported without a verdict: row 295's exact form (entry at the 10:00 bar's open); both rules read from travel alone (2010
included); long and short; by year; the outer tenth / next tenth / middle three fifths; a coin-flip direction on the same events;
always long.

**What to expect (stated before looking).** If the effect is what 2016-2025 showed (IN_BEFORE about +0.08, AFTER about +0.05),
about 560 events give a standard error near 0.036: IN_BEFORE is confirmed a little over half the time and AFTER less than half.
A real effect of this size will often land as "same direction, under the bar". In 2016-19, when the first-second pop was small,
IN_BEFORE still scored +0.09, so the test does not depend on the pop having existed in 2011-2016.

## 5. Next-step tree (co-022)

- **IN_BEFORE CONFIRMED**: the lead is replicated on untouched history. Next: a forward log at 09:59 (counts only), the sealed-year
  look for this family on the user's go, and a PROP-form plan (one decision a day at 09:59, flat by noon; whether Lucid permits
  holding through a 10:00 report is the user's fact to supply).
- **SAME DIRECTION, UNDER THE BAR**: pooled with 2016-2025 it stays a lead; forward log decides; no sealed look yet.
- **NOT SUPPORTED**: the effect is a 2016-2025 feature (the clock pop grew from 2019). Autopsy by year; the forward log may still
  be worth running because the pop is recent; no sizing on it.
- AFTER follows the same three branches for the "enter after 10:00" form.
- Retire rule (co-025): a second pre-registered null with MDE <= 0.015 ADR20-equivalent retires the opening-ratio ride; otherwise
  park.

## 6. Selftests (synthetic only)

S1 readings exact against a brute-force recount at both decision times, percentile exact, IN_BEFORE enters at the 09:59 bar's
open and AFTER at the 10:01 bar's open. S2 nothing after the decision moves a reading; a thin-front session is dropped. S3 no
signal, 24 seeds pooled, each test statistic: -0.019 and -0.015 (se 0.029); a tighter run of 16 seeds x 800 days: +0.008 and
+0.015 (se 0.013): no built-in bias. S4 planted: both rules CONFIRMED. S5 bookkeeping (long / short scoring, today's dollars,
fixed-sequence p). 5/5.

## 7. RESULT (calibration look 864; the 2010-2016 look 865, 2026-12-04 21:46 ET; written 21:51): the in-before form is CONFIRMED on untouched history; the after-10:00 form is the same direction, under the bar

**Calibration (2016-2025, already read).** The minute-bar ratio ranks the openings like the trade-level ratio (rank correlation
0.985 NQ, 0.970 ES); 803 of 910 trade-level events are minute-bar events on the same side (88%). IN_BEFORE +0.089 (N 926; halves
+0.072 / +0.104; ES +0.051), AFTER +0.065, row 295's form +0.114. RTY, a first read (2017-06 on, descriptive): IN_BEFORE +0.050,
AFTER +0.086, weaker from 2021 (+0.017 / +0.046). Gate OPEN.

**The 2010-2016 look.** Readings exist 2011-02-08..2016-09-08 (1,371 sessions; 2010 has no bid / ask volume).

| rule | N | targets minus stops | 90% interval | one-sided p (sequence-adjusted) | halves | ES | long / short | $ a trade at today's size | verdict |
|---|---|---|---|---|---|---|---|---|---|
| **IN_BEFORE** (read 09:59, enter 09:59) | 599 | **+0.098** | +0.040, +0.157 | **0.0051** | +0.106 / +0.091 | +0.072 (N 601) | +0.047 / +0.149 | +$34.42 | **CONFIRMED** |
| AFTER (read 10:00, enter 10:01) | 597 | +0.054 | -0.005, +0.112 | 0.071 | +0.072 / +0.034 | +0.060 | +0.007 / +0.101 | +$21.34 | same direction, under the bar |

IN_BEFORE detail. Targets 262, stops 203, neither 134. Every year positive: 2011 +0.069, 2012 +0.060, 2013 +0.167, 2014 +0.069,
2015 +0.159, 2016 +0.040. Without the 5 best days +0.091. A coin-flip direction on the same events reaches it in 0.25% of 2,000
draws. Always long over every session scores -0.059 (this ride leans down in that window); the rule's longs (+0.047) and shorts
(+0.149) each sit about 0.10 above their own side's baseline.
Dose response, as in 2016-2025: outer tenth +0.148 (N 338), next tenth +0.034 (N 261), middle three fifths +0.008.
Descriptive: row 295's form (entry at the 10:00 bar's open) +0.084 (p 0.013). From travel alone, 2010 included: IN_BEFORE +0.090
(N 681; 2010 alone -0.046, N 65), AFTER +0.047. Pooled IN_BEFORE (minute-bar rule), 2011-2025: +0.093, N 1,525; no year below zero
(lowest: 2016's twelve late-year events 0.00, 2023 +0.019, 2020 +0.038).

**Audit (before the result was reported).**
- Clock of the older bars (outcome-free, volume only): the cash open's volume jump sits on the 09:30 bar in every year 2010-2016,
  in summer and winter time (the 09:30 bar is 4 to 7 times the 09:29 bar); the close's volume on the 15:59 and 16:00 bars; on ISM
  days the 10:00 bar has 4 times the 09:59 bar's volume. Bars are stamped at their start in New York time, so IN_BEFORE is on
  before the 10:00 bar.
- The bar-level ride equals the trade-level ride on 2016-2025 (same outcome on 100% of 927 event days): the scoring is not an
  artefact of bars.
- Not the reports: ISM-rule days +0.113 (N 62), other days +0.097 (N 537).
- Same events entered at the 10:00 bar's open against the 10:01 bar's open: +0.084 against +0.054 (difference +0.030, 90% -0.003
  to +0.064). The 10:00 minute mattered in 2011-2016 too, less than in 2016-2025 (+0.114 against +0.065).
- From the saved rides only (post hoc, no new read of the bars): 2016-2025's "weak when the daily range is far above normal" does
  not repeat on NQ (thirds +0.016 / +0.236 / +0.068; at the 2016-2025 cuts +0.102 / +0.097 / +0.149), and no weekday pattern
  repeats (Friday highest here, Wednesday there). No filter is taken from either.

**Size at today's index level** (one MNQ; ADR20 about 638 points, so a stop costs about $321 and a target pays about $317;
saved rides of looks 863 / 865, costs in):

| period, fills | band | trades a year | targets minus stops | $ a trade | $ a year | deepest dip | losing years |
|---|---|---|---|---|---|---|---|
| 2011-2016, minute bars | whole fifth | 107 | +0.098 | +$34 | $3,695 | -$3,711 | 0 of 6 |
| 2011-2016, minute bars | **outer tenth** | 61 | +0.148 | +$55 | $3,324 | -$1,957 | 0 of 6 |
| 2011-2016, minute bars | next tenth | 47 | +0.034 | +$8 | $371 | -$4,534 | 3 of 6 |
| 2016-2025, exact trade fills | whole fifth | 108 | +0.077 | +$30 | $3,251 | -$4,525 | 1 of 10 |
| 2016-2025, exact trade fills | **outer tenth** | 59 | +0.133 | +$50 | $2,919 | -$2,732 | 0 of 10 |
| 2016-2025, exact trade fills | next tenth | 49 | +0.009 | +$7 | $332 | -$4,670 | 6 of 10 |

The outer tenth (the most one-sided tenth on each side) carries the result in both periods; the next tenth adds about $7 a trade
and most of the drawdown. It was a named band in row 295's prereg and in this one, reported without a verdict, so its repeat on
2011-2016 is a replication of a pattern stated beforehand and not a registered test.
The tight barrier (+-0.10 ADR20, stop about $130) has the same edge per dollar risked in-sample (whole fifth $12.34 a trade, 0.095
of a stop; outer tenth $18.80, deepest dip -$1,082, 3 losing years of 10) and was not taken to 2011-2016.
Late entry on the outer tenth (2016-2025, in-sample): 1 second before 10:00:00 +0.145 ($51), 1 second after +0.124 ($45), 30 to 60
seconds after +0.09 to +0.10 ($34 to $39), 2 minutes after +0.056 ($24).

**Reading.**
1. A one-sided opening half hour by the user's ratio, entered at 09:59 and held with row 284's stop and target for up to two
   hours, scored +0.098 on 2011-2016, history never read for this idea, against +0.089 on 2016-2025 from the same minute-bar
   rule. Confirmed by the bar frozen beforehand: every year, both halves, both sides against their baselines, ES.
2. Why it was "fast": about a quarter of the 2016-2025 ride is a move in the first second after 10:00:00 that goes the opening's way
   two times in three (+0.098 entered a second before, +0.074 a second after). It is a clock effect present on ordinary days, not a report effect, and it has grown since 2019. Entering
   at 09:59 simply includes it. In 2011-2016 the 10:00 minute carried less (+0.03 of the +0.084).
3. Entered a minute after 10:00 the same idea is still positive in both periods (+0.065, +0.054) but did not clear the bar on
   2011-2016 alone.
4. The weak spots that were noise: 2020 (one quarter), the weekday pattern, the volatility pattern. The one that is real: the
   size of a stop against a small account. At today's range one MNQ risks about $321 a trade and the whole-fifth rule's worst
   stretch was $3,700 to $4,500; the outer tenth halves that ($2,000 to $2,700) for nearly the same yearly dollars.
5. Not yet shown: the sealed year and the months since (about 155 events at today's index level; needs the user's go), anything
   forward, the tight barrier out of sample, and whether Lucid permits a position through a 10:00 report.

**Next (section 5, IN_BEFORE CONFIRMED):** a forward log at 09:59 (a nightly paper log needs no server restart), counts only; the
sealed-year look on the user's go; a PROP-form plan built on the outer tenth.

## 8. Pass odds under the stated evaluation rules (look 867, 2026-12-04 22:18 ET; descriptive, no new rule)

Runner `scripts/edge_plan/opening_half_hour_prop.py`; output `scratch/edge_plan/opening_half_hour_vault/prop_pass_odds.json`.
The registered rule's own trades, nothing re-selected, put through the evaluation rules the user stated on 2026-11-02 (prospective:
no such account exists): a 2,000 USD loss limit trailing the best end-of-day balance, pass at +3,000 USD, no daily limit, no
deadline, one-time fee. Every trade is at today's size (ADR20 637.9 points, one stop on 1 MNQ = 321 USD).

Method: 20,000 paths of 20-trade blocks drawn from the history, each run until it passes or fails. "No edge" is the same paths with
each trade's direction flipped by a coin. Intraday dips are not in the saved outcomes, so two bounds are given: only closed trades
can end it, and (strict) entering a trade with less room than one stop counts as the end. "Every start" replays an evaluation begun
at each trade of the real sequence.

One MNQ:

| History | Trades taken | Pass | Pass, strict | No edge (strict) | Typical time to pass | Every start (strict) |
|---|---|---|---|---|---|---|
| 2011-2016, never used to find the rule | every one-sided opening | 66% | 58% | 24% (18%) | 47 trades, about 5 months | 71% (64%) |
| 2011-2016 | only the most one-sided tenth | 86% | 68% | 24% (19%) | 41 trades, about 8 months | 100% (51%) |
| 2016-2025, where the rule was found | every one-sided opening | 63% | 54% | 24% (18%) | 50 trades, about 6 months | 49% (47%) |
| 2016-2025 | only the most one-sided tenth | 90% | 82% | 24% (18%) | 45 trades, about 9 months | 87% (73%) |
| 2011-2025 joined | every one-sided opening | 65% | 55% | 23% (19%) | 49 trades, about 6 months | 55% (51%) |
| 2011-2025 joined | only the most one-sided tenth | 88% | 76% | 23% (19%) | 44 trades, about 9 months | 93% (66%) |

Two MNQ is worse: every one-sided opening 46% to 53% (strict 31% to 32%), the tenth 61% to 70% (strict 45% to 49%), no edge 27% to
28% (strict 18% to 19%). A bigger size reaches the target in fewer trades, so the edge has less time to work.

Reading:

1. At one MNQ the confirmed rule passes about 55% to 65% of the time on its history, against about 20% to 24% with no edge.
2. Taking only the most one-sided tenth scored higher, about 70% to 90%. That band was named in advance but is not a registered test.
3. The strict bound matters for the tenth on 2011-2016: its worst dip was 1,957 USD against a 2,000 USD limit, so "every start
   passed" holds by 43 USD. The bootstrap is the number to use.
4. One MNQ, not two.

Not covered: the last 18 months (unread), intraday dips (the two bounds bracket them), the funded stage after a pass (its rules are
not known here), and whether a position may be held through a 10:00 report.

## 9. Pass odds by the size of the daily range (look 873, 2026-12-05 00:48 ET; written 00:50; descriptive, no new rule): section 8's "today's size" was the six-month median, and the range is now wider

Runner `scripts/edge_plan/opening_half_hour_prop_adr.py`; output `scratch/edge_plan/opening_half_hour_vault/prop_pass_odds_by_adr.json`.

**Correction to section 8 and to every "today's size" dollar figure in this file.** Those used ADR20 = 637.9 points, the median of
2026-06-15..2026-12-03. That is not the current value. November had daily ranges of 1,000 to 2,100 points, and the rule's own ADR20
(the mean of the prior 20 full-session ranges) was 917 points on 2026-12-04 and will be about 910 on 2026-12-07 (monthly medians:
September 390, October 480, November 818). So on 2026-12-07 a stop on 1 MNQ is about **457 USD, not 321 USD**. Found while
checking the live reader (register row 301).

The evaluation's limit and target are fixed in dollars, so what matters is how many stops fit inside them. Same trades, method and
functions as section 8 (joined history 2011-2025, 1 MNQ, 20,000 block-bootstrap paths; "strict" = entering a trade with less room
than one stop counts as the end); only the points-per-ADR20 conversion changes:

| ADR20 (points) | Stop on 1 MNQ | Stops inside the 2,000 USD limit | Every one-sided opening: pass (strict) | Most one-sided tenth: pass (strict) | No edge (strict) | Typical time to pass |
|---|---|---|---|---|---|---|
| 390 (September 2026's median) | 197 USD | 10.2 | 80% (74%) | 98% (96%) | 19% (17%) | 109 trades, about 12 months (the tenth: 83 trades, 17 months) |
| 638 (the six-month median, section 8) | 321 USD | 6.2 | 65% (55%) | 88% (76%) | 23% (19%) | 49 trades, about 5.5 months (the tenth: 9 months) |
| **910 (the rule's value for 2026-12-07)** | **457 USD** | **4.4** | **57% (38%)** | **75% (59%)** | **25% (19%)** | **28 trades, about 3 months (the tenth: 5.4 months)** |
| 1,069 (late November's peak) | 536 USD | 3.7 | 50% (35%) | 69% (50%) | 26% (18%) | 21 trades, about 2.4 months (the tenth: 4.2 months) |

Dollars a trade scale with the range (+20 / +34 / +49 / +58 USD for every one-sided opening). The pass odds go the other way.

Reading:

1. One MNQ is the smallest size there is, and at the current range it is large against a 2,000 USD limit: about 4 stops fit.
   The edge needs many trades to show, and 4 stops of room does not give it many. At the current range the confirmed rule passes
   about 57% of the time (strict bound 38%) against about 25% (19%) with no edge.
2. In a quiet month the same rule passes about 80% (74%). The odds section 8 gave (about 55% to 65%) sit at the six-month median.
3. So when an evaluation is started matters about as much as which band is traded. Three levers, none tested as a rule: wait
   until a stop is a smaller share of the limit; a plan with a larger limit (if its target scales with it); a tighter stop and
   target (+-0.10 ADR20 had the same edge per dollar risked on 2016-2025 and was not taken to 2011-2016).
4. The strict bound matters more as the range grows: at 4.4 stops inside the limit, one bad week ends it.

Not covered, as in section 8: the last 18 months (unread), intraday dips beyond the two bounds, the funded stage.

**How long the wide range lasts (added 2026-12-05 05:36; arithmetic on highs and lows only).** The 910 is the mean of the last 20 full-session ranges, and its first thirteen (2026-11-09 to 11-25) average about 1,080 points while its last seven average about 595. The wide ones drop out of the window one by one. If daily ranges stay like the last seven sessions (about 595 points), the rule's ADR20 is about 840 on 12-14, 710 on 12-21 and 600 by 12-28, first at or under 640 (a 321 USD stop) on 12-23. If they stay like the last ten sessions (about 825), it stays above 760. So the stop is likely, not certain, to be back near 300 USD within about three weeks.

## 10. Pass odds by evaluation plan size (look 874, 2026-12-05 00:52 ET; audit look 875, 00:55; written 00:55; descriptive, no new rule)

Runners `scripts/edge_plan/opening_half_hour_prop_plans.py` and `scripts/edge_plan/opening_half_hour_prop_audit.py`; output
`scratch/edge_plan/opening_half_hour_vault/prop_pass_odds_by_plan.json`.

**Plan numbers are from Lucid's help pages as fetched on 2026-12-05 and are NOT confirmed by the user.** LucidFlex evaluation page
(dated 2026-10-19) and LucidPro evaluation page (dated 2026-08-26) list the same targets and loss limits:

| Plan | Profit target | Maximum loss | LucidPro daily loss limit | Largest size |
|---|---|---|---|---|
| 25K | 1,250 USD | 1,000 USD | none | 20 micros |
| 50K | 3,000 USD | 2,000 USD | 1,200 USD | 40 micros |
| 100K | 6,000 USD | 3,000 USD | 1,800 USD | 60 micros |
| 150K | 9,000 USD | 4,500 USD | 2,700 USD | 100 micros |

LucidFlex: the daily loss limit is optional and a 40% consistency rule applies (its definition is not on the page). Neither page
states the type of the loss limit or when it stops trailing; every size below uses the rule the user stated on 2026-11-02 (it trails
the best end-of-day balance). Fees are not on these pages. Sources:
https://support.lucidtrading.com/en/articles/12945790-lucidflex-evaluation-account and
https://support.lucidtrading.com/en/articles/12890029-lucidpro-evaluation-account

1 MNQ, joined history 2011-2025, same method as section 8. Each cell is "pass (strict bound)". The range in a cell is the two
methods of the audit (20-trade blocks and single-trade draws).

**At the current range (ADR20 910, one stop = 457 USD):**

| Plan | Stops inside the limit | Every one-sided opening | Most one-sided tenth | No edge | Typical time to pass | One target day as a share of the profit target |
|---|---|---|---|---|---|---|
| 25K | 2.2 | 51-54% (34-36%) | 61-64% (43-45%) | 37% (25%) | 7 trades, about 1 month | 37% |
| 50K | 4.4 | 55-57% (38-42%) | 72-75% (58-59%) | 25% (19%) | 28 trades, about 3 months | 15% |
| 100K | 6.6 | 58% (47%) | 86% (72%) | 15% (11%) | 73 trades, about 8 months | 8% |
| 150K | 9.8 | 74-75% (66-68%) | 93-97% (89-95%) | 14% (11%) | 137 trades, about 15 months | 5% |

**At the six-month median range (ADR20 638, one stop = 321 USD):**

| Plan | Stops inside the limit | Every one-sided opening | Most one-sided tenth | No edge | Typical time to pass |
|---|---|---|---|---|---|
| 25K | 3.1 | 55-56% (39-42%) | 69-70% (52%) | 34% (25%) | 12 trades, about 1.3 months |
| 50K | 6.2 | 63-65% (53-55%) | 83-88% (73-76%) | 23% (19%) | 49 trades, about 5.5 months |
| 100K | 9.3 | 72% (65%) | 96% (93%) | 13% (11%) | 128 trades, about 14 months |
| 150K | 14.0 | 87-89% (83-86%) | 98-100% (97-99%) | 11% (10%) | 229 trades, about 26 months |

(100K was run with the block method only.)

**Audit (look 875).** An independent recount (single trades drawn at random, array arithmetic, different code and seed, 50,000
paths) agrees with the block bootstrap within 1 to 3 points for every one-sided opening and within 3 to 6 points for the tenth
(largest difference 6.1 points, 150K strict). The block method is the higher of the two for the tenth because the trade dollars
are slightly negatively correlated from one trade to the next (-0.02 for every opening, -0.05 for the tenth; not different from
zero), which blocks keep and single draws do not. The lower figure of each range is the cautious one.

Reading:

1. The 50K plan's own numbers are the tightest for this rule at one MNQ: about 4 stops inside the limit at the current range.
2. A larger plan with the same one MNQ passes far more often (150K: about 75%, the tenth about 93% or more) and takes far longer
   (15 months and up), because the target grows with the plan and one MNQ earns about 49 USD a trade.
3. The 25K plan is close to a coin flip at any range: 2 to 3 stops inside the limit. One target day is 37% of its profit target
   at the current range, close to LucidFlex's 40% consistency line.
4. LucidPro's daily loss limit does not bind on any size: the rule takes one trade a day and one stop is under every daily limit.
5. Which plan is best in money terms needs the fee of each plan and the funded stage's payout rules, which are not known here.

Not covered, as before: the last 18 months (unread), intraday dips beyond the two bounds, the funded stage, the point at which
the loss limit stops trailing (which would help a little).

## 11. The tight stop and target as a sizing lever: plan (register row 302; written 2026-12-05 00:57 ET, before the run)

**Why.** Sections 9 and 10: at one MNQ the odds depend on how many stops fit inside the loss limit, and one MNQ is the smallest
size. A tighter stop and target is the only way left to make a stop smaller. Section 7 noted that +-0.10 ADR20 "has the same edge
per dollar risked" on 2016-2025 (look 863, from the raw trades) and that it was never taken to 2011-2016.

**What is fixed before the run.**
- The same events and entry as the registered rule (09:59, the opening's side), the same 120 minutes, the same costs and scoring
  function (`opening_half_hour_vault.rides`). Only the barrier changes: **0.10 x ADR20**, the one tight barrier named in section 7.
  No other barrier or horizon is tried.
- History: NQ 2016-09-09..2025-05-16 only. That is the history the rule was found on, and the tight barrier was one of several
  looked at there. So every number is **in-sample twice over**: a description, not evidence. 2011-2016 is not read.
- Reported side by side, registered barrier and tight barrier, same history: targets minus stops, dollars a trade, and pass odds
  at one MNQ on the 50K plan (2,000 USD limit, +3,000 USD) at ADR20 638 and 910, both bands, both methods of section 10, the
  strict bound, and the coin-flip baseline.

**What it can and cannot decide.** It can show whether the lever is worth asking the user for one look at 2011-2016. It cannot
show that the tight form has an edge. If the tight form scored the same +0.09 on 2011-2016 (about 599 events), that look would
confirm it about 3 times in 4; at +0.07 about 1 time in 2.

**Next-step tree.**
- Tight form passes clearly more often here (10 points or more at ADR20 910, both methods, strict bound included): offer the
  user one look at 2011-2016 for exactly this form, with the odds above.
- Otherwise: the lever is dropped; the registered barrier stays the only form.
- Retire rule: none (a sizing description).

### 11.1 RESULT (look 876, 2026-12-05 00:57 ET, minute bars; audit look 877, 01:00, exact fills; written 01:02): in-sample, the tight form passes about 20 points more often at the current range and takes about four times as long

NQ 2016-09-09..2025-05-16 only, 1 MNQ, 50K plan (2,000 USD limit, +3,000 USD). **In-sample twice over: a description, not evidence.**
The exact-fill columns come from look 863's saved first passages from the raw trades (no bar or trade was read again); they are the
ones to use, because a tight trade is over in about 6 minutes and minute bars are coarse for it.

| | Registered +-0.25 ADR20, exact fills | **Tight +-0.10 ADR20, exact fills** | Tight, minute bars |
|---|---|---|---|
| Events | 934 | 934 | 926 |
| Targets / stops / neither | 378 / 306 / 250 | 516 / 407 / 11 | 521 / 397 / 8 |
| Targets minus stops | +0.077 | +0.117 | +0.134 |
| Typical time in a trade | 52 minutes | 6 minutes | not measured |
| Edge as a share of one stop | 0.094 to 0.096 | 0.095 to 0.100 | 0.115 to 0.121 |
| **At ADR20 910:** one stop | 457 USD (4.4 inside the limit) | 184 USD (10.9 inside the limit) | 184 USD |
| Dollars a trade | +44 | +18 | +22 |
| Pass (strict bound), two methods | 52-53% (40%) | **72-74% (66-69%)** | 76-79% (72-74%) |
| No edge (strict) | 26% (19%) | 20% (17%) | 20% (17%) |
| Typical time to pass | 26 trades, about 3 months | 101 trades, about 11 months | 86 trades, about 9.5 months |
| **At ADR20 638:** one stop | 321 USD (6.2 inside) | 130 USD (15.4 inside) | 130 USD |
| Pass (strict bound) | 57-59% (50-51%) | 82-84% (78-81%) | 87-89% (84-87%) |
| Typical time to pass | 45 trades, about 5 months | 177 trades, about 19 months | 149 trades, about 16 months |

The most one-sided tenth with the tight form, exact fills: 87-93% (83-90%) at ADR20 910, about 19 months; 95-98% (93-98%) at 638.

Reading:

1. The tight form has the same edge per dollar risked as the registered form (about 0.095 of a stop) at 40% of the size. That is
   all it is: a smaller position, which one MNQ cannot otherwise be.
2. With about 11 stops inside the limit instead of 4, it passed about 72 to 74% of the time in-sample at the current range
   (strict bound 66 to 69%) against 52 to 53% (40%). The price is time: about 11 months instead of 3.
3. The minute-bar score overstates the tight form (+0.134 against +0.117 from exact fills). Any check on 2011-2016 would be on
   minute bars only, since no trades exist there, so it would carry that coarseness.
4. A tight trade is the first minutes after 10:00:00. It depends more on a clean fill than the registered trade does.

**Next (section 11's tree: 10 points or more, both methods, strict bound included, on both scorings): the user is offered one
look at 2011-2016 for exactly this form.** Odds stated in advance: about 599 events, standard error about 0.04. If the tight
form's true score there is +0.09 it clears the family's bar about 3 times in 4; at +0.07 about 1 time in 2. The in-sample +0.117
will shrink. Nothing is read until the user says so. The registered rule is unaffected either way.

## 12. One MES instead of one MNQ as a sizing lever: plan (register row 303; written 2026-12-05 05:37 ET, before the run)

**Why.** Sections 9 to 11: the pass odds depend on how many stops fit inside the loss limit, and one MNQ is large against 2,000 USD
at the current range. The PROP bucket also allows MES (5 USD a point). The registered rule was scored on ES in both periods as a
reported cell and as a condition of CONFIRMED (2011-2016 +0.072, N 601; 2016-2025 +0.051), with the registered barrier. So unlike
the tight form, the ES outcomes on 2011-2016 are out of sample for the rule and no barrier was chosen after looking.

**What is fixed before the run.**
- The registered rule on ES's own reading, events and barrier (0.25 x ES ADR20, 120 minutes). Outcomes: the saved 2011-2016 file of
  look 865 and the 2016-2025 trades recomputed by the frozen function (history already read). Nothing is re-selected.
- One MES: 5 USD a point; cost 0.7 point a round trip (one tick each side and Lucid's 0.50 USD a side; `scripts/quant/contract_specs.json`).
- The 50K plan (2,000 USD limit, +3,000 USD), the two methods of section 10, the strict bound, the coin-flip baseline.
- Two sizes of the range: ES's own ADR20 for 2026-12-07 and its median since 2026-07-29 (both computed from highs and lows by the script).
- Reported: ES targets minus stops by period with its interval, dollars a trade, pass odds for every one-sided opening and for the
  most one-sided tenth, joined history and each period, beside one MNQ at the same dates' ranges.

**What it can decide.** Whether one MES is the better instrument for an evaluation at one contract. It is a description of
outcomes already read, not a new test of the rule. ES was never the registered test instrument.

**Next-step tree.** One MES passes clearly more often than one MNQ at the current range (10 points or more, both methods, strict
bound included) -> it is named to the user as the sizing form to consider, and the paper log's ES rows (already logged by row 297's
design) become the thing to watch. Otherwise -> MNQ stays the only form. Retire rule: none (a sizing description).

### 12.1 RESULT (look 878, 2026-12-05 05:38 ET; written 05:41): one MES is not a better way to pass; it is safer against the strict bound and five times slower

Joined history 2011-2025, 50K plan (2,000 USD limit, +3,000 USD), each instrument at its own range for 2026-12-07 (NQ ADR20 910,
ES ADR20 158). Each pass cell is the two methods, with the strict bound in brackets.

| | One MNQ | One MES |
|---|---|---|
| The rule's score on that market, 2011-2025 | +0.093 (0.057 to 0.129), N 1,525 | +0.059 (0.024 to 0.094), N 1,520 |
| 2011-2016 alone (out of sample for the rule) | +0.098, one-sided p 0.005 | +0.072, p 0.022 |
| One stop | 457 USD (4.4 inside the limit) | 201 USD (9.9 inside the limit) |
| Dollars a trade, costs in | +49 | +11 |
| Edge as a share of one stop | 0.107 | 0.056 |
| **Pass, every one-sided opening** | **55-57% (38-42%)** | **57-60% (51-53%)** |
| Pass, most one-sided tenth | 72-75% (58-59%) | 81-83% (75-78%) |
| No edge | 25% (19%) | 16% (14%) |
| Typical time to pass | 28 trades, about 3 months | 134 trades, about 15 months |

At ES's recent median range (ADR20 80, a 104 USD stop) one MES earns about 4 USD a trade and the typical pass takes over four
years; costs take too large a share of so small a stop.

Reading:

1. The rule's edge on ES is about half its edge on NQ per dollar risked. More stops fit inside the limit with MES, and the two
   effects cancel: the pass rate is about the same (57-60% against 55-57%).
2. MES does better only on the strict bound (51-53% against 38-42%), because one bad week cannot end it, and it takes about five
   times as long.
3. By the rule set in section 12 (10 points or more on both the plain and the strict figure) this is **not** a clearly better
   form. MNQ stays the instrument. No further instrument variants.

The one-MNQ figures here equal looks 873 and 874 to the digit, so the same machinery was used.
