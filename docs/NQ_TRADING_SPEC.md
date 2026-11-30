# NQ Intraday System — Edge Discovery & Self-Correction Spec

> Brackets filled 2026-11-30 (Claude, from repo facts + the user's answers that day). All user choices answered 2026-11-30. Spec designed by Opus High; saved here from the Antigravity brain copy.

---

## 0. Context

- **App:** `/home/mmoniz/trading-journal`, React (Vite) + Express (Node) + PostgreSQL; research scripts in Node and Python
- **Broker / data API:** Sierra Chart DTC (Sim1 = `DTC-Live-Simulator`, prop-firm evaluation); data from Sierra Chart tick files (`.scid`)
- **Instrument:** NQ (Nasdaq-100 E-mini). Use MNQ for testing and small size.
  - Tick = 0.25 pt. NQ = $5/tick ($20/pt). MNQ = $0.50/tick ($2/pt).
- **Existing setups:** 233 `setup_type`s fired ACTIVE/SHADOW in the 30 days to 2026-11-30. Families: level fades (OR5/10/15/30, IB, PD, Camarilla, floor pivots, ONH/ONL, daily open), VWAP fade / magnet / reclaim (RTH + Globex), AMT tell, vacuum expansion, POC rotation join, failed auction, bracket breakout, ODTE ORB, grind-up (shadow). All are unproven hypotheses here (§11).
- **Historical data:** `/mnt/c/SierraChart-DTC/Data/*.scid` (tick), NQ + ES ~2016 to 2026-11 (batch download running 2026-11-30) and VX futures; already in the DB as 1-min: NQ `price_bars_primary` 2022-12-14 to now, ES `price_bars_es` 2023-02-23 to now
- **Account risk budget:** prop evaluation, $2,000 end-of-day trailing loss from start, $3,000 target, no firm daily limit; **1 MNQ max** (user 2026-11-30: gate-only sizing); max risk per trade = the trade's own stop at 1 MNQ; daily loss stop derived by the pass-race simulation (§8)

## 1. Objective & Non-Negotiables

**Objective:** Find statistically real, after-cost edges in NQ intraday. Trade them with calculated, EV-based bets. Keep improving by learning from losing trades without overfitting.

**Non-negotiables:**
1. **No martingale.** Never increase size to recover losses. Size only shrinks during drawdowns.
2. **Hard stop on every position.**
3. **Paper trading by default.** Live trading only after I explicitly approve.
4. **No look-ahead bias.** Every feature uses only data available at decision time.
5. **Honesty over results.** If something has no edge after costs, say so. Don't force it.
6. **Stop at every checkpoint (🛑)** and wait for my approval.

---

## 2. Phase 0 — Codebase Audit & Plan 🛑

- Map the current architecture: data ingestion, signal generation, order execution, risk checks, logging.
- List existing setups and their parameters, and say how those parameters were chosen, if that's known.
- Find gaps against this spec. Flag risks such as missing stops, look-ahead bugs, and hard-coded sizing.
- Propose an implementation plan with file-level changes. **Stop for approval.**

## 3. Phase 1 — Research Infrastructure

**Data**
- Back-adjusted continuous contract, with rollover dates logged. Tag RTH (9:30–16:00 ET) and ETH sessions.
- Optional inputs if available: volume, bid/ask / order flow (delta), ES, VIX/VXN, economic calendar, mega-cap earnings dates.
- **Timezone:** raw `.scid` timestamps are UTC as the repo's parsers treat them (confirm against Sierra's Intraday Data File Format docs, hr-027). Convert everything to `America/New_York` with DST handled, and add a unit test that 9:30 ET lines up correctly across DST changes.
- **Session calendar:** tag CME holidays and early-close days, e.g. the day after Thanksgiving and Christmas Eve. Exclude them from discovery by default.
- **Rollover:** use back-adjusted prices for signals. Compute $ P&L from the actual traded contract's prices.

**Locked holdout (critical)**
- **Split (user 2026-11-30):** Dec 2022 to now has been mined ~660 times in this repo (look ledger), so it cannot be a blind holdout.
  - **Discovery + walk-forward:** the never-mined Sierra history, ~2016 to 2022-12-13.
  - **Second out-of-sample check (labeled SEEN):** 2022-12-14 to the freeze date. Reported separately, never called blind.
  - **Blind one-time holdout:** forward sessions after the rules are frozen (paper / shadow), the Phase 7 paper period. Register it as a sealed look (`spendSealedLook()`).
