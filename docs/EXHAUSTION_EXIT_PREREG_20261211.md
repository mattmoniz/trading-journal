# The exhaustion exit model (register row 461): PREREG

FROZEN 2026-12-11 16:11 ET (stamp from `date`), before any exit-model outcome.

**What was read before this (row 460):**
- Look 1279: every trail is worse than HOLD on these entries.
- Look 1280: stalls described.
- Look 1281: round trips described. The bigger the run, the less often it returns to the full stop. RTH LEARN: 56% of 20+ runs return, 21% of 100+, 11% of 200+.

**The user (2026-12-11 16:55 / 17:00 / 17:05):**
- "study the shape of when the market stops moving that direction ... if price lingers too much";
- "trails are hard to nail down";
- "build it into the model, the exit model".

## 1. Entries (fixed)

These are row 460's: the row 457 S trades, with the move out of the fight, the original stop, a minute walk with the stop checked first, out at the stop or the session cut.
- LEARN: 2023-04..2025-06.
- The gate: 2025-07..2026-12-10, one look for the pick, declared reused.

## 2. Decision rows and label

- **Decision rows:** at the close of each minute j while the trade is open and its best run is >= 0.5 R.
- **Exit price:** the decision is filled at the open of minute j+1, minus 0.25 slip and the 1 pt fee.
- **Label:** EXIT_GAIN = (exit at j+1's open) - (the trade's HOLD result). A positive value means getting out at j beats holding.
- **Inputs (bars <= j only), all in R or ADR20 units:**
  - RUN_R, RUN_ADR, CUR_R, GIVE_FRAC (giveback from the best / best);
  - MIN_SINCE_BEST;
  - STALL_RANGE_ADR, STALL_VOLR (volume per minute in the stall / in the run leg), STALL_DELTA (signed);
  - LEG_DELTA, SPEED (best / minutes to the best, in ADR per hour);
  - VOL5R (the last 5 minutes' volume per minute / the leg's);
  - MIN_IN_TRADE, CLOCK, SESS, R_ADR, DIST_STOP_R.
- **Learner:** LightGBM regression with Huber loss (heavy tails) and row 457's tree settings. Month folds over trades (`level_fight_models.fold_of`); out-of-fold predictions.

## 3. Policies (each exits at most once; otherwise HOLD)

- **P1 MODEL:** exit at the first decision row with a predicted EXIT_GAIN > 0.
- **P2 LATE PROTECTION:** ADR-scaled, so that about 100 / 200 pt sits at a typical ADR20 of about 330.
  - Once the run is >= 0.30 ADR20, the stop moves to entry + 1 pt.
  - Once the run is >= 0.60 ADR20, the stop moves to entry + 0.30 ADR20.
  - Fills are as in row 460: stop first in a bar, a gap fills at the open.
- **P3 = P1 + P2:** whichever exit comes first.

## 4. Tests (LEARN, out of fold)

- **Y1:** for each P in P1..P3, mean(P - HOLD) per trade > 0. Paired, 5-day stationary block bootstrap, Holm across the 3 at 0.10.
- **Y2 (guard):** the same policy on the same entries with a RANDOM direction (seed 461, a symmetric stop R). The model trained on the real trades is applied to the random trades' decision rows. The real gain must exceed the random gain (paired bootstrap), or the policy only reshapes luck.
- **Pick:** the passing policy with the largest Y1 mean.
- **The pick's ONE gate look:**
  - mean(pick - HOLD) > 0 on the gate trades, one-sided 0.10;
  - with the model refit on ALL LEARN rows and frozen before the gate (sha recorded).
- **Reported:**
  - each policy's net, win share, average win / loss;
  - the share of trades that ran >= 50 / 100 / 200 pt and ended at the full stop;
  - the share of 100+ runs kept as 50+ wins;
  - RTH / Globex; the halves.

## 5. Power

- Paired on about 14.5k trades. Row 460's exit differences had a CI half-width of about 1.3 pt, so the MDE is about 1.5 pt.
- The gate has a similar MDE.

## 6. Reading

- **A pick passes the gate:** the exit for the departure-entry test (queued). The two-lot runner (queued) is then tested on top.
- **Nothing passes:** HOLD stays the exit. Next is the departure entry.

## Files

- Script: `scripts/tape_state/exhaustion_exit.py` (`--selftest`, `--build`, `--learn`, `--gate`).
- Output: `scratch/tape_state/exhaustion_exit/`.
- Claim: `exhaustion_exit_model_20261211`.

## FIRST RESULT (Huber fit, LEARN) and AMENDMENT L2 (written 2026-12-11 16:15 EST, before the L2 fit)

### First result: nothing passes

| Policy | Minus HOLD | 90% CI | Note |
|---|---|---|---|
| HOLD | net -0.27 | | |
| P1 model exit | -1.30 | -2.85 to +0.20 | exits 64% of trades early: win share 63%, average win +14 |
| P2 late protection | -1.06 | -1.99 to -0.27 | worse than HOLD |
| P3 | -1.29 | | |

- Guards: P1 +0.03, P2 +0.28 (both about 0). The halves are worse in the second half.
- **P2 reading:** late protection cuts round trips (100+ runs ending at a full loss: 3.4% -> 0.9%), but a breakeven stop after a 0.30 ADR20 run is hit by normal pullbacks in runs that then go on. It costs more than it saves.

### Design error in P1 (Claude's)

- Huber loss estimates something between the median and the mean.
- EXIT_GAIN is strongly skewed: most held trades end at the stop, while a few run 100-200 pt.
- So the fit leans toward 'exit now', while the decision needs the MEAN gain.
- P1 as written tested a mis-specified model, not the user's idea.

### AMENDMENT L2

- P1' = the same inputs, folds, rows and rule (exit when the predicted gain > 0), with an L2 (mean) objective.
- P3' = P1' + P2.
- Y1 compares P1' and P3' with HOLD (Holm 2); Y2 is the same guard.
- This is a new look, and the Huber result above stands as recorded.
- P2 is not re-tested; its result stands.

## L2 RESULT (look 1283; written 2026-12-11)

**NOT SHOWN.**

| Policy | Minus HOLD | 90% CI | Note |
|---|---|---|---|
| P1' (L2 model) | -0.13 | -0.38 to +0.07 | exits only 0.3% of trades |
| P3' | -1.09 | | driven by P2 |

- **P1':** the mean-targeting model finds almost no moment where the expected value of exiting beats holding. The guard is +0.03, and the halves are -0.06 / -0.22.
- **Holm 1.0 / 1.0.** No pick, so the gate is not spent.
- **Row 461 reading:**
  - On these fixed entries, HOLD to the original stop is the best tested exit.
  - The stall shape predicts whether a new best comes (look 1280), but not by enough to pay for cutting the runs that continue.
- **Next:**
  - the departure entry (queued, with HOLD + the skid stop);
  - then the two-lot runner (queued) on top of it.
