# Pre-registration: single-price absorption on the tape, a latency-penalised forward-drift event study (register row 489, 2026-12-13)

FROZEN 13:43 ET 2026-12-13, before any event or forward price was computed. Family / claim `absorption_tick_event_20261213`. Script `scripts/edge_plan/absorption_tick_event.py`.

## Why

The user pasted a plan at ~13:40, after the absorption script failed on bars (row 488). Its key lines:
- "do not build another full backtest engine yet. Run a fast forward-drift event study first";
- "tick-level absorption has two brutal failure modes (short alpha half-life and passive adverse selection)";
- a hard kill gate: if the net drift at the real live delay "is flat or negative across all horizons, or only works at d = 0s where you cannot execute, close the book on absorption permanently".

It asked for two facts. Both were measured before this was frozen:
1. **Data.** The 10-year tick store holds trades only: time (µs), price, size, aggressor side. Market-by-price depth exists only for about 2026-06..12. There is no MBO.
2. **Live delay**, tick-triggered Sim1 orders, `scratch/fire_sim/live_lag.json` sidecar source, n 244: trigger to submit median 11.5 s (p25 7.5, p75 15.8); submit to fill 0.2-0.7 s. **d = 12 s** is our real delay.

Prior: absorption at levels has failed six times (rows 144, 145, 286, 288, 427, 488). What is new here is the trigger: heavy selling into ONE exact price within seconds, with nothing trading below it.

## Data

- Ticks: `scratch/stat_model/ticks/NQ/<date>.parquet`.
- Day context: from the stat book, `scripts/statbook/days.py load('NQ')`: `pd_h`, `pd_l`, `pd_vah`, `pd_val`, `on_h`, `on_l`, `adr20` (prior 20 sessions, shifted), `full`, `contract`.
- A date is used only if all hold:
  - the stat book row is `full`;
  - `adr20` is known;
  - the tick file's contract (`meta.code`) equals the stat book contract. Roll mismatches are dropped and counted.
- Explore: 2016-09-09..2025-05-16. Recent: 2026-06-15..12-11, reported separately. Sealed out (asserted); vault not read.

## Trigger (long; the short is the exact mirror: buy aggressor, nothing traded above)

At each sell-aggressor trade i at price P and time t:
- X_i = total sell-aggressor size at exactly P over (t - 5 s, t].
- No trade at any price below P over (t - 5 s, t].
- X_i >= theta, where theta = the pooled 99th percentile of X over every sell-aggressor trade of the prior 20 eligible sessions, in the same session part (RTH or Globex). This is causal; the first 20 eligible sessions are warm-up.
- The event is the first trade where all three hold. After an event, the same side waits 60 s before the next one.
- Session parts:
  - RTH events: 09:30:00-15:44:59 ET.
  - Globex events: 18:05:00-09:14:59 ET. Overnight levels are not complete there, so Globex uses the prior-day levels only.
- The 3-second window is a described variant only.

## Forward measurement (signed by side, in NQ points; $ = 1 MNQ at $2 / pt)

For each delay d in {0, 1, 3, 5, **12**, 20} s and horizon H in {5, 15, 30, 60, 300, 900} s:

- **Raw drift (the physics):** last trade price at or before t + d + H, minus the last trade price at or before t + d.
- **Executable net (the gate).** The order arrives at t + d + 0.25 s. Fills are taken from trades only, per the 12-05 house rule: the WORSE of the last same-side print at or before the arrival and the first one after it.
  - The buy fills at the worse ask-side print; the exit sell at t + d + H + 0.25 s fills at the worse bid-side print.
  - Then 1 extra tick each way (MNQ is thinner than NQ) and the $2 round trip (1.00 pt).
  - The optimistic first-after fill is reported beside, never used.
- **Location:** an event is AT A LEVEL if |P - L| <= 0.02 x ADR20 for any L in the side's set:
  - long: `pd_l`, `pd_val`, `on_l` (RTH only);
  - short: `pd_h`, `pd_vah`, `on_h` (RTH only).
  - Otherwise it is ELSEWHERE. Swing levels are not used.
- **Placebo:** the same days, sides and count, at times shifted +17 min 13 s (or minus that, if the shift would leave the session part), with the same fills.

## Counted test (one family, 6 tests; the KILL gate)

