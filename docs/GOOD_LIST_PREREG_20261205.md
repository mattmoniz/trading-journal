# The good list, round 1: which of the library's setup ideas hold on 15 years (PREREG, register row 310)

**Written 2026-12-05 11:30 ET, before any outcome was read.** Family / claim `good_list_20261205`. Runner `scripts/edge_plan/good_list.py`.

**User, 2026-12-05 ~11:16:** "Yea lets build that good list. Feel free to modify how a particular setup is executed if you see it greatly
improves the odds. Lots of my mechanical setups were my best effort from what I saw but could be better." This answers my offer of the same
long-history test STRONG_OPEN went through (a screen on 2016-2025, then one confirming look at 2011-2016 for survivors), starting with the
prior-week POC overnight short. I read that go as covering both stages of this family. It does NOT cover any bar from 2025-05-17 on.

## 1. Why this, and what it can and cannot say

- Sim1's own record cannot pick the good setups: 66 of 169 non-blind setups with 20+ real trades are positive, none separable from zero, and
  past results did not predict the next week (row 156). The whole book walked as an evaluation passes about 4 in 10 at any plan size (look 895).
- So each setup IDEA is tested on the 15-year minute series, the way row 296 was. These are raw-bar tests of the ideas (hr-057), not replays
  of the live detectors. A survivor earns a registered replay of its own live detector before any roster claim.
- Already settled, not repeated here: prior-day high / low / close, overnight high / low, initial-balance high / low and VWAP touches in the
  cash session (row 308: no survivor; "no further cells" there meant those plain levels, which stay closed); the order-flow setups (row 248).
- NOT in this round (named so they are not lost): the ACD family (TRT, C_PAIRED, A_ / C_ points), POC rotation join, opens and weekly /
  monthly VWAPs, multi-day and monthly profile levels. Round 2 if the user wants it.

## 2. The 20 cells (one counted test each)

Levels are known before the window starts. Level tables = the stitched Sierra minutes + the app's own `computeProfile` (hr-021 / hr-022);
checked against the app's stored `level_prices` on 122 recent sessions: prior-day and prior-week value levels equal within 1 point on 99-100%
of rows, pivots 97% (`scratch/edge_plan/good_list_level_parity.py`, levels only).

**Level cells (16).** Event = a FRESH touch of the level inside the window: the window's first touch, and any later touch that follows a close
at least 0.10 ADR20 away from the level, at least 120 minutes after that level's previous event. A touch = a bar whose range (with the gap
from the prior close) holds the level. A touch in the window's first five minutes is never an event. Trade = FADE (short if price came from
below, long if from above) at the NEXT bar's open, stop and target 0.25 x ADR20, out after 120 minutes. Windows: cash 09:35-15:29 (`_C`),
overnight 18:05-07:29 (`_O`, so every ride ends before the 09:30 open).

