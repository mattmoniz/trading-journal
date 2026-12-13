# Day-context exits on our longer trades: pre-registration (register row 480)

Frozen 2026-12-13 ~08:40 ET, before any rule result is read. User: "Help us firing winning trades and manage them longer or shorter" (07:35), "lets test #3" (08:21) after Claude's plan from the claims ledger (about 20 earlier management tests on flush / major pivot / overnight order flow mostly lost to HOLD; generic trails and locks are NOT re-tested here). Hydrogen J293 (`scratch/hydrogen_queue_reports/J293.md`) proposed the ideas; Claude's audit corrected its 'hold longer' rule (S20 counts range growth on EITHER side, CLAUDE.md cv-139).
Family / claim `context_exits_20261213`. Script `scripts/statbook/context_exits.py`. Research only: nothing live changes on any result.

## 1. What is new here
Rows 460 / 461 / 207 and the flush / pivot / overnight claims tested exits that ignore the DAY. This test is the stat book's day context only: how much of its usual range the day has used (S20: range past its 20-day mean + 1 SD), the 10:30 outlook's day-type call (row 476, walk-forward skill 14.5 %), and 'the high / low is already in' (skill 19-23 %).

## 2. Trades (saved house books, HOLD = each trade's own exit, unchanged)
NQ 2016-10-07..2025-05-16 (the sealed year and later are NOT read; blind Sim1 rows are NOT read):
- **Break and run (BR)**: `scratch/edge_plan/older_years_checks/calib_trades_NQ.parquet` (4,063 trades): entry at the open of the bar after the break, target `dist`, stop `risk`, out at the cash close; stop checked first, fills at the level or the bar's open if it opened past it (`globex_break_run.plain_trade`).
- **Strong open (SO)**: `scratch/edge_plan/opening_half_hour_vault/calib_NQ_IN_BEFORE.parquet` rows `fifth` (926): entry at the 09:59 bar open, stop and target 0.25 ADR20, out at the close of the 120th minute; both levels in one bar = that bar's close (`drop_anticipation.first_passage`).
- **OOB_ORB (OOB)**: `lean_test2.oob_all()` (the rebuild with 60 / 60 live parity, row 479), PLAIN 2R (the MNQ lock-then-3R runner live since 2026-12-12 is NOT modelled; noted as a limit): 1R stop, 2R target, out at the 15:54 close.
- **Grind-up long (GU)**: the `roster_priority.gu_trades` rule (stop 4 U, out at the 15:55 close, no target).
Bars: the stat book's own RTH minute arrays (`days.load('NQ')`, contract per the roll calendar) plus their opens from `scratch/statbook/min_NQ.parquet`. A PARITY stage (run before the look; it compares only HOLD re-walks with the saved books, no rule is computed) must show at least 99 % of a setup's trades reproduced (gross within 1e-6 points); mismatching trades are dropped and counted; a setup under 95 % is not judged.
Units: delta = rule gross minus HOLD gross in the trade's ADR20 share, shown as dollars on one MNQ at ADR20 910.4 (house convention). Costs are identical in both arms (one round trip each).

## 3. Day context (no hindsight; the live card's functions, hr-022)
- range so far through bar j = running max(H) - running min(L) from 09:30; threshold = `rr_m20 + rr_s20` of `days.build` (the S20 line). The cross bar = the first bar where the range reaches it; its side = up if that bar set a new high, down if a new low, none if both.
- the 10:30 outlook = `outlook.match` + `outlook.summarise` at the `ib` checkpoint over table rows strictly before the day (its pool includes 2011-2016 days, exactly as the live card; no vault-year TRADE is scored). Day type shares (quiet / normal / big), 'high in' and 'low in' with their all-days rates, and the median extra range after 10:30 (`more_ib` quantile 50 %).
- Bars are stamped at their start (cv-118): a reading 'through bar j' is used from bar j+1's open.

