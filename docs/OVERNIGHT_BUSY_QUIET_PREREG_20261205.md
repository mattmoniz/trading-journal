# Overnight ideas: busy versus quiet volume, and the trade shapes not yet tried

Register row 321. Family / claim `overnight_busy_quiet_20261205`. Runner `scripts/edge_plan/overnight_busy_quiet.py`.
Drafted 2026-12-05 18:41 ET. User, about 18:27: "we need to test the right shape for it and differentiate busy volume vs not"
(after I said the overnight continuation ideas had only been scored with the cash-session trade shape). Sections 1 to 8 are
FROZEN at the commit that adds this file, before the script reads an outcome. Section 9 (outcome-free counts, the volume cuts
they fix, the power) is added and committed before the look. Results go in section 10.

## 1. The question

Four overnight continuation ideas looked alive on 2016-2025 and then failed or vanished on other data. None was ever split by
how busy the market was when the event happened. The user's point: a break that happens on real participation may carry on,
and one in a dead market may not, and pooling the two hides both.

Two questions, in this order of weight:

1. Does the result after an overnight continuation event differ between BUSY and QUIET volume? (counted)
2. Do trade shapes that were never tried (a tight stop with a far target, held to the morning) change the picture? (described)

## 2. What has already been seen on these years (disclosed)

- Every event used here was found on these same years, 2016-09-09..2025-05-16. Each idea's POOLED level is therefore biased
  upward here. The new information is the DIFFERENCE between busy and quiet events, which no earlier look split on.
- Look 897 (row 310) already ran a symmetric shape grid for the overnight break, the pooled overnight levels and the Globex
  flush continuation: stop / target 0.10, 0.25, 0.40 of ADR20 by 60, 120, 240 minutes. Dollars a trade barely moved with the
  shape (overnight break about $7 at 0.10 and $13 to $14 at 0.25 / 0.40, the second half $1 to $8; flush continuation $3 to
  $9). The cash shape (0.25 / 120) reaches a barrier on only 20% of overnight trades; 0.10 / 120 reaches one on 72%.
- 2011-2016 (looks 899, 921): overnight break 0.000, its 0.10 / 60 form +0.010, flush continuation 0.10 / 60 +0.011, monthly
  open 0.000. Held-back year (look 842): quiet wake-up overnight 0.000 on 25 events.
- Row 284 split the wake-ups by NOISE (quiet or busy volatility before the burst), not by volume: quiet-origin was best on
  2016-2025 and worst on the held-back year.

## 3. Data

- NQ (counted) and ES (sign check) stitched one-minute bars, 2016-09-09..2025-05-16, through
  `opening_half_hour_vault.frame(root, 'calib')` (it asserts that no held-back bar is loaded). No 2010-2016 bar and no bar
  after 2025-05-16 is read.
- Events are not rebuilt. They are loaded from the saved tables of looks 896, 920 and 841, event columns only (cell, trigger
  bar, date, ADR20, side). The outcome columns in those files are not read.

## 4. Populations (the trade is always WITH the event)

| Name | Events | Saved rows (NQ) |
|---|---|---|
| BREAK | prior-day high or low touched overnight, traded with the break (`EXT_PD_O`) | 1,939 |
| FLUSH | Globex flush continuation (`FLUSH_GLX_CONT`) | 1,000 |
| MOPEN | monthly open touched overnight, traded with the break (`MOPEN_O`, NQ only) | 356 |
| WAKE | quiet wake-up bursts outside cash hours, traded with the burst | 605 |
| NAMED | the four above together (a row that appears twice at one instant and side is kept once) | counted |
| LEVELS | all eight overnight level cells of row 310, traded with the break (BREAK is inside it) | 23,883, counted |

Kept: entries from 18:00 to 08:59 ET, sessions that are not thin-front (roll week). The 16:00-17:00 hour is left out because
a prop position must be flat by 16:59.

## 5. The busy reading (no price, nothing after the trigger bar)

Volume traded in the 30 clock minutes ending at the trigger bar's close, ranked against the same clock window on the prior 60
traded, non-thin sessions (at least 30; ties count half). The rank is rolling, so the tripling of overnight volume since 2016
and the time of night are both taken out: BUSY means busy for that hour, lately.

