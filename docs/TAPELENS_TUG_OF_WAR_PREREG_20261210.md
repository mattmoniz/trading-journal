# The tug-of-war at a turn: does the side that keeps winning the rounds take off? (row 446) — pre-registration

Family / claim: `tug_of_war_rounds_20261210`. Script: `scripts/tape_state/tug_of_war.py`. Frozen 2026-12-10 21:15 ET, before any outcome is read.

## The user's read (2026-12-10 ~20:55 ET)
At an inflection point (a pivot, support or resistance) they wait for the "pull stack flip". It is a sharp back-and-forth: the bulls take a few
punches, the bears punch back, the bulls take a few more and get further, and eventually one side goes "up up and away". Following that
"water flow" gets them on before the take-off, because they can see the move being defended and moving the right way. Earlier the same night:
"recognize the cadence of the day": wide days (600-700 pt, 100-200 pt swings) are where turns pay, and on slow days most turn signals should be ignored.

Row 255 read the pull stack as single snapshots (an imbalance now, defenders stacked or pulled at the touch) and found powered nulls. This test
measures the SEQUENCE: who is winning the rounds.

## Data
- NQ minute bars with buy / sell volume, `scratch/msm/minutes/NQ_minutes.parquet`: 959 trade dates, 2023-03-07..2026-12-10.
  Bars are stamped at their start (cv-118); `sec` counts from the 18:00 ET open (cv-119).
- Book: Sierra-rule pull / stack per minute, rebuilt and doc-validated in row 255 (`scratch/pull_stack/*.parquet`, 2026-06-15..2026-12-02).
  Used only in Part C.
- ADR20 = mean full-session range (high - low) of the prior 20 sessions (causal). Days with fewer than 20 prior sessions are skipped.

## Definitions (fixed before outcomes)
- **Rounds.** A zigzag on minute highs and lows with reversal size r = 0.04 x ADR20 (about 18 pt at an ADR20 of 450).
  - A swing point is confirmed at the close of the minute whose close is r beyond the extreme in the reversal direction. It is known only then.
  - Swing points are walked on one continuous sequence per session (cv-098). Sessions do not join.
- **Long candidate** (shorts are the mirror):
  - The moment a swing LOW is confirmed that is higher than the previous swing low, i.e. a pullback defended higher.
  - Entry = the next minute's open + 1 tick.
  - Stop = that swing low - 1 tick. A stop fills at the stop or at the bar open if it is beyond it (cv-030).
  - Target = entry + L, with L = ADR20 / 3 (a "good move").
  - Time exit = 90 minutes, or the session cut (RTH 15:59; overnight 09:29, or 16:59 on the RTH-close side).
  - A minute that touches both the stop and the target counts as a stop.
  - Costs: MNQ $2/pt, $2 round trip.
- **Features at the candidate (all known at confirmation):**
  - `won`: the count of consecutive rounds in the candidate's direction, i.e. each new swing high higher than the last and each new swing low higher, counted back from now.
  - `progress`: (last swing high - the swing high `won` rounds back) / ADR20.
  - `pb_ratio`: this pullback's depth / the previous pullback's depth.
  - `delta_rounds`: oriented buy - sell over the last 3 rounds, divided by their volume.
  - `delta_pb`: oriented delta inside the last pullback (negative = the other side pushed hard and still failed).
  - `speed`: minutes per round.
  - `at_level`: the first swing of the run is within 0.05 x ADR20 of a major level. Levels: prior RTH high / low / close; overnight high / low and the RTH open (only after 09:30).
  - `range_so_far`: the session's range so far / ADR20 (the day's cadence).
  - `tod`: time of day.
  - `sess`: RTH or overnight.
- **Outcome:** trade P&L in $; also TAKE-OFF = target before stop.

## Parts
- **A. The forest (describe only).** Legs = zigzag with reversal r_L = ADR20 / 6, legs of at least L = ADR20 / 3. Describe:
  - legs per session, split by day-range tercile;
  - where legs start (time, at a level or not);
  - the "telegraph" numbers: once a move off a confirmed swing has gone 0.10 / 0.15 / 0.20 / 0.25 ADR20, how often it reaches L before
    returning to its start.

  No verdict.
- **B. The rounds (price + delta, 959 days).** LEARN = the first 2/3 of eligible dates; CHECK = the last 1/3.
  - On LEARN, describe take-off rate and $/trade by each feature.
  - Choose ONE cell from a fixed grid of 3 x 2 x 2 = 12, by net $/trade with at least 200 LEARN trades:
    - `won` in {>=1, >=2, >=3};
    - `delta_rounds` agrees (> 0) or any;
    - `range_so_far` in the top LEARN tercile for its time-of-day hour, or any.
  - The chosen cell is frozen and run once on CHECK.
  - Opposite-side placebo, same stop distance and target (cv-029).
  - Day-blocked CI (`validate.block_ci`, one-day blocks on daily means).
- **C. The book (depth days, about 100).** Inside the chosen cell, only on dates with valid pull / stack minutes:
  - `book_net` = (pull_bid_5 - pull_ask_5) summed over the minutes of the last pullback, oriented to the candidate's side
    (+ = the defender stacked or the attacker pulled).
  - Report $/trade and take-off for the top vs the bottom book_net tercile (cutpoints from the first half of the depth days, read on the second half).
  - Described only (about 100 days cannot carry a verdict).

## Pass / read
- B PASS (WATCH bar): CHECK $/trade > 0 with day-blocked t >= 2, AND it beats the placebo in >= 90% of the draws, AND both halves of CHECK are positive.
- Short of that: NOT SHOWN for this definition. The description (A, B LEARN tables, C) is still reported as the shape map.
- A pass goes to a frozen forward paper test (Sim1 log-only first), never straight to orders.
- One look (the ledger is charged before outcomes). RTH and overnight are reported separately (hr-002); the chosen cell is picked per session.

## Known limits
- Minute bars blur sub-minute punches; rounds at r = 0.04 ADR20 are the user's "punches" only approximately.
- Pre-chosen sizes (r, L, the level list) are one setting, not a sweep.
- 959 days is 2023-2026 only.