## 4. Three rules, one counted test each (Holm over 3, one-sided H1: rule beats HOLD, alpha 0.05)
- **M1 SHORTER ON CAPPED DAYS.** Decision bar = max(10:30, the trade's entry bar). If the outlook's top day-type is QUIET and the range has NOT crossed the threshold, cap mode is on: the target becomes the nearer of the trade's own target and the range budget (long: day low so far + expected total range; short: day high so far - expected total range; expected total range = (first-hour range + median extra range) x ADR20, recomputed each bar from the extremes through the previous bar). If the range later crosses the threshold, cap mode ends and the trade's own target returns. A budget already passed at a bar's open exits at that open. Affected = trades still open at the decision bar with cap mode on.
- **M2 LONGER ON THE TRADE'S SIDE.** If the range crosses the threshold before 12:00 (cross bar starts before 12:00) on the trade's side while the trade is open, from the next bar the trade's target and clock exit are removed and it is held to the 15:54 close (stop unchanged; a later clock exit is never shortened). GU has no target and already holds to 15:55, so M2 does not apply to it. Affected = trades open through the cross bar.
- **M3 SMALL TREE.** Checkpoints 10:30, 11:30, 13:00. For a trade open at a checkpoint: features through the previous bar = range used / 20-day mean range, cross state (+1 on the trade's side, -1 opposite, 0 none), outlook P(quiet), P(big), 'trade-direction extreme already in' minus its all-days rate, checkpoint, open profit, distance to target and to stop (ADR20 units), setup. Label = HOLD's final gross minus exiting at the checkpoint bar's open. `DecisionTreeRegressor(max_depth=3, min_samples_leaf=200)`, walk-forward by year: trained on years before Y, applied to year Y, Y = 2019..2025; exit at the first checkpoint whose prediction is below 0. Affected = 2019-2025 trades with at least one checkpoint.
Statistic for each: mean delta over affected trades, `older_years_checks.one` (days then months resampled, its one-sided p, halves to 2022 / 2023-25, MDE).
**Verdicts**: SHOWN = Holm p < 0.05, both halves above 0, AND its context contrast (section 5) above 0; LEAN = raw p < 0.05 and both halves above 0; else NOT SHOWN.

## 5. Beside each (not counted)
- M1 contrast: the identical cap on trades whose outlook top is NOT quiet (range not crossed); M1 should help more on the capped days (`overnight_busy_quiet.diff_test`).
- M2 contrasts: the identical hold-longer action when the cross comes on the OPPOSITE side; and at a random bar drawn from M2's trigger bars on trades of days with no cross before 12:00 (seed 480).
- M3 placebo: random exits at the tree's own exit rate per checkpoint and year (seed 480).
- Side check (days, not trades): after a before-noon cross, how often the range grows another 0.25 ADR20 on the crossing side vs the other side.
- Per setup: n affected, delta, p; how often each rule changed the exit; independent recount of 200 random M1 / M2 trades by a second walker written separately.

## 6. Next-step tree
- SHOWN: a forward shadow tag on the live trades (log only, the rule's would-be exit beside the real one) under its own prereg; any order change only on the user's word after a forward read.
- LEAN: park with that forward tag as the next step (co-025).
- NOT SHOWN: record it; the stat stays card context. Part B (RTH flush via its JavaScript detector; overnight context for Globex trades) follows on its own prereg either way.

## Note added after the parity stage, before the look
The parity stage found the grind-up book labels each bar by its END minute (V.frame `clock`) while the stat book labels by its start; the GU entry bar and the 15:55 exit bar were moved back one minute (code fix, no rule change). Parity then: BR 3,949 / 3,949, SO 891 / 891, OOB 544 / 544, GU 1,052 / 1,064 (the 12 without a reference are before the house builder's 2016-11-18 start).

## Result (2026-12-13 08:33, look 1336)
All three NOT SHOWN; see register row 480 and `scratch/statbook/context_exits/result.json`.
