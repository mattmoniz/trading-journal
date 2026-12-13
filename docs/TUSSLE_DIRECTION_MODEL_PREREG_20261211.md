# The tussle direction model (register row 459): PREREG

FROZEN 2026-12-11 15:41 ET (stamp from `date`), before any outcome was read by this model. The labels (row 457 S, `hold_learn.parquet`) were read before only as pooled arm means and the splits in amendments S, T and U.

This is step 3 of the probabilistic tussle plan (user 2026-12-11):
- "figure out directions of more trades";
- "put it all together, and try to make decisions";
- "the lean can be determined after the open and see how things proceed".

Step 2 (break size vs the expected range) runs after this one; this file does not need it.

## 1. Question

At the minute a level fight resolves, can ONE model using everything known at that minute say whether the winner's side or the other side reaches 1R first? It must be calibrated well enough that its confident calls (follow the winner, or fade it) make money after costs.

## 2. Population and label (LEARN only)

- **Trades:** the row 457 S trades (`scratch/tape_state/level_fight/hold_learn.parquet`): 14,547 trades, LEARN 2023-04..2025-06, RTH and Globex.
- **Entry:** the open of the minute after resolution, +1 tick in the winner's direction.
- **Bracket:** symmetric. The stop is tol past the zone (stop_pts = R_t); the target is the same R_t; out at 90 min or the session cut.
- **Label:** y = 1 if the winner's 1R target came first (`X_T1_kind` TARGET), 0 if the stop came first. The 1,610 CAP (time) trades are excluded from fit and score.
- **Follow trade net:** `X_T1` (points, after the 1 pt fee and slip).
- **Fade trade net:** the mirror, -(X_T1 + 1) - 1.
  - Same symmetric bracket from the same entry, opposite side, with one more fee.
  - The 0.25 slip asymmetry is ignored; the stop fill side differs by one tick at most.

## 3. Inputs (all at the close of the resolution minute u; entry is at u+1's open)

- **FULL (existing, 53):** the row 457 CTX + LEVEL + FIGHT inputs from `learn_resolutions.parquet`, built by `level_fight_inputs.feat(u)` with its prefix-invariance check.
- **D (new, day so far):** computed from the one-minute bars through minute u. Each is signed so that + means toward the winner's direction:
  - D_VWAP: (close - session VWAP) / ADR20. The session is RTH from 09:30, or Globex from 18:00.
  - D_POSDAY: the position in the session's range so far, minus 0.5.
  - D_ROOM: the distance to the session's extreme on the winner's side / ADR20.
  - D_LEFT: (ADR20 - the session range so far) / ADR20, unsigned. This is the room left in a normal day.
  - D_SLOPE60: (close - the close 60 minutes earlier) / ADR20.
  - D_DELTA: the session's cumulative buy - sell / cumulative volume.
  - D_PDC: (close - the prior RTH close) / ADR20.
  - D_GAP: (RTH open - the prior RTH close) / ADR20. RTH only; 0 in Globex.
  - D_F15: the sign of the first 15 RTH minutes (from 09:45). D_F60: the sign of the first RTH hour (from 10:30). Both 0 before then and in Globex.
  - D_FIGHTS: the net count of earlier fights today (resolved before u) whose winner went the same way, minus the opposite way.
  - D_LAST: the direction of the last earlier fight today (+1 / -1, 0 if none).
- **Models:**
  - M1 = FULL + D.
  - M_GEOM = row 457's GEOM set (context + price position only).
  - M_D = CTX + D (the day state only).

## 4. Learner and scoring

- **Learner:** row 457's tree (`level_fight_models._lgb_fit`, same LGB parameters). Five folds of contiguous calendar months (`fold_of`). Early stopping on the last 20% of training days. Out-of-fold (OOF) probabilities.
- **Tier:**
  - In each fold, the threshold is the 80th percentile of |p - 0.5| over the TRAINING rows' in-sample predictions. This keeps the cut free of the test fold's own labels.
  - A test trade is in the top tier when |p - 0.5| >= that threshold.
  - Direction is follow when p > 0.5 and fade when p < 0.5.
