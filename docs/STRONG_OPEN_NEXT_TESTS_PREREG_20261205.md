# After STRONG_OPEN: what gets tested next, how, and what decides each outcome

Register rows 306 (test A), 307 (test B), 308 (test C). Written 2026-12-05 09:40 ET, before any of these tests read an outcome.
FROZEN at the commit that adds this file; results are appended in section 8 and never change sections 1 to 7.

The user (2026-12-05 ~09:25 ET), after being shown the ideas: "Yes yes, go tight. but also spec out how you're going to test all
this and then proceed. and what the decision factors are and everything going into it in that spec and then proceed. I just want it
saved. Do not wait for me. Keep going. Dig in, baby".

That message is recorded here as the user's go for: the one 2011-2016 look of test A, and the pre-registered 2011-2016 confirmation
look of tests B and C **only if their own screen rule below opens it**. It is NOT a go for the held-back data (2025-05-17 to
2026-12-04, row 298), for any change to a scheduled job, or for any Sim1 order change. Those stay the user's separate calls.

## 1. What the opening rule taught (the reasons for these tests)

1. **Direction was the missing piece.** The setup library is a location and timing sensor, not a direction picker (row 57, about
   4,000 real fires). STRONG_OPEN (row 296) is the first confirmed direction read: known at 09:59, good for about two hours.
2. **It only became visible on 15 years.** An opening-drive test on 343 days (row 63) could not tell; the same idea on 1,525 trades
   over 2011-2025 was confirmed. An edge of this size (about +0.09 targets minus stops) needs roughly 600 or more clean events.
   The existing level setups have only ever been judged on a few months of their own fires.
3. **The form is simple.** A fixed clock time with a real reason behind it, a plain price-movement reading ranked against the last
   60 sessions, a stop and target sized to the recent range, a time exit. Order flow added nothing (row 305).

## 2. Rules shared by every test here (the decision factors)

**Data.**
- Screen history: 2016-09-09 to 2025-05-16, NQ and ES one-minute bars (the stitched full-history series). Already read by rows
  290-305 for the 09:59 idea; for new clock times and for level touches it has not been read.
- Untouched history: 2011-02 to 2016-09-08 ("2011-2016"). One look per family, logged before a bar is loaded.
- Never loaded by anything here: 2025-05-17 to 2026-12-04 (held back for row 298). Forward data starts 2026-12-07.

**Yardstick (unchanged from row 296).** Targets minus stops as a share of trades: +1 target first, -1 stop first, 0 neither.
Stop and target sit the same distance away, a fixed share of ADR20 (the average daily range of the prior 20 sessions). Time limit
120 minutes. Costs: 1 tick each side plus the Lucid fee (1.0 NQ point a round trip). Scoring function: `opening_half_hour_vault.rides`
(`drop_anticipation.first_passage`): a bar that touches both barriers is scored 0 and closed at that bar's close.

**The bar for CONFIRMED (the family's bar, all six must hold):**
1. one-sided p under 0.05 after counting the tests taken to that history (day-block and month-block bootstrap, the harder one);
2. targets minus stops at least +0.05;
3. both halves of the history positive;
4. ES the same sign;
5. dollars positive after costs at today's range (ADR20 910, the rule's value for 2026-12-07);
6. a coin-flip placebo beats it in under 5% of draws.

**Two stages, never one.** Nothing is called confirmed on the history it was found on. A new idea is screened on 2016-2025 and
only a survivor is taken, once, to 2011-2016.

**Checked before any result is reported to the user (no hope-then-kill):** an independent recount from explicit timestamps; the
result without its 5 best days; year by year; long and short each against that side's baseline; the entry one and two minutes late.

**Power is stated before each look** (sections 3 to 5). A miss whose smallest detectable effect is above +0.05 is "not shown":
parked with its next step, not retired (co-025).

**What a pass buys, in order.** (1) Confirmed on untouched history. (2) A nightly paper log, counts only (a scheduled-job change:
the user's go). (3) Sim1 orders (the user's go plus a flat restart; trade-prevention register first, hr-073). (4) A paid
evaluation only after the forward bar the user sets. No step is skipped.

**Dollars** are quoted at ADR20 910 (now) and 638 (six-month median), one MNQ.

## 3. Test A (row 306): the tight stop and target on 2011-2016

