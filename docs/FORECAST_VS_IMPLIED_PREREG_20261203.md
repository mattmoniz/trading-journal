# Does our size information beat what the options market already prices for the next day? Pre-registration (row 260)

Status: FROZEN 2026-12-03 ~08:50 ET, before any outcome of this question was read. User go 2026-12-03 ~08:00 ET ("I'm a go on step 2 3
and 5", decision `edge_plan_20261203`, step 5). Family / claim: `forecast_vs_implied_20261203`. Script: `scripts/edge_plan/forecast_vs_implied.py`.
Paper check only: nothing here trades. Design critique: Claude (Gemini paused), section 7.

## 1. Why, in plain words
The app's proven edge is knowing how BIG moves will be. In futures that only pays when multiplied by a direction edge. Options pay
directly for size: a straddle bought when the market underprices tomorrow's move earns, one sold when it overprices earns. That only works
if our size information knows something the option price does not already contain. VIX1D (Cboe, from 2022-05) is the market's price of
the next day's S&P 500 move. The question: does our day-size information (recent realized moves, and the VIX1D / VIX ratio the app
confirmed in row 163) predict when VIX1D will turn out too low or too high?

## 2. Data
- `iv_daily_history`: VIX1D and VIX daily closes (16:15 ET), 2022-05-13 on.
- ES stitched front-month 1-minute bars (`scratch/stat_model/stitched_1m_ES.parquet`) as the S&P 500 proxy.
- Day t = a date with both closes. Window(t) = 16:15 ET on t to 16:00 ET on the next such date (the life of a next-day option bought at
  the close). Excluded: a window that spans a contract roll; a window with under 80% of its 5-minute buckets.

## 3. Quantities (frozen)
- RV(t) = sum of squared 5-minute log returns of ES over window(t) (last close in each 5-minute bucket; the 17:00-18:00 halt gap and
  weekend gaps count as one return each, as an option holder bears them).
- IV2(t) = (VIX1D_t / 100)^2 / 252. (The scale constant cancels in every test below.)
- y(t) = log RV(t) - log IV2(t): how far realized came out above (+) or below (-) what was priced.
- Straddle proxy: s(t) = |log P(16:00, t+1) - log P(16:15, t)| / sqrt(IV2(t)), the move in units of the priced move.
- Inputs at 16:15 on t (all known then): x1 = log RV(t-1) (the window that ended 16:00 on t), x2 = log mean RV(t-5..t-1),
  x3 = log mean RV(t-22..t-1), x4 = log IV2(t), x5 = log(VIX1D_t / VIX_t), w = 1 if window(t) spans a non-trading day.

## 4. Models and tests
- M: OLS y ~ 1 + x1 + x2 + x3 + x4 + x5 + w. BASE: y ~ 1 + w (implied is right up to a constant premium, calendar-aware).
- Walk-forward: at each month start fit both on every earlier eligible day (at least 250), predict that month. Sealed year
  2025-05-17..2026-06-14 is neither fitted nor scored (only with the user's explicit go).
- P1 (gate): out-of-sample R2 = 1 - SSE_M / SSE_BASE > 0, one-sided Diebold-Mariano on e_BASE^2 - e_M^2 with Newey-West (lag 5), p < 0.05.
- P2 (economic, must be > 0 for PASS): rank each day's M prediction against the previous 120 out-of-sample predictions (at least 60);
  TOP = rank >= 2/3, BOTTOM = rank < 1/3. Spread = mean s(t) on TOP - mean s(t) on BOTTOM; moving-block bootstrap CI (10-day blocks).
- PASS = P1 and P2 > 0. Reported, never gating: the same with RV / IV2; a straddle P&L proxy in % of premium (premium = sqrt(2/pi) x
  priced move): always-buy, TOP-buy, BOTTOM-sell, TOP-buy + BOTTOM-sell; variants M without x5 and x5 alone; coefficients; by year.

## 5. Next-step tree (co-022)
- PASS: our size information predicts option mispricing. Not tradeable in a futures evaluation. Next: the user decides whether options
  are in scope; if yes, buy real SPX / NDX 0-1DTE option quotes and re-test with real spreads before any paper trading.
- FAIL: the option market already prices what we know about size; the options fork is closed; size stays a risk / direction-multiplier
  input (NOT SHOWN with the MDE in OOS R2 terms).

## 6. What this does not do
No orders, no Sim1 change, no option data purchase.

## 7. Design critique (Claude, before any outcome)
1. VIX1D is a model-free variance index (like a variance swap), not an at-the-money straddle price: P1 is in variance terms (matches the
   index); the straddle proxy is secondary and approximate.
2. Timing: everything in the inputs is known by 16:15 on t; the window starts at 16:15. No lookahead (hr-020).
3. Calendar: weekend / holiday windows are longer; both M and BASE get w, so M is not credited for knowing the calendar.
4. Known events (FOMC, CPI) are priced by options and unknown to M: this penalizes M, so a PASS is conservative on that point.
5. Basis: ES vs SPX differ by carry and an overnight session; realized ES variance is a close proxy for SPX's over the option's life.
6. Sample: VIX1D starts 2022-05; minus the sealed year and the 250-day warm-up, about 600 scored days. An OOS R2 of a few percent is
   detectable; a smaller one is reported with its MDE, not called proof of nothing.
7. Costs: no option quotes; the P&L proxy is gross. A P2 spread smaller than typical short-dated option spreads would not survive trading.

## 8. RESULT (look 812, 2026-12-03 ~09:00 ET): NOT SHOWN -> options fork CLOSED
Output `scratch/edge_plan/forecast_vs_implied.json`; claim `forecast_vs_implied_20261203`. 766 eligible days, 502 scored (2023-08-01 ..
2026-11-24; sealed year and the 22 days after it excluded).
- P1: OOS R2 -1.4% (CI90 -4.4% .. +1.7%), Diebold-Mariano t -0.76, p 0.78: our size information does not predict when VIX1D comes out
  too low or too high, beyond a constant premium. Variants: without the VIX1D/VIX ratio -0.5%, ratio only -0.9%, history only -1.3%.
- P2: TOP minus BOTTOM +0.090 priced moves (CI90 -0.021 .. +0.211, p 0.12). Straddle proxy (gross, no option spreads): TOP buy +0.9%,
  BOTTOM sell +10.5%, combined +5.2% of premium (CI90 -2.2 .. +12.7), always-buy -7.0%.
- By year: R2 2023 -6.4%, 2024 -3.0%, 2025 (pre-seal) -4.0%, 2026 (post-seal, 90 days) +7.6%. One positive slice, not a pattern.
- Mean log(realized / implied) -0.28: realized variance averages 0.85 x VIX1D's. That is the well-known insurance premium options sellers
  earn (with crash risk), available to anyone; our information does not add to it.
Next (section 5, FAIL branch): the options fork is closed; size stays a risk / direction-multiplier input. Register row 260.
