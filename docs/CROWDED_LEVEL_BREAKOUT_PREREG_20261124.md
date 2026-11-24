# Crowded-level breakout (stop-cascade A2) prereg, written 2026-11-24 10:59 ET from `date`, BEFORE the script exists or any outcome is read

Origin: user 2026-11-24 ("Stop loss cascades are interesting" ... "Yes run it"). Design: Hydrogen High J63 A2 (scratch/hydrogen_queue_reports/J63.md), audited in docs/STOP_CASCADE_AND_FLOW_PERSISTENCE_PLAN_DRAFT_20261124.md. Family `crowded_level_breakout_20261124`. Mechanism (Osler 2003 / 2005): stops pile up beyond a level the longer it is defended, so the break of a CROWDED level should run further than the break of a FRESH one. Known precedent, lowering the prior: 4-hour levels defended >= 3 bars broke no better than K = 1 levels (docs/FOUR_HOUR_DEFENDED_LEVEL_PREREG_20261026.md, NOT SHOWN); this test is intraday, session levels, touch count within the session.

## Data
scratch/msm/minutes/NQ_minutes.parquet (1-minute bars stamped at their START, sec since 18:00 ET; aggressor buy / sell). Explore sessions 2023-03-07..2025-05-16 only; sealed 2025-05-17..2026-06-14 never read. Excluded: NQ roll weeks (delta_absorption_p0.is_inside_nq_roll_week, the port of acdShared.isInsideNqRollWeek), early-close dates (scratch/early_close_dates_20261108.json), the first 20 sessions (ADR20 warm-up); GBX track and ONH / ONL also skip sessions with evening_missing.

## Levels (causal, computed from the minute bars; validated against level_prices in Phase 0)
PD_HIGH / PD_LOW = previous session's RTH (09:30-15:59 bars) high / low; ONH / ONL = current session 18:00-09:29 high / low, active from the 09:30 bar's close; IB_HIGH / IB_LOW = 09:30-10:29 high / low, active for decisions at bar closes >= 10:31. RTH track (decisions 09:35-15:15): all six. GBX track (decisions 18:30-09:00): PD_HIGH / PD_LOW only.
Pseudo-level placebo: each real level shifted by +0.5 x ADR20 and -0.5 x ADR20 (ADR20 = mean of the prior 20 RTH high-low ranges), run through the identical state machine.

## Touch / breach state machine (per level per session; bar i decision at its close)
ATR15[i] = mean true range of bars i-14..i; tol = 0.25 x ATR15[i]; rearm = 1.0 x ATR15[i]. At activation the level is armed once price has closed outside [L - tol, L + tol]; side = which side price is on. A TOUCH starts when an armed level's band is reached by the bar's high (level above) / low (level below). From the touch: a close beyond L by more than tol on the far side = BREACH (event, the level retires for the session); a close back on the original side at distance >= rearm = DEFENDED touch (count += 1, re-armed). BREACH direction: LONG when breaking upward, SHORT when breaking downward. CROWDED = count >= 2 defended touches before the breach; FRESH = count 0; count 1 = MIDDLE (descriptive only).
Event selection: decision-window bars only; one candidate per bar (if several levels breach on the same bar, the first in the order PD_HIGH, PD_LOW, ONH, ONL, IB_HIGH, IB_LOW); max one open position per track and a 20-minute cooldown after each entry.

## Outcome
Entry Open[i+1]; stop 1.5 x ATR15[i] from entry; target 2R; hold max 45 minutes, flat at the close of the last bar starting before 15:55 (RTH) / 09:20 (GBX); stop wins a same-bar tie; a bar opening beyond the stop fills at its open (cv-030); a target fills at its price. Net USD = side x (exit - entry) x 2 - 2.00 (1 MNQ, $2 round trip, hr-005). Flipped placebo (cv-029): the same entry, stop and target distances in the opposite direction; S1 = (real - flipped) / 2.

## Phase 0 (outcome-blind; no exit simulated)
Counts per track of CROWDED / MIDDLE / FRESH events, by level and half; level validation vs level_prices (share within 1 tick for PD_HIGH / PD_LOW / ONH / ONL / IB_HIGH / IB_LOW); MDE80 using J63's outcome SDs (RTH SD 56.62, S1 SD 49.68; GBX SD 21.49, S1 19), DEFF 1.25 RTH / 1.35 GBX. GATE: Phase 1 runs only if level agreement >= 95 percent and the RTH T1 MDE80 <= $14; otherwise park with the counts (no outcome read).

## Phase 1 counted tests (Holm m = 4, alpha 0.10; day-block bootstrap B 10,000, seed 20261124)
T1_RTH CROWDED minus FRESH real USD/trade, one-sided > 0. T2_RTH CROWDED S1, one-sided > 0. T3_GBX CROWDED minus FRESH, two-sided (hr-039). T4_GBX CROWDED S1, two-sided.
PASS (per test) = Holm-adjusted p < 0.10, same sign in both halves (<= 2024-04-12 / >= 2024-04-15), CROWDED real mean > 0, and (T2 / T4) the real CROWDED S1 exceeds the pseudo-level CROWDED S1. MDE80 printed first.
Descriptive: MIDDLE; by level family; 15 / 30-minute markouts; speed (points per minute over the 5 bars after the breach, A1 kept as a diagnostic); the mirror question for the fades (FRESH vs CROWDED is also 'when not to fade').

