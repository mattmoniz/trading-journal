# Book methods notes: what the trading-system books add to what we already do (2026-12-04, wake-ups 1-3; FINAL)

Sources actually read: Narang, *Inside the Black Box* (2009, user-supplied PDF), Halls-Moore, *Successful Algorithmic Trading* (user-supplied
PDF), Carver's own open-source documentation of his book's methods (`pysystemtrade/docs/backtesting.md`, read via the raw GitHub file; a code
guide, not the book), and Chan, *Quantitative Trading* (2008; a copy in the user's Downloads folder since 2026-11-24, found and read at
wake-up 3, section 6). Not read: Davey, Kaufman, Kissell x2, Johnson (no copies on this machine; no pirated copies fetched). Lines marked
**[memory]** are Claude's recollection of the author's published method, not checked against a source in this session. Candidates only:
nothing here is a prereg.

## 1. Mapped to what we already do
| Book method | Ours | Status |
|---|---|---|
| Narang: alpha / risk / cost / portfolio / execution separated | stat model (alpha), T5A size + vol rules (risk), Lucid cost model, B0 gates (portfolio), fill sim (execution) | have it |
| Narang: trend vs reversion by horizon; act when two signals agree (Exh. 3.4, 3.9) | rows 276 / 277 (regime switch) | tested: backwards, then a weak null |
| Halls-Moore: Hurst / variance ratio, ADF before mean-reversion | row 59 VR by clock, row 276 VR(6) | tested |
| Halls-Moore / Davey: walk-forward, out-of-sample, Monte Carlo of results | yearly walk-forward folds, sealed year, vault, day-block bootstrap, placebos | have it (stricter than the books) |
| Carver: forecast scaled to an average absolute value of 10, capped at 20 (pooled median of abs forecasts) | s_lean / pred are unscaled; we trade sign only | **candidate** (section 2) |
| Carver: forecast weights equal or handcrafted, then a diversification multiplier | one model per question; no combination of the confirmed pieces | **candidate** |
| Carver: volatility targeting, fixed notional capital, rounding to whole contracts, buffering (trade only outside a ~10% band, to its edge) | Lucid: fixed 1 contract; T5A / VIX1D size forecasts unused for sizing | **candidate** |
| Carver: costs in Sharpe-ratio units x turnover; drop rules whose cost exceeds a ceiling (`ceiling_cost_SR`, example 0.13 annual SR) | costs in ADR20 units per trade | partly; see 2c |

## 2. Candidates suggested by the books for the one confirmed direction signal (row 279's daily lean)
a. **Forecast strength, not just sign.** Carver trades in proportion to a scaled, capped forecast. Ours takes sign(s_lean) on every block.
   With a 1-contract floor this becomes: trade only when |scaled forecast| is large (e.g. above 10 of a 0-20 scale) and stand aside
   otherwise. Fewer trades, the same cost per trade, a higher edge per trade if strength carries information (row 230 tried "strongest 5%"
   on v2 and kept skill but not profit on ES: a warning, not a verdict for the daily lean).
b. **Volatility-scaled size within Lucid's limits.** Position = forecast / 10 x (daily cash risk target / one contract's daily $ risk)
   **[memory: Carver's formula]**. At 1 MES minimum it reduces to: 0, 1 or 2 MES depending on forecast and today's size forecast (T5A /
   VIX1D-VIX, both confirmed). This is the one place our confirmed SIZE skill could earn something without options: lower exposure on days
   we know will be wide, which matters for a trailing-drawdown account.
   *Checked 12-04 (wake-up 2) against Carver's free pysystemtrade `docs/backtesting.md`:* the average position is "the ratio of target
   volatility vs volatility of instrument" (`get_average_position_at_subsystem_level`), the average absolute position is "what we get with a
   forecast of 10", defaults `percentage_vol_target: 16.0` on `notional_trading_capital`. The formula above matches; the [memory] mark is
   lifted for 2b.
c. **Cost speed limit.** Spend no more than about a third of the expected Sharpe on costs **[memory: Carver]**. Daily lean at today's
   ranges: ~0.02 ADR20 gross per day vs ~1 point cost = ~0.002 ADR20 at a ~500-point median ADR: about a tenth: inside the limit. At
   2014-19's ~66-point ranges it was about half: outside it (which is why that era's one-position form lost).
d. **Buffering** (trade only when the target position leaves a band) cuts flips of a slowly moving daily signal. *Checked 12-04 (same doc):*
   "forecast buffering" sizes the band from the average absolute position and, outside it, trades "to the nearest edge of the buffer, rather
   than going to the optimal position". With a 0-2 MES range the band is about one contract wide, so it mostly decides when 1 becomes 2.