- Every threshold is scale-free (ATR / ADR units or rolling percentiles, hr-003): NQ traded ~4,000-16,000 in the discovery years vs ~27,000 now.
- If you tune again after seeing holdout results, the holdout is spent. Report that.

**Cost model**
- $1.00 commission per side per MNQ ($2 round trip; ground truth `server/config/instruments.js`).
- **Normal slippage:** max(1 tick, k × the current 1-min ATR), k calibrated from Sim1 fills (`order_placements`, purpose ENTRY, cv-121); until then use the repo's fire_sim bands: REALISTIC (15 s delay, 1 tick) and STRESS (90 s, 3-4 ticks), and report both. It scales with volatility rather than staying fixed.
- **Tier-1 news (CPI, NFP, FOMC, etc.):** any stop or market order filled from 30 s before to 2 min after the release is penalized by at least **10 points**; the window per event type comes from `event_window_profile` (measured), not a fixed 30 s / 2 min.
- Once paper/live fills exist, recalibrate both numbers from them.

**Backtest / replay engine**
- Event-driven and bar-by-bar, with realistic fills: stops fill at the stop price plus slippage, and limit orders fill only when price trades through.
- All-or-nothing fills. Ignore queue position and partial fills.
- Enforce the news blackout inside the backtest: entries in the window are rejected. Open positions follow the Section 8 news rule.
- The same signal code is used for backtest, paper, and live. No separate copies.

**Historical bootstrap (learn from existing data before going live)**
- I have about **10 years** of historical data. Discovery + walk-forward uses ~2016 to 2022 (~6 years); see the split above. Use coarser buckets (e.g. 3 regimes × 3 time windows) so each bucket has enough trades. Merge buckets that have fewer than 30 trades.
- After Phase 2, replay the out-of-sample period **in date order** through the full stack: EV gate, sizing, loss diagnosis, adaptive adjustments, and circuit breakers. Do this as if it were live, so the adaptive layer only ever learns from the past.
- Write these simulated trades to the trade journal (tagged `source=replay`). This seeds the bucket statistics and EV priors, so the system starts live with history instead of a blank slate.
- **Prove that self-correction helps:** compare the adaptive version against a static version (same setups, no adjustments) on the same replay. Keep the adaptive layer only if it improves risk-adjusted returns or drawdown.
- Past Sim1 fills: `order_placements` / `order_placements_updates` (since 2026-09-28). Use them only to calibrate slippage and fill assumptions. They are not signal data.
- Live results gradually outweigh the replay priors as live trade count grows: shrinkage weight 50 equivalent trades (= the Appendix A backtest-prior cap).

## 4. Phase 2 — Edge Discovery 🛑

### 4.1 Approach

Hypothesis-driven event studies. Each idea becomes a precise, testable rule (trigger + entry + stop + target/exit). Measure its results against a baseline. **Existing setups get no special treatment.** They're tested the same way as new ideas and must earn their place.

### 4.2 Hypotheses to test

| Category | Examples |
|---|---|
| Session structure | Opening range (5/15/30 min) break vs. fade; initial balance (first hour) extensions; overnight high/low tests; gap fill vs. gap-and-go |
| Key levels | Prior day high/low/close; VWAP and its standard-deviation bands; overnight VWAP; weekly high/low |
| Time of day | 9:30–10:30 open drive; 11:30–13:30 lunch chop; 14:00 afternoon/FOMC; 15:50 MOC flows |
| Catalysts | 8:30 / 10:00 data releases; FOMC days; mega-cap earnings (NVDA, AAPL, MSFT, AMZN, META, GOOGL, TSLA); OPEX / quad witching; rollover week |
| Regime | Trend vs. range day; ATR percentile; VXN level; NQ vs. ES relative strength; day of week |
| Order flow *(only if data exists)* | Delta divergence; absorption at levels; high-volume nodes; TICK/ADD extremes |
| Literature-backed | **Intraday momentum:** the 9:30–10:00 return predicts the 15:30–16:00 return (Gao et al. 2018; Baltussen et al. 2021). Needs its own exit exception to the §8 flatten time. **Pre-FOMC drift:** strength into the announcement (Lucca & Moench 2015). **OPEX pinning** toward large open-interest strikes (Ni, Pearson & Poteshman 2005) |

