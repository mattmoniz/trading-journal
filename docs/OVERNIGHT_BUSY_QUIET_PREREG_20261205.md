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
