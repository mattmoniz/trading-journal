# Prop risk layer v1 TEST (prereg, written 2026-11-24 11:54 ET from `date`, BEFORE any script exists or any outcome is read)

Origin: user 2026-11-24 ("Run the risk rule now"). Design = docs/PROP_RISK_LAYER_PLAN_DRAFT_20261124.md as changed by Hydrogen High J65 (scratch/hydrogen_queue_reports/J65.md), audited by Claude. Family `prop_risk_layer_20261124`. Build + run by Hydrogen Medium (job J66), audited by Claude; nothing live changes. Stated in advance: risk rules cannot create edge; the roster is roughly break-even, so the expected and useful finding is about FEWER BUSTS at no cost to passing, not a higher pass rate.

## Account rules (the user's, fixed)
Start 0; floor = best end-of-day balance minus $2,000, fixed during the day; ANY intraday equity (realized + open MTM) at or below the floor = BUST; reaching +$3,000 = PASS (floor then locks at +$1,000); flat through 17:00-18:00, re-entry allowed at 18:00; 1 MNQ per trade; $2 per point; $2 round trip.

## Data
Judging window: fire_sim fires 2026-07-09..2026-11-23 (scratch/fire_sim outputs; the LIVE delay band primary, STRESS band sensitivity; NEVER the REALISTIC band), cohort MM_NO_POC = non-approximate MARKET_MECHANICS fires (POC_ROTATION_JOIN excluded), clean rows only, blind SIM_FORWARD_TEST rows excluded from their addedDate (they are not reported or used). Secondary descriptive cohort: the current MM Sim1 roster. Halves split at the 2026-10-11 boundary (H1 <= 2026-10-10, H2 >= 2026-10-13, 10-12 excluded; hr-061). Sealed 2025-05-17..2026-06-14 untouched.
Freezing data (no 2026 outcome): Explore market-mechanics replays J33 pos_ev_4 (2023-03-09..2025-05-16, 524 days, 1,384 fires; the J44 / J46 export) used ONLY to freeze f below.

## Arms (each vs NONE; Holm m = 4, one-sided)
- NONE: 1 MNQ on every cohort fire, existing caps only (16:00-18:00 flat, max open positions as live).
- L1: daily cap. A session = 18:00-16:00 ET (effective_session_date). A new trade is allowed only if (today's realized loss + sum of open trades' worst-case stop losses + the new trade's planned stop loss) <= f x cushion, cushion = equity at session start minus floor. Not a freeze trap: if f x cushion < the new trade's stop but cushion > its stop + kill_buffer, the trade is still refused for the day only (no permanent halt).
- L1_L2: L1 with f_day = f x clip(sigma_ewma / max(sigma_ewma, sigma_forecast), 0.5, 1.0) (continuous, no cutoff; forecast = IV_RIDGE for RTH, the recalibrated GARCH for Globex, both as frozen in J46 / Model R; sigma_ewma = the causal 60-session EWMA of the same session type).
- L1_L2_KILL: L1_L2 + intraday kill: flatten all open trades when equity <= floor + kill_buffer_1ct x open contracts (kill_buffer = compute_kill_buffer_per_contract(), trailing 60-session Q95 one-minute range x $2), then no new trade until the next session; next session trades only if cushion > kill_buffer + the new trade's stop. No EVALUATION_HALT, no c_max, no VAR_VETO.
- ALL_FLAT3K: L1_L2_KILL + flatten everything the moment equity >= +$3,000 (locks a pass).

## f (frozen before any 2026 outcome)
D95 = the 95th percentile of 1-MNQ daily P&L LOSSES (sessions with a loss) on the explore pos_ev_4 replays; M = floor($2,000 / D95); f = 1 / M (the number of worst-typical days before ruin). Printed and written to the prereg results before the 2026 run.

## Simulation and statistic
EvaluationAccount (scripts/fire_sim/model_r_shadow.py) with tick MTM paths (_simulate_fire_with_mtm parameterized to the LIVE / STRESS band). Paired outer day-block bootstrap: B_outer 250 x 200 inner 250-session account paths, seed 20261124; every arm sees the same resampled day sequences. Report P(bust), P(pass), P(undecided at 250 sessions), median sessions to finish, for each arm, LIVE and STRESS, full and halves; plus a zero-mean-centred null P(pass) (each fire's P&L minus the cohort mean) as the 'no edge' reference.

## PASS (per arm vs NONE)
(1) delta P(bust) < 0 with Holm one-sided p < 0.05; (2) non-inferior pass: delta P(pass) >= -2 pp and its lower 95 percent bound >= -5 pp; (3) P(undecided) < 0.50; (4) delta P(bust) negative in both halves and in both LIVE and STRESS. MDE80 on delta P(pass) ~6-10 pp (J65): a pass-rate GAIN cannot be shown; stated in advance.

## Next steps (co-022)
An arm passes -> it becomes the written risk layer for any evaluation account, plus: the live dllGate.js fixes (session day from 18:00, include open trades), forward shadow on Sim1 fires (virtual account, no order change) until the user buys an evaluation, and a re-run when the January 4 reads change the roster. No arm passes -> report which part failed (busts not cut, or pass rate hurt); the layer is redesigned only around what the January roster turns out to be.

Frozen f (2026-11-24, before any 2026 outcome): explore pos_ev_4 (524 sessions, 1,384 fires, 234 loss sessions) D95 = $480.35 -> M = floor($2,000 / $480.35) = 4 -> f = 0.25 (scratch/prop_risk_layer_20261124/f_frozen.json).

## RESULT (look 501, Hydrogen Medium J66, audited and merged by Claude 2026-11-24; scratch/hydrogen_queue_reports/J66.md, reports/prop_risk_layer_20261124.json): ALL FOUR ARMS FAIL
f frozen = 0.25 (explore D95 daily loss $480.35, M 4). MM_NO_POC 2026-07-09..11-23 (89 sessions, 1,185 fires, mean -$1.62 / filled fire LIVE): NONE busts 78.4 percent, passes 21.6 percent (zero-mean null: 75.1 / 24.9, i.e. the cohort is a coin flip). Every arm: bust 0.0 percent (Holm 0.016, both halves, both bands) but P(pass) 3.3-4.2 percent (LIVE; delta -17 to -18 pp) and 90-97 percent UNDECIDED at 250 sessions -> fails non-inferiority and the undecided rule.
Claude audit: the 0 percent bust is largely BY CONSTRUCTION, not protection: a cap of f x cushion per day and a refusal near the floor make the cushion shrink geometrically, so a losing or flat stream ends 'undecided' (frozen near the floor) instead of busted; it converts busts into slow freezes. The prereg said in advance that a risk layer cannot create edge; confirmed. MM_SIM1 descriptive (43 sessions, 129 fires; NONE passes 99 percent) is NOT evidence for the current roster: its membership was chosen using 2026 results (demotions), so it is survivor-selected. NEXT: re-test the layer only on the roster that survives the 2027-01-04 reads (f re-frozen the same way); dllGate.js session-day / open-trade fixes stay required before any evaluation account (separate, user go).