You may propose up to 5 additional hypotheses, plus the user's own reads (grind-up with defended pullbacks, defended IB edges on balance days, falling-VIX calm days). Log each one **before** testing it.

**Operational definitions (required):** Before testing, write every hypothesis and regime as an exact formula with thresholds, and freeze it in a hypothesis log. Examples: "trend regime = price beyond the ±1σ VWAP band and 30-min VWAP slope above its rolling 70th percentile"; "high volatility = ATR(14) above the 70th percentile of the prior 60 days."
- Regimes must be computable **at decision time**. A regime defined by the day's eventual close or range (e.g. "closed near its high") is look-ahead and is not allowed as an entry filter.

### 4.3 Method

1. **Event study:** For each trigger, record the forward result in R-multiples using its defined stop/exit, after costs. Use **triple-barrier labeling** (profit target, stop, time limit; whichever is hit first) so every trade has a defined outcome (López de Prado 2018).
2. **Baseline:** Compare against random entries at the same times of day, with the same stop/exit logic.
3. **Conditioning:** Break results down by regime, time bucket, and day type. Find where each edge works and where it fails.
4. **Walk-forward:** Use rolling in-sample/out-of-sample windows. Parameters are chosen in-sample only.
5. **Multiple-testing control:** Count **every** variant tried. Apply the Benjamini-Hochberg FDR procedure (q < 0.10) to the permutation p-values. Report the deflated Sharpe ratio as well.
   - Many variants are near-duplicates (e.g. 5/15/30-min opening ranges) and are highly correlated. For them, also run the **Romano-Wolf stepdown** or **Hansen SPA** test, which handle correlation properly. An edge must pass both.
6. **Permutation / Monte Carlo test:** The edge must beat shuffled or random versions with p < 0.05.
7. **Robustness:** Nudge parameters ±20%. Results must degrade smoothly, not fall off a cliff.

### 4.4 Acceptance criteria (all required)

- ≥ 100 trades in-sample and ≥ 30 out-of-sample (per session: RTH and Globex judged separately, hr-002)
- After-cost expectancy > 0, with the **lower 95% confidence bound > 0**
- Out-of-sample expectancy ≥ 50% of in-sample expectancy
- Out-of-sample profit factor ≥ 1.2
- Positive in most calendar years, and not dependent on a single year or regime
- Survives the robustness and permutation tests
- Expectancy t-statistic ≥ **3.0**, the hurdle Harvey, Liu & Zhu (2016) recommend for heavily searched results
- **Probability of Backtest Overfitting (PBO) < 0.20**, computed with combinatorially symmetric cross-validation (CSCV) across all variants of the hypothesis (Bailey et al. 2017)
- Passes the locked holdout (one-time evaluation)

### 4.5 Edge report (deliverable) 🛑

For every hypothesis tested, including the ones that failed:
- Rule definition, trade count, win rate, average win/loss, expectancy with confidence interval, profit factor, max drawdown, Sharpe
- In-sample vs. out-of-sample vs. holdout comparison
- Which regimes and times it works and fails in
- Verdict: **Accept / Reject / Needs more data**
- A summary of how many variants were tried in total

**Stop for review.** Only accepted edges move forward.

## 5. Phase 3 (Optional) — ML Meta-Label Filter 🛑

Only attempt this after Phase 2 produces accepted edges.

- **Goal:** Don't predict market direction. Predict **P(win)** for a setup that has *already fired*, so weak instances can be filtered out or downsized.
- **Model:** A simple, interpretable model first (logistic regression), then gradient boosting if it adds value. Features are regime, time, distance to levels, volatility, and recent setup performance.
- **Validation:** Purged and embargoed time-series cross-validation. No random shuffling.
- **Adopt only if** it improves out-of-sample expectancy over the unfiltered setup by > 15% and passes the holdout. Otherwise, drop it and report why.

## 6. Phase 4 — Live Decision Engine

**EV gate (runs before every entry)**
- EV = P(win) × avg win − (1 − P(win)) × avg loss − costs. All estimates are specific to the setup × regime × time bucket.
- Use shrinkage / Bayesian estimates: start from the backtest prior and update with live results, so a few trades can't swing the estimate.
- Skip the trade if EV ≤ 0 R after costs (the Appendix A confidence gate does the rest).

