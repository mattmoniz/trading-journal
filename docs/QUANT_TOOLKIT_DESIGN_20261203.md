# Quant toolkit plan: hunting hours-to-days edges across markets, the way a fund would (design, register row 261)

Status: PLAN 2026-12-03 for the user (asked: "add all of these in ... how to use them either for me personally or for the models
themselves ... write me a plan"). Each strategy family below gets its own frozen prereg before any look. Nothing here places an order;
anything live needs hr-031 + hr-073 + the user's go. Author: Claude (Gemini paused).

## 1. The short version
- The edge does not come from a library. Funds use mostly free tools. What they do differently is (a) test many markets and slower
  horizons, where costs stop mattering, and (b) refuse to fool themselves: every idea tried is counted, every result is discounted for it.
- We already own most of (b). It is scattered across three folders; step 1 joins it into one kit every test must use.
- What we lack is (a): a multi-market, hours-to-days research setup. That is steps 2-5.
- Your instinct fits the evidence: fewer, longer trades (a couple of hours to a couple of days) are where the documented, durable
  edges live, and where $3 of costs is noise instead of most of the profit.

## 2. What we already have (more than it looks)
| Fund tool | What it stops | Where it lives now |
|---|---|---|
| Purged + embargoed walk-forward splits (Lopez de Prado 2018) | Training on information from the test period | `scripts/msm/cv.py`, `scripts/stat_model/htf_direction.py` |
| Deflated Sharpe ratio (Bailey & Lopez de Prado 2014) | A good-looking result that is just the best of many tries | `scripts/stat_model/train.py` `deflated_sharpe()` |
| Probability of backtest overfitting, CSCV (Bailey et al. 2017) | Picking the best parameter set from a sweep | `train.py` `pbo_cscv()` |
| Stationary / block bootstrap | Treating clustered days as independent | `train.py`, `scripts/edge_plan/intraday_momentum.py` |
| Placebo (random side / random timing) | Crediting a rule for what any rule of that shape gets | `scripts/mining/evidence.py`, every recent prereg |
| Anytime e-values, e-BH, CUSUM | Peeking at forward results until they look good | `scripts/mining/evidence.py`, `outcome_gate.py` |
| Trial ledger | Forgetting how many ideas were tried | `research_looks` (every look, with its test count) |
| GARCH volatility (`arch`), hidden-Markov regimes (`hmmlearn`), change points (`ruptures`), fast sweeps (`vectorbt`) | (tools) | installed in `scratch/.venv`; `arch` and `hmmlearn` already used |
Not bought: mlfinlab (Hudson & Thames, now paid). Every piece of it we need is already above or small to write.

## 3. What is missing
| Gap | Why it matters | Step |
|---|---|---|
| One shared validation module | Today each script re-implements its own checks (cv-077, hr-022); one copy, tested once, used by all | 1 |
| Deflated Sharpe fed by the REAL trial count from the ledger | The discount is only honest if it counts every idea tried, automatically | 1 |
| A multi-market hourly / daily panel with roll-adjusted prices | Multi-day trades cross contract rolls; today's stitched series is raw per contract | 2 |
| Costs and specs for micro contracts beyond MNQ (MES, M2K, FX / rates micros) | Never copy a $/pt constant without checking (hr-005); verify from CME before use | 2 |
| Strategy families at hours-to-days horizons | Everything tested so far was minutes-to-hours on NQ alone | 3-5 |
| A sizing layer that uses the size forecast | The one proven skill (size) gets the job it is good at: risk per trade | 6 |

## 4. How it gets used
**For the models.**
- Every model and test (stat model, setup tests, new families) runs through the step-1 kit, so results are comparable and honest.
- A new model family: slower, multi-market strategies (section 5), judged the same way.
- The size forecast becomes the sizing engine: more contracts when moves are forecast small, fewer when large (volatility
  targeting; Moreira & Muir 2017 showed it improves risk-adjusted returns of plain market exposure). Your evaluation allows up to ~30
  micros at once, so this lever exists.

**For you personally.**
- One phone card at 18:00 and 09:00 with only what changes a decision: each market's trend state, the risk regime, the size forecast,
  and event days ahead (FOMC, CPI, month-end). Paper-only labels until a family is proven.
- Before you ever buy an evaluation: the pass-odds simulator (row 243's engine) run on the exact proven book, so you see the odds and
  the expected fees per pass first.

**For the research process.**
- New ideas are screened on 2016-2022, confirmed on 2023-01..2025-05-16, and (when it arrives) confirmed again on 2010-2016. Survivors
  go to forward paper slots scored by the e-value engine. The sealed year stays sealed unless you say so.

## 5. Strategy families to test first (hours to days), in order
Each one is a published, mechanism-backed effect. Our own test decides if it still works on our markets after costs.
| # | Family | What the research says | Our markets | Trades / year (rough) |
|---|---|---|---|---|
| F1 | Trend with volatility targeting | Moskowitz, Ooi, Pedersen 2012: a market's own past return predicts its next, across 58 futures; works best diversified | NQ, ES, RTY, ZN, 6E | many (daily stance) |
| F2 | Calendar: pre-FOMC drift, turn of month | Lucca & Moench 2015: US stocks rose in the 24 h before scheduled FOMC announcements; turn-of-month returns (Ariel 1987; Lakonishok & Smidt 1988) | NQ, ES | ~8 FOMC + 12 month-ends |
| F3 | Risk regime from the VIX futures curve | Contango = calm, backwardation = stress; your own read 'falling VIX = calm = up' (grind-up x falling VIX lead, p 0.026) | NQ, ES stance by VX curve | daily stance |
| F4 | Busy down days, held longer | Row 259's lead (busy sell-offs keep falling into the close), extended into the next session | NQ, ES | ~40 |
Not repeated (already tested or parked): overnight drift (C1, ~0 since 2021), intraday ES-vs-VIX divergence (row 246), style routing
(row 256), size filters on setups (row 241).
Speed check before each prereg: the family must be decidable on the history in one run at an effect that matters (plan rule, 12-03).

## 6. The account rules shape the design
- Flat during the 17:00-18:00 break, re-open at 18:00: a multi-day hold = close at 16:59 and re-enter at 18:00 every day. Every test
  charges those two extra trades and the reopen gap.
- $2,000 trailing floor that counts intraday dips: a multi-day position needs a stop sized to the current cushion. Families are judged
  on pass odds (row 243 engine), not on Sharpe alone.
- Products: whether the evaluation allows micros other than MNQ (MES, M2K, FX / rates micros) is NOT known. Until you confirm, the
  other markets serve as signals for NQ (cross-market) rather than as things to trade.

## 7. Steps, effort, and what each one delivers
1. **One validation kit** (~half a day). `scripts/quant/validate.py`: purged / embargoed walk-forward splits, stationary + block
   bootstrap, placebo helpers, deflated Sharpe with the trial count read from `research_looks` by family, PBO by CSCV, re-exported
   e-values. Lifted from the existing code (one copy), with synthetic tests: a no-edge series must fail at the stated rate, a planted edge
   must pass (cv-120). New scripts must import it; old ones stay as they are.
2. **Multi-market panel** (~1 day). `scripts/quant/panel.py`: hourly and daily bars for NQ, ES, RTY, ZN, 6E and the VX front / second
   month from the 1-minute files; ratio-adjusted continuous prices at the causal roll; the 17:00 break built in; costs per contract
   verified from CME. Arrival checks only (coverage, price scale, rolls). No returns read.
3. **F1 trend screen** (~1 day). Frozen prereg -> one look on 2016-2022 -> confirm on 2023-2025 if it survives.
4. **F2 calendar screen** (~half a day). Same path; power check first (few events a year).
5. **F3 / F4** (~1 day each). Same path. F3 also tests the HMM / change-point regime tools against the plain VX-curve rule.
6. **Sizing layer** (~1 day). Volatility targeting with the size forecast on every survivor; judged on pass odds.
7. **Forward and stack.** Survivors go to forward paper slots (the evidence engine scores them nightly, counts only). Survivors are
   combined with equal risk weights (no weight optimizer on short data). Sim1 only via hr-031 + hr-073 + your go.
8. **The 2010-2016 vault** (when the data arrives). One batch confirmation of every survivor, your go per use.

## 8. Ground rules (what keeps this honest)
- Every look logged before it runs; every family frozen before its look; one look per window.
- Deflated Sharpe counts every trial in the family. Any parameter sweep also reports PBO; a sweep winner with PBO > 0.5 is not a result.
- No more than 8 families queued at once (co-024). Each gets a next-step tree and a retire rule (co-022, co-025).
- No hindsight: decisions use only data before the decision time (hr-020); minute bars are stamped at their start (cv-118).

## 9. Honest expectations
- These are the most durable edges funds know, but each is modest per market. Trend in particular earns from diversification, and five
  markets is a small book. A realistic good outcome is one or two small, proven pieces, not a big single edge.
- A family failing on our markets is useful: it closes a door cheaply, in an hour, instead of after months live.

## 10. Your decisions
- D1: may the evaluation trade micros other than MNQ (MES, M2K, FX / rates micros)? If not, other markets are signals only.
- D2: multi-day holds with the daily 16:59 close / 18:00 re-open: OK to design around?
- D3: order of families (proposed F1 -> F2 -> F3 -> F4)?
- D4 (pending already): the 2010-2016 data source.

## 11. Register and links
Register row 261. Builds on: `docs/EDGE_FACTORY_DESIGN_20261202.md` (find / ride / retire loop), the mining registry
(`scripts/mining/registry.mjs`), row 243 (pass odds), rows 259 / 260 (this morning's tests).

## 12. AMENDMENTS after the J212 Hydrogen High critique (2026-12-03 08:45, Claude-audited; these SUPERSEDE sections 4-7 where they conflict)
Report `scratch/hydrogen_queue_reports/J212.md` (READY AFTER EDITS, 8 edits). Claude re-checked the key claims before accepting:
- CONFIRMED by synthetic re-run: `train.py` `pbo_cscv()` returns PBO 1.0 for 2 configs when the in-sample winner wins out of sample
  every time, and 0.72 (not ~0.5) on 20 pure-noise configs: it overstates overfitting (rank never reaches (K-1)/K + the `<= 0` count).
  `deflated_sharpe()` returns 1.0 for a NEGATIVE-Sharpe series when n_trials = 1 (sr0 = -inf) and divides by zero at 0; it assumes
  independent days. Past impact: none decided a verdict (v1 stat model reported both, its PASS gate used neither; called with 36 configs).
  A second copy, `scripts/ml_meta_labeling/deflated_sharpe.py` (used, reported-only, by msm evals), was not audited: the kit picks ONE.
- CONFIRMED: RTY data starts 2017-06-08; the 2026 VX files start only weeks before the prior contract's expiry (second month missing in
  stretches; mostly inside the sealed year anyway); power arithmetic for F2 (50 scheduled FOMC in the screen -> 80% MDE ~0.45%).
- CONFIRMED (math): under the trailing $2,000 floor, pass odds depend on mean / variance of daily P&L; scaling size up by k divides it
  by k, pulling P(pass) toward the zero-edge 0.22. With a real edge and no deadline (time is free), SMALLER size passes MORE often.
Amended plan:
1. **Kit (step 1)**: one deflated Sharpe (n_trials clamped >= 1 with PSR at sr0 = 0 for 1; optional cross-trial SR variance; effective
   sample size for autocorrelated P&L); PBO with midranks / (K + 1), strict `< 0`, a risk-adjusted metric, purged block edges; trial count
   summed over a `domain_group` (related families on the same history), not one prereg's family. Synthetic tests exactly as J212 section 2.
2. **Panel (step 2)**: store BOTH ratio-adjusted series (signals, % returns) and raw contract prices with explicit rolls (points / $ P&L,
   roll cost charged); monthly VX roll parsing; root-specific session clocks (no 16:15 halt in ZN / 6E; VX sampled 16:00-16:14 ET);
   `vx_pair_valid` flag; RTY from 2017-06-08; decisions read only bars that closed before the decision (cv-118).
3. **Families**: F1 trend is the ONLY first screen (lookbacks 5 / 20 / 60 / 120 / 250 days, daily stance, per market + correlation-aware
   equal risk: equities as ONE bucket, ZN, 6E). It is marginal on 2016-2022 alone (~51% power at a per-market Sharpe of 0.4) and cannot be
   confirmed on 2023-2025 alone: the 2010-2016 data (D4) is what makes it decidable. F2 calendar: DEFERRED (fails the speed check) unless
   pooled across NQ / ES / RTY / ZN. F3: DEFERRED (VX-on-NQ/ES already screened, rows 245 / 246); only a VX roll / carry form later.
   F4: DROPPED until the 2010-2016 vault (row 259 speed check).
4. **Controls** on every family: a random-timing placebo with the SAME long / short / flat shares (circular block shift), and causally
   demeaned returns, so a pass is timing, not 2016-2025's rise.
5. **Sizing (step 6)**: no leverage-up vol targeting. Size only DOWN (0 or 1 micro when the forecast move is large against the current
   cushion); every sizer judged on P(pass) and fees per pass with `scripts/fire_sim/risk_of_ruin_2k.py`, never on Sharpe alone.
6. **Multiple testing**: Holm within a family AND across all families screened on the same history; forward survivors join the ONE
   co-024 queue (max 8) scored with e-BH; no second queue.
7. **Phone card**: no display-only lines. Each line maps to a frozen action (event blackout, size cap, cushion pause) with a logged tag;
   strategy lines only after a forward confirmation.
8. Any pass on 2016-2025 is a LEAD until confirmed on 2010-2016 or forward.

## 13. USER ANSWERS 2026-12-03 ~09:00 ET: two analysis buckets, all micros, Sierra download list (SUPERSEDES sections 6, 10 and 12.3 where they conflict)
User: "They do not allow multi-day holds, but I would like to start tracking that if I trade my own personal capital ... Prop trading
definitely encourages more short-term smaller type trading, whereas the edge is clearly in longer term trading, so we need to add that to
our analysis buckets. You can trade all those instruments, micro instruments."
- D1 = YES: micros in every market of the panel may be traded (micro equity indices, micro rates, micro FX, mini VIX). Contract specs
  ($ / point, tick, commission, trading hours) are verified from CME / CFE before any sizing uses them (hr-005); none are assumed here.
- D2 = NO multi-day holds in the prop evaluation. Multi-day holds ARE wanted for the user's own capital.

### Two analysis buckets (every family is judged in the bucket(s) it fits; results reported per bucket)
| | PROP bucket (evaluation) | PERSONAL bucket (own capital) |
|---|---|---|
| Holding | Within one session, flat by 16:59 ET | Hours to days or weeks; may hold through the 17:00-18:00 halt |
| Instruments | Micros in all panel markets | Micros in all panel markets |
| Rules | $2,000 trailing floor counting intraday dips; $3,000 target; no deadline | The user's own capital and drawdown limit (NOT YET GIVEN: decision personal_bucket_budget_20261203) |
| Judged on | P(pass) and fees per pass (`risk_of_ruin_2k.py`); size only DOWN | Net return after costs, max drawdown and time under water against the user's budget, deflated Sharpe, worst month |
| Families | Intraday forms: session trend / breaks, event-day intraday, row 259's close lead | F1 trend (daily stance, all markets), F2 calendar (turn of month, pre-FOMC), F3 VX roll / carry, F4 busy-down-day held into the next sessions |
Plain note on 'the edge is in longer term trading': the best-documented and most durable published edges are at longer horizons
(trend at 1-12 months, carry), and costs matter far less there. It is not yet shown on THIS data; the PERSONAL-bucket screens decide.
J212's speed check still binds: on 2016-2025 alone, F1 is marginal and F2 / F4 cannot be settled. Longer history is the lever for the
PERSONAL bucket (trend needs many years), which is why the 2010-2016 download covers every panel market.

### Sierra Chart download list, 2010-2016 (user downloads, Sierra feed; file `reports/sierra_symbols_2010_2016_plain.txt`, one symbol per line)
| Root | Contracts | Count | Why this range |
|---|---|---|---|
| NQ, ES, ZN, 6E | M10, U10, Z10, H11 .. Z15, H16, M16, U16 (quarterly) | 26 each | June 2010 up to the contract before Z16, the first one already on disk |
| VX (CFE) | VXM10_FUT_CFE .. VXM16_FUT_CFE (monthly) | 73 | front + second month for the curve; VXN16 onward already on disk |
| RTY | none | 0 | the Russell future moved to CME only in 2017 (before that ICE 'TF'); RTY history stays 2017-06-08 on |
- Total 177 symbols. Two-digit years exactly as listed (NQH11, not NQH1: one-digit names collide across decades, cv-133).
- Sierra's history depth is not documented for these years (one undated support post says CME tick data back to 2011): early
  contracts may come back empty or partial; that is fine.
- Disk: expect tens of GB (the 2016-2026 set was the 100+ GB range); check free space on C: first.
- On arrival (Claude, outcome-blind): per-root session coverage by year, price scale, roll stitching with the existing `roll.py`,
  half days, session clocks per root (the pre-2021 16:15 halt applies to NQ / ES only, J212); NO returns read. Then the data is the 2010-2016 VAULT
  (section 12, plan 2026-12-03 rules: frozen tests only, one look each, the user's go per use).
- Licensing: a Sierra support reply says their data may not be used outside Sierra Chart; the user checks their terms (applies to the
  2016-2026 files too). Alternative: Databento (licensed for this use; quote on request).

## 14. TOOLS AND METHODS ASSESSMENT (J213 Hydrogen High, 2026-12-03 09:02; Claude-audited 09:10; user asked for it)
Report `scratch/hydrogen_queue_reports/J213.md`. Verified by Claude before accepting: `arch.bootstrap` ships SPA, StepM (Romano-Wolf),
MCS and `optimal_block_length` (imported OK); `exchange_calendars` 4.13.3 is installed; `scripts/msm/hmm_filter.py` has a causal
`CausalGaussianHMM.forward_filter`; the second deflated-Sharpe copy (`ml_meta_labeling/deflated_sharpe.py`) defaults the trial-Sharpe
spread to 1.0, which over-deflates daily / per-trade Sharpe enormously (the opposite error of `train.py`'s copy: one too lenient at
n_trials = 1, one far too harsh by default; both reported-only so far).
### Verdicts
| Tool / method | Verdict | Use |
|---|---|---|
| LightGBM | adopt with care (regularize hard on small daily samples) | stat model, size / tail forecasts, meta-labeling |
| scikit-learn | adopt (never its TimeSeriesSplit: no purge) | linear baselines, clustered importance |
| statsmodels | adopt (Markov-switching: FILTERED probabilities only; smoothed ones see the future) | HAC / DM tests, cointegration, regimes |
| arch | adopt: GARCH / HAR, and `arch.bootstrap` SPA / Romano-Wolf / MCS for data-snooping across correlated strategies | kit (step 1), sizing (step 6) |
| ruptures | adopt with care: offline change points see the future; after-the-fact episode labels only, never a live trigger | descriptive |
| hmmlearn | adopt with care: only through our causal `CausalGaussianHMM` (its predict() uses the whole sample) | F3 regimes |
| vectorbt | adopt with care: fast PERSONAL multi-market sweeps / sanity checks only; cannot model the prop floor or B0 gates | PERSONAL |
| mlfinlab | skip (paid; everything needed already exists or is short to write) | none |
| quantstats, empyrical | skip (equity-return tools; duplicate trivial formulas; blind to the floor) | none |
| Event-driven backtesters (nautilus_trader, backtrader, zipline, LEAN), arcticdb, PyMC | skip (our engines model .scid, B0 and the floor; data is small; duckdb + pandas + numba suffice) | none |
| Purged / embargoed walk-forward | adopt: purge by LABEL overlap (entry..exit), not by input lookback length | all |
| CPCV / PBO | build our own (fixed): midranks, strict < 0, risk-adjusted metric, purged block edges | any sweep |
| Deflated Sharpe | build our own (ONE copy): effective sample size, n_trials >= 1, trial count by domain group | every screen |
| Bootstraps | adopt via `arch` (Politis-White block length) | all |
| Placebos | build our own: circular-block-shifted signal keeping long / short / flat shares + causally demeaned returns | every family |
| e-values, e-BH, CUSUM | adopt as built (`scripts/mining/evidence.py`) | forward arms, kill switch |
| Volatility targeting | PERSONAL: inverse-vol, leverage capped; PROP: size DOWN only | step 6 |
### Additions accepted (ranked)
1. Data-snooping control across correlated strategies (SPA / Romano-Wolf / MCS) in the kit: BOTH buckets.
2. Correlation-aware weighting (hierarchical risk parity; equities as one cluster): PERSONAL.
3. Bucket-specific sizing: PERSONAL = fractional Kelly (0.25-0.5) under a drawdown cap; PROP = smallest size + cushion pause.
4. Non-equity families for PERSONAL diversification: VX roll yield / term carry, ZN and 6E carry, stock-bond (ES / ZN) momentum.
5. Tail forecast for PROP: forecast the 90th-95th percentile ADVERSE move (quantile loss) to gate trades against the cushion; this
   uses the one proven skill (size) exactly where the floor bites.
6. Execution stress Monte Carlo (slippage shocks at the open / close / rolls, the 18:00 reopen gap): BOTH.
7. Cointegration / Kalman spreads (ES / NQ, NQ / RTY, ES / ZN), multi-day, drift-neutral: PERSONAL.
8. Meta-labeling (a simple causal primary signal; ML decides take / skip only): note it was tried on B0 fires before (the Meta-Labeler
   kept log-only since 11-02); retry only on a NEW primary signal (e.g. F1), not on B0 setups.
9. Clustered permutation importance (group correlated inputs before measuring): stat model.
10. A separate PERSONAL evaluator and a separate nightly slot (18:15 ET, after settlement), so the 17:05 prop pipeline is not overrun.
### Where Claude disagrees (hr-035: take the diagnosis, not always the remedy)
- 'train.py logged tests = 2 while searching 72 configs' is NOT data-snooping: its tau was chosen per fold from EARLIER folds only
  (`simulate_nested`), so the judged years carry 2 primary tests. The domain-group trial count is still adopted for the deflated Sharpe.
- 'The stationary bootstrap wraps 2022 into 2018 (bug)': circular wrapping is part of the Politis-Romano (1994) definition; kept, with
  `arch`'s implementation as the single copy.
- 'risk_of_ruin_2k.py only trails at end of day': that IS the rule the user gave (best end-of-day balance minus $2,000, intraday dips
  count). Intraday-peak trailing and consistency caps get added only if the firm the user picks has them.
- 'No micros before May 2019': true for MES / MNQ / M2K, not for micro FX (E-micro EUR/USD dates from 2009). The point stands: judge
  2010-2016 on full-size prices with era-appropriate slippage.
### Also flagged (for the user)
- Sierra licensing (again): check the terms before relying on downloaded files; Databento is the licensed alternative.
- Micro specs and all-in fees differ by market; VX full size is $1,000 per point (mini VX smaller): verified from CFE before any use.
- Tax treatment differs between personal futures trading and prop payouts: a question for the user's accountant, not this project.
### Order of work (amended)
Step 1 kit (fixed DSR / PBO, SPA / Romano-Wolf, placebos, bootstraps, synthetic null / plant suite) -> step 2 panel (dual price series,
`exchange_calendars` holidays, verified specs, VX pair flag) -> bucket evaluators (PROP pass odds as built; PERSONAL evaluator after the
user's budget) -> F1 trend (PERSONAL primary) + the PROP tail-forecast gate -> the 2010-2016 vault as ONE frozen batch of survivors.

## 15. STEP 1 DONE 2026-12-03 09:24 ET: `scripts/quant/validate.py` + `test_validate.py`, 31 / 31 synthetic checks PASS
- Null cells (AR(1) 0 / 0.2 / 0.4, Student-t(4), 70% zero days, 2x vol switch): stationary bootstrap and HAC false-pass 4.5-8.0% vs the
  binomial bound 8.0%; DM 4.3%; SPA 3.3% and Romano-Wolf 3.3% on 10 correlated null strategies; deflated Sharpe best-of-10 1.5%,
  best-of-50 0.5%; drift-trap placebo (70%-long random timing on drifting returns) 3.5%.
- Detection: stationary bootstrap 88% at a daily Sharpe of 0.10 over 1,600 days; Romano-Wolf finds one planted strategy among 10 in 80%;
  deflated Sharpe power matches theory (0.77 vs 0.78 at SR 0.12; 0.97 vs 0.96 at 0.15); placebo detects weak real timing 100%.
- Bug fixes proven: PBO = 0.0 for a dominant winner at K = 2 (old code 1.0); PBO mean 0.50 over 20 noise datasets (old 0.72);
  deflated Sharpe 0.014 for a losing series at n_trials = 1 (old 1.0); n_trials = 0 does not crash.
- Two test-side corrections during the build (not kit bugs): the DSR power bar was a guess (now checked against theory, cv-120); a
  single-dataset PBO is too noisy for a band (now the mean over 20 datasets).
- `trial_count('nq_es_10y_2016_2025')` = 79 tests already spent on that history (13 families, `domain_groups.json`).
- Indexed: ARCHITECTURE.md (scripts/quant), where_to_look wl-129 (CLAUDE.md at its 40 KB cap: no new line there).
- Not done: re-scoring an old real result through the kit (no saved per-trade series; would need a new look); old copies left in place.
Next: step 2, the multi-market panel (`scripts/quant/panel.py`), outcome-blind.

## 16. STEP 2 DONE 2026-12-03 09:41 ET: `scripts/quant/panel.py` (multi-market panel, outcome-blind) + `test_panel.py` 16 / 16 PASS
- Output `scratch/quant/panel/`: `daily_<ROOT>` + `hourly_<ROOT>` for NQ, ES, RTY, ZN, 6E, VX; `manifest.json` holds every check.
  Build ~1 minute for all six. Research code reads it only through `panel.load(root, freq)` (drops sealed-year and vault rows unless the
  caller names them) and `panel.asof(df, t)` (rows known by t).
- Two price series (J212 / J213): raw contract prices + `contract` + `roll` + same-contract `pts` (for $ P&L; one extra round trip per roll
  held through) and same-contract `ret` / `ret_log` / `px_ratio` (forward-compounded, so causal; for signals). A return whose previous mark
  belongs to another date than the panel's previous mark is NaN (`ret_break`), so a roll never double counts (1 hourly ES row in 10 years).
- Daily mark = close of the last bar starting in [T-15, T-1 min], T = 16:00 ET equities and VX (VX daily settlement 15:00 CT, Cboe), 15:00 ET
  6E (CME FX settlement 14:00 CT), 15:00 ET ZN (house convention: the CBOT Treasury settlement time was not confirmed). Scheduled early
  closes (exchange calendar or the house list in halt_calendar.py) mark the session's last close; CFE holiday mornings are NON_SESSION.
- Checks (coverage / clocks / scale / rolls only; no returns read): every exchange session present in every market; marks on 96-97% of days
  plus 82-93 scheduled early closes; the only MISSING marks are today's incomplete files and two VX half days. All prices on the tick grid
  (VX on its 0.01 print grid: spread legs). Rolls 37-41 per quarterly market, roll gaps 0.2-0.5% median (max 1.35%); VX 125 monthly rolls,
  8.7% median gap (contango carry). Clocks match the data: NQ / ES had no bars 16:15-16:29 before 2021-06-28 (4 / 7 stray), ZN / 6E trade
  through it. VX front + second both marked on 97% of days 2016-2024, 90% in 2025 and 85% in 2026 (the known 2026 second-month gaps).
- FOUND 1: the holiday-aware VX expiry rule matches the last bar of EVERY expired contract; the older `features_bars.vx_expiry()` (used by
  the frozen v3 features) is one day late on 5 contracts (VXH19, VXH22, VXM24, VXH25, VXK26). Left unchanged (frozen); impact: on those 5
  expiry days its front was a contract that stopped trading at 08:00 CT, so its VX features go stale / NaN after 30 minutes.
- FOUND 2: there is NO micro ZN. CME's micro 10-year is MTN = 1/10 of the ULTRA 10-Year (a longer bond, listed 2024-03-25); a ZN signal
  traded with MTN carries a duration mismatch (alternative: 10Y micro yield futures). Specs in `scripts/quant/contract_specs.json`.
- Specs verified 12-03 against CME / Cboe pages (each value names its source). Commission: MNQ $2 round trip is user-confirmed; MES, M2K,
  M6E, MTN and VXM are PROVISIONAL at $2 until the user's broker figures are known.
- 2010-2016: when the download is finished, ingest -> `roll.py` -> `panel.py --build`; rows before `VAULT_BEFORE` are flagged `vault`.
Next: bucket evaluators (PROP pass odds as built; PERSONAL after the budget), then the F1 trend prereg.

## 17. USER ANSWERS 2026-12-03 ~09:55 ET: Lucid products + fees, personal budget, the 2010-2016 download (SUPERSEDES section 13 "all micros" for PROP)
- PROP = Lucid (user's link; page dated 2026-08-26). Approved in the panel: MNQ / MES / M2K at $0.50 per side ($1.00 round trip), NQ / ES / RTY
  $1.75, 6E $2.40 (full size only). NOT approved: ZN, any micro Treasury, M6E, VX / VXM. So PROP tests use the three equity micros only
  (ZN / 6E / VX stay as SIGNAL inputs). MNQ at Lucid costs half the house $2 assumption: past prop cost figures were conservative.
  Other approved micros (MYM, MCL, MGC, SIL) are outside the panel; adding them needs new Sierra downloads (the user's call).
- PERSONAL = $4,000 to start (user: "honestly no idea" on the rest). Claude defaults, PROVISIONAL: max acceptable loss $1,000 (25%), no
  overnight exclusions. The evaluator reports every result across budgets / loss limits, so the choice can be made from numbers later.
  Fees PROVISIONAL at $2 round trip until a broker is chosen.
- 2010-2016 download: all 177 files present, last written 09:52 ET (order NQ -> ES -> ZN -> 6E -> VX). Real depth: the 2010 contracts are
  ~4 MB stubs (history effectively starts early 2011); VX files before VXK12 are empty (header only), so VX history starts ~mid-2012.

## 18. 2010-2016 VAULT INGESTED 2026-12-03 10:20 ET (user: "yes its all there"); outcome-blind arrival checks only
- 177 Sierra files -> 154 minute-bar files + 23 empty (VX before VXK12) in 17 minutes. Formats checked on raw records: 2010 files are
  1-minute bar records (no bid / ask split); 2011-2014 files are one trade per record (open = high = low = close = the trade, bid / ask
  volume present); both are built correctly by ingest_scid.py. All price scales 1.0, timestamps monotonic (3 files with a few out-of-order
  samples, handled by the minute grouping).
- LOCK: the vault contracts live in `scratch/stat_model/bars_1m_vault/`, NEVER `bars_1m/` (the 17:05 nightly re-runs roll.py over bars_1m
  and live T5A reads its stitched files; bars_1m is back to its original 671 files). `scripts/quant/roll_full.py` runs the ONE roll over
  both folders into `scratch/quant/roll/`; the panel reads that. It matches the existing roll on every shared day except the 2016 seam
  (1-4 days where the old roll could only pick Z16). Panel rows before VAULT_BEFORE carry `vault = True` and `load()` hides them.
- Coverage now: NQ / ES / 6E from 2010-03-11, ZN from 2010-02-25, VX from 2011-11-28 (pair from VXK12), RTY unchanged (2017-06-08).
  Vault days: ~1,690 per quarterly market, 1,160 VX. Every exchange session present; every price on its tick grid; 66-67 rolls per market
  (max gap 1.35%); stray weekend prints in the old files (2,200-2,700 bars in NQ / ES, Sunday ~07:10 ET) are dropped by a fixed weekly
  schedule filter (Fri 17:00 -> Sun 18:00 ET closed). Remaining missing marks: 2-13 old data gaps per market (incl. 2012-10-29 Sandy).
- VX: the expiry rule holds for all 175 expired contracts; the data shows the last trade on the session BEFORE settlement through VXV14
  (30 contracts) and on the settlement morning from VXX14 on (145). Front selection is the same either way.
- Using the vault: frozen tests only, one look each, the user's go per use (section 13 / J213 item 10: one batch confirmation manifest).

## 19. STEP 3 DONE 2026-12-03 10:25 ET: `scripts/quant/evaluate.py` (bucket evaluators) + `test_evaluate.py` 18 / 18 PASS
- PROP (Lucid): `prop_days_from_hourly` turns hourly positions into per-day net $ and the day's worst open-equity dip (each held hour's
  low / high; first-hour entries at the open; flat at the session end; Lucid fees $0.50 per side; MNQ / MES / M2K only, others refused).
  `prop_race`: the user's account rules (floor = min(+$1,000, best EOD - $2,000) fixed in the day, intraday dip busts, pass +$3,000 EOD),
  stationary block bootstrap of days via the kit (or the real order replayed once). Checked: rule cases exact; pass odds within 0.03 of
  the diffusion formula (0.236 vs 0.223 at zero drift: the real floor trails EOD balances, so slightly fewer busts than the formula).
- PERSONAL ($4,000, loss limit $1,000 provisional): `pnl_from_positions` (same-contract pts x micro $/pt, fees + slippage per change, one
  extra round trip per roll held, unpriced rows flagged), `personal_eval` (return, max drawdown, loss-limit day, Sharpe, deflated Sharpe,
  bootstrap p), `personal_size_table` (P(loss limit within 1 year) and 1-year median / 5th percentile per capital x size).
- Kit change: `validate._stationary_idx` takes an optional path `length` (default unchanged); test_validate 31 / 31 re-run PASS.
- Not done (on purpose): no real rule has been scored; that starts with step 4's frozen prereg and its logged look.
Next: step 4, the F1 trend prereg (PERSONAL primary; PROP read through the intraday evaluator only if a same-day form exists).

## 20. STEP 4 IN PROGRESS 2026-12-03 11:52 ET: F1 trend prereg DRAFT v2 (docs/F1_TREND_PREREG_20261203.md), NOT frozen
Library `scripts/quant/f1_trend.py` + `test_f1_trend.py` (21 / 21 synthetic checks PASS). The user asked for a Hydrogen critique first
(J214, High; per-request exception to the Gemini pause): FREEZE AFTER EDITS, all 10 accepted after Claude re-checked the two decisive
claims (expanding demean biased: -0.27 Sharpe on noise; domain-group look count 79 makes the deflated Sharpe gate undecidable). Primary =
ensemble L {20, 60, 120, 250}, 3 equal-risk sleeves, pooled Screen + Confirm + Vault with two futility stops; synthetic power of the
full rule 24 / 30 at a sleeve Sharpe of ~0.45, false passes 1 / 30 on noise and on drift. Waiting on the user's go to freeze.

FROZEN 11:58 ET on the user's go ('Freeze them and continue'); register row 262. Screen look 813 + Confirm look 814 run (results in row 262 and claim
f1_trend_20261203, PROVISIONAL): screen positive (Sharpe 0.65), confirm negative (-0.73), pooled t 0.87, no futility stop. The verdict needs the vault
(user's go: decision f1_trend_vault_go_20261203). Next in the plan meanwhile: step 5, the PROP adverse-move tail forecast gate.

VERDICT 12:13 ET (user 'Run it', vault look 815): NOT SHOWN. Pooled net Sharpe 0.28 (boot p 0.12), net placebo p 0.37: the long / short mix at
random times does as well, so no timing edge beyond exposure on these five markets after costs. 1st powered null; F1 parked (row 262).
Next: step 5, the PROP adverse-move tail forecast gate (J213 #5).

BUSY-DOWN CLOSE SHORT (row 263, the intraday F4; user 'Yes on freeze' 12:48): confirm look 816 NOT SHOWN (mean x ~0, p 0.56, MNQ -$2.54 /
trade); the user chose to stop, vault not opened, parked. Step 5 (PROP tail gate) stays on hold: no PROP rule has an edge to protect yet.

F2 PRE-FOMC DRIFT (row 264; user standing go 13:00, vault 'Open it' 13:17): NOT SHOWN. Modern +0.15 sigma (p 0.05) but 2010-2016 -0.09;
pooled p 0.25, same-hours placebo p 0.39. Parked. Turn-of-month stays deferred (speed check).

F3 VX BASIS CARRY (row 265; user 'Lets do f3'): NOT SHOWN at the modern floor (13:28): -$1.76 per VXM-day, placebo p 0.89; vault not opened.
Shorting only in steep contango earned ~0 and the backwardation longs lost. Always-short paid +$4.56/day with a -$5.9k drawdown (reported only).

SPREADS (row 266; user 'Yea lets try the spreads'): the cointegration form failed the outcome-blind speed check (~35 entries in 14 years),
so the distance method (Gatev et al. 2006) on NQ/ES + NQ/RTY; ES/ZN dropped before the freeze (user, after the DeepSeek day review).
NOT SHOWN at the modern floor (look 820, 14:03): -1.56 bp/day, Sharpe -0.42, placebo p 0.90; vault not opened. The losses came from shorting
NQ after it ran ahead (it kept running). DeepSeek day review (13:53, Claude-audited): no bug flips any of today's verdicts.