BUSY = rank at or above `hi`; QUIET = rank at or below `lo`. `lo` and `hi` are each counted population's own thirds of the
event ranks, rounded to 0.05, fixed by `describe` from counts alone (section 9). The four single ideas use NAMED's cuts.

Described only: the same split on the session's volume so far (18:00 to the trigger bar), and the split inside three parts of
the night (18:00-01:59, 02:00-07:59, 08:00-08:59).

## 6. Trade shapes (entry at the next bar's open; 1.0 point of costs in every dollar figure)

| Shape | Stop | Target | Exit if neither | Role |
|---|---|---|---|---|
| MATCH | 0.10 ADR20 | 0.10 ADR20 | 120 minutes | COUNTED. Reaches a barrier on about 72% of overnight trades, the same share the cash recipe reaches in cash hours (73%). Fixed for that reason, not for its result (0.10 / 60 scored higher in look 897). |
| CASH | 0.25 | 0.25 | 120 minutes | the forward logs' shape, for reference |
| ASYM | 0.10 | 0.30 | the 09:25 close | never tried: tight stop, far target, held to the morning |
| RUN | 0.10 | none | the 09:25 close | never tried: tight stop, let it run |
| HOLD | none | none | the 09:25 close | the raw drift, with the signed move at 15, 30, 60, 120, 240 minutes |
| ASYM flipped | 0.10 | 0.30 | the 09:25 close | every direction turned: the placebo an uneven shape needs (cv-029) |

