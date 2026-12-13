# Managed exits for the fight trade (register row 460): PREREG

FROZEN 2026-12-11 16:02 ET (stamp from `date`), before any managed-exit outcome was computed.

**What was read before this:** look 1278 (`scripts/tape_state/winner_sizes.py`, described only) read hold-to-stop-or-close and one give-back exit (half the run after 1R) on these entries.
- Hold: RTH LEARN +0.44, Globex -1.97; now RTH -2.98, Globex -4.56.
- Give-back: RTH LEARN -1.29.
- About 24% of trades ran 1R and were then stopped at the full stop.

The give-back variant is NOT re-tested here; its parameters differ from E3.

**The user (2026-12-11 ~16:45):** "That's way too many trades that are in profit that come back around ... 50 points, hundred points, 200 points ... It's our exits now, or management."

## 1. Entries (fixed, not under test)

- **Trades:**
  - The row 457 S trades: LEARN 2023-04..2025-06, 14,547.
  - The row 459 gate trades: 2025-07..2026-12-10, 10,241.
- **Entry:** with the move out of the fight, at the open of the minute after resolution, +1 tick.
- **Stop:** the original stop, tol past the zone. R = the stop distance.
- **Bars:** a minute-bar walk to the stop or the session cut (`tug_of_war.cut_sec`: RTH 15:58, overnight 09:29).
  - The stop (and any moved stop) is checked first in a bar; a gap through a stop fills at the open (cv-030).
  - The best run is updated after the stop check, so a bar's high cannot both raise the trail and stop the trade inside that bar.
- **Costs:** 1 pt fee, plus 0.25 slip on stop / trail / close exits.

## 2. Exits

| Exit | Rule |
|---|---|
| E0 HOLD | the original stop to the cut |
| E1 BREAKEVEN | once the run is >= 1R, the stop moves to entry |
| E2 RATCHET (primary) | once the run is >= kR (k = 1, 2, 3...), the stop moves to entry + (k-1)R; it never moves back |
| E3 WIDE TRAIL | once the run is >= 1R, the stop = best - max(1R, 0.4 x run); never below the prior stop |
| E4 DAY TRAIL | once the run is >= 1R, the stop = best - 0.10 ADR20; never below the prior stop |

## 3. Control (cv-029, cv-042 spirit)

- The same entries and times, with a **random direction** (seed 460; one draw per trade).
  - Stop R on the side against that direction; the same five exits.
- On a coin-flip entry no exit can earn more than -costs on average, so this measures what an exit does to pure luck.
- **The exit effect:** D_x = (Ex - E0) on the real entries minus (Ex - E0) on the random entries. Both are per-trade means.

## 4. Tests (LEARN only; RTH and Globex pooled; session reported)

- **X1:** for each x in E1..E4, mean(Ex - E0) on the real entries > 0. Paired per trade, 5-day stationary block bootstrap, one-sided. Holm across the 4 at 0.10.
- **X2 (guard, for each x passing X1):** D_x > 0 by the same bootstrap. An exit that helps the real entries no more than coin flips is NOT credited.
- **Pick:** E2 if it passes X1 and X2. Otherwise the passing exit with the largest LEARN mean.
- **The pick gets ONE look on the gate** (2025-07..2026-12-10): mean(pick - E0) > 0 AND the pick's own net > 0.
  - The gate was used by rows 445-459; it is declared reused.
  - CONFIRM 2016-22 would follow a gate pass.
- **Reported:**
  - each exit's net, win share, average win / loss;
  - the share of trades that ran >= 1R and then ended at a loss;
  - the share of the >= 100 pt runs kept as >= 50 pt wins;
  - RTH / Globex; the LEARN halves.

## 5. Power

- The comparisons are paired on the same trades, so the variance comes from the exit difference only.
  - An estimated SE of about 0.3-0.5 pt for (Ex - E0) on about 14.5k trades with a design effect of 1.5.
  - The MDE is about 1 pt.
