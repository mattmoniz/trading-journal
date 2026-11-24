# Pre-Registration: a model that decides which setup fires (weekly walk-forward selector), offline test on the real fire ledger

Written 2026-11-24 (from `date`) BEFORE any script exists and before any outcome of this family is read. Family `setup_selector_wf_20261124`; claim slug `setup_selector_wf_20261124`.
- Origin: user 2026-11-24, "i want the model to determine what fires and what doesnt. isnt that its job?"; Argon's critique (shrink to zero skill, unblocked training labels, prove it offline first, keep the model simple); user "write the prereg".
- This is the OFFLINE phase only. Wiring the selector into the Sim1 order path is a separate, later step under hr-031 (design critique, build, review-only pass) and needs the user's go.

## 1. Question
Does a simple model, retrained every week on past fires only, pick better fires than (a) taking every fire, (b) a random gate that takes the same number of fires, and (c) the current hand-set Sim1 list? "Better" means a higher net dollars per selected fire, with the total kept visible beside it.

## 2. Data (the real fire ledger)
- **Rows:** `active_setups` rows passing the canonical `REAL_TRADE_FILTER` (exported by `scripts/backtest_setup_status.mjs`; ACTIVE and SHADOW provenance only, no BACKFILL, hr-006 / hr-012), `is_cluster_primary` (hr-007), `actual_pnl` not null, no fires 16:00-18:00 ET (cv-051 / cv-058), trade dates 2026-07-09..2026-11-23.
- **Size:** about 10,600 cluster-primary fires across 272 setup types and about 108 trading days (count checked 2026-11-24 before any outcome analysis).
- **Label:** `net = actual_pnl - 2.0`. `actual_pnl` is already net of the $2 MNQ commission in the resolver and order paths (it subtracts `commissionPerRoundTrip`). The extra $2.0 is assumed slippage, so total friction is $4 per trade (MNQ, hr-005). This is checked per setup family in step 1; a family whose `actual_pnl` turns out NOT to include commission gets $4 subtracted instead, and the count of such families is reported.
- **Times:** a fire's features use only information up to its `fired_at` floored to the minute, from bars ending before that minute (cv-010, cv-118). A fire's label enters training only once the row is RESOLVED before the training cutoff (by its resolution timestamp), so an open trade's outcome never leaks.
- **Confounds:**
  - The 2026-10-11/12 boundary (hr-061): every result is also shown separately before and after 2026-10-12.
  - Roster and detector changes over time (hr-063): weekly counts of active setup types are printed.
  - The 11-13 scoring fix: whatever the table holds today is what is scored, with no re-scoring.

## 3. Walk-forward protocol
- **Weeks** run Monday 00:00 to the next Monday 00:00 ET. For each week w from the 5th full week of the ledger onward (the first 4 weeks are training-only warm-up), the model is fit on every fire resolved before Monday 00:00 of week w, then scores every fire in week w. It never sees week w's outcomes.
- **Fire rule:** the selector "takes" a fire when its predicted net is above $0, i.e. predicted gross above the $4 friction.

