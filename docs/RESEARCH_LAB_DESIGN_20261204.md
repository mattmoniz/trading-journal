# Research Lab: a self-serve backtesting and research dashboard (DESIGN v1, 2026-12-04, for critique before any build)

The user (12-04): a dashboard where they can "play with all these dials and levers" themselves, see how each factor the models use improves or
does not improve results, with "every ticker, every data point, going back to 2010, all the different instruments ... all the models and
ideas we're testing, everything we've built", each "implemented in the way in which we anticipated strengths to be", and a library of all the
tests they have asked for. Scope -> external critique -> implement. This document is the scope; nothing is built yet.

## 0. Goals and non-goals
**Goals.** (1) The user can answer most "what if" questions without Claude (no Claude usage once built). (2) Everything the project has
(data, factors, models, setups, tests) is reachable from one place. (3) Each component is offered in the ROLE its evidence supports
(section 4). (4) It is hard to fool yourself: the guardrails of the research protocol are built in, not optional (section 5).
**Non-goals.** No live orders, no Sim1 changes, no edits to any live gate from the Lab (hr-073: live changes go through the combined B0
replay and the user's go). No new top-level tab (cv-110). Not a replacement for pre-registered tests: the Lab explores; the protocol confirms.

## 1. Inventory: what the Lab must reach (as of 12-04)
| Area | What exists | Span | Where |
|---|---|---|---|
| Futures minutes | NQ, ES, ZN, 6E (68 contracts each), RTY (39), VX (178+), FESX (2) | 2010-03 (RTY ~2017) .. today | `scratch/quant/bars_1m_all`, stitched `scratch/quant/roll`, panel daily / hourly `scratch/quant/panel` |
| Ticks | NQ, ES (aggressor side) | 2016-09 .. today (msm store 2023-03 ..) | `scratch/stat_model/ticks`, `scratch/msm/ticks` |
| Order book | NQ `.depth` (per-price, with order counts), VX | 2026-06 .. today | Sierra MarketDepthData |
| Implied vol | VIX, VIX1D, VIX9D, VVIX, VXN daily | 1990 / 2009 .. today | `scratch/iv` |
| Breadth | TICK-NQ, NISS-NQ, ABVDIFF-NQ, UDVR-NQ | recent | Sierra scid |
| Positioning | CFTC TFF (ES, NQ, VX) | 2009 .. today | `cot_tff_*` |
| Setups | ~150 setup types, 34k `active_setups` rows (ACTIVE / SHADOW / BACKFILL), 16.9k simulated fires with outcomes | 2023 .. today | DB `active_setups`, `fire_sim_outcomes`, tags tables |
| Models | B0 (Sim1 mirror) + tournament B1-B7; stat model v2 / v3; T5A 2-hour size; daily lean (row 238/279); MSM heads; Brk break-vs-inside (row 249) | various | `scripts/stat_model`, `scripts/fire_sim`, `scripts/msm` |
| Research record | 281 register rows, ~1,620 claims, 837 ledger looks, preregs | 2026-08 .. today | `docs/IMPROVEMENT_REGISTER_20261104.md`, claims, `research_looks` |
| Forward tests | ~15 forward / shadow streams (some BLIND) | 2026-11 .. | `public/forward_shadow_counts.json`, tournament.json |

## 2. Where it lives and how it is built
- **Placement:** a "Research Lab" view inside Health & Execution (cv-110), app first (the primary surface). Phone: Test Library only (read-only cards).
- **Lab store (nightly, precomputed):** one folder of parquet tables queried by DuckDB, rebuilt by a nightly job after the existing pipeline:
  - `lab_bars_{1h,4h,1d}_<root>`: bars for every root back to 2010 (from the existing panel and stitched files; no new download).
  - `lab_factors_<grain>`: every factor at each decision point, strictly causal (values known at the bar BEFORE, cv-118): the daily lean's 55
    inputs, T5A forecast, VR(6), VIX family, COT, gap, busy / quiet day, grind-up flag, Swing10 tag, value-area / POC position and migration
    (new: see 3d), order flow (delta, ABVDIFF), bar duration, day type, time of day, session.
  - `lab_outcomes`: per decision point the forward moves (30 min, 2 h, rest of day, next day; ADR20 units and points) and per setup fire the
    simulated $ at the LIVE / REALISTIC bands (existing fire_sim; never re-implemented, hr-022).
  - `lab_catalog`: register rows, claims, looks, preregs, forward-stream status, parsed into searchable records.
- **Query service:** a small Python service (DuckDB over the store) behind Express `/api/lab/*` (reuses the project's validate.py kit for every
  statistic; no new stats code). Heavy requests (exit re-simulation) run as background jobs with a progress bar.
- **Frontend:** React, `src/views/ResearchLab*` + components in `src/components/lab/` (cv-052); views stay mounted, polling gated (cv-047).

## 3. The four pages
**3a. Test Library** (all 281+ tests). One card per register row: the user's question in their words, the plain answer, key numbers, a chart
where one exists, status chip (PASS / NOT SHOWN / RETIRED / FORWARD / BLIND), next step and read date. Search and filters: topic (VIX, fades,
order book, size, direction, exits, Globex ...), status, date, instrument. Links to the prereg and the claim. Numbers come from the claims
/ result JSONs, never hand-typed (hr-019). Blind streams show counts only.

**3b. Factor Explorer** ("does this factor help?"). Pick a factor (or two), a target (setup trades $ / next 2 h move / next-day move / a chosen
setup family), session (RTH / Globex / all), date range within the explore window. Shows: buckets (terciles / quintiles by ROLLING past-only
cutoffs, hr-003; or the factor's natural states), mean outcome, win rate, N and N of days per bucket; top-minus-bottom with a day-block
bootstrap CI; the same split on random timing (placebo); by year; RTH vs Globex (hr-002). Two factors: a grid. A "model view" per model:
its inputs ranked by importance (e.g. the daily lean: COT ~40%, VIX ~25%, price ~15%) with each input explorable.

**3c. Data Browser.** Any root or series back to 2010 at 1 h / 4 h / daily: price, volume, VIX family, COT, breadth, with factor overlays and
the model readings (lean, size forecast, break chance) drawn over price. Answers "what did the market look like when X".

**3d. Strategy Builder** (the dials). Build a rule from components, each in its supported role (section 4): a DIRECTION source, optional
FILTERS, SIZING, EXITS, an ACCOUNT. Results: total $, EV per trade, win rate, max drawdown, by year, vs random timing, Lucid pass odds (the row
243 engine). Phase 1 = selection over stored outcomes (instant); phase 2 = exit dials re-simulated on bars with fire_sim (seconds to minutes).
New factor requested by the user and not yet built: 4-hour value-area / POC migration (POC, VAH, VAL per 4-hour block via computeProfile
semantics, hr-021; migration up / down / overlapping; acceptance above / below prior value).

## 4. Components and their supported roles ("the way we anticipated strengths")
| Component | Evidence | Offered as |
|---|---|---|
| Daily lean (row 238 / 279) | replicated direction, 13 years, 11 positive; small | DIRECTION (daily), FILTER (skip trades against it) |
| T5A 2-hour size, VIX1D / VIX, VX rise | size confirmed several times; no direction | FILTER (busy / quiet), SIZING (risk down on big days) |
| Stat model v2 / v3 Globex | real timing skill, ~break-even after cost | DIRECTION (Globex), shown with its cost warning |
| Regime switch reversed (row 277) | weak null at the hint size | DIRECTION, flagged "not shown" |
| Swing10 tight wall | confound-controlled filter; forward BLIND | FILTER (counts only until its day-40 read) |
| ODTE ORB expansion-only | sealed pass; Sim1 BLIND | FILTER on ODTE fires after its blind read |
| Setups (~150 types) | mostly not shown; a few forward | DIRECTION sources, with their status shown |
| Brk break-vs-inside (row 249) | shown on history (size-type) | FILTER (breakout vs range days) |
Anything with a NOT SHOWN / RETIRED status stays usable but carries a red status chip and its numbers in the result panel.

## 5. Guardrails (the part that makes it safe to use)
1. **Windows.** EXPLORE = 2016-09 .. 2025-05-16 (free use). VAULT 2010-03 .. 2016-09: charts and raw data free (3c); statistics on it only
   through CONFIRM (it is the project's reserve; "unlock vault for exploration" is a user switch that records that the vault is spent for
   that topic). SEALED 2025-05-17 .. 2026-06-14: never loaded (asserted in the service, as in F2.load_minutes). RECENT 2026-06-15 .. today:
   CONFIRM only.
2. **Trial counter.** Every Factor Explorer / Strategy Builder run is logged (`lab_trials`: user, time, config hash, window); the page shows
   the running count and adjusts the headline significance for it (deflated Sharpe / Holm over the session's trials, validate.py).
3. **Always-on placebo.** Every result shows the same rule on random timing (rotation placebo, min_shift=1, row 275 finding).
4. **Consistency flags.** By-year chart always visible; a result driven by one year or five days is flagged.
5. **CONFIRM.** Freezes the config (hash), writes a one-paragraph prereg stub, logs ONE look (hr-023), runs on the vault and / or the recent
   window once, and stores the result. A second CONFIRM of a near-identical config is refused (cv-006).
6. **Blind streams.** The Lab reuses `compute_blind_mask` and the tournament's blindSlots: blind data shows counts only, everywhere.
7. **Data rules.** BACKFILL filtered and cluster primaries only for setup stats (hr-006 / 007); minute bars stamped at start (cv-118); real
   P&L via the CumPL method only (hr-004; the Lab shows simulated $ and says so).
8. **Promotion path.** "Send to Claude" packages a config into a prereg draft for a proper test; anything live still needs the protocol and
   the user's go. A Lab config can become a tournament challenger only through a queue amendment.

## 6. Phases (each shippable; user sees value early)
| Phase | Delivers | Rough size |
|---|---|---|
| P0 | Lab store skeleton + catalog parser + query service + guardrail plumbing (windows, trial log) | 1 session |
| P1 | Test Library (app + phone) | 0.5-1 session |
| P2 | Factor Explorer on setup trades + next-day / 2-h moves, all existing factors | 1-2 sessions |
| P3 | Data Browser (all roots, 2010+, overlays) | 1 session |
| P4 | Strategy Builder phase 1 (selection, Lucid pass odds) | 1-2 sessions |
| P5 | New factors (4-hour value migration first) + exit re-simulation | 1-2 sessions |
| P6 | CONFIRM + Send-to-Claude path | 0.5 session |
Each phase: lint + build + measured load time (hr-049 / 051), tunnel allowlist for phone paths (hr-058), ARCHITECTURE.md rows.

## 7. Open questions for the critique
1. Is the EXPLORE / VAULT / SEALED / RECENT split right, or does free 2010+ statistics (the user's wish) outweigh keeping the vault?
2. Is a per-session trial counter with deflated significance enough, or should exploration results be hidden behind a minimum-N / consistency
   gate?
3. DuckDB-over-parquet behind a Python service vs computing in Postgres: memory on a 16 GB WSL box with 10 years x 6 roots of minutes.
4. Which statistics to show by default without overwhelming a non-statistician (the user wants plain answers).
5. Anything in sections 3-5 that would let the user mislead themselves anyway.