- The gate (10k trades) has a similar MDE.

## 6. Reading

- **A pick passes the gate and nets > 0:** a LEAD. CONFIRM 2016-22, then forward paper.
- **It passes but still nets < 0:** the exit helps, but the entry still loses. It becomes the exit for the departure-entry test (the user's staircase + opponent weakening).
- **Nothing passes X1 / X2:** management on these entries only reshapes luck. The departure entry is the lever.

## Files

- Script: `scripts/tape_state/managed_exits.py` (`--selftest`, `--learn`, `--gate`).
- Output: `scratch/tape_state/managed_exits/`.
- Claim: `managed_exits_fight_20261211`.

## RESULT (look 1279, LEARN; written 2026-12-11)

**NOT SHOWN: every managed exit loses to holding.** Nothing passes X1, so the gate is not spent.

| Exit | Net pts/trade | Minus HOLD | 90% CI | Win share | Avg win / loss | Ran 1R then lost | Runs 100+ kept as 50+ |
|---|---|---|---|---|---|---|---|
| E0 HOLD | -0.27 (RTH +0.44, Globex -1.97) | | | 25% | +87 / -29.5 | 24% | 71% |
| E1 BREAKEVEN | -0.83 | -0.56 | -1.48 to +0.26 | 16% | | 33% | 47% |
| E2 RATCHET | -1.47 | -1.21 | -2.56 to +0.08 | 27% | +52 / -21 | 23% | 51% |
| E3 WIDE TRAIL | -1.41 | -1.14 | | 47% | +29 / -28.5 | 2.3% | 41% |
| E4 DAY TRAIL | -1.49 | -1.22 | | 44% | | 5.7% | 44% |

- **Holm:** 1.0 for all four.
- **X2 vs the random direction:** only E1 is better than on random entries (+0.62, p 0.064). It still loses to HOLD.
- **Halves:** every exit's deficit vs HOLD is larger in the second half.
- **Reading:**
  - The trails do what they were built for: a +1R run rarely becomes a loss.
  - The price is the big runs, which are cut early.
  - On an entry with no directional edge, the two effects cancel or worse (the martingale result).
  - The giveback is the cost of keeping the 100-200 pt winners. The lever is the entry: fewer trades that fail outright.
- **Next:** the departure entry (user 16:20 / 16:30), with HOLD as its primary exit and the skid-forecast stop.

## DESCRIBED: HOW RUNS STOP (look 1280, `scripts/tape_state/run_stalls.py`, LEARN, no test; user 16:55 'the shape ... if price lingers too much')

**Events:** 44,677 stall events in 4,235 trades with a 50+ pt run. A stall is k minutes without a new best.

**The share that later makes a new best falls with the stall's length:**

| Stall length | New best later | Exit now minus hold | 90% CI |
|---|---|---|---|
| 5 min | 74% | -8.9 | -12.8 to -5.1 |
| 10 min | 67% | -6.5 | |
| 15 min | 62% | -4.8 | |
| 20 min | 57% | -4.2 | |
| 30 min | 53% | -3.6 | -7.8 to +0.4 |

**Shape:**
- A tight, quiet stall usually continues (5 min, low range: 85%).
- A WIDE stall with HEAVY volume vs the run leg usually ends the run:
  - 30 min, high range: 36%;
  - 30 min, high volume: 44%.

**But exiting at a stall is still worse than holding, in every cell, on average.** The continuing runs are large.
- 150+ pt runs lose the most when exited: -10 to -21 pt.
- Cells near zero: 30 min with a 50-100 run +0.8; 20 min with a wide range -1.1; 30 min with high volume -1.7.

**Reading:**
- The shape is real: it predicts whether a new best comes.
- No single cut pays yet. A combined exhaustion model (stall length + churn range + volume + run size + time of day) is the candidate.
- It must beat HOLD in a pre-registered LEARN fit, then get one gate look.
