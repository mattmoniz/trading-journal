# Stat book leans: the OOB_ORB trade, and the break-side lean on 2010-2016 (register rows 478, 479)

Frozen 2026-12-12 21:59 ET, before either is run. User: "Run both. Dont change anything" (after row 477). Research only: no live code, Sim1, roster or setting changes.
Script `scripts/statbook/lean_test2.py`. Helpers, outlook functions and verdict words as row 477 (`docs/STAT_LEAN_ON_TRADES_PREREG_20261212.md`).

## Part A (row 478): row 477's L2 on 2010-2016 (vault, the user's go: "Run both")
- Trades: the saved break-and-run book `scratch/edge_plan/older_years_checks/vault_trades_NQ.parquet` (NQ 2010-04-09..2016-09-08), cell IB_BO only, unchanged; dollars as row 477.
- Days from 2011-04-11 on only (the outlook needs a year of earlier days for its thirds and its pool).
- With / against exactly as row 477 L2. ONE one-sided test (H1: with > against), `diff_test`, alpha 0.05.
- CONFIRMED = p < 0.05 and both halves (split at 2014-01-01) above 0. SAME DIRECTION = diff > 0 but not confirmed. NOT SUPPORTED = diff <= 0. Placebo (previous day's outlook) beside.
- Next: CONFIRMED -> with row 477 (+$32.7, p 0.054) the lean has two periods: propose a log-only forward tag on BREAK_RUN_IB fires (needs the user's go; break and run is paused on Sim1, so the tag waits for it). Otherwise the lean stays parked (co-025).
- Family / claim `stat_lean_vault_l2_20261212`.

## Part B (row 479): stat-book leans on OOB_ORB, NQ 2016-10-07..2025-05-16
**Trades, rebuilt from the minute cache `scratch/statbook/min_NQ.parquet` by the rule as `scripts/edge_plan/oob_orb_live.py` states it** (the live scanner reads one day of Sierra .scid at a time and cannot replay ten years; old .scid names collide, cv-133):
front contract of the day; prior RTH session of the SAME contract with >= 60 RTH bars within 8 days (else the day is skipped and counted); open = first RTH bar's open (first bar by 09:35); out of balance = open > PDH or < PDL;
OR = 09:30-09:59 bars (>= 25), range in (1 pt, 100 pts] (the NQ $200 cap; the ES leg is not tested); first completed bar 10:00-11:29 closing strictly outside the OR; entry = next bar's open; stop 1 x OR, target 2 x OR (the plain 2R rule, not the 3R profit-lock variant);
walk minute bars from the entry bar: stop first if both in one bar, a stop gapped through fills at the bar's open, target fills at the target; exit at the 15:54 bar's close if neither. Cost 0.5 pt + $2 a trade; dollars on one MNQ, unscaled.
**Parity before the look (outcome-blind):** the real `oob_orb_live.evaluate_root` on 60 random non-sealed dates (exact .scid contract), compared on state, side, fire minute, OR high / low. Under 90 % agreement on fired days = stop, report, no look.

**Three tests (Holm over 3, one-sided, alpha 0.05; verdicts SHOWN / LEAN / NOT SHOWN as row 477; halves split at 2023-01-01):**
- O1 outlook side: trades entering at or after 10:31; 'with' = the 10:30 outlook's share for this side breaking ONLY is above its all-days share (as row 477 L2).
- O2 outlook size at the open: all trades; 'with' = the 09:30 outlook's 'big day' share above its all-days share.
- O3 back toward yesterday's range (the S13 pull): 'with' = the trade points back toward yesterday's range (long after an open below PDL, short after an open above PDH); 'against' = it points away.
Beside (not counted): the plain OOB result by year, placebo (previous day's outlook) for O1 / O2, O3 split by open below PDL / above PDH.
- Next: SHOWN -> a log-only tag on live OOB_ORB fires under its own prereg (the user decides any change); LEAN -> parked with that tag; NOT SHOWN -> recorded.
- Family / claim `stat_lean_oob_20261212`.
