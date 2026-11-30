# NQ Statistical Model — Phase 0 Audit & Plan (2026-11-30)

**Spec:** [docs/NQ_TRADING_SPEC.md](NQ_TRADING_SPEC.md) (designed by Opus High, brackets filled 2026-11-30).
**Status:** 🛑 Phase 0 checkpoint. Nothing is built yet. Waiting for the user's approval of §6.
**Working name:** Statistical Edge Model (code folder `scripts/stat_model/`).

## 1. Decisions already made (user, 2026-11-30)

| Topic | Decision |
|---|---|
| Data split | Discover + walk-forward on ~2016 to 2022-12-13 (never mined here). 2022-12-14 to freeze = second out-of-sample check, labeled SEEN (about 660 research looks already). Blind hold-out = forward sessions after the freeze (the Phase 7 paper period). |
| Sessions | RTH and Globex, tested separately (hr-002, hr-039). |
| Sizing | Gate only, max 1 MNQ. Kelly + drawdown scaler computed and logged, never applied above 1 MNQ. |
| Relation to Sim1 | Parallel challenger in shadow. Sim1 orders only after it beats B0 and the user says go. |
| Trade frequency | No quota or cap. It fires as much or as little as the probabilities say. |
| Daily loss stop | Derived by `scripts/lib/pass_race.py` (best pass odds for $2k trailing / $3k target). |
| Losing-streak pause | None; the posterior update and change-point alarm handle it. |

## 2. Current architecture (what the spec calls "the app")

| Layer | Where it lives today |
|---|---|
| Data ingestion | Sierra `.scid` tick to 1-min `price_bars_YYYY_MM` partitions (`server/services/priceBarService.js`); NQ from 2022-12-14, ES from 2023-02-23 (`price_bars_es`). Contract calendar `price_bars_contract_calendar`; research stitches `scripts/lib/nqRollStitch.mjs` / `nq_roll_stitch.py`. |
| Signal generation | Mostly inside the `/api/acd/setup-detection` route (`server/routes/acd.js`, polled every 15 s), plus standalone detectors and Python sidecars (AMT tell, vacuum, ODTE ORB, grind-up shadow). |
| Execution | Sierra DTC (`server/services/sierraChart/`): kill switch, order eligibility, sweep, reconciliation, protection; test harness `scripts/test_order_path_harness.mjs`. |
| Risk checks | Trade-prevention gates (one family, `docs/TRADE_PREVENTION_REGISTER.md`), DLL, Sim1 switch gate, prop pass race. |
| Logging | `active_setups`, `order_placements(_updates)`, `performance_audit`, `research_looks`, `RESEARCH_CLAIM`, `docs/MODEL_CHANGELOG.md`. |

## 3. Existing setups and where their parameters came from

- 233 `setup_type`s fired ACTIVE/SHADOW in the 30 days to 2026-11-30 (level fades, VWAP family, AMT tell, vacuum, POC rotation, failed auction, bracket breakout, ODTE ORB, grind-up).
- Stops/targets come from `update_optimal_stops.mjs` (OPTIMAL_STOP) and suppression from `backtest_setup_status.mjs` (SETUP_STATUS). Both are calibrated on 2023-2026 data, mostly synthetic BACKFILL rows (hr-006).
- So every current parameter was chosen on the SEEN window. Under the spec they are hypotheses with no head start (§11).

## 4. Spec vs what exists

