# Your reads as new test ideas: plan and draft definitions (2026-11-12)

Written 2026-11-12 08:27 ET from `date`, at the user's request ("Get new ideas from somewhere other than the current library ... You can do all these"). Sources: your own words in memory notes `user_profile_reading_method_20261103`, `user_lens_tpo_auction_day_types_20261104`, `user_trading_style_breakout_preference`, `feedback_charts_need_live_approach_not_frozen`. Nothing below has been run. Register rows 81 to 83.

## What of your method is already tested (so not repeated)

IB day types and carried-forward levels (register row 8, retired), rotation-leg VWAP as a tell filter (row 11), the B / D shape and its formation (overnight study, not confirmed), a defended edge as a way to call a D day (did not help, reverted at your word), short location into an accepting node (row 10, waiting on your answer), footprint imbalances (row 15, closed by you), capitulation at a defended level (rows 42, 43, parked).

## The three untested ones, in the order I would run them

### 1. The overnight / IB breakout that builds (you: "I love trading breakout")
- **Your words:** price closes beyond the overnight high or low and keeps making new extremes beyond it, volume piling up outside the old value; then keep firing in that direction. A drive has to be past the IB high/low or the overnight high/low.
- **Draft rule (to correct):** after 09:35, the first 1-minute close beyond the overnight high (or low); it "builds" when, within the next 15 minutes, price makes at least two new session extremes beyond that close and more volume trades beyond the level than inside the overnight range over the same minutes. Enter at the next minute's open in the breakout direction; stop back inside the overnight range by a rolling quantile of past pullbacks; exit by time (rest of the morning) or a trailing level, both calibrated, not typed.
- **Test:** explore 2023-04 to 2025-05-16 (1-minute bars and the per-second record), against the same entries with the direction randomised (placebo) and against "breaks that did not build". One counted test. Forward shadow log if it is a lead.
- **Why first:** it is the one style you trade best, the library has almost no breakout setups, and nothing like it has been tested.

### 2. Poor highs and lows as unfinished business
- **Your lens:** a high or low with no excess (price sat at the extreme instead of leaving a tail) or a single-print area is unfinished, and price tends to come back.
- **Draft rule (to correct):** a session high is POOR when two or more 30-minute periods touched it within one tick (no single-print tail); otherwise CLEAN. Question 1 (no trade): how often price returns to a poor high within the next session against a clean high, and how fast. Question 2 (a trade only if 1 shows a difference): from the next session's open, a position toward the poor extreme, out on the touch or at a time stop.
- **Test:** outcome-light first (a return rate, not P&L), then one counted trade test.

### 3. Fading the defended edge of a balance day
- **Your words:** balance is set early; the market tests a low, does not revisit it, makes a high, then defends both; fade the edges (no longs at the very top); a defended level = a zone that denied the second and third attempts; the stop goes beyond the last defended level.
- **Draft rule (to correct):** after 11:00, a day whose range so far is inside 1.0 x IB range of the IB (no extension past a rolling quantile); an edge counts as defended after 2 failed attempts to close beyond it; fade the 3rd test at the edge, stop beyond the furthest failed attempt plus a rolling overshoot, target the session POC or VWAP.
- **Test:** explore, against the same entries without the defended condition (does the defence matter?) and a direction placebo. One counted test.

## What I need from you before any counted test

For each one, look at the draft rule above and tell me what is wrong in it (the words "builds", "poor", "defended" are mine until you confirm them). For number 1 I will first show you about 10 real events on charts with the last minutes played back, so you can say "yes, that is it" or "no, that one does not count" (your note: frozen charts hide the tussle you look for).

## Separate from these: the two near-misses (done 2026-11-12)

- NQ-only fade (row 79): a lead at the edge on a fresh window, forward shadow log live, read at 60 rows.
- Stop sweep (row 80): second push not shown; the real near-miss (STOP_SWEEP +7.97 a row) is read forward at 60 rows; its rows were being dropped by a bug fixed 2026-11-11.