- **Population:** RTH, explore, AT-LEVEL events, d = 12 s, worse fill, net.
- **Cells:** side {long, short} x H {60, 300, 900} s. These are the horizons a minutes-scale trader can use; the user cannot trade on speed.
- **Statistic:** per-day sum of net $ over the cell's events, on days with at least one event. One-sided `validate.stationary_boot_p` (mean > 0), with Holm over the 6 cells at alpha 0.05. $ / event = sum / N (hr-062).
- **ALIVE** if at least one cell has net mean > 0 and Holm p < 0.05, and the recent window has the same sign there (described).
- **KILL** (the user's pasted rule) if no cell is ALIVE. If additionally the net mean is <= 0 at d = 12 s for EVERY H, side and location, it is reported as "closed at our speed".
  - Whether that retires absorption research for good is the user's call: co-025 needs two pre-registered nulls with MDE <= 0.015 ADR20, and this would be one of them.
  - MDE80 is reported per cell in ADR20 units.

## Described, not counted

- Every other d, H and location; ELSEWHERE vs AT LEVEL; the 3 s window.
- Globex, judged by the same gate (hr-002; hr-039 says to test it from scratch); the recent window; the placebo.
- Part 2 (depth, about 2026-06..12 only): the iceberg condition, X > 3 x the largest displayed best-bid size at P over the window, read from `scratch/msm/head2/stage1/bbo`.
  - Run only if Part 1 shows a net-positive mean at d >= 12 s anywhere. A filter on about 120 days cannot rescue a dead curve, and its power is low.

## Hygiene

- A look is logged before any forward price is read (hr-023). The selftest uses synthetic ticks only.
- Days are processed one file at a time (hr-028), with 2 workers under `scripts/msm/guard.sh 2000`.
- The claim is updated with the result, whichever way it goes (hr-024).

## Result (look 1369): KILL. No cell passes; the net is negative at our delay for every horizon, side and location

- Run: `scratch/edge_plan/absorption_tick_event/{run.log,summary.json,events.parquet}`, exit 0.
- 547,591 events in total (both windows, both session parts, 3 s and 5 s windows).
- Day status: 2,404 sessions ok, 4 without ticks, 1 contract mismatch.

**Counted cells** (RTH, explore, at a level, d = 12 s, worse fill, net):

| Side | H | Events (days) | $ / event | p (Holm) | MDE80 |
|---|---|---|---|---|---|
| Long | 60 s | 3,842 (1,123) | -4.95 | 1.0 (1.0) | 0.0016 ADR20 |
| Long | 300 s | 3,842 | -5.15 | 1.0 | 0.0034 |
| Long | 900 s | 3,842 | -5.34 | 1.0 | 0.0060 |
| Short | 60 s | 4,947 (1,330) | -4.17 | 1.0 | 0.0022 |
| Short | 300 s | 4,947 | -3.37 | 1.0 | 0.0025 |
| Short | 900 s | 4,947 | -3.98 | 1.0 | 0.0046 |

**The physics (described).** At ZERO delay and before any cost, the last-trade move 5-30 s after an at-level event is:
- long -0.06 / +0.03 / -0.09 pt;
- short -0.14 / -0.17 / -0.11 pt.

The placebo at shifted times moves the same. There is no snap-back for a faster trader to catch either: this is not an execution-speed problem.

The net loss of about 2.1 pt per event is the cost:
- 1.00 pt round trip;
- 0.50 pt for the extra ticks;
- about 0.5 pt from the worse fill.

There is no drift to pay for any of it.

**Elsewhere vs at a level.** The same, so the level adds nothing.

Recent 2026-06..12, Globex and the 3 s window all agree. The best net cell at d >= 12 s anywhere is recent RTH short at a level, d = 20 s, 900 s: +0.17 pt on 264 events. Its d = 12 s sibling is -0.86 pt and the explore window is -1.99 pt: one noisy cell of about 144.

**Part 2 (depth / iceberg) not run.** The prereg's condition ("only if") is not a duty. That one cell does not justify a filter on about 120 days.

**Verdict:** NOT SHOWN. By the user's pasted rule the book on absorption is closed at our speed, and at any speed (zero-delay drift is about 0).

**co-025:** this is a pre-registered null with MDE80 <= 0.006 ADR20. Row 488 on 500-contract bars is a second one, with a CI half-width of about 0.014 R on 8-9 pt risk, about 0.1 pt. Both are far below 0.015 ADR20. Retiring absorption-at-levels research is flagged for the user (`absorption_retire_20261213`).
