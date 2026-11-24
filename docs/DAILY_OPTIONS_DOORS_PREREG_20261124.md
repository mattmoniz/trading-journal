# Daily options doors 2, 3, 4A, 6 (prereg, 2026-11-24)

Program: docs/VIX_OPTIONS_TEST_PROGRAM_20261124.md. Script: `scripts/vx_flow/daily_doors.py --door <2|3|4A|6>`. One family per door.
Shared: NQ daily table from `price_bars_primary` (RTH 09:30-15:59; day dropped if its window spans a contract change). Signals use CBOE closes of the PREVIOUS date (`iv_daily_history`, refreshed 2026-11-24 to 11-23). Explore days 2022-12-14..2025-05-16 + 2026-06-15..2026-11-24; sealed 2025-05-17..2026-06-14 (one JOINT confirm for all daily survivors, program rule 7). Inference: OLS, 90% moving-block bootstrap (20 trading days), chronological thirds. Controls in every primary: z(prior VIX close), z(trailing-5-day mean of O1), plus door-specific ones. Gatekeeper before the joint sealed run: Holm 0.10 within the door, thirds agree, practically meaningful (>= 0.10 x median range, >= 0.05 efficiency, or >= 0.10 ADR20 for returns).
Outcomes: O1 = RTH range / trailing-20 median; O3 = range of the Globex night BEFORE day D (18:00 D-1..09:29 D) / trailing-20 median; O2 = sign(close 10:29 - close 09:29) x (close 15:59 - close 10:29) - 2 pts; O_EFF = |close 15:59 - close 09:29| / RTH range; R_k = (close 15:59 of D+k-1 - close 09:29 of D) / trailing-20 median RTH range (k = 1, 3, 5).

## Door 2: 0DTE demand (family `iv_0dte_vix1d_nq_20261124`)
Signal: r1d = VIX1D / VIX (prior close), percentile in the trailing 60 dates; HIGH >= 2/3, LOW < 1/3. Extra control: z(1-day VIX change). Primaries: HIGH - LOW on O1, O3, O2 (3). Secondary: r9d = VIX9D / VIX on O1 (1). Expect O1, O3 > 0.

## Door 3: OPEX pin / release (family `opex_rolloff_nq_20261124`)
Calendar: monthly OPEX = 3rd Friday (Thursday when that Friday is an exchange holiday, e.g. 2025-04-18 -> 04-17). POST = Mon-Wed of the week after OPEX; PRE = Mon-Thu of the OPEX week; CONTROL = days in neither (same weekdays only: POST vs control Mon-Wed, PRE vs control Mon-Thu). Primaries: POST - CONTROL on O1 and O_EFF; PRE - CONTROL on O1 and O_EFF (4). Expect POST > 0, PRE < 0. Secondary: VIX expiry week Tue-Wed (Wednesday 30 days before the next month's OPEX) on O1 (1).

## Door 4A: Nasdaq vs S&P fear (family `vxn_vix_nq_20261124`)
Signals: VXN / VIX and VVIX / VIX (prior close), trailing-60 percentile terciles. Primaries: HIGH - LOW on O1 and O_EFF for each ratio (4). Expect O1 > 0.

## Door 6: VIX stretch, daily horizon (family `vix_stretch_daily_nq_20261124`)
Signal: stretch = (VIX - mean of prior 20 closes) / sd of prior 20 closes, at the prior close (continuous, z-scored). Outcome R_k. Model: R_k ~ z(stretch) + z(prior VIX) + z(vol5). Primaries: coefficient on stretch for k = 1, 3, 5 (3). Expect POSITIVE (VIX stretched up -> NQ rebounds over the next days; user: VIX spikes 'when a move finishes'). Secondary: inversion (VIX9D > VIX at the prior close) as a dummy on R_3 (1). Overlapping R_3 / R_5 handled by the 20-day block bootstrap.

## Explore results (looks 521-524)
- Door 2: r1d HIGH-LOW O1 +0.250 (CI90 0.173..0.357, p 0.0005, thirds +0.13 / +0.38 / +0.31), O3 +0.311 (0.207..0.407, p 0.0005), O2 -12.6 pts (n.s.); r9d O1 +0.136 (secondary). Holm: O1, O3 pass. Event diagnostic (same look): with an event-day control O1 +0.33, O3 +0.26; non-event days only O1 +0.31, O3 +0.26 (all p <= 0.001); HIGH-tercile days are 29% event days vs 1% LOW. Gatekeeper met.
- Door 3: all 4 primaries null (POST O1 -0.07 p 0.21; PRE O1 -0.06; efficiency ~0); VIX-expiry null.
- Door 4A: all 4 null (VXN / VIX and VVIX / VIX add nothing beyond VIX).
- Door 6: stretch -> R1 -0.066 (p 0.14), R3 +0.088 (p 0.46), R5 +0.084 (p 0.68); inversion null; R3 by stretch quintile -0.05 / +0.10 / -0.21 / +0.20 / +0.15 ADR20.

## Amendment: JOINT SEALED CONFIRM, frozen BEFORE the run (2026-11-24)
Only door 2 survived, so the joint confirm is door 2 alone: cells r1d HIGH-LOW on O1 and O3, exactly the explore model (controls z(prior VIX), z(vol5), z(1-day VIX change); terciles of the trailing-60 percentile computed on the full series), window 2025-05-17..2026-06-14, `--door 2 --window sealed --frozen`. PASS = both estimates > 0 with CI90 lower bounds > 0 (Holm over the 2). One-cell pass = PARTIAL (report which). Anything else = NOT CONFIRMED.

## Sealed result (look 525): door 2 CONFIRMED
RTH range +0.310 x median (CI90 0.179..0.474, p 0.0005, 260 days, thirds +0.31 / +0.43 / +0.15); Globex night before +0.367 (0.212..0.499, p 0.0005, 218 nights). Both pass Holm.

## Post-audit notes (Hydrogen J69, verified by Claude, 2026-11-24)
- O3 bug: the trailing-20 median used min_periods = 20, so one missing Globex night (roll / holiday) dropped the next 20 nights: explore O3 used 436 of 583 nights, sealed 218 of 260. Fixed (min_periods = 10). The sealed O3 confirmation stands on the 218 nights it used; the sealed window is NOT re-read (one look per family). Explore O3 rerun with the fix + door 2 robustness controls (prior-day O1, day-of-week) logged as an explore look.
- Door 6 boundary leak: R3 / R5 of the last explore days before 2025-05-17 used RTH closes up to 4 days inside the sealed window. Fixed (an outcome may not end inside the sealed window). Door 6 was null; no verdict changes; the touched sealed closes are noted here.
- Program rules 6 (top-5-days share) and 8 (day-block label-permutation placebo) were NOT implemented in today's scripts. Owed for any future gatekeeper / sealed decision.
Post-audit explore results (look 533): O3 with the fix +0.306 (CI90 0.212..0.387, 576 nights); O1 + prior-day O1 +0.235 (0.146..0.356); O1 + prior-day O1 + day-of-week +0.233 (0.136..0.357); O3 + both +0.299. Door 2 holds.
