# Stealth flow continuation (order-flow persistence B3) prereg, written 2026-11-24 11:06 ET from `date`, BEFORE the script exists or any outcome is read

Origin: user 2026-11-24 ("order flow persistence"; "use bar rate completion to help validate ... big players"; "Run it"). Design: Hydrogen High J63 B3 (scratch/hydrogen_queue_reports/J63.md), audited in docs/STOP_CASCADE_AND_FLOW_PERSISTENCE_PLAN_DRAFT_20261124.md. Family `stealth_flow_20261124`. Mechanism: a big player working an order for an hour leaves one-sided aggressor flow; if price barely moves, someone is absorbing it; persistence (Lillo & Farmer 2004, Bouchaud et al. 2009) predicts the flow continues and price eventually follows. Opposite direction to the failed short-horizon absorption FADES (looks 53, 169-171, 471, 490). Known lean: look 497 (heavy effort slightly better, not significant), same explore window.

## Data
scratch/msm/minutes/NQ_minutes.parquet (1-minute bars stamped at START; aggressor buy / sell). Explore 2023-03-07..2025-05-16; sealed never read. Excluded: roll weeks (is_inside_nq_roll_week), early closes, GBX on evening_missing sessions, first 20 sessions (norm warm-up).

## Features at the close of bar i (causal; window = bars with start in (start_i - 3600, start_i], inside the track)
D60 = sum(buy - sell) / sum(v); d = sign(D60). M60 = |c_i - o_first| / mean true range of the window bars. RV60 = sum(v) (the 500V bar completion rate is volume per minute / 500, so RV60 is the bar-rate measure). Each ranked (share of values <= it) against the same quantity at bars within +-15 minutes of the same clock time over the prior 20 sessions of the same track (min 10 sessions with data, else skipped).
Decision windows: RTH closes 10:30-14:55 ET; GBX closes 19:30-08:25 ET.
STEALTH: pct(|D60|) >= 0.80 AND pct(M60) <= 0.33. C_ACTIVE control: pct(|D60|) >= 0.80 AND pct(M60) >= 0.67. One open position per track (held through its exit bar), 60-minute cooldown after each entry, STEALTH and C_ACTIVE events tracked as separate arms (each with its own lock).

## Outcome
Entry Open[i+1] in direction d; stop 1.5 x ATR15 (mean TR of the last 15 bars); target 2R; max hold 60 minutes; flat at the last bar starting before 15:55 (RTH) / 09:25 (GBX); stop wins a same-bar tie; gap through the stop fills at the open (cv-030). Net USD = d x (exit - entry) x 2 - 2.00. Flipped placebo (cv-029): same entry, opposite direction; S1 = (real - flipped) / 2.

## Phase 0 (outcome-blind): counts of STEALTH / C_ACTIVE per track and half. GATE: RTH STEALTH N >= 140 (J63's MDE <= $14). If N < 140: pre-declared FALLBACK pct(|D60|) >= 0.75, pct(M60) <= 0.40, 30-minute cooldown, re-counted; still < 140 -> park with counts, no outcome read. GBX has no gate (J63: SD ~$20, powered at ~200).

## Phase 1 counted tests (Holm m = 4, alpha 0.10; day-block bootstrap B 10,000, seed 20261124; two-sided, hr-039)
T1_RTH STEALTH S1; T2_RTH STEALTH S1 minus C_ACTIVE S1; T3_GBX STEALTH S1; T4_GBX STEALTH S1 minus C_ACTIVE S1. PASS = Holm p < 0.10, same sign in both halves (<= 2024-04-12 / >= 2024-04-15), and STEALTH real mean > 0 (for a positive estimate). MDE80 printed first.
Descriptive (user's idea, not counted): STEALTH split by bar rate, FAST = pct(RV60) >= 0.67 vs NORMAL/SLOW, real / S1 means (Dufour & Engle 2000 predicts FAST one-sided flow follows through more); 15 / 30 / 60-minute markouts; by year; top-5-days share.

## Next steps (co-022)
A PASS -> one forward read 2026-06-15..2026-11-23 (split at 10-11, hr-061) of the passing test, its own look, rule written before the run; then a context proposal (stay-out of fades against stealth flow) for the user. No pass -> parked; the order-flow-persistence family (B2 saturated, B3 here) closes for direction.

Phase 0 (outcome-blind, ~11:10 ET): primary parameters kept. RTH STEALTH 425 (304 days), C_ACTIVE 1,057; GBX STEALTH 1,135 (446 days), C_ACTIVE 3,070. GATE met.

## RESULT Phase 1 (look 500, explore; scratch/stealth_flow_20261124/phase1.json): NO PASS, no forward read
| Test | Estimate USD/trade | 95% CI | MDE80 | Holm p | Halves | PASS |
|---|---|---|---|---|---|---|
| T1_RTH stealth S1 | +0.45 | -3.27..+4.25 | 5.95 | 1.0 | -2.09 / +3.39 | no |
| T2_RTH stealth minus active S1 | -1.38 | -5.59..+2.95 | 6.73 | 1.0 | -2.68 / +0.24 | no |
| T3_GBX stealth S1 | -0.74 | -1.64..+0.14 | 1.39 | 0.30 | +0.19 / -1.69 | no |
| T4_GBX stealth minus active S1 | -1.58 | -2.70..-0.48 | 1.79 | 0.02 | +0.09 / -3.34 | no (halves disagree) |
Stealth trades lose: RTH real -2.74 (N 425, win 30 percent), GBX -2.96 (N 1,135); following an hour of quiet one-sided flow does not pay, and in Globex it is slightly worse than following active flow. Bar rate (user's split, descriptive): RTH FAST stealth +1.02 real / +5.95 S1 (N 103) vs NORMAL/SLOW -3.94 / -1.31 (N 322), the Dufour & Engle direction, but small N and not tested; GBX no difference (-2.68 vs -3.03). Powered nulls in both tracks (MDE 5.95 RTH, 1.39 GBX <= ~$14). The order-flow-persistence family closes for direction (B2 saturated, B3 here); the RTH fast-stealth lean is noted only.