**Question.** Does the 09:59 rule keep its edge per dollar risked with the stop and target at 0.10 x ADR20 instead of 0.25?
Why it matters: one stop is about 184 USD instead of 457 USD, so about 11 stops fit inside a 2,000 USD limit instead of 4.

**Fixed (from `docs/OPENING_HALF_HOUR_VAULT_PREREG_20261204.md` section 11, written before the in-sample run).** The registered
events and entry (`rules.IN_BEFORE`: 09:59, the opening's side), 120 minutes, the same costs and scoring. Only the barrier changes,
to 0.10. No other barrier or horizon is tried, on any history.

**Test.** One: mean targets minus stops of the NQ events on 2011-02 to 2016-09-08, against the bar of section 2.

**Stated before the look.**
- About 599 events, standard error about 0.04. Chance of CONFIRMED: about 5% if there is no edge, about 53% at a true +0.07,
  about 71% at +0.09, about 89% at the in-sample +0.117.
- **This look is not independent of look 865.** The same events and entry scored +0.098 on this history with the 0.25 barrier.
  What is new is only the path in the first minutes. So the real chance of a pass is higher than the figures above, and a pass
  is weaker evidence than a first look would be.
- This is the third test of the family on 2011-2016 (in-before passed at p 0.0051, a minute after missed at p 0.071). Counting
  all three (Holm) the tight form needs p under 0.025. The verdict uses the bar offered to the user (0.05); the 0.025 line is
  reported beside it and a pass between the two is labelled "at the stated bar only".
- Minute bars are the only data there. Bars touching both barriers are counted; a worst case scoring every one as a stop is reported.

**What each outcome means.**
- CONFIRMED: the tight form is an accepted second form of the same rule. Pass odds are recomputed on 2011-2025 for the user's
  plan choice. The paper log already stores what is needed to score it forward. Sim1 keeps the registered barrier unless the user asks.
- Positive but under the bar: the lever is unproven; the registered barrier stays the only form.
- Zero or negative: dropped. Either way no other barrier is tried.

## 4. Test B (row 307): the same recipe at other clock times

**Question.** Is the 09:59 effect a property of "the first half hour after real volume arrives", so that it also exists at other
such times? Or do those times reverse (a fade)?

**Recipe (identical at every time, nothing tuned per clock).** Reading: price travel, log(sum of one-minute rises / sum of
one-minute falls) over the 29 one-minute bars that follow the clock event (the 09:59 rule's reading is this within rank
correlation 0.997, row 305). Percentile among the prior 60 sessions' readings at the same clock (at least 30). Event: top or
bottom fifth. Enter at the open of the bar that starts 29 minutes after the clock event, on the reading's side. Stop and target
0.25 x ADR20, 120 minutes. A session needs at least 20 of the 29 bars and its entry bar.

**The four clock times, chosen for a reason, before any outcome:**

| Name | Clock event (local exchange time) | Enter | About, New York time |
|---|---|---|---|
| EU_OPEN | European cash open, 09:00 Frankfurt | 09:29 Frankfurt | 03:29 (04:29 in the weeks the clocks differ) |
| PRE_OPEN | the 08:30 report time | 08:59 New York | 08:59 |
| LAST_HOUR | the last hour of the cash session, 15:00 | 15:29 New York | 15:29 |
| ASIA_OPEN | Tokyo cash open, 09:00 Tokyo | 09:29 Tokyo | 19:29 or 20:29 |

Not repeated: 09:59 (row 296) and the 18:00 reopen (row 295, nothing). Why only four: testing all 48 half hours would need a bar
so strict that the 09:59 effect itself would not have cleared it.

**Stage 1, screen, 2016-2025, NQ.** Four tests, two-sided (plus = carries on, minus = reverses), Holm 0.10. A clock survives if:
Holm p under 0.10, the effect at least 0.05 either way, both halves the same sign, ES the same sign.
- Power: about 850 to 930 events a clock, standard error about 0.03 (less overnight, where more trades end with neither barrier).
  An effect the size of the 09:59 one (0.09) survives about 4 times in 5; an effect of 0.05 about 1 time in 3.
- No survivor: 2011-2016 is not opened; the family is parked with its smallest detectable effect. No other clock times or
  variants are tried on this history.

**Stage 2, confirm, 2011-2016, survivors only.** One look, each survivor in the direction it was found (one-sided), Holm 0.05
across the survivors, the bar of section 2. A fade is scored as its own trade (side flipped, costs charged again).
- Power: about 600 events; with one survivor a true 0.09 is confirmed about 3 times in 4; screen winners shrink, so about 1 in 2.

**Reported without a verdict:** the entry 1, 2 and 5 minutes late; how often the same day also has a 09:59 event and whether the
sides agree (PRE_OPEN's two hours overlap the 09:59 trade); the next tenth and the middle; always-long at that clock.

**Outcomes.** Confirmed -> a second clock rule, small and at a different time of day; next is its paper log (user's go).
Screen survivor that misses on 2011-2016 -> parked, forward only. Nothing survives -> the 09:59 effect is specific to the US
cash open; clock-time search stops here.

**My rough odds before the look (judgment, not computed):** about 1 in 3 that one clock is confirmed.

## 5. Test C (row 308): touches of the plain price levels on 15 years

**Question.** Do the level ideas behind the existing fades have an edge the market shows on its own, at which time of day, and
does trading with or against a strong open matter? This tests the level idea on raw bars (hr-057). It is NOT a replay of the live
detectors (touch quality, sizing and gates are not copied), so it cannot pass or fail a live setup by itself.

**Levels (each known before the touch, from bars only).** Prior-day cash-session high and low (PD extremes); prior-day cash close
(PDC); overnight high and low, 18:00 to 09:29 (ON extremes); initial-balance high and low, 09:30 to 10:29 (IB extremes, usable
from 10:30); the running cash-session VWAP (a touch counts only after price has been at least 0.10 x ADR20 away from it).

**Event.** The first cash-session bar from 09:35 whose range reaches the level (IB from 10:30), one event per level per session;
a level already touched 09:30 to 09:34 gives no event. Side of approach from the prior bar's close. Trade: FADE (against the
approach), entered at the next bar's open at market, stop and target 0.25 x ADR20, 120 minutes, last entry 15:30.

**Stage 1, screen, 2016-2025, NQ.** Nine cells, two-sided (plus = the fade works, minus = the break works), Holm 0.10:
PD extremes, PDC, ON extremes and VWAP each split at 11:00 (row 59's map: mornings carry on, afternoons lean to reversal), and
IB extremes (after 10:30 only). Survival rule as in test B.
- **One more registered test, the strong-open question:** on 09:59-event days, touches entered 09:59 to 11:59, pooled over levels:
  fades on the open's side minus fades against it, two-sided, alpha 0.05, not part of the nine. If the opening drift is real the
  expected gap is about 0.10 to 0.18; smallest detectable gap about 0.13 (stated again from the real counts before the look).
- Event counts and power per cell are printed outcome-free and written into section 8 before the look; a cell with under 300
  events is reported but cannot survive.

**Stage 2, confirm, 2011-2016, survivors only**, as in test B.

**Outcomes.** A surviving level and window -> the live setup built on that level gets a registered replay of its own detector on
its real fires (forward), and its roster place is argued from this. No survivor -> the levels are context, not entries (the
user's 11-18 direction); the roster question moves to what the model does with them, not to more level tests.
The strong-open split shown -> a 09:59-to-noon direction filter for the existing setups is designed and judged on the combined
replay with every live gate (hr-073), then offered to the user. Not shown -> no filter; Sim1's own blocking stays as it is.

**My rough odds before the look:** about 1 in 4 that a level cell is confirmed; about 1 in 2 that the strong-open split shows.

## 6. The existing setups on Sim1 while STRONG_OPEN is live (no test, no build)

On the 14 strong-open days since 2026-10-06 the other Sim1 setups entered against the open 53 times and with it 21 times. Our own
fires cannot settle whether the against-entries lose: 21 event days since August, and those months are the held-back data. Sim1
already blocks opposite entries while a STRONG_OPEN trade is open (row 304). So: counts only, read with row 304's forward read;
test C's split is the powered answer.

## 7. Order of work and what is saved where

1. Test A now (the user's go). 2. Test B: build, self-test, outcome-free counts, screen, then the confirmation only if the screen
opens it. 3. Test C the same way. After each: this file's section 8, the register row's last column, the claim, OPEN_THREADS.
Runners: `scripts/edge_plan/opening_half_hour_tight_vault.py`, `scripts/edge_plan/clock_times.py`, `scripts/edge_plan/level_touches.py`.
Claims: `opening_half_hour_tight_vault_20261205`, `clock_times_20261205`, `level_touches_20261205`.
Families: A stays in `opening_half_hour_20261204`; B is `clock_times_20261205`; C is `level_touches_20261205`.

## 8. Results

Erratum (2026-12-05 09:44): the header's "09:40 ET" was typed, not read from the clock. This file was committed at 09:33:16 ET (git 23cf462a), before the first look of these tests (look 882, 09:34).

### 8.1 Test A (row 306): the tight form is CONFIRMED on 2011-2016 (check look 882; the 2011-2016 look 883, 2026-12-05 09:35 ET; audit look 884; written 09:39)

User go: "Yes yes, go tight". The check stage reproduced look 876 exactly (926 events, 521 / 397 / 8) as a separate command first.
The registered barrier on the same run equals look 865 to six decimals (599 events, +0.098497), so the events are the same.

| 2011-02 to 2016-09-08, NQ, minute bars | Tight +-0.10 ADR20 | Registered +-0.25 (look 865) |
|---|---|---|
| Events | 599 | 599 |
| Targets / stops / neither | 341 / 253 / 5 | 262 / 203 / 134 |
| Targets minus stops | **+0.147** (90% +0.082 to +0.215) | +0.098 |
| One-sided p | 0.0003 (also under the count-all-three 0.025 line) | 0.0051 |
| Halves | +0.129 / +0.165 | +0.106 / +0.091 |
| ES | +0.107 (601) | +0.072 |
| Long / short (each side's baseline) | +0.121 (-0.023) / +0.172 (+0.023) | +0.047 / +0.149 |
| By year | 2011 +0.06, 2012 +0.14, 2013 +0.16, 2014 +0.44, 2015 +0.11, 2016 -0.09 | every year positive |
| Without the 5 best days | +0.140 | |
| Coin-flip placebo at or above | 0 of 2,000 | 0.25% |
| Dollars a trade, 1 MNQ, ADR20 910 / 638 | +25.51 / +17.27 | +49.98 / +34.42 |
| Edge as a share of one stop (ADR20 910) | 0.139 of 184 USD | 0.109 of 457 USD |
| Entry 1 / 2 minutes late | +0.119 / +0.038 | |

All six conditions of the bar hold: **CONFIRMED**. The independent recount equals every ride (1,371 sessions). One event bar touched
both barriers; scoring it as a stop gives +0.145.

**Audit (look 884, post hoc, from the saved rides; nothing here changes the verdict).**
1. **Not a copy of look 865.** Of the 599 events, 203 hit the target in both forms and 142 the stop in both; 61 won tight and lost
   registered, 58 the reverse; the rest ended with neither in one form. It is the same edge seen on a different path.
2. **It is the minute after 10:00.** 105 trades ended inside the 10:00 bar (+0.343, 41% of the net count), 336 in the next eight
   bars (+0.137, 52%), 143 later (+0.049). Entered at 10:00:00 it is still +0.119; entered at 10:01 only +0.038. Median 5 bars in a trade.
   The position must be on before 10:00:00, more strictly than for the registered form.
3. **At the ranges of 2011-2016 it would not have paid.** The tight barrier was then about 4.5 points (2.9 to 8.9) against a 1.0
   point round-trip cost: -0.59 USD a trade (2016-2025 in-sample: +5.65). The look confirms the SHAPE (the target comes first more
   often); the dollars come from today's range, where the barrier is about 91 points and the cost about 1% of it. If the range fell
   back toward 100 points a day the tight form would stop paying before the registered one does.
4. **Ordinary days also leaned the opening's way with the tight barrier on 2011-2016** (middle three fifths +0.098, 5 years of 6,
   long and short; the registered barrier on them +0.008), but not on 2016-2025 (-0.031). Not a pattern that repeats; no rule is
   taken from it. The most one-sided tenth is the strong band on both histories (+0.240 here, +0.181 on 2016-2025); the next
   tenth is weak on both (+0.027, +0.082).
5. **Pass odds, 1 MNQ, 50K plan (2,000 USD limit, +3,000 USD), the two methods (strict bound):**

| History | ADR20 910 | ADR20 638 | No edge | Typical time |
|---|---|---|---|---|
| 2011-2016 (untouched until this look) | 87% / 84% (82% / 80%) | 95% / 93% (94% / 91%) | 20% (17%) | 86 trades, about 10 months |
| 2016-2025 (in-sample) | 76% / 79% (71% / 73%) | 87% / 89% (83% / 87%) | 20% (17%) | 86 trades, about 9 months |
| Pooled 2011-2025, 1,525 events | **76% / 81% (71% / 76%)** | 86% / 91% (84% / 88%) | 20% (17%) | 86 trades, about 10 months |
| Pooled, most one-sided tenth only (824) | 95% / 94% (92% / 91%) | 99% / 98% | 20% (17%) | 74 trades, about 15 months |

   The registered form at ADR20 910: 52 to 57% (strict 38 to 42%), about 3 months (looks 873 / 874). These odds assume the
   evaluation rules as modelled; the plan and its lock rule are still unconfirmed with Lucid.

**What it means (section 3's tree).** The tight form is an accepted second form of the same rule: a smaller bite of the same edge,
about 24 USD a trade instead of about 50, with roughly 3 in 4 odds of passing a 50K evaluation at one MNQ instead of about 1 in 2,
at the price of about 10 months instead of 3. No other barrier will be tried. Sim1 keeps the registered barrier. Two things a
tight Sim1 or evaluation form would need that the registered form does not: a resting limit order at the target (the app's
close-on-touch is too slow for a 5-minute trade), and the entry confirmed filled before 10:00:00. The forward paper log's stored
bars are enough to score the tight form at each read (entry bar high / low / close plus the minute bars).

### 8.2 Test B (row 307): NO clock time survives the screen; 2011-2016 was not opened (screen look 885, 2026-12-05 09:42 ET; audit look 886; written 09:44)

Selftest 4/4 first (clock placement including the weeks Europe's clocks differ, no lookahead, noise 0 of 5 families, a planted clock
found). Outcome-free counts before the look: 903 to 939 events a clock, every window complete (29 bars), each clock's side unrelated
to the 09:59 side (47 to 55% agree).

| 2016-09 to 2025-05, NQ | Events | Targets minus stops (90%) | Two-sided p (Holm) | Target / stop / neither | Halves | ES | Points a trade before costs, today's range | Smallest detectable |
|---|---|---|---|---|---|---|---|---|
| EU_OPEN (enter about 03:29 New York) | 922 | +0.035 (+0.011, +0.058) | 0.017 (0.068) | 104 / 72 / 746 | +0.064 / +0.008 | +0.027 | -0.1 | 0.040 |
| PRE_OPEN (enter 08:59) | 939 | -0.037 (-0.084, +0.012) | 0.21 (0.63) | 360 / 395 / 184 | -0.029 / -0.045 | +0.026 | -8.4 | 0.081 |
| LAST_HOUR (enter 15:29) | 908 | +0.018 (-0.013, +0.049) | 0.40 (0.81) | 161 / 145 / 602 | +0.030 / +0.006 | +0.031 | +1.5 | 0.053 |
| ASIA_OPEN (enter 19:29 / 20:29) | 903 | 0.000 (-0.019, +0.019) | 1.00 (1.00) | 52 / 52 / 799 | +0.009 / -0.008 | +0.003 | -0.9 | 0.032 |

**None survives** (needed: Holm p under 0.10 AND an effect of at least 0.05 AND both halves and ES the same sign).

- **EU_OPEN is a lean, not money.** It clears the Holm line (0.068) but not the size floor (+0.035), it fades (first half +0.064,
  second +0.008; 2022 to 2025 about zero), and in points it is zero: the 176 trades that reached a barrier made +41 points each, the
  746 that timed out lost 10 each. Entering 1, 2 or 5 minutes late changes nothing (+0.034 / +0.033 / +0.030), so there is no clock
  jump like the one at 10:00.
- **PRE_OPEN leans the other way** (the 08:30 move partly reverses into the cash open: -8 points a trade before costs with it), not
  significant, and ES has the opposite sign. No rule.
- **LAST_HOUR and ASIA_OPEN: nothing.** At the Tokyo open 799 of 903 trades reach neither barrier.

**Audit (look 886).** Positive control: the same code pointed at the 09:30 New York open reproduces the 09:59 travel rule exactly
(923 events, +0.0932, the same side and outcome on all 923 days). So the four nulls are the market, not the code.

**What it means (section 4's tree).** The 09:59 effect belongs to the US cash open, with its 10:00 jump; it is not a general
"first half hour after volume arrives" effect. An effect the size of the 09:59 one (0.09) is ruled out at the European open, the
last hour and the Tokyo open (smallest detectable 0.03 to 0.05) and unlikely at the pre-open (0.08). Parked, not retired (co-025
needs two nulls at 0.015). **The clock-time search stops here: no other clocks, barriers or horizons are tried on this history.**
One honest note for later: +-0.25 ADR20 is rarely reached overnight, so a rule built for overnight sizes was not tested; that would
be a new registered idea judged forward, not a re-cut of this one.

### 8.3 Test C (row 308): counts before the look, and amendment A1 (committed 2026-12-05 09:49:10 ET, git 6b97b6f8, before any outcome of test C was read)

Selftest 4/4 (levels, touch bar and side recounted on 60 sampled events; no bar after the touch is used; a random walk gives
1 family of 5 with a survivor, inside the allowed 2; a planted reversal at the prior-day extremes is found).

Outcome-free counts, NQ 2016-09 to 2025-05 (2,238 sessions, 8,408 first touches; ES 8,616):

| Cell | Events (days) | Effect found 4 times in 5 if at least |
|---|---|---|
| PD extremes, before 11:00 | 833 (810) | 0.10 |
| PD extremes, from 11:00 | 454 (441) | 0.14 |
| Prior-day close, before 11:00 | 628 (628) | 0.12 |
| Prior-day close, from 11:00 | 245 (245) | under 300 events: reported, cannot survive |
| Overnight extremes, before 11:00 | 1,224 (1,153) | 0.08 |
| Overnight extremes, from 11:00 | 526 (516) | 0.13 |
| VWAP, before 11:00 | 1,712 (1,712) | 0.07 |
| VWAP, from 11:00 | 310 (310) | 0.17 |
| Initial-balance extremes (from 10:30) | 2,476 (2,064) | 0.06 |

So the screen can find an edge the size of the 09:59 one (0.09) in the four large cells, and only a much larger one in the others.

**Amendment A1 to the strong-open split (outcome-free; the reason is in the counts).** On 09:59-event days there are 1,759 touches
09:59 to 11:59 on 870 days: 812 on the open's side, 947 against. But the two groups are different levels: VWAP 441 with / 15
against, IB extremes 208 / 532, overnight extremes 78 / 153, PD extremes 47 / 159, prior-day close 38 / 88. A pooled difference
would compare VWAP pullbacks with tests of highs and lows, not with against. So the registered statistic becomes: **the
difference inside each level family (IB, overnight, PD, prior-day close), combined with weights fixed from these counts**
(n with x n against / their sum); VWAP is reported only. Same alpha (0.05, two-sided), same bootstrap with the weights held fixed.
Effective size about 264, so the smallest detectable gap is about 0.15 (was stated as 0.13 for the pooled form). The pooled raw
difference is printed beside it and is not the test.

### 8.4 Test C (row 308): NO level cell survives; the strong-open split is NOT SHOWN; 2011-2016 was not opened (screen look 887, 2026-12-05 09:49:30 ET; written 09:52)

FADE the first cash-session touch, next bar's open, +-0.25 ADR20, 120 minutes. Plus = the fade works, minus = the break works.

| 2016-09 to 2025-05, NQ | Events | Targets minus stops (90%) | Two-sided p (Holm) | Halves | ES | Smallest detectable |
|---|---|---|---|---|---|---|
| PD extremes, before 11:00 | 833 | -0.037 (-0.086, +0.011) | 0.27 (1.0) | +0.003 / -0.075 | -0.038 | 0.083 |
| PD extremes, from 11:00 | 454 | -0.022 (-0.081, +0.037) | 0.58 (1.0) | -0.009 / -0.035 | -0.073 | 0.100 |
| Prior-day close, before 11:00 | 628 | -0.013 (-0.067, +0.043) | 0.73 (1.0) | +0.010 / -0.035 | -0.051 | 0.095 |
| Prior-day close, from 11:00 | 245 | +0.082 (+0.004, +0.159) | 0.10 (0.77) | +0.074 / +0.089 | -0.087 | 0.133 (under 300 events) |
| Overnight extremes, before 11:00 | 1,224 | -0.015 (-0.054, +0.025) | 0.55 (1.0) | +0.006 / -0.037 | +0.042 | 0.067 |
| Overnight extremes, from 11:00 | 526 | +0.004 (-0.048, +0.055) | 0.93 (1.0) | +0.064 / -0.051 | -0.082 | 0.088 |
| VWAP, before 11:00 | 1,712 | -0.025 (-0.060, +0.009) | 0.27 (1.0) | -0.025 / -0.025 | -0.011 | 0.059 |
| VWAP, from 11:00 | 310 | -0.016 (-0.077, +0.045) | 0.71 (1.0) | -0.019 / -0.013 | -0.014 | 0.102 |
| **Initial-balance extremes (from 10:30)** | 2,476 | **-0.042 (-0.066, -0.018)** | **0.0044 (0.040)** | -0.050 / -0.034 | -0.025 | 0.041 |

**None survives** (needed: Holm p under 0.10 AND an effect of at least 0.05 AND both halves and ES the same sign).

- **Fading these levels has no edge of its own.** Eight of nine cells are inside noise, and seven of the nine lean to the break
  side, not the fade side. In the four large cells an edge the size of the 09:59 one (0.09) would have been found; it is not there.
- **The one lean: the initial-balance extremes break more than they hold.** Fading the first touch of the IB high or low after
  10:30 lost: -0.042, both halves, ES the same sign, placebo 0.4%, the same 1 or 2 minutes late (-0.034), about +19 USD a trade for
  the break side at today's range. It clears the Holm line but is under the size floor (0.05), and it is fading: 2017 to 2021
  -0.05 to -0.11 a year (2018 zero), 2022 to 2025 -0.003 / -0.014 / -0.031 / +0.009. By the frozen rule it does not survive.
  It is a mark against fading IB extremes, not a rule for trading the break.
- **The strong-open split (amendment A1): NOT SHOWN.** Inside each level family, fades on the open's side minus fades against it:
  -0.012 (90% -0.111 to +0.092), p 0.86, 870 event days; halves +0.118 / -0.118; ES +0.057 (p 0.33). Smallest detectable gap 0.18.
  By family (with / against): IB +0.019 (208) / -0.066 (532); overnight -0.103 (78) / +0.052 (153); PD -0.277 (47) / -0.038
  (159); prior-day close +0.026 (38) / 0.000 (88); VWAP (reported only) +0.009 (441) / +0.200 (15). A gap of the expected size
  (0.10 to 0.18) is not ruled out but there is no sign of it; the IB family alone points the expected way, the others do not.

**Audit.** 400 sampled real touches of each of NQ and ES recounted the slow way (level from bars before the touch, the touch bar
reaches it, no earlier cash bar does, the side, the next-bar entry): all equal. The scoring function is the one recounted in test A.
The selftest finds a planted reversal (+0.62) and a random walk gives nothing, so a real fade edge of size would have shown.

**What it means (section 5's tree).**
1. No survivor: **the plain levels are context, not entries**, as the user said on 11-18. The existing level fades cannot be
   justified by the level alone; whatever they earn has to come from what the detectors add (touch quality, the gates, the
   model), and that is judged on their own fires and the model's replay, not by more level tests. No further level cells are
   tried on this history.
2. No 09:59-to-noon direction filter is built. Sim1's own blocking while a STRONG_OPEN trade is open stays as it is.
3. One thing this does say about the roster: IB-extreme fades start from a small headwind on the raw history (IB_HIGH_FADE_SHORT
   is such a fade and is in the Sim1 forward test, row 85; its own read decides, this is context for that read).
4. Parked, not retired (smallest detectable effects 0.04 to 0.13, far above co-025's 0.015).

## 9. Where this leaves the plan (2026-12-05 09:52 ET)

| Test | Outcome | What changes |
|---|---|---|
| A, tight barrier | CONFIRMED on 2011-2016 | A second accepted form of STRONG_OPEN: smaller stop, better pass odds, slower. |
| B, other clock times | Nothing survives | The effect is specific to the US cash open. Clock search closed. |
| C, level touches | Nothing survives; split not shown | Levels are context, not entries. No direction filter. |

Still the user's calls, unchanged: the held-back data look (row 298); which form (registered or tight) an evaluation would use and
which plan; a resting-target order form if the tight form is ever to trade on Sim1.

## 10. Update after the held-back look (2026-12-05 10:10 ET; row 298, looks 888 / 889; full result in `docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md`)

The user said "Open the back held data". On the last 18 months (164 events): the registered form +0.030, CONSISTENT WITH ITS
HISTORY (not a pass); **the tight form 0.000 (82 targets, 82 stops), WEAKER THAN ITS HISTORY.** By the rule written before the
look, test A's tight form is **dropped as an evaluation candidate**. Section 8.1 stands as a result about 2011-2016. Section 9's
row for test A now reads: confirmed on 2011-2016, not carried to 2025-2026; the registered barrier is the only form. No resting
target order is to be built.

