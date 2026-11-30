# Regime re-entry for the S2 day switch: pre-registration (2026-11-29)

User 2026-11-29 ~21:30 ET: "run that test but try and think of every scenario". Question: can the model notice a
market shift faster by reading the market state itself, instead of waiting for a benched setup's P&L to recover?
Family `regime_reentry_20261129`, register row 216, script `scripts/fire_sim/regime_reentry_test.py`.
Written BEFORE any arm was run.

## Why

The S2 day switch (adaptive_switch.run_s2_day_switch) benches a unit (setup family | direction | session) after a bad
5-active-day stretch and turns it back on only after 7 good active days. Look 641: back-on lag median 29 sessions
(p25 9, p75 46, 15 episodes); on-to-bench median 14. Per-trade CUSUM / Bayes / Thompson switches were PARKED on 11-25
(J95, whipsaw). The live system already reads the market state every minute: va_ib_regime.compute_causal_va_ib
(EXPANSION if the last 15 one-minute closes are all outside the prior day's value area, and in RTH after 10:30 also
beyond the IB; else BALANCE; expansion carries UP / DN). L1 and the ODTE gate use it live.

## Engine, window, baseline

- Engine: the verified live-like B0 (j146 build_live_like_context + run_live_like_book): S2 day switch, prop risk cap,
  off-for-the-day, $1k DLL, no opposite-direction stacking, OVN SHORT profit lock, OVN LONG / tell LONG / VACUUM_EXP
  demoted, tell exempt from the switch, ODTE blind-masked, and the LIVE L1 gate (live_l1_gate_stand_down, Globex only).
  hr-073: every arm runs with every live gate; only the day switch's mask changes.
- Window 2026-07-09..2026-11-25 (no forward or sealed dates; the engine asserts).
- Regime per fire: setup_capture_arming.tag_fires_causal (bars with ts < floor(fired_at), prior session's VA; causal).
- Baseline B0 = S2 as live. Parity check first: the re-implemented S2 path must reproduce C['day_mask'] exactly.

## Arms (all causal; each only replaces the S2 mask, then the same prop-risk cap is applied)

Confirmatory (Holm 0.10 across these three):
- **V1 regime-change re-entry**: S2 as live; while a unit is benched, a fire is taken if its own regime at fire time
  differs from the unit's bench regime (the majority regime of the unit's fires on its last 5 active days before the
  bench day). Fires in the bench regime stay benched. Normal S2 earn-back still applies.
- **V2 per-regime switch**: S2 run separately per (unit, BALANCE / EXPANSION) cell: run_s2_day_switch on the same
  fires with unit_dir := unit_dir|regime. A unit can be benched in expansion and on in balance at the same time.
- **V3 per-regime-and-direction switch**: as V2 with cells BALANCE / EXPANSION_UP / EXPANSION_DN (market direction
  state without ROC).

Controls (not tested for promotion; they decide what a V-arm's gain means):
- **C1 speed only**: S2 with faster earn-back (w_up 3, c_min 2), no market information. A V-arm must beat it, or its
  gain is just "come back sooner".
- **C2 regime placebo**: V1/V2/V3 with each fire's regime replaced by the regime of a random fire of the same session
  type on a randomly mapped day (day-level shuffle, 50 seeds). A V-arm must beat its placebo's 90th percentile.
- **C3 no switch**: every unit always on (S2 removed), all other gates on (upper bound for "re-enter at once").

Descriptive (not promotable from this look): **V7 model decides direction** = V3 + tell under the switch (not exempt)
+ tell LONG and OVN LONG un-demoted.

## Scenarios reported for every arm (the "every scenario" list)

Delta vs B0 overall and by: NQ up days / down days (beta_split session move); RTH / Globex; fire regime BALANCE /
EXPANSION_UP / EXPANSION_DN; long / short; unit fire rate low (<= 0.46 fires/day, look 637) / mid / high;
chronological halves; Jul-Sep vs Oct-Nov; with the top-5 delta days removed; max drawdown and trade count; switch
churn (on/off transitions per unit); re-entry lag (sessions from bench to first taken fire); the gate reason mix
(DLL_1K, OFF_FOR_DAY, BUSY_OPPOSITE, GUARD_EXPANSION_FADE, PROP_RISK_CAP); day-block (5-day) bootstrap CI80 and p.

## Decision rule (fixed now)

A V-arm is QUEUED as a tournament challenger (slow clock, forward-judged; not live) only if ALL hold:
delta vs B0 > 0; beats C1; beats its C2 placebo 90th percentile; up-day AND down-day delta > 0 (E1 rule); both
chronological halves > 0; delta still > 0 with the top-5 days removed; max drawdown no worse than B0 + $500.
Holm-passing (0.10) on the day-block bootstrap p is reported but NOT required (replay is context; the forward
tournament is the judge). Otherwise PARKED with the failed condition named (co-025: never retired on one look).

## Known limits (stated before the run)

100 sessions, one falling stretch in Oct-Nov; the tell / OVN fires exist only from late October; S2 needs warm-up so
early July decisions are thin; the regime rule (15 closes) is the live constant and is not tuned here (hr-044/053:
no parameter sweep of the regime rule in this look).

## Amendment 1 (2026-11-29, POST HOC, after the no-placebo smoke run)

The smoke run showed C3 (no switch) at -222.75 vs B0 overall but RTH -8,020 / Globex +7,797. Added descriptive arm
**C4 switch RTH only** (S2 on RTH units, Globex units always on). It was chosen after seeing the data, so it cannot
be promoted from this look; at most it gets its own forward-only prereg.
