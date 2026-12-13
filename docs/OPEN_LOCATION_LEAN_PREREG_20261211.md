# The open-location day lean (register row 458): PREREG

FROZEN 2026-12-11 15:37 ET (stamp from `date`), before any outcome was read. The only outcome-blind read before this was the signal count (`--count`).

This is step 1 of the probabilistic tussle plan agreed with the user on 2026-12-11 (memory `user_open_location_and_range_scaling_20261211`). The plan's steps:
1. a day lean;
2. how the break size scales with the expected range;
3. a calibrated tussle direction model, traded only in its top tier;
4. a decision layer for stop, target, managed exits and re-entry, using an EV gate and a random-direction control.

## 1. The user's claim (2026-12-11)

"A lot of days that opened up near the overnight high or previous day high and the overnight low and previous day low and immediately went for it were days that were gonna go in that direction, so prepare yourself accordingly as far as managing the trades."

**Mechanism (who is forced to trade):**
- An open at an extreme puts the stops of the overnight and prior-day traders within reach.
- Attacking the extreme at once forces those stops and the breakout orders resting there.
- If the day really has a direction, the run keeps going as those traders are trapped on the wrong side.

**Closest prior work:** STRONG_OPEN, the one-sided opening half hour (rows 296-300). It held up to 2025-05 and has faded since (row 358). The location condition here is new: the open must sit at the extreme and attack it first.

## 2. Data and periods

- NQ one-minute bars from `scratch/msm/minutes/NQ_minutes.parquet`, read through `tug_of_war.load_days()`. 959 sessions, 2023-03-07..2026-12-10.
- Levels and range:
  - PD_H / PD_L: the prior session's RTH high and low.
  - ON_H / ON_L: the 18:00-09:29 high and low.
  - ADR20: the mean full-session range of the prior 20 sessions.
- LEARN 2023-03..2025-06-30: tests H1 and H2.
- CHECK 2025-07-01..2026-12-10: described only. This window has been read about a dozen times by rows 445-456.
- Confirmation is not in this file. It is the 2010-2016 vault, one look, which needs the user's go (panel.py rule), OR the 2016-22 history. The 2016-22 history is reserved as the level-fight CONFIRM, so it is not used here.

## 3. The rule (all from the 09:30-09:44 bars, known at 09:45:00; cv-118)

- **Near:** the 09:30 open is within NEAR = 0.10 ADR20 of ON_H or PD_H (upper), or of ON_L or PD_L (lower).
  - Chosen on counts only. NEAR 0.05 gave 54 LEARN days; NEAR 0.10 gives 137.
  - At ADR ~300, 0.10 is about 30 pts.
- **Went for it (up; down mirrors):** all three must hold.
  - The 09:30-09:44 high trades 1 tick beyond that level.
  - It did so before price had moved NEAR ADR20 the other way from the open.
  - The 09:44 bar closes at least PUSH = 0.03 ADR20 above the open.
- **LEAN day:** the rule fires. If none of the four levels qualify but the first 15 minutes moved at least 0.03 ADR20 one way, the day is a **BASE** day. BASE is the same-pass baseline for the one-sided first 15 minutes (hr-041).
- **Trade (both kinds):**
  - Enter at the open of the 09:45 bar, 1 tick worse, in the signal direction.
  - Bracket of +-B = 0.25 ADR20, first passage. A bar touching both counts as the stop first; a gap through the stop fills at the open (cv-030).
  - Out by the 15:58 bar (the real walker `tug_of_war.walk` with its hold limit lifted).
  - Fee 1 pt per round trip, plus 1 tick of slip on a stop or time exit.
  - Score: net points / ADR20.
- **Days skipped:** a missing 09:30 or 09:45 bar, a gap inside the first 15 minutes, or no ADR20 yet.

## 4. Hypotheses (LEARN), Holm across 2 at 0.10, one-sided

- **H1:** mean net on LEAN days > 0.
- **H2:** mean net on LEAN days minus mean net on BASE days > 0. This asks whether the location adds anything to the plain first-15-minute direction.

