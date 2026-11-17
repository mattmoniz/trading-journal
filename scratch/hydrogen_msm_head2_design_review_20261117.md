# Head 2 (Direction Engine) — Hydrogen High Design Critique

**Date:** 2026-11-17
**Scope:** Critique of the 7-phase Head 2 blueprint (`docs/MSM_NEXT_PHASE_DIRECTION_BLUEPRINT_20261117.md`) against `docs/MARKET_STATE_MODEL_PLAN_20261116.md`, `scripts/msm/`, `scripts/depth_absorption/depth_reader.py`, and the 10 prior negative direction/depth claims. No outcome data or P&L was queried.

## 1. Phase-by-Phase Verdict (Keep / Modify / Cut)

| Phase | Verdict | Concrete Change & Math |
|---|---|---|
| **1. Alpha Score `[-1, 1]`** | **MODIFY** | Cut any hand-weighted composite (`hr-003`). Keep components as standardized features inside `scripts/msm/cv.py`, separating **depth-OFI** (forward era) from **tick-only** (`2023+`). |
| **1a. OFI (CKS 2014)** | **MODIFY** | Cont-Kukanov-Stoikov OFI (not "Puhle") sums best-quote queue deltas `Delta_W_n = I(Pb_n>=Pb_{n-1})*qb_n - I(Pb_n<=Pb_{n-1})*qb_{n-1} - I(Pa_n<=Pa_{n-1})*qa_n + I(Pa_n>=Pa_{n-1})*qa_{n-1}` over `dt in {5,30,60,300} s`, scaled by rolling 20-day same-clock depth. **Critical (`depth_reader.py`):** skip `Delta_W` across `CLEAR_BOOK` -> `FLAG_END_OF_BATCH` 10-min resnapshots so rebuilds do not inject phantom flow. |
| **1b. ES-NQ Divergence** | **MODIFY** | Keep `C6_es` in `features2.py` (`e_div5`, `e_div30`, `e_div30s`, `e_imb30`) as state inputs; optionally add `f_imb5 - e_imb5`. Cut sub-minute lead-lag triggers (untradable with ~15 s order path). |
| **1c. Hawkes Intensity** | **MODIFY** | `features2.py` (`f_hawkes10`, `f_hawkes60`) pools both sides (activity only). Split by aggressor side at `tau in {10,60,300} s`: `lam_pos(t,tau) = sum_{t_i<t, side=+1} exp(-(t-t_i)/tau)` and `lam_neg` analogously. Feed `log((lam_pos+1)/(lam_neg+1))` and volume-weighted (`size * exp(...)`) ratios; avoid unstable live MLE. |
| **2. Spatial KDE + `0.5-1.5` Multiplier** | **MODIFY** | Cut the clamped `0.5-1.5` multiplier. Compute causal KDE `f_hat(p)` over `sec < t` from prior `N in {1,5,20}` same-contract sessions (`nqRollStitch.mjs`) plus today-so-far (never EOD `developing_value_log`). Select Gaussian bandwidth `h in {0.5,1.25,2.5,5.0} pts` (2-20 ticks; Silverman over-smooths multimodal profiles) in inner CV. Because `f_hat'(p) > 0` means HVN lies *above* `p` and LVN *below*, directional friction is `sign(direction) * f_hat'(p)` (negative = moving into LVN vacuum; positive = moving into HVN wall). Pass `f_hat(p)`, `f_hat'(p)`, and the directional interaction into CV. |
| **3. FFD (`min d` passing ADF)** | **CUT (or 1 ablation)** | Added `-0.13%` in Head 1 Step 2 (look 397); `C1_price` (`p_r5/30/120`, `p_pos1/5/20`, `p_eff30/120`) already captures multi-scale memory. Spend at most 1 trial slot fitting `d*` per fold on stitch-broken 1-min closes, or cut to save Deflated Sharpe budget. |
| **4. Triple Barrier** | **KEEP** | Reuse `scripts/msm/labels.py` (`trade_label`, `excursions`) and `fills.py` (`REALISTIC`/`STRESS`, stop-first ties `fs <= ft`, `USD 2.00` RT). |
| **5. Meta-Labeling** | **MODIFY** | Require rolling clock-matched 90th/10th percentiles (`hr-003`), reuse `cv.py` (`ridge`/`lgb`/`hybrid`, inner-fold early stopping) instead of adding XGBoost, and **gate on a proven primary edge** (Q5). |
| **6. Purged WF CV** | **KEEP** | Reuse `scripts/msm/cv.py` (`outer_folds`, `walk_forward`, `Prep`, `uniqueness`, 1-session embargo). |
| **7. Execution FSM & HMM** | **CUT / DEFER** | Cut the Python DTC order path, 400 ms chasing loop, and undefined "HMM regime" (use Head 1 + EWMA `sigma`). Route approved signals through `server/services/sierraChart/` (Q7). |

