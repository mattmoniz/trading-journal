# Row 394: the all-factor break-and-run trade model (DESIGN, draft for critique), 2026-12-08

**The user, 2026-12-08 ~11:15 ET**, after the row 393 map: "all this needs to be considered. all of it, and factored in. Let's not be myopic about it. I don't want to paralyze the model, but I also want it to consider the factors that are most likely going to contribute to positive trade expectancy day and day out, and I assume with time it will get better. This is the type of situation I'm worth waiting for with a model."

## 1. What the model decides
For every break-and-run event (the live detector's trigger, unchanged), at the entry bar:
- **Take / skip** (skip = 0 dollars).
- **Which trade plan**, chosen from a small fixed MENU, each one simulated on the bars by the real walk (`globex_break_run.trades`, extended, hr-022):

| Plan | Target | Stop | Exit rule |
|---|---|---|---|
| P0 (today's rule, the yardstick) | 4R (the range distance) | 1R (1/4 of it) | out at the session's last bar |
| P1 bank at 1R | 1R | 1R | same |
| P2 bank at 2R | 2R | 1R | same |
| P3 breakeven after 1R | 4R | 1R, moved to entry once +1R is touched (cv-030 fill rule) | same |
| P4 bank half at 2R, rest P3 | 2R for half, 4R for half | as P3 | same |

The menu is small on purpose: the model chooses among plans that can each be simulated exactly and placed by the existing order path. Size is a later step (1 MNQ until the model has a forward record).

## 2. How it decides
- **Labels:** each historical trade gets the dollars it would have made under EVERY plan (today's MNQ terms: gross / ADR20 x MULT - cost, as the row 393 map). One walk per plan, the same entry bar, stop-first when stop and target share a bar.
- **Inputs:** every row 393 factor known at the break bar (89 columns less the outcome columns): cell, side, entry minute, minutes to close, ADR20, range used, relative volume, VIX / VIX9D / VXN, VX term structure, gamma, ES / RTY confirmation, NQ minus ES, ZN / 6E, break-bar range / close / touches / compression, prior-day levels, gap, VWAP stretch, events, calendar. VIX1D only as a "missing before 2022-05-13" input, never a split.
- **Model:** one gradient-boosted model per plan predicting that plan's dollars (shallow trees, strong shrinkage, minimum leaf size of a few dozen DAYS, monotone constraints only where the mechanism is clear); a ridge regression on the same inputs as the simpler rival. The decision: the plan with the highest predicted dollars if that is above a margin, else skip. The margin and the regularisation are tuned INSIDE each training window only.
- **Grouping:** trades are grouped by DAY everywhere (ON and IB breaks share a day; cv-025): folds, the minimum leaf size, the bootstrap.

## 3. How it is graded (no fooling ourselves)
- **Walk-forward, expanding, by year:** train 2016-10..2018-12, decide 2019; train ..2019, decide 2020; ... train ..2024, decide 2025-01..2025-05-16. A 5-day gap between training and decision windows. Every decision is made by a model that never saw that year.
- **Two yardsticks, computed in the same pass (hr-041):** (a) P0 on every trade (today's rule); (b) the BEST SINGLE FIXED plan chosen on each training window (if "always bank at 1R" is as good, the model adds nothing). The model must beat BOTH.
- **Counted tests (two, Holm 0.10):** model minus P0, and model minus the best fixed plan, in dollars a DAY over the 2019-01..2025-05-16 decision years; day-blocked bootstrap 90 % intervals (`dayBlockedBootstrapCI` equivalent, scripts/quant/validate.py), plus the sign in each decision year and with the best 5 days removed.
- **One look**, logged before any label is read (hr-023). The held-back months after 2025-05-16 are NOT used: for break and run they are spent (row 358). The forward test is the live shadow below.

## 4. What happens with each outcome
- **Beats both on the decision years:** run in SHADOW beside live break and run (it decides, writes its choice on every live event, no orders), checkpoints at 30 and 60 live events (fixed in advance, no daily re-checking, cv-006); after the 60-event checkpoint, the user decides whether it feeds Sim1.
- **Beats P0 but not the best fixed plan:** the fixed plan is the finding (simpler); it goes the same shadow route; the model is parked with what it would need.
- **Beats neither:** say plainly what could not be shown, keep the map and the self-check running so new factors and live trades can reopen it; no retirement on one null (co-025 needs two powered nulls).

## 5. Getting better with time (the user: "with time it will get better")
- Retrain on a fixed schedule (monthly) with every new live event added to the map; each retrain is a new version in `docs/MODEL_CHANGELOG.md`.
- The self-check (nightly, run by hand until the user schedules it):
  - **Drift alarm:** CUSUM of live dollars minus the model's predicted dollars, per plan; an alarm raises an OPEN_DECISION.
  - **Input health:** every factor fresh and inside its historical range; a stale or broken input marks that night's decisions "inputs broken", never silently uses it.
  - **What the misses shared:** monthly, the events with the biggest prediction errors against every factor NOT yet in the model; candidates go to `docs/CANDIDATE_QUEUE.md` and need their own registered test before joining (no self-adding).

## 6. Known risks, stated up front
- About 4,000 trades on about 2,100 days, 5 plans, ~70 inputs: real risk of fitting noise. Shallow trees, day-sized leaves, the ridge rival and the best-fixed-plan yardstick are the guards; the walk-forward years are the judge.
- Plans P1..P4 change the exits only; the entries are the live ones, so the model's results do not depend on any new detector.
- The years differ (2020, 2022): the per-year signs are reported, not hidden in a pooled number (cv-033).

## 7. Registration
Register row 394, family / claim `break_run_model_20261208`, group `nq_es_10y_2016_2025`, kind EXPLORE, tests = 2. Script `scripts/edge_plan/break_run_model.py` (stages: `labels` (the per-plan walks, with a reproduction check that P0 equals the saved book), `selftest`, `run`). Hydrogen High critique of this design BEFORE the build; the look is logged only after the critique is folded in.

## 8. Amendment A (the user, 2026-12-08 ~11:35, while J256 ran): decide INSIDE the trade, from the map's odds
The user: "taking .5R or whatever is great, but then also assessing the map and creating probabilistic terms with more expectations based on those other factors for further continuance in those minute circumstances ... to make more dynamic decisions, either within the trade or before the trade."

The model therefore decides at TWO kinds of moments, not one:
- **Before the trade** (section 2): take / skip, and the starting plan.
- **Inside the trade, at decision points:** the close of the bar in which the trade FIRST reaches +0.5R, +1R, +2R, +3R, and the time checkpoints 15 / 30 / 60 / 120 minutes after entry (whichever come first while the trade is still open). At each point it estimates, for this trade's exact circumstances:
  - P(continue): the chance of reaching the next milestone (and the target) before the stop, and the expected dollars of HOLDING from here;
  - against the dollars of the alternatives available right now: EXIT now (market, the next bar's open, cv-030), or TIGHTEN the stop (to breakeven or to the previous milestone).
  It takes whichever has the higher expected dollars, with a margin tuned inside training.
- **In-trade inputs** (known at the decision point only): every entry factor, plus the trade's own path so far (minutes to reach this milestone, worst drawdown so far in R, bars since entry, pace in R per minute, pullbacks so far), and the other markets NOW (ES / RTY past their own edge now, NQ minus ES since entry, VX change since entry, relative volume since entry).
- **Labels:** from each decision point forward, by the same bar walk: the dollars of holding to today's rule's exit, of exiting at the next bar's open, and of each tightened stop. No decision point uses a bar at or after the one it acts on.
- **The P(continue) numbers are the product the user asked for**, shown as probabilities ("from here, in cases like this, about X in 10 went on to the target"), CALIBRATED: on the walk-forward years, predicted probabilities are checked against what happened (reliability by decile); a model whose 70 % means 50 % is not used.
- **Grading unchanged in spirit:** the whole policy (entry choice + in-trade decisions) against today's rule and against the best fixed plan, dollars a day, walk-forward 2019..2025-05; plus the calibration check. Because in-trade decisions multiply the number of choices, the counted tests stay at two (whole-policy vs each yardstick); everything else is described.
- **Live:** in the shadow phase the model writes, at every live decision point, its P(continue) and its choice to a log; the phone shows the live P(continue) for an open break-and-run trade. Orders only after the 60-event checkpoint and the user's go.

## 9. Amendment B (the J256 Hydrogen High critique, audited by Claude 2026-12-08; written before any label was built or read). These OVERRIDE sections 1-8 where they differ.
- **Explicit input allowlist (BLOCKER, adopted).** Allowed at entry: cell, side, entry_min_et, min_to_close, adr, range_used, rvol30_clock, vix, vix9d_ratio, vxn_vix_ratio, vx_front_minus_second, vx_fms_chg_30m, gex, es_confirm, rty_confirm, nq_minus_es_sess_adr, zn_ret_30m, zn_ret_sess, 6e_ret_30m, 6e_ret_sess, bb_rng, bb_close_loc, touches, pre30_range_adr, d_pd_high, d_pd_low, d_pd_vah, d_pd_val, d_pd_poc, overnight_gap_adr, d_vwap_rth, cpi, nfp, fomc, opex_day, quad_witch, month_end, quarter_end, nq_roll_week, month, weekday. NOTHING else from the map (every mfe / mae / reached / ran / code / gross / usd / held / exit column is an outcome). In-trade inputs are computed fresh by the walk at each decision point, never read from the map. **vix1d_ratio dropped** (its missingness is a date proxy).
- **Same-bar ambiguity (BLOCKER, adopted).** Every in-trade decision acts at the CLOSE of the bar in which the milestone was first reached; a tightened stop or an exit takes effect from the NEXT bar (exit = next bar's open, cv-030). Nothing inside the milestone bar is assumed about order of high and low. The milestone bar itself is walked with the ORIGINAL stop (stop first).
- **Plan menu cut (BLOCKER, adopted).** P4 (half off) dropped: the live account trades exactly 1 MNQ. Plans: P0 today's rule; P1 bank at 1R; P2 bank at 2R; and the in-trade choices of amendment A (hold / exit at next open / tighten to breakeven / tighten to the previous milestone, which is the trailing lock the user's +87 example asks for). Placement: P1 / P2 are a t1 change on today's order path; breakeven / trailing stops for BREAK_RUN_ are NOT built (ovnProfitLock is off and scoped to other types): needed before any order, not for the shadow.
- **Fewer degrees of freedom (SHOULD-FIX, adopted).** Stage 1: ridge (and logistic for the probabilities) on the allowlist, predicting PAIRED differences (plan dollars minus P0 dollars, which removes the shared entry noise) and take / skip on P0. Stage 2 (only if stage 1's training-window fit is stable): shallow gradient boosting as a rival, same targets. Collinear groups (prior-day distances, the volatility block, ZN / 6E) entered as the group's first principal component inside each training window. Cells are allowed separate intercepts and a cell x factor term for the VWAP / gap inputs (NaN for ON breaks before 09:30).
- **Statistics named (SHOULD-FIX, adopted).** The day-blocked interval in Python = `scripts/quant/validate.py` `block_ci` / `stationary_boot_p` on the DAY-summed difference series in date order (not `dayBlockedBootstrapCI`, which is the JS server helper). Tests ONE-SIDED (model better), Holm over the two counted tests at 0.10, matching the gold / crude study's house use. Inner tuning uses `purged_walk_forward` inside each training window.
- **A third, descriptive yardstick (adopted).** "P0 with the model's take / skip only", so a filter gain is not credited to the exit choices.
- **Power, stated (from counts only).** About 1,600 decision days (2019-01..2025-05-16): the smallest improvement likely to show (80 %) is about 12 to 22 dollars a DAY on one MNQ (about 6 to 12 a trade). Anything smaller will read "not shown". Single years will often flip sign: reported, not judged.
- **Shadow phase (SHOULD-FIX, adopted).** Weights FROZEN during the shadow (no monthly retrain until the shadow read). The 30 / 60-event checkpoints are plumbing checks (decisions logged, inputs healthy, probabilities sane), NOT verdicts: a dollars verdict needs about 180 to 240 sessions (`scripts/mining/evidence.py` `score_for_payoff`). The drift alarm uses `evidence.py`'s scaled, winsorised CUSUM against zero after costs and against the P0 counterfactual, not against the model's own predictions. Monthly "what the misses shared" candidates are tested only on data AFTER their own discovery date.
- Not adopted: none of the critique is rejected; `nq_roll_week` stays (it is derived from the roll file, deterministic in advance on the exchange calendar, to be confirmed in the build's selftest).

## 10. Amendment C, 2026-12-08 13:05 ET: the PAPER ADVISOR (register row 396). A recorded deviation from section 4's tree, on the user's direction
**The user, 2026-12-08 about 12:50 ET:** "I'm not just looking for a black and white rigorous determination. I'm looking to learning grow here ... maybe a model would've had a way of deciding no take it here instead due to these umpteen factors is that all implemented as expected? or are we still playing footsy".
Section 4 parked the model when it beat neither yardstick (it did not: section 9 result, row 394). That tree treated a learning project as a pass / fail exam. The yardstick was also tilted (the exit shape was picked on the same years). So the model runs anyway, on paper, as an advisor. **No orders, no change to what Sim1 trades.** The row 394 verdict stands as written: NOT SHOWN on 2019-01..2025-05-16.

### What it is
- For every break and run trade from 2026-12-09 on, after the close: what the frozen model said at entry (take / skip, expected dollars, bank-at-1R or 2R against the full target) and at each milestone the trade reached (+0.5R, +1R, +2R, +3R, 15 / 30 / 60 / 120 minutes): the odds that holding beats banking now, the odds the trade ends a loser from there, and its call (hold / bank / breakeven / trail to the previous milestone). Beside it, what each fixed plan actually paid on that trade (today's rule, bank at 1R, bank at 2R, breakeven at +1R, trail), walked by the same code that built the history labels (hr-022).
- The model = stage 1 (ridge / logistic, section 9's allowlist) refit ONCE on all 4,063 trades (2016-10..2025-05-16), frozen and hashed, plus the two inputs the truth audit found missing: the target distance against the 20-day range (D / ADR20) and row 391's measure (the broken edge against yesterday's close, in ADR20, both sides). Further inputs (0DTE ratio, breadth, the daily lean, a wider event list) join only as logged columns first; a refit is a new version with its own start date.
- An input with no live source is filled with its training median and counted (`n_missing`); the log shows how many inputs each call had.

### How it is read (fixed in advance, cv-006)
- **Every Saturday review:** counts only (trades logged, calls by kind, inputs missing). Plumbing.
- **At 30 and at 60 logged trades:** the table of plan-minus-today's-rule differences and of the model's calls against what happened (did "bank" calls beat holding; were the odds honest by third). Differences between plans only: break and run's own paper dollars stay hidden until its own read (60 trades or 2027-01-18).
- No dollars verdict before about 180 sessions; the 30 / 60 reads can change what is LOGGED or switch on a Sim1 trial on the user's word, never retire the model.

### Next-step tree
- The odds are honest and "bank" / "breakeven" calls beat holding at the 60-trade read: propose a Sim1 trial of the model's in-trade call (needs the stop lock build, `docs/BREAK_RUN_STOP_LOCK_DESIGN_20261208.md`, and the user's go).
- The odds are honest but the calls add nothing: keep it as a display (odds on the phone for an open trade); retune the margin on forward data only.
- The odds are off (calibration fails by third): refit with the forward trades added (a new version), find which input drifted.
- Inputs missing on more than a third of trades: fix the feed first; the read does not count.
Failure autopsy goes in register row 396.

### Described the same day (look 1070, `scripts/edge_plan/break_run_far_target.py`; 2016-10..2025-05-16, description only)
The user's idea from the day's long break (bank near +1R when the target is far). By the target distance against ADR20, thirds of the book (cuts 0.385 / 0.557): today's rule earns +8.15 / +32.10 / +34.62 dollars a trade (near / middle / far); a 1R target instead is -8.96 / -29.12 / -21.93 against it. At the bar that first reaches +1R: out at the next open against holding -21.05 / -56.63 / -44.91; a breakeven stop against holding -7.01 (90 % -21.16..+7.51) / -19.41 / +12.12 (-15.05..+39.55); the share that still ends a loser under hold 53 % / 45 % / 40 %. The day's long (D 322 points, about 0.35 of ADR20) sat in the NEAR third. Not a test; the near third's weakness repeats look 1005.

## 11. The reach forecast as the target (register row 397; frozen 2026-12-08 before any label below is built)
**The user, 2026-12-08:** "I want the system to see it dynamically ... if we only have .5 R left, then that's OK. We take .5 R. I want the back testing to prove that with all these other variables ... we're probably only gonna get X at this point". Sections 1-10 only let the model choose between three fixed targets. This is the direct form.
- **Reach** of a trade = the furthest it ran in its favour, in R (R = entry to the original stop), before the original stop or the 16:00 exit, with no target. From the calib bars; a bar that hits the stop adds nothing.
- **Forecast:** at the break, a linear quantile regression of reach on the 43 entry inputs (section 9's allowlist + D / ADR20 + the broken edge against yesterday's close; `break_run_model`'s own preprocessing, fit inside each training window only). The run-up before the break (pre30_range_adr), the range used and the target size are among them.
- **Rule:** target = the forecast quantile of reach, clipped to 0.5R..4R (4R = today's full target), tick grid; stop and 16:00 exit unchanged. The quantile (0.5 / 0.6 / 0.7 / 0.8) is chosen inside each training window on its last 30 % (never on a decision year).
- **Walk-forward by year** as section 3: train to the end of the year before (5-day gap), decide 2019 .. 2025-05-16.
- **Counted (one-sided, Holm 0.10 over the two), dollars a DAY on one MNQ in today's terms:** the dynamic target minus today's rule; the dynamic target minus the best single fixed target of each training window (0.5 / 1 / 1.5 / 2 / 3 / 4R).
- **Described:** does the forecast SEE reach: realised reach by forecast third (median, share reaching 1R and 2R); the targets it set; each year's sign; without the best 5 days.
- **Power and odds, before the look:** as section 9: an improvement under about 12 to 22 dollars a day will read "not shown". Three fixed alternatives already failed against today's rule on these years, which were also the years the exit shape was picked on. **My odds: the forecast separates reach (the description) about 3 in 4; the dynamic target beats today's rule in dollars about 1 in 4.**
- **Tree:** beats both -> the advisor logs the dynamic target on every live trade and the user decides a Sim1 trial. Forecast separates reach but dollars not shown -> the forecast goes into the advisor log and the phone as "likely reach", judged forward. Forecast does not separate -> said plainly, with which inputs were missing. Autopsy in row 397.