| Family | Levels | Cells |
|---|---|---|
| VA_PD | prior cash session's value-area high and low | _C, _O |
| POC_PD | prior cash session's POC | _C, _O |
| VA_PW | prior week's value-area high and low (Mon-Fri cash bars) | _C, _O |
| POC_PW | prior week's POC | _C, _O |
| EXT_PW | prior week's cash high and low | _C, _O |
| FLOOR | floor pivot, R1-R3, S1-S3 from the prior cash high / low / close (the app's formulas) | _C, _O |
| CAM | Camarilla R1-R4, S1-S4 (the app's formulas) | _C, _O |
| EXT_PD | prior cash high and low | _O only (cash is row 308) |
| OR15 | the 09:30-09:44 range's high and low, touches from 09:45 | _C only |

**Cell 17, the user's named candidate:** `POC_PW_O_SHORT` = the short-side rows of POC_PW_O (the prior-week POC overnight short).

**Flush cells (3).** `flushMechanics.js` as written, with its 50-point break expressed as THETA x ADR20, THETA = 0.08 (50 points was 0.077 of
ADR20 at the median of 2026-07-13..08-31, the months the rule was designed in; outcome-free). Trigger -> the next 30 bars are the balance ->
the first later close THETA x ADR20 beyond the balance -> trade WITH that close at the next bar's open, +-0.25 ADR20, 120 minutes.
- `FLUSH_RTH`: trigger = the first close beyond the initial balance (from 10:30) or beyond the overnight range (from 09:30), whichever is
  first; one event a day; break bar no later than 15:29.
- `FLUSH_GLX_CONT` / `FLUSH_GLX_REV`: trigger = the first close from 15:59 outside the previous cash session's value area (the live
  `findDeparture`), watched to 09:29; CONT = the break agrees with the departure, REV = it disagrees.

## 3. Screen (2016-09-09..2025-05-16, NQ; ES as the same-sign check)

- Statistic: targets minus stops per event (the ride), day-block bootstrap, TWO-SIDED (a negative level cell means the break side works; a
  negative flush cell means fading the break works).
- Multiple testing: Benjamini-Hochberg across the 20 cells at 0.10. (Rows 307 / 308 used Holm; here the confirming look on unseen years is the
  real gate, so the screen is allowed to be more sensitive. Decided before any outcome.)
- A cell SURVIVES if: BH q < 0.10, |effect| >= 0.05, N >= 300, both halves the same sign, ES the same sign. At most 4 survivors (smallest p).
- Described for every level cell, never forwarded: the same touch as a resting LIMIT at the level (filled at the level, a stop inside the
  touch bar counted against the trade). A limit-only effect is a LEAD whose next step is a trade-level fill test.
- Outcome-free counts (NQ; events / days), and the smallest effect each cell can see (80% power, two-sided 5%, days as the unit):

| Cell | Events / days | Smallest visible effect |
|---|---|---|
| CAM_C, CAM_O | 11,810 / 1,881; 11,888 / 2,074 | about 0.05 |
| FLOOR_C, FLOOR_O | 5,492 / 2,024; 3,823 / 1,691 | about 0.05-0.06 |
| OR15_C | 4,640 / 2,164 | about 0.05 |
| VA_PD_C, VA_PD_O | 2,811 / 1,479; 2,712 / 1,482 | about 0.06 |
| FLUSH_RTH | 1,917 / 1,917 | about 0.06 |
| EXT_PD_O | 1,940 / 1,229 | about 0.07 |
| POC_PD_C, POC_PD_O | 1,503 / 1,069; 1,590 / 1,010 | about 0.08 |
| FLUSH_GLX_CONT, _REV | 1,002; 954 | about 0.08 |
| VA_PW_C, EXT_PW_C | 1,093 / 733; 952 / 684 | about 0.09-0.10 |
| VA_PW_O, EXT_PW_O | 788 / 513; 680 / 435 | about 0.11-0.12 |
| POC_PW_C, POC_PW_O | 562 / 407; 471 / 296 | about 0.13-0.15 |
| POC_PW_O_SHORT | 220 / 176 (under the N floor) | about 0.19 |

- **What to expect (my estimate, before the look):** the plain levels showed nothing in row 308, so most level cells will most likely not
  survive; the flush and the 15-minute opening range are the likelier places for a lean, and a lean may be on the break side. Zero or one
  survivor is the most likely outcome. The prior-week POC overnight short fires too rarely (about 25 fresh touches a year) for 15 years to
  settle it unless its effect is very large: the likely verdict there is "too thin on history, forward only".

## 4. Shape (execution), survivors only, on the screen years

The user's leave to change how a setup is executed. For each survivor, in its found direction: stop / target 0.10 / 0.25 / 0.40 x ADR20,
time limit 60 / 120 / 240 minutes, entry at the next bar's open or (level cells) a resting limit at the level; flush cells also the rule's
own structural form (stop at the far edge of the balance, target the same distance). The best form by dollars a trade at ADR20 910 after
costs replaces nothing: it is ADDED as a second form only if it is positive in both halves and at least 1.5 times the standard form's
dollars ("greatly improves"). Chosen before the confirming look.

## 5. Confirm (2011-02-01..2016-09-08, ONE look for the family, survivors only)

One-sided in the found direction, Holm 0.05 across every forwarded form. CONFIRMED ON 2011-2016 needs: Holm p < 0.05, effect >= +0.05, both
halves positive, ES the same sign, dollars positive at ADR20 910, placebo under 5%. Otherwise NOT SUPPORTED or SAME DIRECTION, UNDER THE BAR.
No survivor -> 2011-2016 stays closed.

## 6. What each outcome leads to

- **Confirmed cell:** joins STRONG_OPEN on the good list as "confirmed on 2011-2016, unproven on today" (edges fade); the plan-size table is
  rerun for the combined book; then, each on the user's go: the one held-back look for this family (2025-05-17 on), a registered replay of
  the live detector, a forward count. Sim1 is not changed by this test.
- **No survivor in a family:** that idea is context, not an entry, on this history. Parked (co-025), no further cells on it.
- **All of it null:** the good list is STRONG_OPEN alone for now, and the question for the user becomes whether Sim1 should keep trading the
  rest (their call; trade-prevention changes are judged as one family, hr-073).
- Autopsy on any failure: by side, by level, by year, first touch vs later, one and two minutes late, without the five best days.

## 7. Checks before the look

Selftest 5/5 on synthetic bars (touch geometry, flush hand case, Benjamini-Hochberg known case, limit hand case, a random walk passes no
cell). First touches of the prior-day high / low in the cash session equal row 308's recounted detector exactly (1,287 of 1,287). Level
tables equal the app's stored levels (section 2).

## 8. Screen result (look 896, 2026-12-05) and Amendment A1

**Screen.** Fading lost in all 16 level cells (every ride negative for the fade); the frozen rule passed ONE cell: `EXT_PD_O`, prior-day
high / low touched overnight, on the BREAK side (fade -0.053, p 0.0002, BH q 0.0013, N 1,939, halves -0.058 / -0.048, ES -0.028, every year
2016-2025 negative for the fade; break side about +$13.66 a trade at ADR20 910). Leans that passed BH and both halves and ES but sit under the
0.05 floor: prior-day value-area edges overnight -0.034, Camarilla overnight -0.029, prior-day POC overnight -0.026, floor pivots cash -0.030,
and the Globex flush continuation +0.041 (p 0.0018, every year positive). Prior-week value-area edges in the cash session -0.060 failed only
on ES (+0.013). The prior-week POC overnight short: -0.005 on 220 events = nothing visible, too thin to settle. Flush RTH +0.012 and Globex
flush reversal +0.007: nothing.

**Amendment A1, written 11:34 ET after the screen and BEFORE the shape stage and before any 2011-2016 bar was read.** Two things the screen
showed that the plan did not allow for: (1) overnight, about 80% of rides reach neither barrier at 0.25 ADR20 (EXT_PD_O: 140 targets, 242
stops, 1,557 neither), so an overnight ride is on a compressed scale and the 0.05 floor, set on cash rides, is not comparable there; (2) the
overnight lean is ONE pattern across all eight overnight level cells (all negative for the fade), carried mostly by touches from above
(price falling to the level: fade longs -0.089 against fade shorts -0.020 in EXT_PD_O). Decisions, none of which uses a 2011-2016 outcome:

1. The frozen rule stands. `EXT_PD_O` is the survivor; its shape grid and its confirming test run as registered.
2. Added on the screen years (exploratory, its own look): the same shape grid for `OVN_ALL` = all eight overnight level cells pooled, break
   side; for `OVN_DOWN` = the same events where price FELL to the level (the break trade is a short); and for `FLUSH_GLX_CONT`.
3. Forwarded to the ONE 2011-2016 look, Holm across all of them, the registered cap of four tests: (T1) EXT_PD_O, standard form; (T2)
   EXT_PD_O's added form if section 4 gives one; (T3) OVN_ALL and (T4) OVN_DOWN, each in the form the grid picks for OVN_ALL (the best
   dollars a trade that is positive in both halves; next-bar-open entries only, so no fill assumption); FLUSH_GLX_CONT in its picked form only
   if a slot is free.
