# Research Lab: a self-serve research dashboard (DESIGN v2, 2026-12-04, after Neon's critique J216)

The user (12-04): a dashboard where they can "play with all these dials and levers" themselves, see how each factor the models use improves or
does not improve results, with "every ticker, every data point, going back to 2010, all the different instruments ... all the models and
ideas we're testing, everything we've built", each "implemented in the way in which we anticipated strengths to be", and a library of all the
tests they have asked for. Process: scope (v1, commit e45b9177) -> Neon critique (J216, user "Yes neon", a per-request exception to the Gemini
pause; report `scratch/hydrogen_queue_reports/J216.md`) -> this v2 -> build.

## v2 changes (what the critique changed and why)
Claude re-checked Neon's factual claims before accepting them (hr-034). All held: the register is out of order (rows 158-225 sit after 281);
`compute_blind_mask` covers only ODTE_ORB and SIM_FORWARD_TEST types; vault dates are per root (`panel.py` VAULT_BEFORE, RTY starts 2017);
swap is nearly full (3.96 of 4 GB); `ResearchBoardSection`, `ResearchLedgerView`, `BacktestView`, `ScenarioTesterView` exist; row 241 (size
forecast as a fire filter) is a powered null; rows 4 / 170 / 171 (volatility-scaled stops / targets) are closed nulls.
1. **Centre of gravity flipped (C1).** The Lab opens on "What is alive + Test Library + today's model readings", not the Strategy Builder.
   With small true effects, a free mix of ~150 mostly-null setups x dozens of factors x exit dials mostly finds noise.
2. **Interactive exit re-simulation is cut (C1, N1).** Exits are the weakest record in the program (rows 4, 12, 30, 114, 170, 171, 198,
   207, 208, 224); exit ideas stay pre-registered offline `fire_sim` tests.
3. **Strategy Builder is bounded (C1).** Selection over stored outcomes only, always against a named baseline (B0 for setups; random timing /
   always-long for market rules, hr-041), split PROP vs PERSONAL, with a "$100/day reality check".
4. **Trial counting is cumulative and persistent, not per session (C2).** Seeded from `validate.trial_count(group)` (the 837+ ledger looks),
   plus every Lab run; picking 1 of K setups or a non-prespecified bucket charges K; Lab runs roll up daily into `research_looks`.
5. **Three-tier display (C2).** Hard-masked / greyed / full colour, and a plain five-state verdict chip (section 5).
6. **Windows fixed (C3).** Per-root vault; SEALED physically absent from the store; one fail-closed blind registry applied at build time;
   recent-only domains (setups, depth, breadth) explorable on 2026-06-15+; the vault locks model overlays as well as statistics.
7. **Evidence roles corrected (C4).** Section 4 rewritten with four honest tiers; missing components added.
8. **No Python daemon for the first release (I1).** The Test Library is a nightly JSON served by Express; the DuckDB service arrives later as a
   memory-capped, separately supervised sidecar.
9. **Catalog numbers only from structured sources (I2).** Register prose is narrative, never scraped into KPI tiles (hr-019 / hr-037).
10. **Repo-rule checklist added (I3)**, result card simplified (I4), phases re-ordered (N1), model view tied to today's readings (N2).
**Deviations (hr-035):** (a) Neon proposed folding / retiring `ResearchBoardSection`, `ResearchLedgerView`, `BacktestView`, `ScenarioTesterView`.
Retiring existing views is the user's call: v2 leaves them in place and links to them; the question is listed in section 7. (b) Neon allowed
raw vault OHLCV in the Data Browser. Kept, with the note that price itself is the outcome: the vault chart shows price only, never a model,
factor or setup overlay, until a topic's vault is spent.

## 0. Goals and non-goals
**Goals.** (1) The user can answer most "what is alive / what did we find / does this factor matter" questions without Claude. (2) Every
data set, model, factor and test is reachable from one place. (3) Each component is offered only in the ROLE its evidence supports
(section 4). (4) It is hard to fool yourself: the protocol's guardrails are built in (section 5).
**Non-goals.** No live orders, no Sim1 changes, no edits to any live gate (hr-073). No new top-level tab (cv-110). No interactive exit
re-simulation. Not a replacement for pre-registered tests: the Lab explores and drafts; the protocol confirms.

