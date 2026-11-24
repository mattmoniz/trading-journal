# Prop-account risk layer v1: DRAFT for Hydrogen High critique (2026-11-24)

Status: **DRAFT, nothing frozen, no look logged, no outcome read, nothing live.** User 2026-11-24: "Put them together" (a single set of risk rules for a possible January prop evaluation: $2,000 trailing end-of-day floor with ANY intraday dip below it a breach, $3,000 target, floor locks at +$1,000 once the target is reached, no daily limit, one-time fee, no deadline, 1 MNQ, flat through 17:00-18:00 but may re-enter at 18:00; reference_prop_account_rules_20261102). The user is NOT trading now; Sim1 only.

## What the evidence says (inputs to the design, already measured)
- Daily loss cap: 2026-11-02 pass-race simulation on 463 explore days with a NO-edge 1-contract day trade under the intraday-breach rule: no stop passes ~20 percent, a fixed $250 daily stop ~32 percent, a daily stop sized at 15 percent of the current cushion ~36 percent; standing down below $600 cushion removes breaches but leaves 79 percent undecided (reference_prop_account_rules_20261102; OPEN_THREADS 11-02).
- Volatility-forecast risk: Model R forecast sizing (register row 141, looks 474 / 478 / 479, J40-J46): Head 1 / IV / GARCH forecasts consistently lower daily P&L SD and lean better on drawdown / pass (tail tests not significant); positive-EV market-mechanics families pass ~52 percent of simulated accounts at 1 MNQ without Model R's halt; forward tracker (3 arms) since 2026-11-24, futility 2027-01-04. Head 1 U1 skip (target > 0.5 x forecast next-hour range) reads ~early January (docs/MSM_STEP3_U1_SKIP_PREREG_20261117.md).
- Model R as configured (scripts/fire_sim/model_r_shadow.py: c_max 0.10, kelly_frac 0.25, K_cap 1, VAR_VETO, intraday kill at floor + Q95 1-minute buffer, EVALUATION_HALT): vetoes 99.7 percent of history fires and halts 66-89 percent of accounts; 2026-11-23 shadow: 166 fires, 0 taken (8 cushion vetoes, 6 EV vetoes, halted). Too tight to be usable.
- Things that did NOT help (do not include): post-stop cooldowns and halt-after-2-stops (row 137, powered nulls), dead-tape skip (row 140), push-state skip (looks 371-373). Small lead: repeat-fire-in-a-jumpy-market skip (row 140 G2 / G3, ~+$1.5-2 / fire, forward-tagged).
- Post-pass growth: stay at 1 MNQ (J47).

## Proposed layer (critique: keep / change / drop each piece, and how to freeze its numbers from data, hr-003)
- L1 DAILY LOSS CAP sized to the cushion: stop opening new trades for the day once the day's realized + open loss reaches f x cushion (cushion = balance minus the current floor); f chosen on history only, one value frozen; existing open trades keep their own stops. Also a hard rule: no new trade if the trade's planned stop loss exceeds the remaining daily allowance.
- L2 WILD-DAY CARE from the volatility forecast (1 contract cannot be halved, so care = skip, not size): on days / hours where the Head 1 (or GARCH / IV) forecast is in its top band vs its own rolling history, either (a) skip setups whose planned stop is wide relative to the cushion, or (b) use a tighter f for L1. Pick one, frozen.
- L3 MODEL R RECALIBRATION: keep the intraday kill (flatten when equity nears the floor by less than the Q95 1-minute adverse move) and the EV veto; replace c_max / VAR_VETO with L1 + L2 so the layer does not block almost everything; or drop Model R's halt entirely in favour of L1.
- L4 (optional) the G2/G3 repeat-fire skip only if its forward tag confirms.

## How to test (proposal)
Simulated evaluation accounts (scripts/fire_sim/pass_race.py and the EvaluationAccount class in model_r_shadow.py) on the CURRENT roster's fires: arms = NONE (1 MNQ, every roster fire), L1, L1+L2, L1+L2+L3-kill; outcome = P(pass), P(breach), median days to finish, share undecided at 250 days; block bootstrap of whole days. Windows: f and L2 band fitted on explore 2023-03..2025-05-16 (BACKFILL fires for roster types; real fires do not exist then), judged on 2026-06-15..11-23 real fires (hr-061 split at 10-11), sealed year untouched. Blind A30 streams: their fires may enter the simulation only as part of the roster without per-setup P&L being reported (or excluded until 2027-01-04; critique decides). Then a forward shadow of the chosen layer on Sim1 fires (counts + virtual account, no order change) until the user buys an evaluation.

## Questions for the critique
1. Is each of L1-L4 sound, and the right way to freeze f and the L2 band without a static threshold (hr-003)?
2. Is the test design right (data windows, BACKFILL vs real, roster drift, the blind streams, intraday breach approximation from fills vs bars)?
3. Minimum evidence before the user should rely on it for a paid evaluation; what MDE on P(pass) is reachable.
4. Anything in the repo that already answers part of this (grep pass_race, virtualEvalAccount, model_r, prop / evaluation / cushion work; cite looks).
5. Plain-English summary the user can read in 30 seconds.
