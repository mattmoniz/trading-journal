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