## 2. What Is Genuinely Different From the 10 Prior Failures?

- **What IS a re-run:** Trade-aggressor delta/imbalance/big-print rules or raw snapshot depth imbalance (`bid_qty - ask_qty`). Seven flow claims and three depth claims (`bookmap_stage_b_raw_depth_null_20261102`, `fable_book_imbalance_divr_20261112`, `event_snapshot_allmoments_depth_tiny_untradable_20261102`) already falsified them.
- **What is genuinely new:**
  1. **Update-based CKS OFI vs snapshot imbalance:** Tracks passive BBO add/modify/cancel flow rather than standing spoofable depth, though its half-life on index futures is sub-second to a few seconds (surviving a 15 s delay is unproven).
  2. **Joint conditioning** (signed Hawkes + ES divergence + causal KDE gradient + EWMA/Head-1 volatility) scored on **tick-resolved `1:2`/`1:3` asymmetric boxes** rather than single-feature or setup-restricted tests.
  3. **Zero-drift constraint:** Under any martingale, a `1u` stop / `2u` target box still has **zero gross EV** (`1/3*2u - 2/3*1u = 0`) minus `USD 2.00` RT and slippage. Asymmetric boxes pay only if features predict **directional drift** or **local path asymmetry** (LVN acceleration vs HVN absorption).

## 3. Depth-OFI Power, Cleanest Test, MDE, and Trade-Side Proxy

- **Is 95-138 sessions powered?**
  - **At `H = 60 min`: NO.** Decile firing with intraday overlap gives roughly `N_eff ~ 200-350` effective trades. For a `1:2` box (`SD ~ 1.41 R`), 80% power (`2.8*SE`) yields `MDE ~ 0.21-0.28 R`. At `1u ~ 30-50 pts`, MDE is **6-14 pts (`USD 12-28`/trade)** — above the `~7 pts` ceiling and blind to a `USD 3-8`/trade edge.
  - **At `H = 5 min`: Marginally powered, likely untradable.** `N_eff ~ 600-1,200` gives `MDE ~ 0.08-0.11 R` (~1-2 pts), but `REALISTIC` 15 s delay + 1-tick slip (`0.50` pt RT) + `USD 2.00` RT (`1.00` pt) consumes ~10-15% of `1u` after most OFI signal decays.
- **Cleanest test (1 pre-registered look):** On the 95 full-size `.depth` sessions, measure **out-of-fold IC / regression decay** of `OFI(dt)` (`dt in {5,30,60,300} s`) predicting `r_{[t+15s, t+T]}` for `T in {30,60,300,900,3600} s`, controlling for lagged returns and `f_imb*`. Kill Depth-OFI immediately if OOF IC after 15 s fails Holm `p < 0.05` at `T >= 60 s` or implied gross move `< USD 2.00` RT.
- **Trade-side proxy on `2023+`:** **Invalid.** `f_imb1/5/30` measures market orders; CKS OFI measures passive queue updates. Calling trade imbalance "OFI" re-runs the 7 failed flow tests.

## 4. Learning the Alpha Score & KDE Multiplier Inside Purged CV

