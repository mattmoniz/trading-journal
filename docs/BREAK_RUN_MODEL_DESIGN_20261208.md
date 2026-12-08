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
