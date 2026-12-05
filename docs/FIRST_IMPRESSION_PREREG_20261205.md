# First impression of the day: a level defended on its first test, with a trade-by-trade signature, ridden on the next test (PREREG, row 312)

**Written 2026-12-05 12:07 ET, before any outcome was read.** Family / claim `first_impression_20261205`. Runner
`scripts/edge_plan/first_impression.py`.

**User, 2026-12-05 ~12:05:** "is there any way to take a first impression of the day if a setup or a market level seems to be defended
that day we can ride it for the next one if it has the same tick signature for the day we just get paid on it for that day and move on and
forget about it and for the next day" and "Are you checking tick level data? ... We're still in rocket scientist mode here."

**The idea in one line:** do not ask whether a level works in general (it does not: rows 308 / 310). Ask whether it is being defended
TODAY. Watch its first test; if it held, and the next test shows the same trade-by-trade signature, take that one. Nothing is carried to
the next day.

## 1. Data: every trade

- Levels (known before the cash session): prior-day high / low, prior-day value-area high / low / POC, prior-week high / low and
  value-area high / low / POC, floor pivots, Camarilla pivots (row 310's tables, equal to the app's `level_prices`), plus the overnight
  high / low.
- Minute bars are used ONLY to find which minute a level is touched and whether the first test held. Everything else is from the raw trades
  (`scratch/stat_model/ticks/NQ`, price, size and aggressor side of every trade): the second of the touch, the signature, the entry and
  the trade's path to its stop or target.
- NQ, cash session, 2016-09..2025-05-16. SCREEN to 2021-12-31, CONFIRM 2022-01-01..2025-05-16. The held-back year is not read.

## 2. Definitions

- **First test** of a level on a day: the first bar from 09:35 (to 15:29) whose range reaches it, the level untouched 09:30-09:34.
- **First impression:** after the first test, whichever comes first: a one-minute close 0.10 ADR20 back on the side price came from =
  DEFENDED; a close 0.10 ADR20 beyond the level = RUN OVER. Known the moment it happens.
- **Next test:** the first bar after that which reaches the level again (to 15:29).
- **The touch second** t0: the first trade at or through the level inside the touch minute.
- **Signature** (trades from t0 to t0 + 30 seconds): `into` = net aggressor volume pushing INTO the level / all volume (buyers lifting
  into a resistance, sellers hitting into a support); `hold` = the last trade of the window is back on the side price came from.
  **ABSORBED** = into > 0 and hold (pressure into the level that did not get through). Otherwise NOT.
- **Trade:** fade the next test, entered at the first trade at or after t0 + 30 seconds (the signature is known then), stop and target
  0.10 x ADR20, 30 minutes, first passage on the trades themselves (a stop fills at the first trade through it). Cost 1 point a round trip.
- **The day's first impression:** the first level of the day whose first test resolves gives the day its label (DEFENDED or RUN OVER).

## 3. Tests (5 counted, two-sided, Holm 0.05 on the screen years)

| Test | Statistic (targets minus stops per trade) |
|---|---|
| T1 ride the defended level | fade at the next test of a level whose first test was DEFENDED |
| T2 does the first impression matter | T1 minus the same fade at the next test of a level that was RUN OVER |
| T3 same signature | among defended levels: next test's signature class equals the first test's, minus when it differs |
| T4 absorbed twice | defended level, ABSORBED at the first test and ABSORBED at the next test |
| T5 the day's character | fade at the first test of OTHER levels later that day: day labelled DEFENDED minus day labelled RUN OVER |

- A test survives the screen with Holm p < 0.05, |effect| >= 0.05, the same sign in both halves of the screen years; T1 and T4 also
  need positive dollars after costs.
- CONFIRM (survivors, 2022-01..2025-05-16): one-sided, Holm 0.05, effect >= +0.05, dollars positive (T1, T4).
- Described, not counted: by level family; the fade at every first test (the baseline); the next-test fade in all four signature pairs; by
  thirds of `into`; how long after the first test the next one comes.

## 4. Expect, and what follows

Counts and the smallest visible effects are filled in section 5 from the outcome-free count. My estimate before the look: fades at these
levels lost on average, so T1 alone is unlikely; the fair chance is in T2 / T5 (does TODAY's behaviour carry) and T3 / T4 (does the
signature sort them): perhaps 1 in 4 that something survives the screen.
- A survivor that confirms -> a live SHADOW detector for it (counts only), a registered replay against Sim1's level fades as a same-day
  on / off switch, then the held-back year on the user's go.
- Nothing -> a level's behaviour earlier in the day does not carry to its next test, with or without the signature. Parked (co-025).

## 5. Outcome-free counts and power (filled before the look)

Selftest 3 / 3 (sequence hand cases; touch trade, signature and entry on hand-built trades; the difference test). 300 random level-days
recounted by a bar-by-bar loop written from this text: all equal. The touch second was found in the raw trades for 9,850 of 9,886 first
tests on the screen years and for all 6,648 on the confirm years.

| | Screen years (1,291 days) | Confirm years (833 days) |
|---|---|---|
| First tests | 9,886 | 6,648 |
| DEFENDED / RUN OVER | 4,919 / 4,842 | 3,191 / 3,392 |
| Next test after DEFENDED / after RUN OVER | 3,275 / 3,269 | 2,195 / 2,303 |
| ABSORBED at the first test / at the next test of a defended level | 21% / 23% | 17% / 21% |
| Same signature class at both tests | 65% | 70% |
| ABSORBED at both | 184 | 89 |
| Day labels DEFENDED / RUN OVER | 734 / 557 | 451 / 382 |
| Later first tests on DEFENDED / RUN OVER days | 4,127 / 2,769 | 2,806 / 1,901 |