## 4. Two model arms (both simple; Argon flaw 4)
- **Arm A, shrunk setup base rate (empirical Bayes):**
  - Cell = setup_type x session (RTH / Globex by the row's `is_rth`, cv-004).
  - Within each training set, nets are winsorized at that set's 1st / 99th percentiles.
  - Prediction for a cell with n fires and mean `y`: `mu0 + n / (n + kappa) * (y - mu0)`, with `mu0 = -$4`. That is zero skill: gross 0, so every setup starts at minus the friction and must earn its way above it (Argon flaw 1).
  - `kappa = sigma2_within / tau2` is estimated by method of moments from the training set each week (`tau2` floored at a small positive value), never a typed number (hr-003).
  - A cell never seen gets `mu0` and is never taken.
- **Arm B, Arm A plus context (ridge):**
  - Ridge regression of the net on: Arm A's prediction, plus 4 context features interacted with the setup's bet class (`getBetClass()` in `server/config/setupTypes.js`, grouped into CONTINUATION-like vs FADE-like vs OTHER by a fixed mapping written in the script header before the run).
  - The 4 features, computed at `fired_at` from the 1-minute bars:
    - (1) 60-minute efficiency ratio `|C_t - C_{t-60}| / sum of the last 60 one-minute true ranges`.
    - (2) volatility expansion: the last 5 minutes' true range sum divided by its same-time-of-day median over the previous 20 sessions.
    - (3) the latest completed 5-minute bar's POC escape `(C - POC) / TR_ref`, signed in the trade's direction.
    - (4) that bar's compaction `1 - (VAH - VAL) / (H - L)`.
  - The ridge penalty is chosen by time-ordered 5-fold cross-validation INSIDE each training set.

## 5. Baselines (same weeks, same fires)
- (a) **Take-all:** every fire in the week.
- (b) **Random gate:** for each week, the same number of fires as the arm took, drawn at random from that week's fires; 1,000 draws, seed 20261124.
- (c) **Hand-set list:** fires of the setup types that sent Sim1 entries in the window (the tells, the liquidity pull family, and the `SIM_FORWARD_TEST` types), as one fixed list written in the script header before the run.

## 6. Counted tests (4), Holm alpha 0.10
- T1: Arm A mean net per taken fire > the take-all mean.
- T2: Arm A mean net per taken fire > the random-gate mean (the share of the random-gate distribution at or above the arm).
- T3: Arm B mean net per taken fire > the take-all mean.
- T4: Arm B mean net per taken fire > the random-gate mean.

T1 and T3 are tested with a day-block bootstrap of the paired difference: days resampled jointly, 10,000 draws, seed 20261124, one-sided.

## 7. Descriptive (uncounted)
- Total net dollars per day for every arm and baseline (a gate can raise the mean by taking fewer, better trades yet lower the total).
- Share of fires taken.
- The arm vs the hand-set list (c).
- Results by bet class, by session, before and after 2026-10-12.
- Weekly chronology.
- Level setups (VALUE_FADE / GLOBEX_LEVEL) shown separately: how many the model would take and their net.
- Calibration: predicted vs realized net by predicted-value decile.
- **One-position-slot simulation (Argon flaw 2):** every arm is also run with one open position at a time, in fire order. Two slot rules are compared:
  - "first taken fire wins the slot";
  - "fire only if predicted net exceeds the 75th percentile of the week's taken predictions" (Argon's opportunity-cost hurdle, a percentile of the model's own outputs, tested here rather than adopted).
- MDE printed before any comparison is read.

## 8. Rules
- **PASS (eligible for the Sim1 wiring step):**
  - T2 or T4 passes Holm, AND the same arm beats take-all on the paired day-block CI (lower bound above 0).
  - The win holds both before and after 2026-10-12.
  - It also survives removing the 5 best days.
  - It beats the hand-set list (c) on mean net per taken fire.

  Absolute profitability is NOT required to be eligible for Sim1 (fake money, "let the model rule and prove it"), but is reported plainly.
- **PASS next step:** a design document for the live Sim1 decider. The scorer is the SAME exported function, imported unchanged (hr-022). Hand-set exemptions are removed. Level setups may be taken on Sim1 only when their cell has at least 50 fires AND a shrunk prediction above $0. Weekly live scoreboard vs (a), (b), (c). hr-031 three phases.
- **NOT SHOWN:** park, with the MDE stated. The likely reading would be that the ledger's setups carry no learnable per-setup or regime edge at this sample size. The hand-set Sim1 list stays as it is unless the user decides otherwise. A re-read becomes possible after about 12 more weeks of fires.

## 9. Procedure
1. **Data check:**
   - Commission inclusion per family.
   - Row counts per week.
   - Features computed and lookahead-tested (future-poison and later-rows-removed tests, run as their own passing command first).
2. **Ledger look** (EXPLORE, tests 4) logged before any number (hr-023).
3. **Run once;** then `recordClaim()`, register row, research-index rebuild (co-023), and an independent re-derivation of one week's arm-A picks (cv-020).

## 10. Addendum 1 (2026-11-24, after the build and the lookahead tests, BEFORE any real outcome was read)
- **Rows:** the canonical filter leaves 9,448 cluster-primary fires (not the ~10,600 pre-filter count) over 21 weeks. The partial week starting 2026-07-06 is warm-up week 1, so 17 weeks are scored (from the week starting 2026-08-03).
- **Opportunity-cost slot rule:** the hurdle is the 75th percentile of the PREVIOUS week's taken predictions. The same week's percentile would be lookahead.
- **Arm B's training rows:** these carry their as-of Arm A prediction (made for their own week), never an in-sample one.
- **Feature 3 (POC escape):** uses the latest 5-minute bar that ended at or before the fire minute and started no more than 15 minutes earlier; else NaN, imputed with the training median.
- **Files:** `scripts/setup_selector/` (`export_meta.mjs` exports the canonical filter and bet classes, `data.py`, `model.py`, `run.py`, `test_selector.py`).
- **Tests:** all 8 lookahead / unit checks pass on synthetic labels:
  - label poison after a cutoff leaves earlier weeks' predictions unchanged;
  - bar poison after T leaves earlier fires' features unchanged;
  - empirical-Bayes shrinkage pulls a 3-fire lucky streak below $0 and keeps a 400-fire real edge.