Fills: the barrier price, or the bar's open if it opened beyond it. Stop and target inside one bar count as the stop for the
uneven shapes (the symmetric shapes keep the house rule: no result, out at that bar's close). A contract change ends a trade.

## 7. Tests and the rule (fixed now)

Statistic for the counted tests: targets minus stops per trade under MATCH, BUSY events minus QUIET events.

- T1: NAMED. T2: LEVELS. Two-sided (the direction was not predicted), Holm at 0.10 across the two.
- p value: days are resampled whole with both groups together, then months; the larger p of the two is used (10,000 draws).
- **LEAD** needs all of: Holm p under 0.10; the winning side's own cell at +0.05 or more; both halves positive; 2023-2025
  positive in targets minus stops AND in dollars; dollars positive after costs at ADR 637.9; ES difference of the same sign.
- Anything else is **NOT SHOWN**. The single ideas, the other shapes, the session-so-far reading and the parts of the night
  are descriptions and carry no verdict.
- ADR references for dollars: 637.9 (the screen years' reference) and 910.4 (ADR20 on 2026-12-04).

## 8. What each outcome leads to, and what this cannot show

- **LEAD:** not a confirmation, because the events came from these years. I ask the user for one read of the bars after
  2025-05-16 with the rule frozen as it stands, stating its power first, and propose scoring the forward events a second way
  (same events, the lead's rule). No Sim1 order from this test.
- **NOT SHOWN:** parked with the smallest difference the test could have found. No other volume window, cut or shape is run on
  these years afterwards. The forward logs stay as they are.
- **Shapes:** an untried shape is PROPOSED as a second scoring arm on the forward events only if it shows at least 1.5 times
  MATCH's dollars with both halves and 2023-2025 positive (row 310's rule) and its flipped twin does not. The user decides.
- **Retire rule:** co-025 does not apply (first test of this split).
- **Limits:** a positive pooled figure here repeats what the screens already showed. A busy-versus-quiet difference found on
  the screen years can still be a pattern of 2016-2022, like the pooled ideas were; only later data can say.

## Checks

- `selftest`: 18 synthetic checks (window volumes against a brute-force sum; no rank changes when later volume changes; thin
  sessions carry no event and no reference; eight hand-built trades for the walker; the bar-by-bar recount equals both trade
  walkers; the difference test rejects 18 of 200 null draws at 0.10; a planted effect is found, no plant is not). PASS 18 / 18.
- `audit` before the look: stored ranks of 300 random events per market against a plain-loop recount.
- `recount` after the look: 300 random trades per shape against a bar-by-bar loop written from this text.

## 9. Counts, the cuts they fix, and the power (written 18:43 ET, before any outcome)

`describe` (counts only) and `audit` (no outcome) ran after the freeze commit 562bdeb6.

| NQ population | Saved | Kept (18:00-08:59, not thin) | BUSY | MID | QUIET | No rank yet |
|---|---|---|---|---|---|---|
| BREAK | 1,939 | 1,939 | 640 | 566 | 726 | 7 |
| FLUSH | 1,000 | 967 | 328 + | 337 - | 300 | 2 |
| MOPEN | 356 | 356 | 107 + | 123 - | 124 | 2 |
| WAKE | 569 | 500 | 325 | 122 | 49 | 4 |
| NAMED (counted) | 3,645 | 3,645 | 1,386 | 1,060 | 1,184 | 15 |
| LEVELS (counted) | 23,883 | 23,883 | 8,788 | 7,408 | 7,566 | 121 |

(FLUSH and MOPEN group counts are from the first describe run, before correction 2 below moved rank-0.85 events from MID to
BUSY; their exact counts are in `scratch/edge_plan/overnight_busy_quiet/describe.json`.)

- **Cuts fixed:** NAMED and the four ideas: QUIET at or below 0.60, BUSY at or above 0.85. LEVELS: 0.50 and 0.80. The events
  themselves happen in busier-than-usual windows (median rank 0.72 to 0.75; wake-ups 0.90), so "QUIET" here means "not busier
  than usual", not "dead". Session-so-far reading (described): 0.40 and 0.75 for both.
- **Two corrections after the freeze, both before any outcome:**
  1. The saved wake-up table also holds 110 NQ rows dated 2026 from a later descriptive run. The script's own date guard
     stopped the first run; those rows are now dropped at load and were never used. WAKE has 569 saved rows, not 605.
  2. The cuts are rounded to two decimals so that a rank exactly on a cut falls on the stated side.
- **Audit (no outcome):** the stored ranks of 300 random events per market and reading equal a plain-loop recount, 1,200 of
  1,200.
- **No level events 08:00-08:59** (the level cells stop at 07:29), so that part of the night holds flush and wake-up events only.
- **Power.** One unit of the counted statistic is one barrier, 0.10 ADR20: about $128 on one MNQ at ADR 637.9, $182 at 910.4.
  - NAMED: standard error of the difference 0.034 to 0.038. A true difference of 0.10 to 0.12 (about $13 to $15 a trade at
    ADR 637.9, $19 to $21 at 910.4) is found 80% of the time. Smaller differences will mostly be missed.
  - LEVELS: 0.013 to 0.024. A true difference of 0.04 to 0.075 (about $5 to $10 at 637.9) is found 80% of the time.
- **My odds before the look:** about 1 in 4 that either difference clears the test, about 1 in 8 that one meets every LEAD
  condition. A LEAD would still need later data.

## 10. RESULT (look 929, logged 2026-12-05 18:43:59 ET, after commits a31f6892 and 49b7aab8): NOT SHOWN on both counted tests

**Counted (targets minus stops at +-0.10 ADR20 / 120 minutes, BUSY minus QUIET, NQ 2016-10..2025-05):**

| Population | BUSY | QUIET | Difference [90%] | Two-sided p | Holm | Verdict |
|---|---|---|---|---|---|---|
| NAMED (3,645 events) | +0.066 (n 1,386) | +0.084 (n 1,184) | -0.017 [-0.072, +0.039] | 0.63 | 0.77 | NOT SHOWN |
| LEVELS (23,883) | +0.037 (n 8,788) | +0.022 (n 7,566) | +0.015 [-0.013, +0.043] | 0.39 | 0.77 | NOT SHOWN |

- Smallest difference the test would have found 80% of the time: 0.095 (NAMED), 0.048 (LEVELS). Not a powered null in the co-025 sense.
- Inside each of the four ideas the sign is the same and none is separable: BREAK -0.015, FLUSH -0.065, MOPEN -0.045, WAKE -0.086
  (quiet at or above busy). ES leans the other way (NAMED +0.095, p 0.007 described; LEVELS +0.026). The two markets disagree.
- 2023-2025, NAMED: BUSY -0.002 (n 406), QUIET +0.099 (n 293). By year the sign flips back and forth.
- Described second reading (the session's volume so far): NAMED -0.053 (p 0.15), LEVELS -0.032 (p 0.075): quiet nights no worse.

**Audit.** Ranks: 1,200 of 1,200 equal a plain-loop recount (before the look). Trades: 300 of 300 per shape (MATCH, CASH, ASYM,
RUN) equal a bar-by-bar loop written from this text. Reconciliation with look 897: BREAK at 0.25 / 120 is +0.0526 and $13.66 at
ADR 910.4 here and there; at 0.10 / 120 +0.0609 and $6.42 here and there.

**Shapes (described; dollars a trade on one MNQ at ADR 910.4, after costs; these pooled levels are biased up, section 2):**

| Shape | NAMED all years | 2016-2020 | 2021-2025 | 2023-25 (n 995) | BREAK | FLUSH | MOPEN | WAKE |
|---|---|---|---|---|---|---|---|---|
| CASH 0.25 / 0.25 / 120 min | +19.51 | +24.03 | +15.11 | +7.92 | +13.66 | +11.76 | +38.63 | +38.37 |
| MATCH 0.10 / 0.10 / 120 min | +10.91 | +12.88 | +8.99 | +5.94 | +6.42 | +8.19 | +15.72 | +30.20 |
| ASYM stop 0.10, target 0.30, to 09:25 | +15.85 | +25.52 | +6.42 | +11.17 | +9.81 | +15.95 | +20.14 | +37.66 |
| RUN stop 0.10, no target, to 09:25 | +5.15 | +11.74 | -1.28 | +14.04 | -1.10 | +4.31 | +10.39 | +23.65 |
| HOLD no stop, to 09:25 | -3.03 | +0.39 | -6.36 | -4.06 | -5.95 | -31.25 | +39.98 | +18.36 |

- No untried shape beats the cash shape on the pooled ideas. ASYM is 1.49 times MATCH's dollars at ADR 637.9 (10.50 against
  7.05), under the 1.5 rule, and below CASH; its flipped twin loses $18.07, so the direction is real on these years, as known.
- **The continuation is a one-to-two-hour effect and is given back by the morning.** NAMED drift with no stop, share of ADR20:
  +0.0054 at 15 min, +0.0068 at 30, +0.0081 at 60, +0.0089 at 120, +0.0029 at 240, -0.0006 at 09:25. A longer hold is the
  wrong shape for these events.
- Busy and quiet differ in path, not separably: BUSY +0.0110 at 120 min and -0.0113 by 09:25; QUIET +0.0083 at 120 and
  +0.0073 by 09:25 (HOLD, BUSY minus QUIET -0.019 [-0.041, +0.003], p 0.16). A busy event pops and is faded by the morning; a
  quiet one drifts and holds. Described only.
- By idea: the wake-up burst peaks at 30 minutes (+0.018) and is gone by two hours; the monthly-open break is the only idea whose
  drift keeps building (to +0.046 at four hours) on 356 events; the flush continuation reverses by the morning (-0.016).
- Described slice, thin, post hoc: flush and wake-up events entered 08:00-08:59 (162, about 19 a year) +0.222 at MATCH, first
  half +0.071. Not a finding; it overlaps the 08:30 release question that is already parked.

**What a forward log can settle (from the same rides; 80% power, one-sided 5%):**

| Idea, cash shape | Events a year | Dollars a trade (all years / 2023-25) | Spread per trade | Years of forward events needed |
|---|---|---|---|---|
| WAKE overnight | 58 | 38 / 20 | 328 | 8 / 30 |
| MOPEN break | 41 | 39 / 35 | 252 | 6 / 7 |
| FLUSH continuation | 112 | 12 / 1 | 235 | 22 / never |
| BREAK | 225 | 14 / -2 | 248 | 9 / never |
| NAMED pooled | 424 | 20 / 8 | 257 | 2.5 / 15 |

The tighter MATCH shape reads faster only for the wake-ups (4 years in place of 8 at the all-years size); for the others it is
slower. No shape brings any single idea under about four years.

**Verdict and next step.** NOT SHOWN, parked. Per section 8: no other volume window, cut or shape is run on these years, and the
forward logs stay as they are. The shape was not what held the overnight ideas back, and a busy / quiet volume split does not
separate them. The forward logs are watch lists: at their event rates they cannot confirm or reject an edge of this size in
under several years.

**Autopsy.** Why the split found nothing: the events already happen in busier-than-usual windows (median rank 0.72 to 0.90), so
"quiet" events are ordinary-volume events, and the two-hour outcome is about the same in both. Why the shape does not matter:
the edge on these years is a small drift (under 1% of the daily range, about $16 gross at today's range) that any stop / target
pair collects in roughly the same amount; shapes move the win rate and the worst trade, not the expectation.