A first test is close to a coin flip between held and run over (50.4% held). Smallest effect each test can see on the screen years
(80% power): T1 about 0.05-0.06; T2 about 0.08; T3 about 0.10; T5 about 0.08; **T4 about 0.20: only 184 "absorbed twice" cases, so T4 can
only see a large effect and a null there is not a strong null.**

## 6. Screen result (look 902) and audit (look 903), written 12:13 before the confirm years were read

- **T1 ride the defended level: -0.010** (p 0.68; 1,314 targets, 1,347 stops). **T2 defended minus run over: -0.020** (p 0.51). **T3 same
  signature minus different: -0.014** (p 0.67). **T4 absorbed twice: -0.027 on 184** (p 0.74; a weak null). None survives: what a level did
  on its first test does not carry to its own next test, with or without the 30-second signature.
- **T5 the day's character: SURVIVES.** Fading the first test of other levels later in the day: +0.034 on days whose first tested level
  was DEFENDED (N 4,108) against -0.062 on days it was RUN OVER (N 2,765): difference +0.096 [90% +0.040, +0.150], p 0.005, Holm 0.025,
  halves +0.056 / +0.133.
- Described: fade at every first test -0.006 (N 9,849); next test of a run-over level +0.010; signature pairs (first -> next) absorbed ->
  absorbed -0.027, absorbed -> not +0.042, not -> absorbed -0.044, not -> not -0.014; thirds of the push into the level -0.008 / -0.031 /
  +0.009; median 38 minutes from the first test to the next.
- **Audit before the confirm years (look 903): PASS.** Day labels recounted by a loop for all 1,291 days: equal; the two means from plain
  group means: equal; 400 fades recounted trade by trade with python loops: all equal; day labels shuffled across days 4,000 times: a
  difference this large in 0.43% of shuffles. The confirm code run on the screen years as a separate command reproduces +0.0959.
- Forwarded to 2022-01..2025-05-16 as registered: T5 only, one-sided, effect >= +0.05.

## 7. RESULT of the confirm years (look 904) and Amendment A1 (the SETUP half of the idea)

**T5 on 2022-01..2025-05-16: NOT SUPPORTED.** DEFENDED days -0.050 (N 2,806) against RUN OVER days -0.012 (N 1,901): difference -0.037
[90% -0.105, +0.027], the opposite sign to 2016-2021 (+0.096). By half: +0.056, +0.133 (2016-2021), +0.005, -0.081 (2022-2025). The day's
first impression sorted later level tests through 2021 and has not since. Fade at every first test on 2022-2025: -0.027.

**Amendment A1, written 12:14 ET, before any of its outcomes was read.** The user's sentence was "a setup or a market level". The setup
half, with the fires and trades already built for row 311 (liquidity pull cash / overnight, tell; own direction, +-0.10 ADR20, 30 minutes):
- **First impression of a setup:** its first fire of the session WON (target first) or LOST (stop first); no label if neither.
- **S1 (one counted test):** the own-direction ride of that setup's LATER fires the same session (at least 30 minutes after the first, so
  its result is known), WON days minus LOST days, the three units combined with weights fixed from their screen-year counts of later fires.
  Two-sided 0.05 on the years to 2021; survives with p < 0.05, |effect| >= 0.05, same sign in both halves; then one-sided on
  2022-01..2025-05-16.
- Described: each unit's two means, and the later fires' own ride on WON days (is anything there to trade).

## 8. RESULT of Amendment A1 (look 905, 2026-12-05 12:16) and the verdict for row 312

**S1, the setup half: NOT SHOWN on the years to 2021** (confirm years not read for it). Later fires' own direction, first fire WON minus
LOST, weighted +0.008 [90% -0.017, +0.033], p 0.63, halves -0.009 / +0.024. Pull cash -0.027 after a win against -0.031 after a loss; pull
overnight -0.006 against +0.022; tell +0.015 against -0.038 (a gap in the idea's direction on 1,448 later fires, not tested alone).

**Verdict (NQ, to 2025-05-16; the held-back year was not read).** In the forms tested, the first impression of the day does not carry:
- a level's first test is a coin flip between held and run over (50.4% held), and its next test is a coin flip again whichever way the
  first one went (T1 -0.010, T2 -0.020);
- the 30-second trade-by-trade signature at the touch (push into the level, held = absorbed) does not sort the next test (T3 -0.014;
  absorbed twice -0.027 on only 184 cases, so that one is a weak null);
- the DAY's first tested level did sort later level tests on 2016-2021 (+0.096, placebo 0.4%) and reversed on 2022-2025 (-0.037): a
  pattern of one period;
- a setup's first fire winning or losing says nothing about its later fires that session (+0.008).
PARKED (co-025). Not tried, so not ruled out: a signature LEARNED from many trade features by a walk-forward model (2022-2025 is still
unread for the per-level tests); the app's own level-fade detectors rather than raw level touches. The form of this idea that IS confirmed
is row 296: the day's first impression read from the opening half hour, ridden for two hours, forgotten the next day.