## Next steps (co-022)
Any PASS -> one forward read on 2026-06-15..2026-11-23 (split at 2026-10-11, hr-061) of the passing test only, its own look; if it holds, a fade-veto / breakout context proposal for the user (Sim1 only on the user's go). No pass -> parked; RTH powered null if MDE <= $14 (co-025 count 1 of 2 for the crowded-level idea, with the 4-hour study as a related prior).

## Phase 0 result (2026-11-24 ~10:59 ET, outcome-blind; scratch/crowded_level_20261124/phase0.json)
Levels agree with level_prices on 98.6-99.8 percent of dates (PD 0.986, ON 0.996, IB 0.998). Counts: RTH FRESH 554 / MIDDLE (1 touch) 240 / CROWDED (>= 2) 177 on 521 days; GBX 198 / 51 / 35 on 276 days. RTH T1 MDE80 $15.31 > $14: GATE NOT MET as written.

## Amendment A1 (written 2026-11-24 11:00 ET from `date`, after Phase 0 counts, BEFORE any outcome is computed; Claude's decision, disclosed to the user)
Primary contrast becomes DEFENDED (count >= 1) vs FRESH (count 0): the stop-accumulation mechanism applies after any defense; >= 2 stays as a descriptive split (its own T1 / S1 printed, not counted). Expected MDE80 with J63's SDs: RTH T1 ~$11.5 (417 vs 554), GBX T3 ~$9.9 (86 vs 198). Everything else unchanged (4 counted tests, Holm 0.10, halves, flipped and pseudo-level placebos, PASS rule with 'DEFENDED real mean > 0'). Phase 0 is re-run on the amended definition (still outcome-blind) and its gate re-checked before Phase 1.
Amended Phase 0 re-run (outcome-blind): RTH DEFENDED 417 / FRESH 554, GBX 86 / 198; MDE80 RTH T1 11.50, T2 7.62, GBX T3 9.94, T4 7.34; GATE met.

## RESULT Phase 1 (look 498, explore; scratch/crowded_level_20261124/phase1.json)
| Test | Estimate USD/trade | 95% CI | MDE80 | Holm p | Halves | PASS |
|---|---|---|---|---|---|---|
| T1_RTH defended minus fresh | -0.93 | -9.63..+7.74 | 12.42 | 0.58 | +2.67 / -5.13 | no |
| T2_RTH defended S1 | +3.21 | -1.43..+7.90 | 6.68 | 0.27 | +4.96 / +1.21 | no |
| T3_GBX defended minus fresh | +5.04 | -2.99..+13.34 | 12.83 | 0.45 | +3.48 / +4.68 | no |
| **T4_GBX defended S1** | **+7.66** | **+2.70..+12.74** | 7.87 | **0.0056** | +2.08 / +12.08 | **YES** (pseudo-level S1 -0.01) |
GBX defended (N 86, 85 days): breakout real +5.65 (median -8.03; without the 5 best days +0.33), flipped (fade) -9.68 (median -12.38, win 23 percent, without the 5 worst days -6.79; by year -2.67 / -9.66 / -18.95); fresh: real +0.61, fade -2.54. Both sides positive (long +5.71 N 50, short +5.56 N 36). Twice-or-more (N 35): real +10.83. RTH: nothing.
Reading (Claude): the robust part is the FADE side: fading a Globex break of a prior-day high / low that was defended earlier in the session loses consistently; trading the breakout itself is carried by 5 days. A context / veto finding, not an entry.

## Forward read rule (written 2026-11-24 from `date` above, BEFORE the forward run)
Window 2026-06-15..2026-11-23 from NQ_minutes.parquet (no earlier date loaded; the first 20 sessions are ADR warm-up, so events start ~2026-07-14). Levels re-validated vs level_prices (>= 95 percent). ONE counted test: T4_GBX defended S1 one-sided > 0, PASS = p < 0.05 AND S1 > 0 in both sub-periods (before 2026-10-11 / after 2026-10-12, hr-061) AND the defended fade mean < 0. Descriptive: defended / fresh real and fade means, counts. Expected N ~25-35 defended events: an underpowered confirmation (a sign check), stated in advance.

## RESULT forward read (look 499; scratch/crowded_level_20261124/forward.json): FAIL, sign reversed
Levels agree 98.9-100 percent. GBX defended N 28 / fresh 44. T4 defended S1 -14.56 (CI -31.74..+4.04, MDE80 25.5, p one-sided 0.94); before 10-11 -5.89, after 10-12 -27.95. Defended breakout real -12.84, fade +16.27 (explore: +5.65 / -9.68); fresh real +10.33, fade -14.06. The explore 'don't fade a defended Globex PD break' finding does not carry into 2026 (underpowered, but the sign flips in both sub-periods). PARKED; no live change. RTH: nothing on explore (T1/T2). The crowded-level idea now has two non-confirmations (4-hour 10-26, intraday 11-24); not a powered null (forward MDE 25.5), so not retired (co-025).