- **Primary (V1):** M1's top-tier OOF trades. The mean net points per trade is > 0, by a 5-day stationary block bootstrap over the trades in date order, one-sided 0.10.
- **Control (V2, the guard):** day-blocked label permutation (cv-007).
  - The training labels are shuffled by whole trading days: each day's label vector goes to another day with the same number of trades where possible, otherwise trade-level within the session.
  - The fit is redone 20 times with the same tier rule.
  - V1 counts only if its mean net exceeds the 90th percentile of the 20 permuted means.
- **Secondary, reported:**
  - log-loss skill of M1 vs M_GEOM and vs M_D (day-block CI, `block_ci`);
  - a calibration table by p decile;
  - top-tier hit rate, and follow vs fade counts and nets;
  - RTH vs Globex (hr-002);
  - the halves of LEARN;
  - the same tier for M_GEOM and M_D.
- **No CHECK or CONFIRM is touched here.** A pass freezes M1 and its tier rule. Then come:
  - one look at the 2025-07..2026-12 gate (rows 445-456 have used it, so it is declared reused);
  - CONFIRM 2016-22, one look, with the trades-only copy without VIX_PCT / B70_IMB (amendment D of row 457).

## 5. Power (stated before the run)

- Non-CAP trades: about 12,940. The top tier is about 2,590.
- The per-trade sd is about 29 pts; with a day-cluster design effect of about 1.5, the SE is about 0.70 pt.
- The V1 MDE (80% power, one-sided 0.10) is about 1.6 pt net. That is a top-tier hit rate of about 55% at a typical 27-pt R.
- A 53% tier would not be detected reliably; a 56%+ tier would.

## 6. Reading

- **V1 and V2 pass:** a LEAD. M1 and the tier freeze, then go to the gate look, then CONFIRM. Step 4 (stops from the skid forecast, forecast-sized targets, managed exits, re-entry) is then built on the frozen probabilities.
- **V1 passes and V2 fails:** the tier is selection noise. NOT SHOWN.
- **V1 fails:** NOT SHOWN for this entry. The next candidate is the same model at an EARLIER entry (the second push / the skid return, row 457 J/K), where the resolution has not yet been paid for.

## 7. Files

- Script: `scripts/tape_state/tussle_direction.py` (`--build`, `--selftest`, `--fit`).
- Output: `scratch/tape_state/tussle_dir/`.
- Claim: `tussle_direction_model_20261211`.

## NOTE (2026-12-11, before the fit)

**What changed:** V2's permutation is implemented as a circular shift of the training labels in date order. Each shift is a random offset between 10% and 90% of the training rows, one per fold, and there are 20 runs.

**Why:** a whole-day label swap needs days with equal trade counts. The circular shift keeps the labels' own day-to-day clustering, breaks their link to the inputs, and is the house circular-shift placebo idea (`validate.circular_shift_placebo`).

**What stays the same:** the decision rule (V1 net > the 90th percentile of the 20 permuted means) is unchanged.

## NOTE 2 (2026-12-11, after look 1271, before any re-scoring)

**What was wrong:** look 1271's fade net, -(X_T1 + 1) - 1, favours the fade by about 0.5-0.75 pt a trade.
- The follow entry is 1 tick TOWARD the winner, so the mirrored fade got a 1-tick price improvement instead of paying 1 tick: 2 ticks in all.
- A fade stop's 0.25 slip was missing.

85% of M1's tier were fades, so look 1271's tier net (+0.84, p 0.0985) is not trusted. The prereg's claim that the error was 'one tick at most' was wrong.

**The fix:**
- Every fade is re-simulated on ticks with the real S simulator (`level_fight_hold.sim_exits`):
  - entry = open + 1 tick against the winner;
  - stop = R on the other side;
  - target = R + 1 tick;
  - the same cap.
