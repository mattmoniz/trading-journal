# Book methods notes: what the trading-system books add to what we already do (2026-12-04, wake-up 1)

Sources actually read: Narang, *Inside the Black Box* (2009, user-supplied PDF), Halls-Moore, *Successful Algorithmic Trading* (user-supplied
PDF), Carver's own open-source documentation of his book's methods (`pysystemtrade/docs/backtesting.md`, read via the raw GitHub file; a code
guide, not the book). Not read: Chan, Davey, Kaufman, Kissell x2, Johnson (no copies uploaded; no pirated copies fetched). Lines marked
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

## 5. Pending
- Chan / Davey / Kaufman / Kissell / Johnson: read only if the user uploads copies they own.
- The section 2 candidates go into the PROP-form prereg for row 279 only if the user wants them; that prereg needs the user's Lucid facts.