## 1. Inventory (as of 12-04)
| Area | What exists | Span | Where |
|---|---|---|---|
| Futures minutes | NQ, ES, ZN, 6E, RTY (stitched); VX (hourly / daily only) | vault start per root (RTY 2017) .. today | `scratch/quant/roll` (441 MB), panel `scratch/quant/panel` (37 MB) |
| Ticks | NQ, ES (aggressor side) | 2016-09 .. today | `scratch/stat_model/ticks`, `scratch/msm/ticks` (never loaded by the Lab) |
| Order book | NQ `.depth`, VX | 2026-06 .. today | Sierra MarketDepthData |
| Implied vol | VIX, VIX1D, VIX9D, VVIX, VXN daily | 1990 / 2009 .. today | `scratch/iv` |
| Breadth | TICK-NQ, NISS-NQ, ABVDIFF-NQ, UDVR-NQ | recent | Sierra scid |
| Positioning | CFTC TFF (ES, NQ, VX) | 2009 .. today | `cot_tff_*` |
| Setups | ~150 types, `active_setups` (ACTIVE / SHADOW / BACKFILL), simulated fires | 2023 .. today | DB, `scratch/fire_sim/fire_sim_outcomes.parquet` (1.8 MB) |
| Models | B0 + tournament B1-B7; stat v2 / v3; T5A; daily lean; MSM; Brk | various | `scripts/stat_model`, `scripts/fire_sim`, `scripts/msm` |
| Research record | 281 register rows, ~1,620 claims, 837+ looks, preregs | 2026-08 .. today | register, `performance_audit` RESEARCH_CLAIM, `research_looks` |
| Forward tests | ~15 streams, several BLIND | 2026-11 .. | `public/forward_shadow_counts.json`, tournament.json, unified_account.json |
| Existing research UI | ResearchBoardSection, ParkedResearchSection, ResearchLedgerView (`/api/research/ledger`), BacktestView, ScenarioTesterView | | `src/components/dashboard`, `src/views` |

## 2. Where it lives and how it is built
- **Placement:** a "Research Lab" view inside Health & Execution (cv-110), app first; phone: the hub + Test Library cards (read-only).
- **Catalog (P1, no daemon):** nightly `scripts/lab/build_catalog.mjs` writes `public/lab_catalog.json`: register rows (sorted by numeric id +
  suffix, prose kept as narrative with the register's mtime), joined to their claims (RESEARCH_CLAIM rows), looks, preregs and result
  JSONs; forward-stream status from `forward_shadow_counts.json` / tournament.json through the blind registry. Served by Express with
  `cacheGet` / `cacheSet` (cv-044); React calls `${API_URL}/lab/...` (cv-043); phone paths in the tunnel allowlist (hr-058).
- **Blind registry (P1):** one fail-closed module (`scripts/lib/blindRegistry.mjs` + a Python twin reading the same JSON) that unions
  `compute_blind_mask`, tournament `slot_blind_info`, unified_account.json `blindTypes` (cv-129) and the non-setup blind streams (MSM H60, U1,
  grind-up, trade-flow cue, overnight lock forward, regime / HTF forward, Swing10 A7). Unknown stream = blind.
- **Lab store (P2):** nightly parquet tables at 1d / 4h / 1h market grain plus event grain for setup fires; SEALED rows are never written;
  blind rows keep counts, timestamps and causal tags but their outcome columns are written as null. Built root-by-year in chunks (hr-028).
- **Query service (P2):** `lab-query` sidecar on 127.0.0.1:3009, stdlib `ThreadingHTTPServer` + DuckDB (`memory_limit 512MB`, 2 threads),
  systemd user unit with `MemoryMax=1500M`, `MemoryHigh=1200M`, `Nice=10`; independent of `server-lifecycle.sh` (dw-001). Express proxies
  `/api/lab/q/*`, returns 503 with a visible banner when it is down or free memory is under ~1.5 GB (cv-103 / cv-136); one heavy job at a
  time, request coalescing (cv-046), cache keyed by (store build id, query hash). Every statistic from `validate.py`; Lucid odds from
  `risk_of_ruin_2k.py` for setup books and `evaluate.py` prop_race for market rules (two engines, labelled).
- **Postgres** holds only small audit tables (`lab_trials`, confirm runs) and the existing `research_looks`.

## 3. The pages (in build order)
**3a. Hub: What is alive + today's readings.** Three strips: (1) ALIVE: things that showed something and are being checked forward, each
with count toward its read and read date (BLIND = counts only); (2) TODAY: each live model's current reading (daily lean, T5A 2-hour size,
VIX1D/VIX day size, Brk break chance) with the top inputs behind it and a link to its history; (3) RECENT RESULTS: the latest verdicts.