4. Bar for T3 / T4 / the flush (forms with a barrier overnight moves reach): the registered bar unchanged (Holm p < 0.05 one-sided, effect
   >= +0.05 on that form's ride, both halves, ES, dollars, placebo).
5. These are post-screen choices and are labelled so in every report. The 2011-2016 look is the judge; nothing here can be called confirmed
   before it.

## 9. Shape result (look 897), audit (look 898) and Amendment A2

**Shape, screen years.** `EXT_PD_O`, break side: standard 0.25 / 120 ride +0.053, $13.66 a trade (halves $22.08 / $4.86; only 20% of rides
reach a barrier); at 0.10 / 60 ride +0.071 (halves +0.066 / +0.077), $7.44 (halves $6.89 / $8.01), 51% reach a barrier: smaller, steadier.
Both trade sides pay at the standard form: break above the prior-day high +$11.08 (ride +0.020, N 1,029), break below the prior-day low
+$16.58 (ride +0.089, N 910); the plain overnight drift at the same entry times is +$0.85. `OVN_ALL` (23,883 pooled overnight touches):
ride +0.028 but $3.77 a trade, second half -$0.49; `OVN_DOWN`: ride +0.054 but $0.84: the pooled overnight lean is visible in the count
of barriers and close to nothing in dollars. `FLUSH_GLX_CONT`: best form 0.10 / 60, ride +0.084 (halves +0.097 / +0.072), $9.23 (halves
$15.15 / $3.62); both sides positive.

**Audit before the look (look 898):** on 450 random sessions per root the overnight prior-day touches and the Globex flush events recounted
by plain loops written from this text equal the runner's (NQ 370 / 370 and 395 / 395; ES 456 / 456 and 405 / 405); 400 rides per forwarded
form recounted by a loop, all equal. PASS 10 / 10.

**Amendment A2, written 11:46 ET, before any 2011-2016 bar was read.**
1. Correction to section 4: "a resting limit at the level" is an entry for a FADE. The survivor is a BREAK trade, and the mirror of the
   fade's limit would be a stop-entry filled at the level with no slippage and with the touch bar's move counted in its favour: not a real
   entry. Break-side cells are judged on next-bar-open forms only. The grid's "added form" (limit, 0.40 / 120) is therefore void; among
   next-open forms nothing reaches 1.5 times the standard dollars, so section 4 adds no form.
2. `OVN_ALL` and `OVN_DOWN` are NOT forwarded (changes A1 item 3): their picked form (0.40 / 120) has a ride of +0.014, which cannot meet
   the bar's 0.05 floor, and their dollars are about nothing. The pooled overnight lean is recorded as a description, not a candidate.
3. Forwarded to the ONE 2011-2016 look, one-sided, Holm 0.05 across the three:
   - **T1** `EXT_PD_O` break side, 0.25 x ADR20 / 120 minutes (the frozen rule's survivor, the registered form);
   - **T2** `EXT_PD_O` break side, 0.10 x ADR20 / 60 minutes (the overnight-scale form of A1: a barrier overnight moves reach; picked on the
     screen years as the steadiest in both halves);
   - **T3** `FLUSH_GLX_CONT` with the break, 0.10 x ADR20 / 60 minutes (A1's free slot; its picked form).
4. Bar, each test: Holm p < 0.05, effect >= +0.05 on its own ride, both halves positive, ES the same sign, dollars positive at ADR20 910,
   placebo under 5%. T2 and T3 are post-screen picks and are labelled so.
5. Before the look the confirm code is run end to end on the screen years as a separate command (cv-111) and must reproduce +0.0526,
   +0.0712 and +0.0840.

## 10. RESULT of the 2011-2016 look (look 899, 2026-12-05 11:49) and autopsy

**None of the three forwarded tests holds on 2011-02..2016-09-08. Nothing from this round joins the good list.**

| Test | 2016-2025 (where it was found) | 2011-2016 (the look) | Verdict |
|---|---|---|---|
| T1 prior-day high / low overnight, break side, 0.25 / 120 | +0.053, N 1,939, every year | 0.000 (130 targets, 130 stops, N 1,285), about -$6 a trade | NOT SUPPORTED on 2011-2016 |
| T2 same, 0.10 / 60 | +0.071 | +0.010 (p 0.32), about -$5 | same direction, under the bar |
| T3 Globex flush continuation, 0.10 / 60 | +0.084, N 1,000 | +0.011 (p 0.37, N 616), about -$8 | same direction, under the bar |

**Autopsy (rows already read; the series check is outcome-free).**
- The older series is usable overnight (median 819 of 930 minutes with a bar against 930; one third of the volume), so the null is not a
  data hole. Its scale is different: ADR20 median 43 points against 213.
- Point in time, T1 on the screen years: 2016-2019 +0.061 ($20 a trade), 2020-2022 +0.056 ($18), **2023-01..2025-05 +0.035 and -$2 a
  trade**. So the overnight break paid from late 2016 to 2022, did not exist before, and had stopped paying in the most recent stretch
  that was read. It is a pattern of one period, not a standing edge.
- 2011-2016 by part: first touches +0.018, later touches -0.024; before midnight +0.020, after -0.011: no part carries it.
- What the screen settles on its own years (2016-2025): fading lost in all 16 level cells (cash and overnight; value-area edges, POCs,
  prior-week levels, floor and Camarilla pivots, the 15-minute opening range). No fade cell was positive.
- The user's named candidate, the prior-week POC overnight short: -0.005 on 220 fresh touches in 8.7 years: nothing visible, and too rare
  for history to settle. It stays a forward-only watch (row 121).

**What it leads to (section 6):** the good list is STRONG_OPEN alone. The value-area, prior-week, pivot and opening-range FADES are context,
not entries, on this history: parked (co-025), no further cells on them. The overnight break and the Globex flush continuation: parked as
patterns of 2016-2022; I do not recommend spending the held-back data on them (a true +0.07 would pass only about 4-6 times in 10 on 18
months, the most recent screen years already pay nothing, and the size is about $7 a trade on one MNQ). The 2011-2016 look for this family
is spent.