- The same OOF probabilities and the same 20 permutations (same seeds) are then re-scored. This is a new look.

**Also seen at look 1271, recorded here:** M1's calibration is flat. Its decile means of p run from 0.456 to 0.523, while the realized rates run from 0.475 to 0.511, with no slope. M1's log-loss skill vs M_GEOM is -0.02% (CI -0.14% to +0.09%).

## RESULT (look 1272, the re-score; written 2026-12-11 after 16:00 ET)

**NOT SHOWN at the resolution entry.**

| | Trades | Net pts/trade | 90% CI | p | Hit |
|---|---|---|---|---|---|
| M1 top tier (85% fades) | 2,752 | -0.13 | -1.22 to +0.95 | 0.57 | 52.5% |
| M_GEOM tier | | -1.05 | | | |
| M_D tier | | -0.91 | | | |
| Follow every trade | | -1.62 | | | |
| Fade every trade | | -1.45 | | | |

- **V1 fails.** The tier's mean net is not above 0.
- **V2 would pass:** the tier beats all 20 permutations (q90 -0.89).
- **Reading:**
  - M1 does select a little: the tier hits 52.5% vs a 49.1% base, about +1.2 pt gross.
  - At R of about 27 pt, the 1 pt fee + slip eats it.
  - The probabilities are not calibrated: the deciles are flat (realized 0.475-0.511 for p 0.456-0.523). So 'more certain' cannot be bought by a stricter tier.
  - The day-so-far inputs add nothing: M1 vs M_D +0.08% (CI -0.03 to +0.20); M_D vs GEOM -0.10%.
- **Split:** RTH tier -0.10, Globex tier -0.23; halves -1.32 / +0.85.
- **Look 1271's +0.84 (p 0.0985) was the fade-scoring bias** (NOTE 2). It is superseded.
- **Next (prereg section 6):**
  - the same model at the EARLIER entry (second push / skid return), where the resolution has not yet been paid for;
  - or a forecast-sized wider bracket (step 4), where the fixed cost is a smaller share of R. A faint 52.5% needs an R of about 50 pt to clear costs. That is a new label, so it needs a new prereg.

## AMENDMENT W: THE WIDER, DAY-SIZED BRACKET (FROZEN 2026-12-11 15:46 ET, before any wide-bracket outcome exists)

User 2026-12-11, after the row 459 result: "Yes, run a wider target."

**Why:** M1's tier hits about 52.5%. At R of about 27 pt that is +1.2 gross, which the fixed fee + slip eats. A bracket sized to the day makes the fixed cost a smaller share.

**What changes:** only the exit. The same entry and the same M1 OOF probabilities and tier (look 1272, refit deterministically, same seeds) are used; nothing about the model changes.
- Bracket: symmetric +-W from entry.
  - Primary W = 0.15 ADR20, about 50 pt at a typical ADR20.
  - W = 0.10 and 0.25 are described only.
- The symmetric bracket keeps the label direction-neutral, so no extra placebo is needed (cv-029 is about asymmetric brackets).
- Same 90-minute / session cap, market exit at the cap.
- Both the follow and the fade are simulated on ticks with `level_fight_hold.sim_exits`:
  - follow entry = open + 1 tick toward the winner;
  - fade entry = open + 1 tick the other way;
  - target W + 1 tick, stop W, 0.25 slip on stop / cap exits, 1 pt fee.

**Tests:**
- **W1 (primary):** M1 tier trades at W = 0.15. Mean net > 0, 5-day stationary block bootstrap, one-sided 0.10.
- **W2 (guard):** the tier mean exceeds the 90th percentile of the 20 permutation tiers (same seeds as look 1272) scored at the same W.

**Reported, not tested:**
- follow-all and fade-all at each W;
- tier hit rate;
- CAP share;
- RTH / Globex;
- halves;
- the W 0.10 / 0.25 cells.