| Spec item | Status | Existing piece / gap |
|---|---|---|
| 10-year bar store (NQ, ES, VX) | **Missing** | Download running; no store before 2022-12 for NQ |
| Roll stitching, back-adjusted signals, raw $ P&L | Partial | `nq_roll_stitch.py` (stitch + bad-bar dates); back-adjustment not built |
| DST-safe timezone + unit test | Partial | Conventions exist (cv-073/074/116); no DST test for the new store |
| Holiday / early-close calendar back to 2016 | **Missing** | `marketCalendar.js` covers 2024-2026 only |
| Event calendar (CPI, NFP, FOMC) back to 2016 | **Missing** | `event_calendar` covers 2023-2026; `event_window_profile` measures blackout windows |
| Cost model | Have | fire_sim bands: REALISTIC (15 s, 1 tick), STRESS (90 s, 3-4 ticks); $1/side MNQ |
| Event-driven replay, same code as live | **Missing for this model** | Golden replay only re-runs recorded passes; old BACKFILL rows came from separate rewritten scripts |
| Triple-barrier labels | Partial | JS `mlExtendedLabelWalker.js`; need a Python version on the new store |
| Random-entry baseline | Partial | Placebo practice exists (cv-029); no shared module |
| Look ledger, sealed hold-out, claims | Have | `look_ledger.mjs` (`spendSealedLook`), `recordClaim()` |
| Day-blocked CIs, Holm, rigor checks | Have | `rigorDiagnostics.js`, `dayBlockedBootstrapCI()` |
| Benjamini-Hochberg FDR | **Missing** | |
| Romano-Wolf stepdown / Hansen SPA | **Missing** | |
| PBO via CSCV, deflated Sharpe | **Missing** | |
| Hierarchical Beta-Binomial buckets, time decay, P(edge>0) gate | **Missing** | Closest relatives: fire_sim shrinkage leaderboard, `adaptive_switch.py` |
| Thompson re-enable, CUSUM change-point | Partial | CUSUM mentioned once; Bayes switching in fire_sim |
| Loss-label classifier (5 labels) | **Missing** | |
| Live vs backtest daily reconciliation | Partial | `attest_live_day.py` (live attestation) |
| Circuit breakers, kill switch | Have | Kill switch, DLL; daily stop to be derived via pass race |
| Config file with every threshold | **Missing** | |
| Daily summary + CHANGELOG | Partial | `MODEL_CHANGELOG.md`; no model-specific daily summary |

## 5. Risks found

1. **Same-code requirement.** Today's detectors live inside an Express route that reads tables starting in 2023, so they can't run on 2016 bars. **Plan:** the new model gets its own pure signal library, used unchanged for backtest, shadow and (later) live. Existing setups enter it as rewritten triggers. Each rewrite must pass a parity test against the real live rows from 2023-2026 (hr-022, cv-031), with mismatches fixed or reported per setup.
2. **Price scale.** NQ was ~4,000-16,000 in the discovery years vs ~27,000 now. Every threshold is in ATR/ADR units or rolling percentiles (hr-003).
3. **Volume quality.** Some mid-2025 RTH volume is ~2.7x inflated (hr-070), and the older history comes from Sierra's own download. Volume features get a per-contract consistency check before use.
4. **VIX history.** VX futures are downloading (back to ~2016-2017). VIX1D started in 2023, so the 1-day VIX signal can't be tested on discovery years; VX front-month is the stand-in, checked against VIX1D on the overlap.
5. **Memory.** One NQ contract `.scid` is ~350 MB; ingest streams in chunks (hr-028), never whole-file.
6. **Gate family.** When the model reaches Sim1, its take/skip decision is a trade-prevention gate and is judged on the combined B0 replay (hr-073).
7. **Strict bar.** t ≥ 3 + FDR + Romano-Wolf + PBO < 0.20 + forward hold-out will reject most ideas. A short survivor list is an answer, not a failure. Ideas that miss are parked with a next step, not retired (co-025).
8. **Calendars.** FOMC/CPI/NFP and CME holiday dates for 2016-2022 must come from official sources (Fed, BLS, CME), fetched, not typed from memory (hr-027).

## 6. Build plan (file level, stops at every 🛑)

**Step 0: register and get a critique (before code).** Register row + prereg stub (co-023). Opus xhigh design critique of the spec + this plan (hr-031). Fix real findings. `MODEL_CHANGELOG.md` entry.

**Phase 1a: data.**
- `scripts/stat_model/ingest_scid.py`: stream each `.scid` to 1-min parquet per contract (OHLC, volume, bid/ask volume, trade count), chunked.
- `scripts/stat_model/stitch.py`: reuse `nq_roll_stitch.py`; back-adjusted series for signals, raw series for $.
- `scripts/stat_model/calendars.py`: extend holidays/early closes and CPI/NFP/FOMC to 2016 from fetched official lists.
- Tests: DST alignment (9:30 ET across every DST switch), and an overlap check of the new store vs `price_bars_primary` 2022-12 to now (by tick range, not DB volume, hr-070).

