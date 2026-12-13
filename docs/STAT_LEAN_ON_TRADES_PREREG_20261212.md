# Stat book leans on our trades: pre-registration (register row 477)

Frozen 2026-12-12 21:53 ET, before any trade result is read. User: "Could we have used these as a lean for when our trades fire" / "Yea prereg and run it".
Family / claim `stat_lean_on_trades_20261212`. Script `scripts/statbook/lean_test.py`. Research only: nothing live changes on any result.

## 1. Why these three, and what is NOT re-tested
Day-SIZE leans were already tested on the two proven trades and did not sort them (row 354: VIX, busy / quiet night, news; row 356: the move-size forecast).
This test is only the stat book's TIMING / SIDE stats, which no earlier row put on our trades:
- S03: a first IB break after 11:30 reaches 1x extension 17 % (random 29 %; all four markets).
- The 10:30 day outlook (row 476): first-hour break class and 'the day's high is already in', walk-forward skill 15-23 % over the all-days rate.

## 2. Trades (the saved house books, unchanged)
- Break and run: `scratch/edge_plan/older_years_checks/calib_trades_NQ.parquet`, NQ 2016-10-07..2025-05-16, 4,063 trades (IB and overnight-range breaks), dollars a trade on one MNQ at today's range after a 1-point cost (`roster_priority` convention: 2 x (gross / ADR20 x 910.4 - 1)).
- Grind-up long: `roster_priority.gu_trades` (the trial as Sim1 takes it: first quiet 2nd+ higher-low long signal 10:00-15:00, out 15:55, stop 4 U), same dollar convention, 2016-11-18..2025-05-16.
- The sealed year 2025-05-17..2026-06-14 and everything after is NOT read. The live Sim1 rows (blind forward streams) are NOT read.

## 3. The outlook at 10:30 for each day (no hindsight)
For every trade day, `outlook.match` + `outlook.summarise` at the `ib` checkpoint over the outlook table rows strictly BEFORE that day (the same functions and table as the live card; hr-022). A day missing from the table (not a full session) has no outlook and is left out of L2 / L3 (counted).

## 4. Three tests (Holm over 3, one-sided, alpha 0.05)
- **L1 late-break skip (break and run).** Trades whose signal bar starts at or after 11:30 ET. Statistic: their mean dollars a trade; one-sided H1 < 0 (skipping them would have added money). Test: `older_years_checks.one` on the sign-flipped trades (day-block, its p_one). Beside it (not counted): late minus earlier trades with `overnight_busy_quiet.diff_test`.
- **L2 outlook side (break and run).** IB-break trades (cell IB_BO; all start at or after 10:30). 'With the outlook' = the outlook's share for THIS side breaking ONLY (up only for a long, down only for a short) is above its all-days share; else 'against'. Statistic: with minus against, dollars a trade; one-sided H1 > 0; `diff_test` (days then months resampled whole), one-sided p = p_two / 2 on the predicted side.
- **L3 outlook high-still-to-come (grind-up long).** Grind-up trades entering at or after 10:31. 'With' = the outlook's 'day's high already in' share is BELOW its all-days share (the high more likely than usual still to come); else 'against'. Same statistic and test as L2.

Verdicts: SHOWN = Holm p < 0.05 and both halves (to 2022 / 2023-25) on the predicted side; LEAN = raw p < 0.05 and both halves on the predicted side; else NOT SHOWN. Each test also reports n per group, the effect it could see 4 times in 5 (MDE), and by year.

## 5. Checks reported beside (not counted)
- Placebo for L2 / L3: the PREVIOUS table day's outlook put on today's trades (expected about 0).
- L1 split by cell (IB vs overnight-range breaks) and by side.
- An independent recount of 200 random trades' late / with flags from raw fields.

## 6. Next-step tree
- SHOWN: a forward shadow tag on the live trade (log only) under its own prereg; any order change only on the user's word after a forward read.
- LEAN: park with the forward tag as the next step (co-025: no retirement on one look).
- NOT SHOWN: record it; the stat stays on the card as context, not as a trade filter. Two pre-registered nulls with MDE under the co-025 floor would retire that lean.