**Position sizing**
- Capped fractional Kelly: at most 0.25 Kelly, and never more than 1 MNQ (user 2026-11-30). **Kelly and the drawdown scaler are computed and logged on every trade but do not change size while the 1 MNQ cap stands.**
- Scale size by EV confidence (how narrow the confidence interval is).
- Drawdown scaler: reduce size by 25% for every 25% of the $2,000 trailing allowance used from the equity peak. Restore size gradually as equity recovers.
- Round to whole contracts using the Appendix A rounding rule. Never exceed the risk cap, and if the result is 0, skip the trade.

## 7. Phase 5 — Self-Correction Loop

### 7.1 Trade journal
Log every trade (paper and live): setup, timestamp, regime tags, time bucket, entry/exit, planned vs. actual R, slippage, hold time, exit reason, the EV at entry, and the size multiplier.

### 7.2 Loss diagnosis (after each loss, automatic and deterministic)
The code assigns labels using fixed, quantitative rules, checked in the order below; the first match wins. An LLM may write a narrative in the daily summary, but **only these coded labels drive automatic adjustments.**

| Label | Quantitative rule | Action |
|---|---|---|
| **Code/data error** | Replaying the day through the backtest engine gives a different signal or entry than live | Halt that setup and flag a bug |
| **Bad execution** | Slippage > 2 ticks beyond the model, or fill latency > 15,000 ms (the REALISTIC band's delay) | Not counted against the setup. Feeds the slippage model |
| **Regime shift** | The regime at entry differs from the regime measured 30 min later | Count it in the regime-transition stats. Review if it happens often |
| **Marginal trigger** | The setup's trigger-quality score (e.g. distance past the level, volume confirmation) is in the bottom 25% historically | Count it. If marginal triggers show negative expectancy, raise that setup's minimum quality score |
| **Normal variance** | None of the above | **No change**. Update stats only |

### 7.3 What the system MAY change automatically (bounded)
- Throttle or disable a setup in a specific bucket when its rolling expectancy's upper confidence bound drops below 0
- Re-enable it only after shadow (paper) tracking shows recovery. Use **Thompson sampling** on the bucket's Beta posterior: draw p from the posterior each day, and re-enable at reduced size when P(edge>0) ≥ 0.70 across the draws. This keeps exploring paused setups without risking real capital (Russo et al. 2018).
- Adjust size multipliers and EV thresholds, by no more than ±20% per adjustment and at most once per 30 bucket trades or once per day, whichever is rarer
- Require at least 30 trades in a bucket (or a fire-rate-scaled floor, hr-072) before adjusting it

### 7.4 What it may NOT change without my approval
- Risk limits, circuit breakers, or stop logic
- Adding new setups. These must go through the Phase 2 pipeline.
- Anything that increases maximum risk

### 7.5 Edge-decay monitoring
- Compare live expectancy to the backtest confidence interval for each setup.
- **Change-point detection:** run a CUSUM on each setup's trade-by-trade R (Page 1954), or Bayesian online change-point detection (Adams & MacKay 2007). This catches a sudden break in an edge faster than waiting for confidence intervals to drift. When it fires, the setup gets the same flag-and-halve action.
- If live results fall below the lower bound over 30 trades, flag the setup, cut its size by half, and notify me.
- Re-run Phase 2 discovery on new data every month.

### 7.6 Live ↔ backtest reconciliation (daily)
- Replay each paper/live day through the backtest engine. Compare signals, entries, exits, and fills.
- Any signal mismatch is a bug. Fill differences update the slippage model.

## 8. Phase 6 — Circuit Breakers (hard-coded)

- Daily max loss: derived, not hand-set (user 2026-11-30). `scripts/lib/pass_race.py` picks the daily stop that maximizes the odds of passing the $2,000 trailing / $3,000 target race, using the model's own trade history; recomputed monthly with Phase 2 re-discovery. When hit: flatten all positions and stop trading for the day
- No losing-streak pause (user 2026-11-30): each loss already lowers the setup's posterior at once, and the §7.5 change-point alarm halves or halts a broken setup. A count-based pause would be a hand-set rule on top of the probabilities.
- **No trade-count cap** (user 2026-11-30: the model fires as much or as little as the probabilities say; only the loss limits and news rule restrict it)
- No new entries within the measured `event_window_profile` window (at least 2 minutes) of scheduled tier-1 news, unless the setup is specifically a news setup
- Open positions before tier-1 news: flatten 1 min before. Use the same rule in backtest and live.
- RTH positions: flatten by 15:50 ET, before the MOC imbalance releases, unless overnight holds are explicitly allowed. If a validated MOC-flow setup exists, it gets its own explicit exception and exit rule.
- Globex positions (in scope, user 2026-11-30) follow their own tested exit; no new entries 16:00-18:00 ET (cv-058).
- Kill switch: one command or flag halts all trading immediately

## 9. Phase 7 — Paper → Live Promotion 🛑

Go live only when **all** of these hold:
- ≥ 50 paper trades or 4 weeks, whichever is longer
- Paper expectancy is within the backtest confidence interval
- Paper max drawdown is within the backtest's 95th-percentile drawdown
- No unresolved execution bugs
- **I explicitly approve**

Start live at the minimum size (1 MNQ) and scale up only after 100 live trades and the user's explicit OK (1 MNQ cap stands until then).

## 10. Deliverables

- Config file holding every threshold in this spec. No magic numbers in code.
- Research module with a reproducible edge report
- Backtest/replay engine
- Decision engine, self-correction loop, and circuit breakers
- Unit tests covering sizing, circuit breakers, look-ahead checks, and loss labeling
- A daily summary covering: trades, P&L in $ and R, loss labels, every automatic adjustment with its reason, and edge-decay flags
- A `CHANGELOG` of every parameter change and its justification

## 11. Agent Rules of Conduct

- Treat existing code, setups, and parameters as **unproven hypotheses**, not as truth.
- Never peek at the holdout. Never tune on test data. Report every variant you tried.
- Report failures and null results as clearly as successes.
- If data is missing for a hypothesis (e.g. order flow), skip it and say so. Don't approximate it silently.
- Ask when something is ambiguous. Stop at every 🛑.
- When implementing a method from Appendix B, cite the reference in the code's docstring. **Never invent citations.** If you're unsure a reference says what's claimed, say so.

---

## Appendix A — Statistical Model (implement exactly)

**Buckets:** setup × regime × time window. These are the units the model learns about.
- Choose the bucket dimensions from Phase 2 results. Use the 2–3 variables that most change each setup's expectancy (e.g. ATR percentile, time window, position vs. the Globex range). Don't use every variable, because too many slices leaves too few trades per bucket.
- The other variables still count, in three ways:
  - (a) **Hard filters:** news windows, trading hours.
  - (b) **Setup triggers:** Globex high/low, VWAP, prior day levels.
  - (c) **Phase 3 meta-label model features:** if adopted, it weighs all of them together for each trade.
- **Decision snapshot:** log every variable at decision time with each trade, whether it was used or not, so later research can test them.

**Hierarchy:** global → setup → bucket. A bucket's prior is its parent's estimate, with strength `k_prior` = 30 equivalent trades. A sparse bucket therefore borrows from its setup's overall stats.

**Win probability (Beta-Binomial):**
- Prior: `α₀ = p_parent × k_prior`, `β₀ = (1 − p_parent) × k_prior`. Backtest priors are capped at 50 equivalent trades, because live results usually come in worse than backtests.
- Update: win → `α += 1`; loss → `β += 1`.
- Recency decay is **time-based, not trade-count-based**. Each trade's weight is `0.5^(age_in_trading_days / H)`, with half-life `H` = 90 trading days, so busy and quiet buckets forget at the same calendar rate. Effective counts never decay below the parent prior.

**Payoff (in R):**
- Average win `W` and average loss `L` are shrunk toward the parent: `(k·parent + n·bucket) / (k + n)`. Recency weighting is the same as above.

**EV and confidence:**
- `EV = p·W − (1−p)·L − cost_R`
- Breakeven win rate: `p* = (L + cost_R) / (W + L)`
- Confidence: `P(edge>0) = P(p > p*)`, read from the Beta posterior.

**Gate & sizing:**
| P(edge>0) | Action |
|---|---|
| ≥ 0.80 | Full size (1 MNQ) |
| 0.60–0.80 | Half size (at 1 MNQ: shadow only) |
| < 0.60 | No live trades; shadow (paper) only until it recovers to ≥ 0.70 |

- Base size = min(0.25 × Kelly, max risk per trade), where `Kelly = p − (1−p)/(W/L)`. Then multiply by the gate multiplier and the drawdown scaler.
- **Rounding:** compute the exact fractional size in contracts, then round to the nearest whole MNQ.
  - If rounding up would break max % risk per trade, round down instead.
  - If the result is 0, skip the trade.
  - Use NQ only when size is ≥ 10 MNQ and NQ doesn't break the risk cap.

**Loss-label routing:**
- **Normal variance / regime shift / marginal trigger:** update the bucket stats as usual.
- **Bad execution:** do **not** count it against the setup's win rate. Feed it into the slippage model, and flag it if it repeats.
- **Code/data error:** exclude it from all stats and halt the setup until the bug is fixed.

---

## Appendix B — Research Basis & Context

> Why each part of this spec exists, and what it's based on. Citations are listed from memory, so verify exact titles and years before relying on one. SSRN papers are working papers, not peer-reviewed. Evidence strength: **Strong** = many peer-reviewed results; **Moderate** = a few peer-reviewed results or strong theory; **Practitioner** = industry experience, not much academic testing.

### B.1 Overfitting & multiple testing → §4.3, §4.4 *(Strong)*

**Context:** If you test enough rule variants on the same data, some will look profitable by pure chance. This is the main reason retail and even professional backtests fail live. Every guard in §4 (holdout, FDR, deflated Sharpe, PBO, t ≥ 3) exists to tell real edges apart from lucky ones.

| Reference | Key finding | Used in |
|---|---|---|
| Bailey, Borwein, López de Prado & Zhu (2014), *Pseudo-Mathematics and Financial Charlatanism*, Notices of the AMS | Testing just a few dozen variants on a few years of data can produce a high in-sample Sharpe from noise alone | Holdout, variant counting |
| Bailey, Borwein, López de Prado & Zhu (2017), *The Probability of Backtest Overfitting*, Journal of Computational Finance | CSCV method: estimates how likely the in-sample "best" variant underperforms out-of-sample | PBO criterion |
| Bailey & López de Prado (2014), *The Deflated Sharpe Ratio*, Journal of Portfolio Management | Adjusts the Sharpe ratio for the number of trials and for skewed, fat-tailed returns | Edge report |
| Harvey, Liu & Zhu (2016), *…and the Cross-Section of Expected Returns*, Review of Financial Studies | After hundreds of published factors, new findings should clear t ≈ 3.0, not 2.0 | t ≥ 3 hurdle |
| Harvey & Liu (2015), *Backtesting*, Journal of Portfolio Management | Practical haircuts to backtested Sharpe ratios for multiple testing | Expectations setting |
| Sullivan, Timmermann & White (1999), *Data-Snooping, Technical Trading Rule Performance, and the Bootstrap*, Journal of Finance | Thousands of technical rules: apparent profits mostly disappear after data-snooping correction and out-of-sample | Why existing setups get no special treatment |
| White (2000), *A Reality Check for Data Snooping*, Econometrica | Bootstrap test of whether the best rule beats a benchmark, given everything tried | Permutation logic |
| Hansen (2005), *A Test for Superior Predictive Ability*, Journal of Business & Economic Statistics | A more powerful version of White's test | SPA test |
| Romano & Wolf (2005), *Stepwise Multiple Testing as Formalized Data Snooping*, Econometrica | Identifies *which* of many correlated strategies are truly significant | Stepdown test |
| Benjamini & Hochberg (1995), JRSS Series B | Controls the expected share of false discoveries | FDR q < 0.10 |

### B.2 Edge decay & adaptive markets → §4.4, §7.5 *(Strong / Moderate)*

**Context:** Even real edges shrink over time as others find and trade them. This is why out-of-sample results must keep at least 50% of in-sample performance, and why live monitoring and monthly re-discovery are required.

| Reference | Key finding | Used in |
|---|---|---|
| McLean & Pontiff (2016), *Does Academic Research Destroy Stock Return Predictability?*, Journal of Finance | Returns fall about 26% out-of-sample and about 58% after publication | OOS ≥ 50% of IS |
| Lo (2004), *The Adaptive Markets Hypothesis*, Journal of Portfolio Management | Edges appear and fade as market participants and conditions change | Whole adaptive layer |
| Page (1954), *Continuous Inspection Schemes*, Biometrika | CUSUM: fast detection of a shift in a process mean | Change-point detection |
| Adams & MacKay (2007), *Bayesian Online Changepoint Detection*, arXiv | Online probability that a regime break just happened | Change-point detection |

### B.3 Bayesian shrinkage & adaptive learning → Appendix A, §7.3 *(Strong)*

**Context:** A setup's win rate after 10 trades is mostly noise. Shrinking it toward the setup's or system's overall average gives more accurate estimates than raw numbers. This is the core of how the system self-corrects without overreacting.

| Reference | Key finding | Used in |
|---|---|---|
| Efron & Morris (1975), *Data Analysis Using Stein's Estimator and Its Generalizations*, JASA | Early-season batting averages shrunk toward the league average predict end-of-season averages much better than raw averages do. This is the same problem as early win rates. | Hierarchical shrinkage |
| Gelman et al., *Bayesian Data Analysis* (3rd ed.) | Standard reference on hierarchical Beta-Binomial models | Bucket hierarchy |
| Russo, Van Roy, Kazerouni, Osband & Wen (2018), *A Tutorial on Thompson Sampling*, Foundations & Trends in ML | Balances exploring uncertain options against using known good ones | Re-enabling paused setups |

### B.4 Position sizing → §6, Appendix A *(Strong)*

**Context:** Full Kelly sizing grows capital fastest *if your estimates are exact*. Estimates never are, and overbetting is far more damaging than underbetting. Fractional Kelly, volatility scaling, and cutting size in drawdowns trade a little growth for much lower risk of ruin.

| Reference | Key finding | Used in |
|---|---|---|
| Kelly (1956), *A New Interpretation of Information Rate*, Bell System Technical Journal | The bet size that maximizes long-run growth | Kelly formula |
| Thorp (2006), *The Kelly Criterion in Blackjack, Sports Betting and the Stock Market*, Handbook of Asset & Liability Mgmt | Practical use of Kelly; why fractional Kelly is preferred | 0.25 Kelly cap |
| MacLean, Thorp & Ziemba (2011), *The Kelly Capital Growth Investment Criterion* (book) | Fractional Kelly greatly cuts drawdowns for a modest loss of growth | 0.25 Kelly cap |
| Grossman & Zhou (1993), *Optimal Investment Strategies for Controlling Drawdowns*, Mathematical Finance | The optimal response to drawdowns is to reduce exposure | Drawdown scaler |
| Moreira & Muir (2017), *Volatility-Managed Portfolios*, Journal of Finance | Scaling exposure inversely to volatility improves risk-adjusted returns | Volatility-scaled sizing |
| Carver (2015), *Systematic Trading* (book) | Practitioner framework for volatility targeting and sizing | Practical implementation |

### B.5 Behavioral risk & circuit breakers → §1, §8 *(Moderate)*

**Context:** The worst thing a trader can do after losses is press harder to get it back. Even professionals do it. Hard-coded circuit breakers and anti-martingale sizing take that impulse out of the loop.

| Reference | Key finding | Used in |
|---|---|---|
| Coval & Shumway (2005), *Do Behavioral Biases Affect Prices?*, Journal of Finance | CBOT futures traders with morning losses took **more** risk in the afternoon | Consecutive-loss pause, no martingale |
| Locke & Mann (2005), *Professional Trader Discipline and Trade Disposition*, JFE | Professional futures traders hold losing trades too long | Hard stops |
| Kahneman & Tversky (1979), *Prospect Theory*, Econometrica | People take more risk when facing losses | The rationale for all of §8 |
| Barber, Lee, Liu & Odean (2014), *The Cross-Section of Speculator Skill: Evidence from Day Trading*, Journal of Financial Markets | Most day traders lose. A small group shows persistent skill. | Base-rate realism |
| Chague, De-Losso & Giovannetti (2019), *Day Trading for a Living?*, SSRN | About 97% of persistent Brazilian futures day traders lost money | Base-rate realism |

### B.6 Intraday patterns → §4.2 hypotheses *(Moderate → Practitioner)*

**Context:** These are documented starting points, **not proven NQ edges**. Most of the research uses SPY or S&P futures, so every one must be re-tested on NQ under §4.

| Reference | Key finding | Used in |
|---|---|---|
| Gao, Han, Li & Zhou (2018), *Market Intraday Momentum*, JFE | The first half-hour return predicts the last half-hour return (SPY) | Intraday momentum hypothesis |
| Baltussen, Da, Lammers & Martens (2021), *Hedging Demand and Market Intraday Momentum*, JFE | Intraday momentum across many futures, linked to options dealers' gamma hedging | Intraday momentum, gamma regime |
| Lucca & Moench (2015), *The Pre-FOMC Announcement Drift*, Journal of Finance | Large average S&P gains in the 24 hours before FOMC announcements | Pre-FOMC hypothesis |
| Andersen, Bollerslev, Diebold & Vega (2003, AER; 2007, JIE) | Futures respond to macro surprises within minutes, with a volatility spike | News blackout, news slippage |
| Admati & Pfleiderer (1988), RFS; Andersen & Bollerslev (1997), J. Empirical Finance | Volume and volatility follow a U-shape through the day | Time-of-day buckets |
| Heston, Korajczyk & Sadka (2010), *Intraday Patterns in the Cross-Section of Stock Returns*, Journal of Finance | Returns repeat at the same half-hour of the day across days | Time-of-day hypotheses |
| Ni, Pearson & Poteshman (2005), *Stock Price Clustering on Option Expiration Dates*, JFE | Prices pin to strikes on expiration days | OPEX hypothesis |
| Lou, Polk & Skouras (2019), *A Tug of War: Overnight Versus Intraday Expected Returns*, JFE | Overnight and intraday returns behave differently | Globex vs. RTH split |
| Holmberg, Lönnbark & Lundström (2013), Finance Research Letters | Opening range breakout profitability in futures | ORB hypothesis |
| Zarattini & Aziz (2023–24), ORB / intraday momentum papers, SSRN | ORB and intraday momentum results on US equities/SPY, net of costs | ORB, momentum (working papers) |
| Crabel (1990); Dalton, *Mind Over Markets*; Steidlmayer (Market Profile) | Opening range, initial balance, value area concepts | Session-structure hypotheses *(Practitioner)* |

### B.7 Machine learning & validation → §5 *(Moderate)*

**Context:** Standard ML practice (random train/test splits) leaks future information in time series and overstates accuracy. Purging and embargoing fix this. Meta-labeling uses ML only to filter setups that are already validated, never to invent direction calls.

| Reference | Key finding | Used in |
|---|---|---|
| López de Prado (2018), *Advances in Financial Machine Learning* (book) | Meta-labeling, triple-barrier labels, purged and embargoed k-fold cross-validation | Phase 3, event-study labels |
| López de Prado (2020), *Machine Learning for Asset Managers* (book) | Feature importance and avoiding false discoveries with ML | Feature selection |

### B.8 Execution & microstructure → §3 cost model *(Strong)*

**Context:** Backtests assume you get the price you see. Live markets charge spread, slippage, and impact, especially when liquidity disappears around news. Underestimating costs is the most common reason a "profitable" backtest loses live.

| Reference | Key finding | Used in |
|---|---|---|
| Almgren & Chriss (2000), *Optimal Execution of Portfolio Transactions*, Journal of Risk | Framework for execution cost and market impact | Slippage model |
| Kirilenko, Kyle, Samadi & Tuzun (2017), *The Flash Crash*, Journal of Finance | E-mini liquidity can disappear in seconds | News penalty, kill switch |
| Hasbrouck (2007), *Empirical Market Microstructure* (book) | Spreads, price impact, measurement | Slippage calibration |
| Aronson (2006), *Evidence-Based Technical Analysis* (book) | Data-mining bias and statistical testing of trading rules, for practitioners | Overall methodology |

### B.9 Honest bottom line

- **Strongly supported:** the *process*, meaning anti-overfitting tests, shrinkage, fractional sizing, circuit breakers, and cost realism.
- **Weakly supported:** any *specific* NQ intraday edge. Peer-reviewed NQ-specific evidence is thin, and many popular patterns (initial balance, VWAP bands, Globex levels) are practitioner lore.
- **What follows:** the spec treats every pattern as a hypothesis, and expects most of them to fail. That's normal and healthy.