## 3. What the books cannot fix
None of the methods creates an edge; they size and combine edges that exist. The program now has one replicated direction signal (row 279,
small) and replicated size skill. The books' tools apply to those two only.

## 4. Wake-up 2 (2026-12-04 14:2x ET)
- No new PDFs uploaded since wake-up 1 (searched the repo and home folders), so Chan / Davey / Kaufman / Kissell / Johnson are still unread.
- Free author material checked: Carver's `docs/backtesting.md` (sizing 2b and buffering 2d now source-checked) and his blog post
  "Optimising weights with costs" (2016-05, linked from the docs). Neither states the "spend at most a third of the Sharpe ratio on costs"
  speed limit, so 2c stays **[memory]**; the docs' own cost rule is `ceiling_cost_SR: 0.13` (drop a rule whose costs exceed 0.13 annual SR),
  which is the checkable version to use if 2c ever goes into a prereg.
- Still candidates only: nothing here is a prereg (wake-up scope: no new direction tests, no option 2/3 preregs).

## 5. Wake-up 3 (2026-12-04 19:20-19:28 ET): Chan found and read
- Correction to sections 1 and 4: "no copies uploaded" was wrong for Chan. `quanttradingbook.pdf` (Chan, *Quantitative Trading: How to
  Build Your Own Algorithmic Trading Business*, Wiley 2008, 204 PDF pages) has been in the user's Windows Downloads folder since
  2026-11-24. Wake-ups 1 and 2 searched the repo and the Linux home only, and for files newer than a date, so they missed it.
- Read in a throwaway environment outside the project (the file copied to its own folder, text extracted in isolated mode, then the copy,
  the extract and the environment deleted). Read closely: backtesting pitfalls (pp. 50-66), transaction costs (pp. 22-23, 60-65),
  execution and paper trading (pp. 87-92), money and risk management (pp. 95-108), the special topics on mean reversion vs momentum,
  regime switching, exits and high-frequency trading (pp. 116-126, 140-143, 151-153). Skimmed only: cointegration, factor models,
  seasonal trades, MATLAB listings. Page numbers are the book's own.
- No other listed book is on the machine by file name (Davey, Carver, Kaufman, Kissell, Johnson). Not on the list and not opened: other
  trading titles in the same folder (a Wyckoff-method book, Steidlmayer on Market Profile, an Ehlers book, a futures-market guide).

