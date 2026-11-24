# Pre-registration: delta-absorption sweep reversal, variant search on explore + ONE forward confirmation (2026-11-24)

Status: FROZEN 2026-11-24 before any variant outcome is read. Follows the Phase 1 FAIL of docs/DELTA_ABSORPTION_SWEEP_REVERSAL_PREREG_20261124.md (look 490). User, 2026-11-24: "Just rerun it again and find something better." This is a NEW family (delta_absorption_variant_search_20261124); look 490's verdict stands.

## Stage A: search (explore 2023-03-07..2025-05-16, look kind EXPLORE, tests = 192, results are LEADS only)
Detector = scripts/delta_absorption_p0.py (unchanged stall 0.25, snap, stop, 0.12 ADR20 cap); exits = scripts/delta_absorption_p1.py sim() / take() (max 1 open, 30-min cooldown per (level, side) on entries).
Grid (4 x 4 x 4 x 3 = 192 cells): delta percentile q in {P80, P85, P90, P95} (longs mirror); pace percentile in {P25, P33, P50, none (P100)}; target in {1.0, 1.5, 2.0, 3.0} x stop distance; side in {both, short only, long only}.
SELECTION RULE (mechanical): among cells with N >= 60 and >= 30 active days AND both chronological halves (A <= 2024-04-12, B >= 2024-04-15) positive, pick the highest net $ / trade. If no cell qualifies: STOP, report, no forward read.
Also reported for the winner (hr-045): top-5-dates share of P&L, median $ / trade, breakout placebo on the same entries.

## Stage B: ONE forward confirmation (2026-06-15..2026-11-13 500V bars, scratch/volbars500_forward_20261116; first 20 sessions = warm-up; sealed 2025-05-17..2026-06-14 never read; look kind FORWARD, tests = 1)
The winning cell only, unchanged. PASS = net $ / trade > 0 AND day-block bootstrap (B 10,000, seed 20261124) one-sided p < 0.05 AND fade beats the breakout placebo on the same entries (point). Expect thin N (about 80 forward sessions); report MDE80. PASS -> counts-only forward shadow tracker, then Sim1 on the user's go. FAIL -> parked; no second forward read of this family.

## RESULT (2026-11-24, looks 491 / 492, claim delta_absorption_variant_search_20261124)
Parity: the cell P85 / P33 / 2R / both reproduces Phase 1 exactly (N 256, -3.59). Stage A: 15 cells qualified; 17.7 percent of 192 cells positive; ALL top-12 cells are SHORT only. Winner SHORT, P90, pace P50, 2R: +4.28 / trade, N 96 on 81 days, halves +5.75 / +2.31, median -19.09, breakout placebo -5.47, top-5 days = 145 percent of the total (without them it loses).
Stage B (forward, ONE read): +13.00 / trade on N 15 (12 days), win rate 40 percent, CI [-21.15, +43.80], one-sided p 0.22, MDE80 about 50 USD, breakout placebo -5.20. FAIL (p >= 0.05): NOT SHOWN, too thin to tell either way; the sign is right and it beats the breakout. Parked under this prereg; no second read of this window. Only path forward: a NEW prereg on data after 2026-11-13 (counts-only tracker), about one fire a week.
Known input issue (J61): scratch/early_close_dates_20261108.json lacks 4 CME holiday half-days (2023-11-23, 2024-02-19, 2024-05-27, 2024-09-02); 0 trades fell on them here. Not edited, because frozen vacuum_sim studies read the same file.