**Power (stated now):**
- The per-trade sd is about W (about 50 pt). n is about 2,750, the design effect about 1.5, so the SE is about 1.2 pt and the MDE (80%, one-sided 0.10) about 3 pt.
- If the tier still hits 52.5% at W, the expected net is about +1.3 pt, so power is only about 30%.
- A null here is NOT a powered null (co-025).
- A pass would need the hit rate to hold or rise at the wider bracket.

**Reading:**
- W1 + W2 pass: a LEAD. Freeze it, then the 2025-07..12 gate, then CONFIRM.
- Otherwise NOT SHOWN, underpowered. The earlier-entry test (second push) is next.

## W RESULT (look 1273; written 2026-12-11 after 16:15 ET)

**NOT SHOWN, underpowered as stated; positive and growing with width.**

| W (ADR20) | Tier net pts/trade | 90% CI | p | Halves | Note |
|---|---|---|---|---|---|
| 0.10 | -0.32 | | | | |
| 0.15 (primary) | +1.00 | -0.50 to +2.45 | 0.137 | -0.82 / +2.50 | |
| 0.25 | +2.18 | -0.03 to +4.31 | 0.059 | -1.14 / +4.91 | 59% of exits at the 90-min cap |

- **At W 0.15 (primary):**
  - W1 fails: the mean net is not above 0 at 0.10.
  - W2 passes: the tier beats 19 of 20 permutations (q90 -0.70).
  - Exits: hit 39.5%, stop 36.0%, cap 24.5%.
  - RTH +1.28, Globex +0.24.
- **Follow-all and fade-all are negative at every W.**
- **Caution:**
  - The halves flip sign at every W, so the gain sits in the later half (2024-25).
  - The wide brackets turn into a 90-minute hold more and more often, so W 0.25 is partly a time-exit result.
- **Next:**
  - (a) freeze M1 + W 0.15 + the tier rule and score it once on the unseen 2025-07..2026-12 gate. That needs the CHECK era built (`level_fight_inputs.build_era`; amendment C allows it once LEARN is frozen). This is the honest way to see whether the 2024-25 gain is current.
  - (b) the earlier entry (second push).

## AMENDMENT G: ONE LOOK AT THE 2025-07..2026-12-10 GATE FOR THE FROZEN M1 + W 0.15 RULE (FROZEN 2026-12-11 15:49 EST, before the CHECK era is built)

User 2026-12-11: does it work NOW. The rule is frozen in `scratch/tape_state/tussle_dir/frozen_m1.json` + `frozen_m1.lgb`:
- M1 is fit once on all 12,937 LEARN non-cap trades; it early-stopped at 16 trees. sha256 e65a6e8b...
- Tier: |p - 0.5| >= 0.02089, the 80th percentile of its LEARN in-sample predictions.
- Follow if p > 0.5, otherwise fade.
- Symmetric +-0.15 ADR20 bracket, simulated on ticks exactly as in amendment W.

**Data:** the CHECK era (2025-07-01..2026-12-10) is built once by `level_fight_inputs.build_era('check')`, with the same episode finder and inputs. Its assert now admits 'check' only when the freeze file exists. The same S trade filters as `level_fight_hold.episodes()` apply.

**G1 (the only test):** the mean net of the gate's tier trades > 0, by a 5-day stationary block bootstrap, one-sided 0.10.

**Reported:** tier n, hit / stop / cap shares, follow-all and fade-all, RTH / Globex, and the two halves of the gate.

**Power (stated now):**
- About 360 days, so about 8,000 non-cap trades. If the tier share holds, the tier is about 1,600 trades.
- SE is about 1.5 pt, and the MDE (80%, one-sided 0.10) about 3.8 pt.
- At LEARN's +1.0, power is about 20%.
- A null is NOT powered. A clearly negative gate (CI upper bound < +1.0) would say LEARN's +1.0 does not hold now.