**Phase 1b: engine.**
- `config/stat_model.yaml`: every threshold in the spec, no magic numbers in code.
- `scripts/stat_model/events.py`: pure trigger library (spec §4.2 hypotheses + existing setups + the user's reads), each a frozen formula.
- `scripts/stat_model/barrier.py`: triple-barrier outcomes using the fire_sim fill bands, news blackout enforced.
- `scripts/stat_model/stats.py`: random-entry baseline, permutation p, BH-FDR, Romano-Wolf, SPA, PBO/CSCV, deflated Sharpe, day-blocked CIs. Each method cites its paper in the docstring (spec §11).
- Unit tests for each statistic against known textbook cases.

**Phase 2: discovery 🛑.** Hypothesis log frozen before any run (`docs/STAT_MODEL_HYPOTHESIS_LOG.md`), a look logged per run, RTH and Globex separately, walk-forward on 2016-2022, then the SEEN check on 2023-2026. Deliverable: edge report for every hypothesis, pass or fail, with the total variant count.

**Phase 3 (optional) 🛑.** Meta-label filter, only if Phase 2 accepts edges.

**Phases 4-5.** `bayes_buckets.py` (hierarchy, time decay, P(edge>0) gate), `loss_labels.py`, then a date-ordered replay of 2023-2026 through the full stack, adaptive vs static, journaled as `source=replay`. Live shadow: a sidecar writing its own table (no orders, nothing in `active_setups`).

**Phases 6-7 🛑.** Circuit breakers (pass-race daily stop, news rule, kill switch), then forward paper period = blind hold-out, judged against B0. Sim1 orders only on the user's go.

## 7. Pending on the user

- Approve §6 (or change it). After approval: Step 0, then Phase 1a once the NQ/ES download finishes.

## 8. Revision 1 after the Opus xhigh critique (2026-11-30)

Critique: `scratch/stat_model/opus_critique_stat_model_20261130.md`. Claims checked by Claude before adopting (hr-034): VXK21 is 1-minute bars (confirmed: 66,509 of 66,509 records); a few 2017-2018 NQ days use an old single-trade format (confirmed, o = h = l = c, now handled); daily VIX / VXN / VIX9D / VVIX cover 2016+ in `scratch/iv/` (confirmed; VIX1D from 2022-05); NQ bars of 2025-05-29..08-20 were repaired in the DB (KNOWN_ISSUES #8), so the SEEN window is rebuilt from `.scid`, not the DB. The ingest still matches `price_bars_primary` exactly on NQZ24 (90,605 bars) after the fix.

**Adopted (must fix before engine code):**
1. **Acceptance bar, restructured.** One frozen primary variant per hypothesis (parameter neighbours are robustness checks, not candidates), so every discovery day is out-of-sample for it. Testing is hierarchical: Benjamini-Hochberg (q 0.10) across hypotheses, then Romano-Wolf within a selected hypothesis, both on DAILY net R with a stationary block bootstrap (trades on one day are not independent). t >= 3 stays as the headline bar. PBO, deflated Sharpe, profit factor and the OOS/IS ratio become report-only (PBO punishes exactly the smooth neighbourhoods the ±20% robustness rule rewards). Each statistic names its sample.
2. **Costs in today's terms.** Outcomes labelled in gross R; today's MNQ cost (1 pt round trip + slippage band) applied in R at deployment scale; tolerances in ADR units; the pass race in today's dollars. Otherwise 2016 (NQ ~5,000) is charged ~10x today's cost per R.
3. **Fill timing.** Decision time = bar CLOSE (ts + 60 s, cv-118) + latency; LIVE and STRESS bands from `fire_sim`, reused, not copied; stops beyond a gap fill at the market (cv-030); a test pins the bar-close rule.
4. **No back-adjustment.** Each contract file already holds its own months of history: signals use the raw contract, with a causal roll rule (switch on the prior day's volume leader). The SEEN 2023-26 window is rebuilt from `.scid`.
5. **Baselines.** Random-time entries with the SAME direction mix, plus a direction placebo (cv-029), so long ideas get no credit for the 2016-21 bull drift.
6. **Scope: two challenger arms, B0 families only.** Arm 1 = the model's take / skip gate over B0's own candidate pool (same candidates as every other model, user rule 11-25). Arm 2 = the full model with its own setup library. Only B0's setup families are ported (not all 233 types); parity is checked on pre-gate triggers (skipped fires write no `active_setups` row, so post-gate parity is biased).
7. **Forward hold-out starts early.** Sealed forward logging starts as soon as the trigger library is frozen, so blind days accrue during discovery; the forward decision rule is written down before it starts; a co-024 deviation note records that this user-requested build is outside the 8-per-quarter candidate queue.

**Adopted, later (before Phase 4):** empirical-Bayes posterior on net R (normal-normal) replacing the win-rate-only Beta model, with k / half-life / gate threshold derived, a leave-one-out parent and cluster siblings collapsed; "Thompson" step dropped (shadow outcomes are free); one change-point alarm with a calibrated false-alarm rate; loss labels applied symmetrically to every trade; hr-073 register entries; Appendix B citation fixes.

**First quick result (new, cheap):** run B0's current roster with its frozen parameters on 2016-2022 as a backward out-of-sample test. It answers "would today's model have worked back then?" before any new discovery.

**Power, stated up front:** at t >= 3 and about one fire a day over ~1,500 discovery days, the smallest edge reliably detectable is roughly 0.13 R per trade (~$12 per MNQ trade at today's volatility). Smaller real edges will read as "not shown", which is a parked lead, not a dead idea (co-025).

## 9. Revision 2 after the Opus final review (2026-11-30): verdict was NOT READY, fixes below

Review: `scratch/stat_model/opus_review2_stat_model_20261130.md`. Claims checked by Claude: the fill model (`scripts/msm/fills.py`) fills on tick prints and its `live_band(delay_s)` delay is measured from `fired_at` (the bar START): both confirmed.

1. **Blocker, tick store for 2016-2022.** Fills are simulated on ticks, never on bars (a bar-level fill model is a second fill model; cv-126 saw +$47 from bars vs -$5 from ticks on the same trades). Build the 2016-2022 per-session NQ / ES tick store by extending `scripts/msm/tick_store.py` with a contract map from the causal roll rule (item 5), not a new reader. The 1-minute bars stay for features and signals.
2. **Gates, restated (replaces spec 4.4 for primaries).** Pass = Benjamini-Hochberg (q 0.10) across hypothesis families, then Romano-Wolf within a selected family at the Benjamini-Bogomolov level q·R/m; AND out-of-sample mean > 0; AND beats the same-direction random-time baseline (direction paired trade by trade; the null is that baseline, not zero, so bull drift earns nothing); AND beats the direction placebo; AND no single calendar year carries more than half the P&L. t-stat, PBO, deflated Sharpe, profit factor, OOS/IS ratio and the 100 / 30 trade counts are REPORTED, not gates. Each family's members are pre-registered now: primary × session (RTH / Globex) × side (long / short). Catalyst ideas with few events (FOMC ~50) are inputs to gates and features, not standalone setups.
3. **Bootstrap.** Stationary block bootstrap on daily net R, block length pre-registered in a 3-10 day range (sensitivity reported), each series centred under the null.
4. **Costs.** Today's cost applied in R (primary), plus two report lines: historical-cost sensitivity and results split by era (tick / ADR regime).
5. **Roll rule.** Front month = prior full session's (18:00-17:00 ET) volume leader, latched so it never switches back. 20-60-day lookback features come from the stitched front-month series, never thin back-month prints. Roll day ±1 excluded from B0 parity.
6. **Latency.** Measured from bar CLOSE, not bar start (adding `live_band`'s fired_at delay to bar close would put entries ~150 s late). Until the model's own sidecar latency is measured, use STRESS. The bar-close pinning test also covers cv-126 (a market entry needs (-1e9, 1e9)).
7. **SEEN ends at the trigger freeze.** The SEEN window is 2022-12-14 to the trigger-freeze date; a code guard refuses later dates; the sealed forward window (`spendSealedLook`) starts the day after. The forward decision rule states its power and is non-inferiority vs B0.
8. **Arm 1 is a strict subset.** The take / skip gate runs on the B0 candidates whose families are ported; unported types keep B0's own rule and are reported separately.
9. **B0 backward run (2016-2022), written before it runs:** static roster, no SETUP_STATUS replay; stops / targets converted from points to ADR units by a stated rule; components without pre-2023 data (order book depth, MSM, VIX1D) excluded by name; B0's frozen parameters declared the primary for the overlapping families (OR, IB, PD, VWAP) BEFORE the run; a look logged first.

Order now: download done -> causal roll + 2016-22 tick store + bars -> hypothesis log (families, primaries, gates, block range) frozen -> B0 backward run -> `events.py` / `stats.py` -> `barrier.py` on the tick store -> discovery.