**Statistics:** a 5-day stationary block bootstrap for each mean (one trade per day). H2 resamples each side separately. CI 90%.

**Reported, not tested:**
- side;
- the two halves of LEARN;
- year;
- target / stop share;
- the CHECK means;
- a sensitivity grid with NEAR 0.05 / 0.15 and B 0.15 / 0.40.

## 5. Power (stated before the run; memory feedback_state_power_before_offering_a_look)

- LEAN LEARN n = 137 and BASE n = 332 (counts). Per-trade sd is about 0.25 ADR20 at a +-0.25 bracket.
- **H1 MDE** (80% power, one-sided 0.05) is about 0.053 ADR20, roughly 17 pts.
  - A 60/40 first-passage split gives about +0.05 gross, so about 50% power.
  - A 65/35 split gives +0.075, so about 85% power.
- **H2 MDE** is about 0.063 ADR20.
- **This test CANNOT retire the idea** (co-025 needs MDE <= 0.015). A null result parks it for the vault look.

## 6. Reading the result

- **H1 and H2 pass:** a LEAD. The next step is the vault look (user's go), and the lean then becomes the day prior for step 3.
- **H1 passes and H2 fails:** the first 15 minutes carry the lean, and the location adds nothing. The plain first-15 direction becomes the day-prior input.
- **Both fail:** NOT SHOWN, underpowered. It is parked, and the vault look stays offered.
- **RTH vs Globex (hr-002):** this is an RTH-open rule. A Globex analog would be the 03:00 London open near ON extremes; it is not tested here and is recorded as an open item.

## 7. Files

- Script: `scripts/tape_state/open_location_lean.py` (`--selftest` 6/6, `--count`, `--run`).
- Output: `scratch/tape_state/open_lean/` (lean_trades.parquet, lean_result.json).
- Claim slug: `open_location_lean_20261211`.

## NOTE (2026-12-11, before any statistic was computed)

**What happened:** look 1269 crashed before computing any statistic. The trade's exit type was written into the same field as the LEAN / BASE label (`kind`), so the LEAN set came out empty.

**What was seen:** while diagnosing, the saved file showed only the pooled exit-type counts over all LEAN + BASE days (LEARN: 225 target / 207 stop / 37 time). Nothing was split by LEAN vs BASE, and no mean was seen.

**Fix and re-run:**
- The exit is now its own field, with an assert, and the selftest still passes (6/6).
- The test re-runs unchanged as the next look.

## RESULT (look 1270, finished from its saved trades by `--stats`; written 2026-12-11 after 15:40 ET)

**NOT SHOWN.**

| | Days | Net per trade (ADR20) | 90% CI | p | Points |
|---|---|---|---|---|---|
| H1: LEAN | 137 | -0.009 | -0.039 to +0.020 | 0.71 | -2.7 |
| BASE (plain first-15 direction) | 332 | +0.0135 | -0.010 to +0.037 | 0.17 | +4.2 |
| H2: LEAN minus BASE | | -0.023 | -0.062 to +0.016 | 0.83 | |

- Holm across H1 and H2: 1.0 / 1.0.
- LEAN exits: target 43%, stop 45%, the rest at time.
- **Described only:**
  - Side: up 81 days +0.011, down 56 days -0.040.
  - LEARN halves: -0.029 / +0.010.
  - Years: 2023 -0.016, 2024 +0.005, 2025 -0.024.
  - CHECK 2025-07..12: 80 days, -0.009.
  - Every sensitivity cell is negative: NEAR 0.05 / 0.15 x B 0.15 / 0.40.
- **Reading:** a day with a 60/40 lean would net about +0.05. The CI's upper bound, +0.020, excludes that, so within this window the claim is answered, not just underpowered.
- **Not retired** (co-025 needs MDE <= 0.015 in each of two nulls). It is parked, and the 2010-2016 vault look stays offered on the user's go.
- **Step 3 consequence:** the location lean does not go into the day prior. The plain first-15 direction (BASE, +0.0135, p 0.17) is no stronger; it is a candidate input only, not a finding.