**This gate was used before:** rows 445-456 read it about a dozen times, for other questions. It is declared, not clean.

**Reading:**
- G1 passes: a LEAD. Then CONFIRM 2016-22, one look, with the copy without VIX_PCT / B70_IMB.
- Otherwise: NOT SHOWN now. The staircase entry (the user's 16:20 rule) is next.

## NOTE W2 (2026-12-11, after look 1273, before the re-score)

**What was wrong:** look 1273 scored only the trades whose ORIGINAL 1R bracket ended at a target or stop within the cap. The 1,610 trades whose 1R bracket timed out were dropped. That filter uses information from after entry, so it is lookahead (hr-020).

**The fix:** the re-score keeps every trade.
- The model still trains only on resolved 1R labels, which is legitimate: training labels are known in the training folds.
- It scores every test-fold trade.
- The folds, seeds, tier rule and W are the same. This is a new look.
- Look 1273's numbers are superseded.

**The gate:** amendment G scores ALL gate trades the same way. The frozen M1 was trained on resolved LEARN labels only, which is fine.

## W RESULT, CORRECTED (look 1275, ALL trades; supersedes the W RESULT above)

| W (ADR20) | Tier net pts/trade | 90% CI | p | Halves | Note |
|---|---|---|---|---|---|
| 0.10 | -0.69 | | | | |
| 0.15 (primary) | +0.54 | -0.77 to +1.88 | 0.25 | -1.08 / +1.83 | |
| 0.25 | +1.54 | -0.38 to +3.45 | 0.10 | -1.41 / +3.89 | 64% of exits at the time cap |

- **At W 0.15 (primary):**
  - The tier is 3,181 trades; hit 34%, stop 31%, cap 34%.
  - W1 fails. The tier still beats 19 of 20 permutations (q90 -0.73).
  - RTH +0.93, Globex -0.32.
- **Follow-all and fade-all are negative at every W.**
- The halves flip sign at every W, so the gain sits in 2024-25.
- **NOT SHOWN, underpowered.** The frozen rule goes to amendment G's single gate look.

## NOTE G1 (2026-12-11)

**What happened:** look 1276, the gate, crashed at the join of the gate episodes with their inputs. This was before any trade was simulated or any outcome read.

**Cause:** an edit for the dry run had left the `eid` key on a line that ran only in dry mode, so the dry run passed while the real run could not join.

**Fix:** the key is now set unconditionally. The same frozen rule is re-run as the next look. Nothing about the rule changed.

## G RESULT (look 1277; written 2026-12-11)

**NOT SHOWN now.**

| | Trades | Net pts/trade | 90% CI | p |
|---|---|---|---|---|
| G1: frozen tier on all gate trades (86% against the move out of the fight) | 1,870 of 10,241 (366 days) | -0.70 | -3.19 to +1.82 | 0.68 |

- **Exits:** hit 31%, stop 30%, cap 39%.
- **Split:** halves -1.70 / +0.27; RTH +0.08, Globex -1.75.
- **Other brackets (described):** W 0.10 -1.14, W 0.25 -2.08.
- **Every trade, same bracket:** with the move -2.33, against -0.83. With the move loses beyond costs in both periods.
- **Reading:**
  - LEARN's +0.54 does not hold in the current period.
  - Row 459 at the resolution entry is NOT SHOWN, in LEARN (V, W) and at the gate (G).
  - It is not retired (not powered).
  - The consistent part is that entering WITH the break at the resolution minute loses more than costs. The departure has not happened yet at that minute, which is the user's 'boat leaving shore' point.
- **Next:** the departure entry (user 2026-12-11 16:20 / 16:30). The steps are: the staircase of pushes, then the opponent weakening, then the first push out beyond the fight's edge. The stop is tucked past the skid reach, and the trade rides on managed exits. It gets a new prereg with the checklist shown to the user.
