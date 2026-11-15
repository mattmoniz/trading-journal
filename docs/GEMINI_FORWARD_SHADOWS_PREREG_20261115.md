# Three forward shadow logs from the Gemini Hydrogen work (pre-registration)

Written 2026-11-15 15:22 ET from `date`, BEFORE any forward data exists (user 2026-11-15: "3. Yes" to the three forward shadow experiments; Claude's review of the Gemini work is in docs/OPEN_THREADS.md 2026-11-15). Definitions confirmed with Gemini Hydrogen (Medium), `scratch/antigravity_response_20261115_152057.md`. Every log is FORWARD ONLY, places no orders, changes no live target, and REUSES Gemini's own classification code (hr-022); the in-sample numbers (sealed window spent, looks 337-340) are the reason to test, not evidence. Each read is ONCE, at its count, through a FORWARD look in the ledger.

## A. Dynamic key-level targets for the 5 Core RTH fades (spec docs/CORE_RTH_FADE_DYNAMIC_TARGET_SPEC_20261114.md, Option A)
- Code: `scripts/forward/core_fade_target_forward.mjs` = Gemini's `scratch/backtest_final_target_ruleset.mjs` with only (i) price bars read up to today (both bounds) and (ii) the report replaced by a forward report. Features, filters (TIGHT_WALL, PREV<=67%, ALIGNED, STRICT_OR_TIGHT), the level pool, nearest-level selection, 0.12 x ADR20 fallback, 1.5R, `runSim` and the 50x shuffled placebo are Gemini's lines unchanged.
- Population: the five qualified groups exactly as Gemini's `setups` list, real rows only (ACTIVE / SHADOW), same-day RTH, fired from 2026-11-16 09:30 ET, combined and made non-overlapping with Gemini's `dedupBase`.
- Statistic: mean of FINAL_PROP minus ORIG per row (ORIG = the row's own live stop and target, i.e. what actually traded), 90 percent day-block bootstrap; secondary FINAL_PROP minus the shuffled placebo.
- READ ONCE at 60 qualified forward rows. PASS = the FINAL minus ORIG interval above zero AND FINAL minus placebo > 0 -> candidate to switch those live targets (user's go). Otherwise parked with its MDE (co-025).

## B. One frozen GBX 2000V liquidity-pull stream
- Config (Gemini's choice): 2000V = 4 consecutive completed 500V bars (`aggregate_bars(S500, 4)`), the same ROC10 z > 2 onset vs the 50-bar band, Globex window 18:30-09:25, entry next bar open, stop 2.5 x EMA10(TR), hold 20 bars (STATIC_20), lock 30, gate ADR20 <= its 250-day median (`adr20_le_med`, known at the prior RTH close).
- Code: `scripts/forward/gbx_2000v_forward.py` calls Gemini's `scratch/gemini_gbx_dynamic_study.py` (`load_full_data_with_rolling_stats`, `run_dynamic_gates_velocity_exits`) unchanged and captures the 'Dyn4: ADR20 <= Rolling 250d Median (50%)' list it already builds; reports only trade dates from 2026-11-16 (the Globex session opening 2026-11-15 18:00). The bar files include the live detector's daily files.
- Statistic: mean r_net points per trade with a 90 percent day-block interval; secondary cf_excess (vs the opposite direction).
- READ ONCE at 60 forward trades. PASS = interval above zero AND mean cf_excess > 0 -> candidate for a Sim1 2000V arm (user's go).

## C. Early-session direction label (RTH_GAP_ACCEPT_HOLD) on existing setups
- Label: Gemini's `RTH_GAP_ACCEPT_HOLD` from `scratch/vacuum_creative_20261114/run_multihour_explore.py` `generate_session_signals` (unchanged): first 15-minute close between 10:00 and 12:00 ET outside the 09:30-09:59 range in the direction of an unfilled gap of at least the rolling 35th-percentile size. The label is known at that bar's close and holds for the rest of the day.
- Code: `scripts/forward/early_direction_forward.py` builds Gemini's session dicts from `price_bars_primary` (same fields) and calls `generate_session_signals`; then splits real primary RTH setup fires (ACTIVE / SHADOW, `real_primary_setups`, resolved, actual_pnl not null) fired AFTER the label became known that day into WITH and AGAINST by direction; days without a label are reported as NONE (descriptive).
- Statistic: mean actual_pnl WITH minus AGAINST, 90 percent day-block bootstrap.
- READ ONCE at 60 forward rows on each side. PASS = interval above zero -> candidate gate on later RTH setups (user's go). The 2026-11-12 '+7.81 vs -12.52' figure used the END-OF-DAY direction (hindsight) and is not evidence for this.

## Plumbing
Each script has `count` (blind, counts only, also run nightly from `scripts/run_daily_calibration.sh`, writing `public/forward_shadow_counts.json` for the research board) and `read` (refuses below its count; logs one FORWARD look first).

## Amendment 1 (written 2026-11-15 15:25 ET, before any forward data)
Counts-only check of log C on 2026-10-15..11-13: 226 WITH / 201 AGAINST rows in a month, so 60 a side can arrive within about a week from a handful of days. Read C additionally requires at least 10 distinct labelled forward days. Parity checks run (counts only): log A finds 10 qualified rows on 2026-11-01..11-14; log B's gate list over all history has N = 285, Gemini's reported N.