- **Avoid hand-set `[-1, 1]` weights and the `0.5-1.5` clamp.** Inside `cv.py` (`Prep` fit on inner train only):
  - Stack each CUSUM event as two rows (`side in {-1,+1}`) with **side-aligned signed features** (`side * f_imb5`, `side * e_div5`, `side * log(lam_pos/lam_neg)`, `side * f_hat'(p_t)`) and **unsigned state features** (`v_garch`, `f_hat(p_t)`, `n_to_next`, Head 1 nested OOF forecast), weighted by `uniqueness(df, H)`.
  - Train `ridge`/`lgb`/`hybrid` on `1:k` outcomes for `E_hat[USD | side]`; set `alpha(x) = E_hat[USD | +1] - E_hat[USD | -1]` (guarantees parity symmetry).
  - Test the KDE multiplier via `cv.py`'s `hybrid` ablation: `M_flow_es` (no KDE) vs `M_spatial` (adding `f_hat(p)`, `f_hat'(p)`, and inner-OOF interaction `alpha_base * side * f_hat'(p)`).
- **Mandatory baselines (`gain_ci` day-blocked bootstrap, Holm-adjusted):**
  1. **Head 1 `sigma` + clock + `C2_vol` only** (rules out volatility/clock timing).
  2. **Random-direction placebo** (same entry timestamps/barriers, random `side in {-1,+1}`, 1,000 draws).
  3. **Momentum/reversal** (`ridge`/`lgb` on `p_r5/30/120` + clock + `sigma`).
  4. **Random-clock event control** (10/session sample in `events.py`).
  5. **Structure + price + vol (`C1+C2+C4+C5`) without flow/KDE** (proves microstructure adds value).

## 5. Primary Signal Gate, Meta-Labeling, and Barrier Design

- **Primary gate before fitting a meta-labeler:** Without primary directional edge, a meta-labeler overfits to clock, volatility, or setup mix (`ml_checkpoint_unseen_trades_no_value_20261021`, Head 3 U1 `msm_u1_reverse_composition_not_state_20261117`). Before fitting a secondary filter, the primary rule (rolling 90th/10th percentile of the learned score) must show on explore CV: (1) positive gross EV and day-blocked 95% CI > 0 vs **random-direction placebo**, (2) beating momentum+vol, and (3) positive sign in both explore halves.
- **Label design:** Keep `labels.py` `trade_label` (`u = sigma_t * sqrt(H) * price`, `1u` stop, `k in {2,3}u` target, stop-first ties, `REALISTIC`/`STRESS`). **Do not** resize barriers by Head 1's range forecast yet — Head 1 had calibration drift in R1 (`look 405`); pass Head 1's nested OOF forecast as an input feature instead. Predict joint outcomes (`TARGET`/`TIME_OUT`/`STOP`) or `E[USD]` directly; never condition on "resolved".

## 6. Honest Explore / Sealed / Forward Split

- **Tick-Only Head 2 (`2023+`):** **Explore:** `2023-03-07..2025-05-16` (~535 sessions). **Sealed (one-shot OOS):** `2025-05-17..2026-06-14` (~270 sessions); Plan v2 §2 permits one `spendSealedLook()` for Head 2 since Head 1 (`look 402`) only inspected activity labels (audit no leakage from Head 1 sealed diagnostics). **Parity only:** `2026-06-15..freeze_date`. **Forward:** `freeze_date+1` onward (60 sessions).
- **Depth-OFI Head 2 (`2026-06+`):** Zero `.depth` data exists before `2026-06-14`. Use `2026-06-15..2026-11-17` (~95-138 sessions) solely as **Depth-Explore** for the fixed-formula Stage 1 IC decay test (zero tuning); if it passes, freeze and require a **fresh 60-session Forward read** (`2026-11-18+`).

## 7. Phase 7 Execution Risks & Required Fill-Model Test