**3b. Test Library** (all 281+ tests). One card per register row: the question, the plain answer (register narrative), status chip
(CONFIRMED / FORWARD / BLIND / LEANING / PARKED / NOT SHOWN / RETIRED, co-025), structured numbers only where a claim or result JSON exists
(else "narrative record only"), links to prereg, claim, look. Search and filters: topic, status, date, instrument.

**3c. Data Browser.** Any root at 1h / 4h / 1d from its vault start, with VIX family, COT, breadth. EXPLORE and recent windows: factor and
model overlays. VAULT: price / IV / COT only, no overlays, unless the topic's vault is spent (daily lean: "VAULT SPENT, look 837"). SEALED
shown as a hatched gap. First new factor: 4-hour value-area / POC migration (offline nightly from stitched minutes, `computeProfile`
semantics, hr-021; VX excluded: no stitched minutes).

**3d. Factor Explorer.** Pick a factor (or two) and a target (next 2 h / next day move, or a setup family's fires on the LIVE band, cv-121),
session (RTH / Globex, always shown side by side, hr-002), within the allowed window. Rolling past-only buckets (hr-003). Result card per
section 5.5; always-on random-timing placebo; by-year chart.

**3e. Strategy Builder (bounded).** Compose from section 4 components in their allowed roles; selection over stored outcomes only; always
shown against its baseline; PROP (Lucid intraday, flat 16:59, MNQ / MES / M2K, fees from `contract_specs.json`, hr-005) or PERSONAL; the
"$100/day reality check" ($/day at 1 contract vs the target, and the smallest edge this sample can detect).

## 4. Components and the roles their evidence supports
| Component | Evidence | Offered as |
|---|---|---|
| B0 live book + trade-prevention gates | the live system | BASELINE for every setup rule (mandatory, hr-073) |
| T5A 2-hour size, VIX1D / VIX, VX rising | size confirmed (rows 163, 233, 267); as a fire filter NOT SHOWN (row 241); vol-scaled stops / targets NOT SHOWN (rows 4, 170, 171) | CONTEXT / DISPLAY; drawdown cap (skip or MES instead of MNQ on extreme days, EV not shown); filter = NOT SHOWN chip; stop sizing = UNTESTED |
| Daily lean (rows 238 / 279) | direction IC confirmed on never-scored 2013-19; money unproven (one-position form lost at 2014-19 ranges) | DIRECTION (IC confirmed, money unproven); FILTER = tournament B6 forward from 12-07, UNCONFIRMED |
| Stat model v2 / v3 Globex | skill vs random, ~break-even after cost; row 278 WEAK | INSPECTION ONLY (closed WEAK) |
| Brk (row 249) | next-2-hour break-of-H/L probability shown on history | DISPLAY (2-hour break chance); as a filter UNTESTED |
| Swing10 tight wall (rows 117-119) | confound-controlled filter; forward BLIND | FORWARD / BLIND (counts only until day 40); tournament B7 |
| ODTE ORB expansion-only (row 211) | sealed pass; Sim1 BLIND | FORWARD / BLIND |
| Grind-up (rows 221 / 225 / 247) | explore + sealed positive, 10-year not confirmed | FORWARD / BLIND |
| Overnight order flow + profit lock (rows 5 / 197 / 207 / 213) | forward tracker | FORWARD |
| Open-noise-band breakout (row 139) | forward tracker | FORWARD |
| Volatility clock exit (row 198) | queued forward | FORWARD (exit; not a Lab dial) |
| Trade-flow cue (row 223), MSM H60 | single-window hints | FORWARD / BLIND |
| Setups by family (level fades, ODTE ORB, order flow, AMT tell, grind-up) | mostly NOT SHOWN | DIRECTION source by FAMILY; a single type charges the family size to the trial count |
| Regime switch reversed (row 277) | weak null | EXPLORE ONLY, NOT SHOWN chip |
| 4-hour VA / POC migration | not built | UNTESTED, EXPLORE ONLY |
Tiers: CONFIRMED CONTEXT / DISPLAY; CONFIRMED DIRECTION (MONEY UNPROVEN); FORWARD / BLIND (COUNTS ONLY); UNTESTED / NOT SHOWN (EXPLORE ONLY).

## 5. Guardrails
1. **Windows (per root, `panel.py` VAULT_BEFORE).**
   - SEALED 2025-05-17 .. 2026-06-14: never written to the Lab store (no query can reach it); shown as a hatched gap.
   - EXPLORE-PRICE: VAULT_BEFORE[root] .. 2025-05-16: free for multi-year price / panel / IV / COT / model studies.
   - EXPLORE-RECENT: 2026-06-15 .. yesterday, blind-masked: free only for recent-only domains (setups, depth, breadth), with the
     2026-10-11/12 confound divider (hr-061) and a note that this window is already spent as explore data for setups. For multi-year price
     rules this window is CONFIRM only (warn if the topic touched `post_sealed_2026_06_11`).
   - VAULT: 2010 .. VAULT_BEFORE[root]: price / IV / COT charts only, no overlays, no statistics. Two ways in: a one-shot CONFIRM through
     `spendSealedLook()` (DB-enforced once per family), or a user switch "spend the vault for topic X" that writes a permanent look and says
     topic X has no untouched history left. Spent topics show their look (daily lean: look 837).
2. **Cumulative trial counter.** Seeded from `validate.trial_count(group)` per domain group, plus every Lab run (`lab_trials`: time, config
   hash, window, domain); correlated trials discounted with `validate.effective_trials`. Choosing 1 of K setups or a bucket that was not
   pre-chosen charges K. Lab runs roll up daily into `research_looks` (`research_lab_<domain>`) and their groups are added to
   `domain_groups.json`, so Claude's later preregs count them (hr-023).
3. **Always-on placebo, and excess over it is the headline.** Every result shows the same rule on random timing (rotation placebo,
   min_shift=1); a long-tilted rule's placebo is also positive, so the card's main number is the edge OVER random timing, not raw $.
4. **Three display tiers.**
   - Hidden numbers: SEALED, BLIND, fewer than 10 trades or 5 distinct days ("too few trades to score: N = 7").
   - Greyed with the reason: 10-19 trades (hr-008), under 15 days, top-5 days over 50% of the total, or halves disagreeing in sign. CONFIRM
     and Send-to-Claude disabled.
   - Full colour: N >= 20, >= 15 days, both halves positive, beats random timing (p <= 0.10) after the cumulative adjustment.
5. **Result card (plain first).**
   - Verdict chip: CONFIRMED / WORTH TESTING / COULD BE LUCK / NO EDGE / TOO FEW TRADES, and one sentence ("after 63 tries on this data,
     random timing looks this good 29% of the time: likely luck"). Window pill (EXPLORE 2016-2025, SEALED excluded, LIVE band).
   - Four tiles: net edge per trade after Lucid costs (sum / N, hr-062); edge over random timing; consistency + sample (years positive, N,
     days, top-5-day share); RTH vs Globex. Strategy Builder PROP mode adds a fifth: Lucid pass odds vs the random baseline, worst intraday
     drawdown.
   - Two charts: by-year bars with that year's random-timing marker; buckets (Factor Explorer) or equity + drawdown (Strategy Builder).
   - Closed drawer: day-block CI, bootstrap p, placebo p, deflated Sharpe, Holm p, MDE, trial breakdown, config hash, engine name; CONFIRM and
     Send-to-Claude buttons.
6. **CONFIRM.** Freezes the config (hash), writes a prereg stub, logs ONE look (hr-023) via `spendSealedLook` for the vault / recent window,
   runs once, stores the result. A near-identical config (same components, or a swap between correlated components such as T5A and VIX1D /
   VIX) is refused.
7. **Repo invariants checklist.** BACKFILL filtered and cluster primaries only (hr-006 / 007); setup fires on the LIVE band (cv-121); the
   2026-07-09..09-16 16:00-18:00 flood rows dropped (cv-051); no `price_bars_primary` volume (hr-070); costs from `contract_specs.json` /
   `instruments.js`, Sim1 $2 RT and Lucid micro $1 RT labelled (hr-005); sum / N per trade, day-block only for the CI (hr-062); minute bars
   stamped at start, factors causal (cv-118); simulated $ labelled as simulated, real P&L only via CumPL (hr-004); no hand-typed numbers
   (hr-019); phone fetches `cache: 'no-store'`, no persisted hiding filters, tunnel allowlist (cv-048 / 049, hr-058); views stay mounted
   and polling is visibility-gated (cv-047).
8. **Promotion path.** Send-to-Claude packages a config into a prereg draft; anything live still needs the protocol and the user's go; a Lab
   config becomes a tournament challenger only through a queue amendment.

## 6. Phases
| Phase | Delivers | Rough size |
|---|---|---|
| P1 | Catalog builder + blind registry + Hub (alive, today's readings, recent results) + Test Library, app + phone; no daemon | 1.5-2 sessions |
| P2 | Lab store (1d / 4h / 1h + setup fire events; SEALED absent, BLIND nulled) + `lab-query` sidecar + `lab_trials` + look rollup + Send-to-Claude | 2 sessions |
| P3 | Data Browser (all roots from their vault start; vault rules) + 4-hour VA / POC migration factor | 1.5 sessions |
| P4 | Factor Explorer (result card, three tiers, placebo, cumulative adjustment, model view tied to today's readings) | 2 sessions |
| P5 | Strategy Builder (selection only, baseline, PROP / PERSONAL, reality check) + one-shot CONFIRM + vault switch | 2 sessions |
| cut | Interactive exit re-simulation | |
Each phase: lint + build + measured load time (hr-049 / 051), tunnel allowlist for phone paths (hr-058), ARCHITECTURE.md rows.

## 7. Open questions for the user
1. Placement and the old views: keep the Lab under Health & Execution and leave BacktestView / ScenarioTesterView / ResearchLedgerView as
   they are (v2 default), or retire the duplicates once the Lab covers them?
2. Memory: swap is nearly full (3.96 of 4 GB) before the Lab exists. The P2 sidecar is capped at 1.5 GB, but a look at what is using memory
   is worth doing first.

## 8. Build log
- **P1 done 2026-12-04** (commits 1d814002, b1638ef4): catalog + blind registry + hub + Test Library, app and phone; live after the 11:57 restart.
- **P2 done 2026-12-04**: store (`scratch/lab/store`, 17 MB, 6 s nightly build; sealed-dated rows 0 in every table, 312 blind fires with every
  outcome NULL, checked independently), `lab-query` sidecar (selftest 10/10, 17 MB resident), Express proxy (cache, coalescing, low-memory
  503), `lab_trials` + `trials.py` + nightly rollup (grouping checked on a rolled-back transaction: 3 configs / one picked of 5 -> 7 tests,
  today's runs excluded), Send to Claude (app + phone). No outcome statistic is served yet (P4 adds them, each logged as a trial first).
- ~~Owed before P4: the setups_recent trial seed~~ Resolved 2026-12-04: `scripts/lab/recent_window_families.py` (nightly, append-only)
  keeps two Lab-only groups in `domain_groups.json`: `setups_recent_2026_06_15` (217 families whose looks read 2026-06-15+ data: dated
  windows, FORWARD looks, fire_sim / tournament replay text) and `lab_market_explore_pre_sealed` (263 families: every EXPLORE look on
  pre-sealed history + the 10-year group). Seeds: setups_recent 2,163 tests (was 1), market_explore 2,103 (was 130). The groups registered
  preregs use (nq_es_10y_2016_2025 = 130, post_sealed_2026_06_11 = 1, ...) are untouched, so no recorded result's count moves.
  `trial_count` sums ALL looks of a matched family (also its other windows): deliberately conservative.
- ~~Owed before P4: blind TAGS~~ Resolved 2026-12-04: the Factor Explorer offers only `scripts/lab/factors.json` (13 factors); each must
  declare `blindStream` (null or a registry key). `scripts/lab/factor_guard.py` (selftest 8/8) refuses the registry on a missing key, an
  unknown stream without `readDone`, or an unreadable blind registry; a blind factor is masked from its stream's start (daily lean
  2026-12-02, Swing10 tag 2026-11-16 = first is_forward tag, early direction 2026-11-16, tell bar speed 2026-11-27). `build_store.py` runs
  the guard first and records each factor's mask date in the manifest.
- ~~Note: the panel is rebuilt by hand~~ Resolved 2026-12-04 (P3): `scripts/lab/refresh_prices.sh` runs nightly before the store build.
- **P3 done 2026-12-04**: Data Browser (Lab -> Data Browser tab): NQ / ES / RTY / ZN / 6E / VX, daily / 4-hour / hourly, presets + an
  "ending" date; canvas chart with the vault years tinted (price, VIX, COT only), the sealed year and any >20-day hole drawn as a labelled
  hatched block (min 2.5% of the width, also when the range starts inside it), lower pane VIX / VIX1D / VIX9D / VVIX / VXN or COT net % OI
  (dealer / asset managers / leveraged funds, at publication + 7 d; NQ / ES / VX). 4-hour value area + POC (NQ / ES, EXPLORE + RECENT only):
  `scripts/lab/build_va4h.py` feeds the stitched minutes (sealed minutes dropped) to the app's own `computeProfile` through
  `scripts/lab/va_profile_worker.mjs` (hr-021 / hr-022); blocks = the same ET clock blocks as bars_4h; migration vs the prior block
  (HIGHER / LOWER / INSIDE / OUTSIDE / OVERLAP_UP / OVERLAP_DOWN / UNCHANGED) and acceptance of the close (ABOVE / BELOW / INSIDE prior
  value); blank across a >4-day gap; `known_at` = block end + 1 min. Parity: `build_va4h.py --check-rth 25` vs `developing_value_log`,
  median |gap| 0.0 for POC / VAH / VAL. 48,169 blocks, ~30 s, 1.4 GB peak. Sidecar `/va` + `/cot` (selftest 12/12). Nightly
  `refresh_prices.sh` (roll_full --keep-stitched -> panel --build -> build_va4h, each under guard.sh 1500 MB): 2 min, 2.2 GB peak. The VA
  overlay is display only: no outcome is joined to it until P4 counts it as a trial. `/api/lab/q/va` needs one server restart.
- **P4 part 1 done 2026-12-04: Factor Explorer, market domain** (Lab -> Factor Explorer, app). `scripts/lab/explore_engine.py` (decisions:
  RTH 10:00 -> 16:00 ET and Globex 18:00 -> 09:00 ET per trade date, NQ / ES, EXPLORE 2016-09-09..2025-05-16; move = store hourly `pts`
  (roll-safe), R = points / ADR20 past-only; Lucid micro fee + 1 tick a side; factors as-of their known time; numeric buckets = past-only
  thirds of the previous 250 sessions) + `explore_stats.py` (per session x bucket x direction: net R and $ per micro (sum / N), edge over
  1,000 circular-shift placebos (min_shift 1), placebo p, deflated Sharpe vs the domain's cumulative tries, day-block CI, halves, years,
  top-5 share; tiers HIDDEN / GREY / FULL; verdicts TOO FEW TRADES / NO EDGE / COULD BE LUCK / WORTH TESTING) + `explore_run.py` (logs the
  Lab trial FIRST, k = buckets x 2 directions x 2 sessions; identical configs count once). Sidecar `/factors`, `/explore` (one run at a
  time, cached per build; ~4-9 s, 536 MB resident). `test_explore.py` 12/12 (windows, clocks, no same-day VIX on RTH, past-only buckets,
  blind mask, planted edge found, long / short mirror, noise not passing). Daily lean: store table `lean_4h` (lean_series, hr-022; SEALED dropped, and
  nothing at or after the forward log's first block 2026-12-01 20:00 ET: a calendar-date cut would have leaked that evening block, caught
  and fixed the same session; test_explore 14/14 checks it). - **P4 part 2 done 2026-12-04: setups_recent domain.** Lab -> Factor Explorer -> Setup fires: rule = take only a family's fires (bet
  class or all) whose factor reading at the fire is in bucket B, judged against random subsets of the same fires (circular shift over
  the family's fire order, so the headline is the FILTER's value); fires = real ACTIVE / SHADOW cluster primaries filled on the LIVE band
  (cv-121), blind streams excluded; $ per MNQ net of Sim1's $2; halves = before / after 2026-10-12 (hr-061); by-month bars. Numeric
  factors are ranked against their OWN daily 10:00 ET readings over the prior 250 store days (cv-028: not against the last few hundred
  fires, which made VIX thirds mean 'vs last week'). k = buckets x 2 sessions. Swing10 / early direction / tell bar speed listed as
  disabled (blind). test_explore 19/19.
- **Swing10 join 2026-12-04:** store `swing10_tags` = swing10_fade_tags with is_forward false AND trade_date before the stream start
  (4,570 fires 07-21..11-13; forward tags never written); factor = tight wall in the opening hour / wide wall in the opening hour / outside
  it (B7's own split); its role chip says that window was its discovery data. Early direction and tell bar speed store forward logs only,
  so they stay listed-but-disabled until a history build exists. test_explore 21/21.
- **Phone 2026-12-04:** quick-check Health -> Lab -> Factor Explorer card (`lab-fx-box`): same engine, domain / root / family / factor,
  verdict rows with tap-to-open why + months / years + halves + luck check; tunnel allowlist `^/api/lab/q/factors$`, `^/api/lab/q/explore$`
  (needs a cloudflared restart). Fix found on the phone check: the top-5 share summed the best 5 TRADES (fires cluster in a day) and
  printed 23800% on a near-zero total; now per DAY, and over 100% reads 'more than the whole total'. test_explore 22/22. P4 left: the
  model view tied to today's readings (optional), then P5. `/api/lab/q/factors` + `/explore` need one server restart.
- **Swing10 closed again 2026-12-04 (before any run):** 'skip wide-wall opening-hour fades' IS tournament B7, which is blind in full
  (replay too) until its day-40 read; any Lab result on the Swing10 history would show B7's hidden replay. `explorerPending` set; the store
  join stays ready; test_explore asserts the refusal.
- **P5 done 2026-12-04: Strategy Builder + CONFIRM** (Lab -> Strategy Builder, app). `scripts/lab/strategy_run.py`: B0 + ONE factor rule
  (skip / take only, chosen buckets, all fires or one bet class), replayed through the tournament's own `simulate_book` (hr-022 / hr-073)
  from `scratch/lab/b0_context.pkl`, which the nightly tournament now writes (`run_tournament_from_frames(context_out=)`, blind-masked
  outcomes zeroed, asserted B0 never takes one; `prepare_frames()` extracted from `build()`, behaviour unchanged; `explicit_ids` skip
  model added; `scripts/lab/b0_context.py` rebuilds it read-only). Shown against B0 (all / replay / forward), the tournament's own
  challenger score, Lucid evaluations ($2k trailing / $3k target), 40 shifted-timing replays (verdict rests on these: B0 loses, so
  skipping almost anything beats B0), deflated Sharpe of the daily difference vs the domain's tries, halves before / after 10-12, and the
  $100-a-day reality check with the smallest detectable daily edge. ~55 s a run, 360 MB. PERSONAL shown disabled (not trading it, 12-03).
  **Deviation from 5.6:** CONFIRM (`POST /api/lab/confirm`, `ConfirmButton.jsx`, app explorer + builder, WORTH TESTING only) FREEZES the
  config into `scratch/lab/confirms/` + a HIGH OPEN_DECISION; it never spends held-back data from the page. Claude runs the one-shot
  (sealed year via spendSealedLook for market rules; a forward tournament challenger for setup rules) only after the user's go in a
  session. Near-identical configs refused (same factor, or one in the same correlated group: VIX family, 4-hour value pair). Deferred: the
  vault switch (same request path when needed), the phone Strategy Builder. Tests: test_strategy 7/7 (B0 parity, skip plumbing, blind
  zeroing, refusals before logging). Pre-existing: scripts/fire_sim/test_tournament.py fails 1 (expects 5 slots; B7 made 6) on HEAD too.