## 6. Chan, *Quantitative Trading*: mapped to what we already do
| Chan (page) | Ours | Status |
|---|---|---|
| Look-ahead check: run on all data, cut the last N days, rerun; the positions must be identical (pp. 51-52, 59) | every runner's "causal" selftest (change later bars, readings up to t must not move); bar-start rule cv-118; hr-020 | have it |
| At most ~5 free parameters; about 252 data points per free parameter (p. 53) | frozen preregs with few fixed choices; 9 years of minutes / every trade | have it |
| Out-of-sample: tune on the first part, test on the later part (test at least a third of the training size); never tune on the test set (pp. 53-54, 60) | explore window, sealed year spent once per family, vault, yearly walk-forward, ledger of looks, Holm | have it (stricter) |
| "Parameterless" models: every threshold re-estimated in a moving lookback window (pp. 54-55, 126) | hr-003: every cutoff is a rolling percentile of the prior 20 sessions | have it |
| Sensitivity: drop conditions one by one, keep the simpler model if the test set does not suffer; then split capital across neighbouring parameter values (p. 60) | halves / splits reported with every test, grid-cell checks hr-044 / hr-045 | partly; averaging across parameter values is a **candidate** (c) |
| Paper trading is the real out-of-sample test; compare paper trades with the backtest's trades to find bugs and look-ahead (pp. 55, 89-90) | Sim1, SHADOW logs, replay-vs-live parity (golden replay, T5A parity), fire_sim live gap | have it |
| A published strategy: the time since publication is a genuine out-of-sample period (p. 55) | the 12-03 edge plan tested published effects on later data (rows 259-275) | have it |
| Costs: half the spread plus commission per trade; "about 1 basis point" for ES; his S&P 500 version of a published one-day reversal model (published Sharpe 4.47 before costs) goes from 0.25 before costs to -3.19 after 5 basis points a trade (pp. 23, 61-66) | 1 tick each side + the Lucid fee in every ride; NQ about 1 point a round trip | have it; today's tick results died on exactly this (rows 286-291: +$3 a trade at best) |
| Live worse than backtest: check bugs, trades vs backtest trades, costs; then data-snooping (strip rules and see if it survives) and regime shifts (pp. 90-92) | the 11-25 / 11-26 Sim1 reviews, exec ledger, era tables in every result | have it |
| Kelly: leverage f = mean / variance per strategy, F = C^-1 M across strategies; trade half of it; cap it by (tolerable one-period drawdown) / (worst historical one-period loss); re-estimate on about six months for one-day holds (pp. 97-106) | fixed 1 contract; Position Size & Halts rules; Lucid's $2k trailing loss | **candidate** (a, d) |
| Model risk: let size fall gradually to zero as the trailing mean decays, rather than shutting a model off after a drawdown (p. 107) | binary on / off switches (S2 day switch, step-down); row 285 D's Bayes switch did not pass | **candidate** (a) |
| Stop losses only help in a momentum regime; for reversion trades a stop "often means you are exiting at the worst possible time" unless news changed the regime (pp. 106-107, 143) | 11-26 exit work: exits are not the edge, long-held trades win; fades carry stops for the drawdown rule, not for edge | consistent with ours |
| Exits: fixed holding period by default; for reversion, the half-life ln 2 / theta from an Ornstein-Uhlenbeck regression on ALL bars, plus the mean as target; or the latest opposite entry signal (pp. 140-143) | fixed 120-minute rides; 60-minute no-progress exit (forward); flip exit failed | half-life from all bars is a **candidate** (b) |
| Momentum comes from slow diffusion of news and, "probably" most often at short horizons, from a large order worked incrementally; competition shortens the horizon over which it lasts (pp. 117-119) | today: one-sided flow and "moves easily" continue a little, absorbed pushes do not reverse, and the effects shrink after 2023 (rows 286-291) | consistent with ours |
| Markov / hidden-Markov regime models are "generally useless for actual trading" (constant transition odds); volatility regimes are the forecastable kind, which helps options traders, not direction (pp. 120-121) | size is forecastable (T5A, VIX1D / VIX), direction is not; rows 285 C and 289 C: a break is not visible beyond activity + clock | same conclusion |
| Intraday ("high-frequency" in his loose sense): more bets give a higher Sharpe; needs bid / ask and sometimes order-book history; costs decide; often only live trading tests it (pp. 151-153) | 10-year tick store with the aggressor side, ~100 sessions of order book; seconds-scale signals real but below costs (rows 130, 196, 288) | have the data; same finding |
| Equity seasonals have faded; once-a-year trades are hard to validate (pp. 143-151). Pairs / cointegration (pp. 126-133) | rows 272 / 274 (calendar, flow calendar), row 266 (NQ / ES / RTY spreads): NOT SHOWN | tested |

**Candidates from Chan (not preregs):**
a. **Trailing-Kelly step-down as the on / off rule.** Size from the trailing mean / variance of a setup's own results (half-Kelly), so
   it shrinks smoothly to zero as results decay and grows back when they return. Our switches are binary. A tournament-challenger idea.
b. **Half-life time limit for the fades.** Estimate how fast price reverts to the level from all bars (the regression on p. 141) and use
   that as the time limit, instead of a limit chosen from the few trades.
c. **Average over neighbouring parameters.** When a rule survives, split size across nearby settings rather than the single best cell.
d. **Contracts from the worst day.** Contracts = (drawdown we can tolerate in one period) / (worst historical one-period loss of the
   rule at 1 contract): for a $2k trailing-loss account this sets the size directly. Check it against the Position Size & Halts rules.

## 7. What the books cannot fix (unchanged), and final status
- None of these methods creates an edge; they size, combine and protect edges that exist. Chan says the same of his own examples: the
  simple published ones fade as others trade them, and the work is finding the special conditions where an effect is strong enough to
  survive costs (pp. 65, 117).
- Read: Narang, Halls-Moore, Chan, Carver's free documentation. Not read: Davey, Kaufman, Kissell (two), Johnson.
- Still **[memory]**: Carver's "at most a third of the Sharpe ratio on costs" (2c). Everything else in this file is source-checked.
- Nothing here is a prereg (wake-up scope: no new direction tests, no option 2 / 3 preregs).

## 8. Pending on the user
- Davey / Kaufman / Kissell / Johnson: read only if the user supplies copies they own. The same for the other trading books in the
  Downloads folder (not on the list, not opened).
- The section 2 candidates (and 6a-6d) go into the PROP-form prereg for row 279 only if the user wants them; that prereg needs the
  user's Lucid facts (18:00 re-entry, drawdown and target, consistency rules, fees).