- **Duplicate DTC socket (Cut):** `server/services/sierraChart/` (`dtcClient.js`, `orderSweep.js` 1-MNQ cap, `killSwitch.js`, `protection.js`, `reconciliation.js`) is the single source of truth. Keep Python (`sidecar.py`) as a read-only scorer feeding Node.
- **400 ms chasing & 3-tick give-up:** Chasing best bid/ask on a directional trigger induces **adverse selection** — fast winners run away unfilled while losers reverse through your resting limit (100% fill on losers, <100% on winners). Over a Beelink -> Sierra Chart DTC link, 400 ms modify loops risk modify-fill races and queue resets to save `USD 0.50-1.00` on a `15-60 min` trade.
- **"HMM regime":** Undefined (Viterbi smoothing also leaks future bars). Use causal Head 1 + EWMA `sigma`.
- **Required fill-model test:** Before wiring passive chasing, build a `.depth` + `.scid` **FIFO queue simulator** (`2026-06-15..2026-11-17`, ~15 s latency, 1-tick through) measuring **net USD per signal** (including USD 0 missed winners) vs `REALISTIC` market entry.

## 8. Minimal Staged Plan (Cheapest Decisive Test First; Globex Separate)

Run **RTH (`09:30-16:00 ET`)** and **Globex (`18:00-09:29 ET`)** separately from Stage 1 onward (flow signals often invert in Globex):

| Stage | Scope & Data | MDE (80% power) | Advance / Kill Rule |
|---|---|---|---|
| **0. Data & Parity** | `.depth` dates, `CLEAR_BOOK` BBO parity vs `.scid`, prefix-invariance of signed Hawkes & KDE. | N/A (no labels) | Fix/kill before any label read. |
| **1. Depth-OFI Decay** | 1 look on `2026-06-15..2026-11-17`: OOF IC of `OFI(dt)` at `15 s` delay for `T in {30..3600 s}` (RTH/Globex). | `\|rho\| >= 0.05-0.07` (~1-2 pts at 5 min) | **Kill Depth-OFI** if max OOF IC `p >= 0.05` (Holm) at `T >= 60 s` or gross move `< USD 2.00`. |
| **2. Tick-Only Primary** | Prereg v1; explore (`2023-03..2025-05`), `K=6` purged CV, `H=60` (`H=15` sec.), `1:2` box, `REALISTIC`: (a) `C1..C6`+signed Hawkes, (b) `+KDE`, (c) opt. FFD. | `~0.12-0.15 R` (~4-7 pts / `USD 8-14`/tr) | **Kill** if day-blocked 95% CI vs random-direction placebo `<= 0`, fails momentum+vol, `STRESS <= 0`, or halves disagree. |
| **3. Meta-Label** | Only if Stage 2 passes: `cv.py` secondary + isotonic calibration on rolling 90th/10th fires (Head 1 nested input). | Must raise OOF USD/day vs Stage 2 | **Kill** if secondary fails to beat take-all-primary (CI) or fails monotone quintiles. |
| **4. Sealed Spend** | Freeze hashes; 1 `spendSealedLook()` on `2025-05-17..2026-06-14` per passing session (RTH, Globex). | `~7-10 pts` (`USD 14-20`/tr) | **Kill** if `REALISTIC` CI `<= 0` or `STRESS <= 0`. |
| **5. Fill Sim & Forward** | Parity on `2026-06-15..freeze`; `.depth` queue sim if passive proposed; 40-day shadow -> 60-fill Sim1 via Node DTC. | Forward read (`USD 3-8`/tr over 60+ fills) | Promote only after forward read + `hr-031`. |

## 9. Honest Odds per Stage (Guesses)

- **Stage 0 (Engineering/parity passes):** ~90%
- **Stage 1 (Depth-OFI keeps IC past 15 s delay at `T >= 300 s`):** ~10-15%
- **Stage 2 (Tick-only primary beats random-direction placebo + momentum/vol after `REALISTIC` costs):** ~15-20% (RTH), ~10-15% (Globex)
- **Stage 3 (Meta-label adds monotone value on a passing Stage 2):** ~40-50% conditional (~6-9% unconditional)
- **Stage 4 (Survives 270-day Sealed Look):** ~50-60% conditional (~4-6% unconditional)
- **Stage 5a (400 ms chasing beats `REALISTIC` market taking):** ~20-25%
- **Overall odds Head 2 ships a live profitable 1-MNQ directional edge:** **~5-10%**.
