# Result 2026-11-18 ~07:20 ET: MSM Head 3 (meta-label take / skip on existing RTH setups), DEV gate D = NOT PASSED -> PARKED

Prereg: docs/MSM_HEAD3_PREREG_20261118.md (DRAFT v2 + Amendment A1 + gate D + job 32 fixes, commit 313b3c9; gate D written before any DEV statistic). Ledger look **420** (EXPLORE, tests 1, family msm_head3_dev_eval_20261118). Script `scripts/msm/eval_head3.py --mode dev --confirm-dev --run-placebos --nb 10000`; output scratch/msm/head3/dev_gate_counted.log. Harness on the same code PASSED first (scratch/msm/head3/harness_job32.log: false full passes 1 / 2 / 2 of 50 for noise0 / noise_neg / static_only; planted and planted-at-MDE PASS). Design: Hydrogen High job 30; builds: Hydrogen Medium jobs 31 / 31b (audited); pre-freeze review: Hydrogen High job 32 (all MUSTs applied).

DEV population: 5,493 clean RTH fires on 90 days (2026-07-09..2026-11-17; REAL_TRADE_FILTER, geometry, target < 1000, created <= 5 min after fired_at, eval_head1 exclusions); walk-forward out-of-sample 3,811 fires on 50 days. Labels: tick first passage, REALISTIC / STRESS (parity with active_setups 94.9%).

## Gate D (pre-registered)
| | Value | Needed | |
|---|---|---|---|
| D1: `Δ_full - Δ_static` vs random-column placebo | **-$0.12 / fire** | > null mean + 2 SD = -0.24 + 2 x 0.71 = **+$1.17** (z vs null 0.17) | FAIL |
| D2: vs label-permutation placebo | -$0.12 | > -$0.73 | pass |

**Gate D = NOT PASSED. Head 3 is PARKED with these numbers; no prospective spend, no freeze, no nightly wiring.** Not a co-025 null (DEV is not a pre-registered powered test of a frozen model).

## Reported (not gated)
- M_full vs take-all: Δ_REALISTIC **-$0.32 / fire** [1-day -2.09, +1.47; 5-day -2.48, +1.49]; Δ_STRESS +2.28; skip rate 0.596.
- `Δ_full - Δ_static`: -0.12 [1-day -1.82, +1.48; 5-day -1.76, +1.37]; VALUE_FADE -0.33; M_static zero-hurdle vs take-all -0.20; M_state alone -0.16.
- Quintiles of predicted dollars: +2.6 / +0.5 / -0.8 / +4.5 / -0.3 (Spearman -0.20, not monotone); halves -2.03 / +1.11.
- By class: VALUE_FADE n 3,282 Δ +0.09; CONTINUATION_LEGACY 319 -0.63; OTHER 210 -6.39.
- ACTIVE (live) fires: Δ -2.63 (n 483). U1 overlap on ACTIVE: U1 skips 122, M_full 349, both 88; U1's own Δ +0.43, M_full beyond U1 -4.59.
- Power: the 60-session read would have detected $2.32 / fire = **$3.90 / skip** (gate 3: $2.15 / fire) at 80% power, far below the co-025 bar of $17.9 / trade. The DEV estimate is near zero, not merely underpowered.

## Reading
With the features and models that passed every synthetic check, causal market state (activity forecast, momentum, flow, volatility, structure, ES) does not tell which fires of the existing RTH setups pay, beyond what the setup family, direction and target / stop distances already say. The static model itself does not beat taking every fire either. This is consistent with Head 2's three direction nulls (looks 412, 414, 415): on this data the market-state library carries activity (Head 1) but not trade-outcome information.

## Next-step tree
- Parked. Revival only via a NEW prereg (e.g. a different label such as heat / MAE-conditioned exits, Globex fires with Stage 2G features, or per-family models) judged on fresh data; do not re-tune on this DEV window.
- U1 (the frozen activity-based skip rule) continues unchanged on its own forward test.
- The 12 Sim1 forward tests continue unchanged.
