# The fight in the ticks: speed, anger and forward progress of the back-and-forth at a level (row 447) — pre-registration

Family / claim: `tick_fight_20261210`. Script: `scripts/tape_state/tick_fight.py`. Frozen 2026-12-10 21:30 ET, before any outcome is read.

## The user's read (2026-12-10 ~21:25 ET, after row 446)
"You're gonna have to look at ticks ... see the fight in the velocity and the anger of the back-and-forth, the way you see it live ... a function
of time and velocity in those ticks and a back-and-forth, and then paying attention to the forward progress of one versus the other after a few
bouts. This should usually happen at a market level, and then be confirmed by like a delta flip." And: use VIX1D to be prepared for a big move
the next day, "to be prepared for looking for larger fights".

Row 446 used minute bars: price and delta alone gave no edge, and continuation matched a random walk. The book defense during the pullback leaned the user's way.

## Data
- NQ ticks: `scripts/msm/store.py`, trade side = aggressor. Dates 2023-04..2026-12 with ADR20.
- ADR20 and levels: from `scripts/tape_state/tug_of_war.py` `load_days()`, the same as row 446.
- VIX1D and VIX: `iv_daily_history` via `scripts/vx_flow/daily_doors.iv()`.
  - The value used for trade date d is the last close dated before d. It is known before the 18:00 open.
  - `r1d` = VIX1D / VIX; its trailing-60-close percentile (`pct_trailing`, house method) = PREPARED when >= 2/3.
- Book: TapeLens replay 500-contract bars (`scratch/tape_state/bars_<date>.json`, 107 days 2026-07-10..12-09), `flow`, + = bids added / asks pulled.
  Used only in Part C.

## Definitions (fixed before outcomes)
- **Bouts.** A tick zigzag with reversal rb = 0.012 x ADR20 (about 10 pt now, 3 pt in 2023). A swing is confirmed at the first trade that is rb
  beyond the extreme. A bout runs from one swing extreme to the next.
  - Per bout: size (pt), seconds, speed = pt / s, contracts per second, oriented aggressor share (buy - sell) / volume.
- **A fight** at the confirmation of swing k: the longest run of the most recent bouts (at least 4 bouts) whose whole span (max - min)
  is <= 4 x rb. The fight has not broken out yet.
- **Long candidate** (shorts are the mirror). At the confirmation of a swing LOW inside a fight (at least 4 bouts) that is higher than the
  previous swing low (a pullback defended higher), with the bulls LEADING:
  - net progress > 0: the count of higher highs + higher lows minus lower highs + lower lows across the fight's swings;
  - AND the mean speed of the up bouts > the mean speed of the down bouts.
- **Features** (known at confirmation):
  - `n_bouts`: bouts in the fight.
  - `progress`: as defined above.
  - `speed_asym`: log of up-bout over down-bout mean speed, oriented.
  - `anger_asym`: the same for contracts per second.
  - `heat`: the fight's contracts per second / the session's contracts per second over the prior 60 minutes.
  - `delta_pb`: oriented aggressor share inside the last pullback bout.
  - `flip`: the confirming segment (from the swing low to the confirmation) has oriented delta > 0 while the pullback bout's delta was < 0.
  - `at_level`: the fight's span is within 0.05 x ADR20 of a major level (prior RTH high / low / close; overnight high / low and the RTH open after 09:30).
  - `prepared`: the VIX1D regime above.
  - `range_so_far` / ADR20, `tod`, `sess` (RTH or overnight).
- **Trade.**
  - Entry = the first trade at least 250 ms after the confirmation, + 1 tick.
  - Stop = the swing low - 1 tick. A stop fill takes the trade price, but no better than stop - 1 tick.
  - Target = entry + ADR20 / 3, as a limit.
  - Time exit = 90 minutes, or the session cut used in row 446.
  - MNQ $2/pt, $2 round trip.
  - Placebo = the opposite side from the same moment, with the same stop distance and target (cv-029).

## Parts
- **A2. Does VIX1D prepare you for a big day? (describe only).** Using row 446's leg parquet, compare PREPARED vs other days on:
  - legs of at least ADR20/3 per day (RTH and full session);
  - the day's range / ADR20.
- **B. The fight (ticks).** LEARN = the first 2/3 of eligible dates; CHECK = the last 1/3 (the same split as row 446).
  - On LEARN, describe take-off vs fizzle profiles (feature medians) and $/trade by each feature tercile.
  - Choose ONE cell per session from 2 x 2 x 2 x 2 = 16, by net $/trade with at least 150 LEARN trades:
    - `n_bouts` >= 4 or >= 6;
    - `flip` required or any;
    - `at_level` required or any;
    - `prepared` required or any.
  - Freeze the cell and run it once on CHECK. Day-blocked CI on daily means; placebo.
- **C. The book (depth days, described).** Inside the chosen cell and inside all candidates:
  - `book_pb` = flow summed over the TapeLens bars that close inside the last pullback bout, oriented.
  - Terciles are cut on the first half of the depth days and read on the second half.

## Pass / read
- B PASS (WATCH bar), per session: CHECK $/trade > 0 with day-blocked t >= 2, AND beats the placebo in >= 90% of draws, AND both CHECK halves positive.
- Otherwise NOT SHOWN for this definition. The profiles (B LEARN, C, A2) are reported as the shape map.
- A pass -> a frozen forward paper test (log-only) with TapeLens marking the fights live. One look; RTH and overnight are reported separately.

## Known limits
- One bout size (0.012 ADR20) and one fight width (4 bouts); not a sweep.
- The book exists on 107 days only, and at 500-contract-bar resolution.
