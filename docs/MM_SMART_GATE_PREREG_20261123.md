# Pre-Registration: Multi-Factor Market-Mechanics Smart Gate (`2026-11-23`)

**Status:** FROZEN 2026-11-23 after Claude's audit (Hydrogen High draft; Claude audit amendments marked [C1]-[C4] below) — written BEFORE any outcome is computed or inspected for this gate.  
**Scope:** `MARKET_MECHANICS` setups only (`STOP_SWEEP`, `OPEN_DRIVE`, `FAILED_SWEEP_REVERSAL`, `RTH_FLUSH`, `GLOBEX_FLUSH`, `STACK_VOL_BREAK`, `VALUE_AREA_RESPONSIVE`, `VACUUM_EXP`, `AMT_TELL`; excludes `VALUE_FADE`, `GLOBEX_LEVEL`, and blind `SIM_FORWARD_TEST` streams).

---

## 1. Motivation & Prior-Art Lessons

1. **Why single-factor & all-setup gates failed:**
   - **MSM Head 3** (Register row 131, `docs/MSM_HEAD3_DEV_RESULT_20261118.md`) and the 27-feature ML gate (`wl-033`) failed because they pooled `VALUE_FADE` and `MARKET_MECHANICS` (which want opposite environments) and overfit high-dimensional trees.
   - **VX 20-day percentile contango throttle** (`J26` / `J33`) failed: the 2026 H1 contango damage flipped sign in H2 and did not replicate on 2023–2025 history (claim `vx_regime_mm_2yr_history_20261123`). [C4: the draft's 'mislabels calm contango as STRESS' explanation is unsupported (J34 found neutral days rare because of spread autocorrelation, not a mislabel) and is removed.]
   - **Post-stop-only cooldowns** (`J37`) failed as a standalone `1x`/`2x` stop-hold timer on `VACUUM_EXP` and had only 27 post-warmup sessions on `MM`.
2. **What *did* show separation in our 2026 diagnostics (`reports/fade_vs_mm_regime_routing_2026-11-23.json`, `reports/claude_handoff_iv_and_5setups_2026-11-23.md`):**
   - **Expected range / dead-tape bleed:** `MM_HEADLINE` bled in `ADR_LOW` (`-$7.57/fire`, `n=384`) and `GLX_LOW` (`-$3.25/fire`, `n=159`, H1 `-$20.06` / H2 `+$9.96`) vs `ADR_HIGH` (`+$26.68/fire`) and `GLX_HIGH` (`+$11.76/fire`, beating `GLX_LOW` in both halves).
   - **Repeat-fire clustering:** `1st_fire` (`N=391`) earned `+$11.79/fire` while `< 30 min` repeat fires (`N=224`) lost `-$2.90/fire`.
   - **Shock / true VX inversion:** `VX1` predicts next-30m range beyond `ATR15` (`T5`, `p = 0.00035`), and true backwardation (`VX2 < VX1`) + extreme `1m` ATR spikes shred fixed/tight stops (e.g. `2026-11-23` morning post-spike chop).

This prereg tests a **low-dimensional, causal, `MARKET_MECHANICS`-only Smart Gate** built from those orthogonal factors.

---

## 2. Frozen Windows & Data Hygiene (`hr-023`, `hr-061`, `cv-118`)

- **Phase 1 — Explore (Primary Inference):** `2023-03-09..2025-05-16` (excluding NQ quarterly roll weeks per `isInsideNqRollWeek()` and the first 60 sessions as rolling-quantile warm-up).
  - **Explore Half A:** `2023-03-09..2024-04-12`
  - **Explore Half B:** `2024-04-15..2025-05-16`
- **Sealed Window (`hr-023`):** `2025-05-17..2026-06-14` — **NEVER READ OR LOADED** (asserted in code).
- **Phase 2 — 2026 Validation Block (Run ONLY for arms that pass Phase 1, with a separate logged `EXPLORE` look):** `2026-06-15..2026-11-20` (`H1`: `2026-06-15..2026-10-10`, `H2`: `2026-10-13..2026-11-20`; `2026-10-12` excluded from the `H1/H2` split per `hr-061`). Blind `SIM_FORWARD_TEST` rows excluded.
- **Causality (`cv-118`):** All 1-minute features use completed bars with `bar_start <= floor(fired_at) - 60s`. All daily/session quantiles (`ADR20`, `GLX_RANGE`, `ATR15/stop_pts`, `hold_time`) use strictly prior completed sessions (`< session_date`). Live VX uses `vxTermStructure.js` 15-minute causal delay (`< floor(fired_at) - 15m`), and Explore VX uses prior-session CBOE settles (`vxHistRegime.mjs`, `90%` agreement with live tags).

---

## 3. Causal Factors (Zero Static Thresholds, `hr-003`)

For each `MARKET_MECHANICS` fire `i` on session `d` and track (`RTH` / `GLOBEX`):

1. **`F_dead_tape` (Low-Range Flag):**
   - `GLX_RANGE_d <= P33_60d(GLX_RANGE)` AND `ADR20_d <= P33_60d(ADR20)` (RTH fires; for Globex fires, `ADR20_d <= P33_60d(ADR20)` AND `prior_RTH_range <= P33_60d(prior_RTH_range)`).
2. **`F_repeat_cluster` (Rapid Repeat-Fire Flag):**
   - Same `(mm_family, track)` already fired earlier in the same session, AND elapsed minutes since the prior fire of that `(mm_family, track)` is `<= P50_60d(resolution_minutes)` (the trailing 60-session median time-to-resolution of that family/track).
3. **`F_shock_mismatch` (Tail-Risk / Inversion Flag):**
   - `VX2 < VX1` (true curve backwardation/inversion — exact structural sign boundary) AND `ATR15_i / stop_pts_i >= P80_60d(ATR15 / stop_pts)` (current 1m volatility is stretched relative to the setup's planned stop).
4. **`F_book_heat` (Concurrent Exposure Flag, secondary context for `G4`):**
   - Count of currently open simulated `MM` positions on the same `(track, direction)` at `fired_at`.

---

## 4. Pre-Registered Gate Arms (`m = 4`, Holm-Bonferroni)

All arms are compared against **Take-All `MM`** (no gate) using `1 MNQ` (`$2.00/pt`, `$2.00` RT commission) at `LIVE` lag (`scripts/lib/data/live_lag_frozen_20261122.json`, source-matched `acd` / `sidecar`) with `REALISTIC` and `STRESS` sensitivity checks:

- **Arm `G1` (Dead-Tape Gate):** Skip fire iff `F_dead_tape == 1`.
- **Arm `G2` (Shock + Repeat-Cluster Gate):** Skip fire iff `F_repeat_cluster == 1` AND (`VX2 < VX1` OR `ATR15_i / stop_pts_i >= P80_60d`). **[C3] This OR form is the frozen definition for G2 and G3; `F_shock_mismatch` (the AND form in section 3) is used ONLY as a G4 input.** VX inversion (`VX2 < VX1`) was rare on 2023–2025 (expect only a handful of sessions): report its fire count; G2's power comes almost entirely from the repeat x ATR-ratio part, and the report must say so.
- **Arm `G3` (Combined Multi-Factor Smart Gate):** Skip fire iff `F_dead_tape == 1` OR (`F_repeat_cluster == 1` AND (`VX2 < VX1` OR `ATR15_i / stop_pts_i >= P80_60d`)).
- **Arm `G4` (Purged Walk-Forward 4-Factor Ridge/Logistic Gate):** Causal L2-regularized linear score over standardized `[F_dead_tape_cont, F_repeat_cluster_cont, F_shock_mismatch_cont, F_book_heat]` trained strictly inside expanding/rolling purged walk-forward folds (`>= 60` prior sessions, embargo = max hold) on Explore, skipping fires with predicted `E[PnL] <= 0`.

---

## 5. Statistical Protocol, Placebo & Pass Rules

0. **[C2] Exact population (Explore):** the J33 history replays only, reused unchanged (`scripts/vx_regime_mm_2yr_history_20261123.mjs` on branch `hydrogen/J33-vx-2yr`, reuse its replay functions, hr-022): `STOP_SWEEP`, `FAILED_SWEEP_REVERSAL`, `RTH_FLUSH`, `GLOBEX_FLUSH`, `SETUP_D` (15-min opening drive) = **PRIMARY cohort**; the liquidity-pull explore onsets (`scripts/vacuum_sim/unified_exit_lock.py` `vacuum_onsets(apply_lock=True)`, 9,116 trades, baseline -$4.21 / trade) = a **SEPARATE secondary cohort, reported apart and NEVER pooled into the primary** (a gate could otherwise 'win' by skipping a losing setup). `STACK_VOL_BREAK`, `VALUE_AREA_RESPONSIVE`, `AMT_TELL`, `OPEN_DRIVE` (5-min) have no explore replay: they enter only in Phase 2 (2026 block, fire_sim LIVE outcomes) and that is stated as a population difference. Entries are MARKET at the live-lag arrival (cv-126).
1. **Blind Power First:** Print `MDE80` (`alpha_1 = 0.025 / 4 = 0.00625` one-sided, `80%` power, day-block `SE`) for each arm BEFORE simulating or inspecting outcomes.
2. **Primary Metric:** Paired daily / per-fire P&L difference `Delta_i = PnL_gated(i) - PnL_take_all(i)` (`$/fire` across all fires, skipped = `$0`), evaluated via day-block bootstrap (`B = 10,000`, seed `20261123`).
3. **Mandatory Random-Skip Placebo (`cv-007`):** For every arm, `N = 2,000` placebo draws. An arm fails automatically if it does not beat its placebo (`emp p < 0.05`). *(Prevents a gate from "winning" solely by skipping a negative-EV baseline.)* **[C1] Placebo must match the gate's level:** for a DAY-level gate (`G1` dead tape: it skips every fire of a flagged day) the placebo skips the SAME NUMBER OF DAYS chosen at random from the eligible days (day-label permutation), because a same-count-within-day placebo is identical to G1 on flagged days and G1 could never beat it; for FIRE-level gates (`G2`, `G4`) the placebo skips the same number of fires per day at random within that day; `G3` uses the day-level placebo for its dead-tape days plus the within-day placebo for its other skips.
4. **HOLD / PASS Rule (all required):**
   - Holm-adjusted one-sided 95% CI lower bound `> $0 / fire` on Explore (`2023-03-09..2025-05-16`),
   - Beats the `cv-007` random-skip placebo (`emp p < 0.05`),
   - Both Explore halves (`Half A`, `Half B`) positive on `Delta`,
   - `2026` Validation block (`2026-06-15..2026-11-20`) positive on `Delta` in both `H1` and `H2` (run only if Phase 1 passes).

---

## 6. Next-Step Tree (`co-022` & `co-025`)

- **PASS:** Wire the winning gate in **`LOG_ONLY` shadow mode** on live `Sim1` fires (stamping `GATE_ALLOW` / `GATE_BLOCK` + factor values on every `MM` fire, **zero live order blocking**), tracked nightly in `forward_variants_counts.json` (counts only) until `n >= 60` blocked fires or 60 sessions. Only after forward confirmation + explicit user `go` may it block live `Sim1` orders.
- **FAIL (`MDE80 <= 0.015 * ADR20`):** Record as powered null #1 (`co-025`) for `MM` multi-factor gating and park.
- **FAIL (`MDE80 > 0.015 * ADR20`):** Park as underpowered / inconclusive; do not wire.

## Amendment A1 (2026-11-23 ~16:45 ET, user: "if it passes, why wouldn't it go live?"; written before any J43 outcome exists)
Replaces the PASS branch of section 6 for **Sim1 only** (fake money; feedback "move fast on Sim1"):
- **PASS (Phase 1 explore AND both 2026 halves):** the winning arm goes LIVE ON SIM1 as a blocking gate (blocked fires get `origin_status = 'SHADOW'` with a `suppression_reason` naming the gate, never a missing row, so every forward tracker keeps its population: cv-125), after a flat-broker restart and a one-line heads-up. Every blocked fire is still priced nightly in shadow (LIVE band, market entry, cv-126).
- **Automatic switch-off (binding, futility-style):** at 20 and 40 forward blocked fires, if the blocked fires' mean $ / fire is HIGHER than the allowed fires' (one-sided, J25 conditional-power boundary on the paired day-block difference), the gate turns itself off (config flag) and the result is recorded. No early success claim.
- **Final forward read:** six-week cap 2027-01-04 or 60 blocked fires, whichever first.
- **Real money unchanged:** promotion ladder (docs/PROMOTION_LADDER_PREREG_20261122.md) and the user's explicit go.
- FAIL branches unchanged.
