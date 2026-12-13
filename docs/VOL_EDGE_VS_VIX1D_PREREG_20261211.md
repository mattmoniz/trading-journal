# Row 464: does our own size forecast beat the options market's (VIX1D)? A direction-free edge test

**Frozen 2026-12-11 19:22 EST (from `date`), before any outcome is read.** Family / claim `vol_edge_vs_vix1d_20261211`.
Script: `scripts/quant/vol_edge_vix1d.py`.

## Why
- User, 2026-12-11: "Rely less on the coin flip aspect of it, and make it mathematically positive"; "1 in 3 is not good enough"; "Now do it, find me edge".
- This project's confirmed skill is forecasting SIZE (rows 163, 233, 267), not direction.
- In futures, size without direction has zero expected value. In options it can be positive, through either of two routes:
  - **(a)** our forecast carries information the option price lacks: buy the straddle when we expect more than it implies, sell it when we expect less;
  - **(b)** the volatility risk premium: options on average imply more movement than happens.
- Neither route needs the side.

## The options market's forecast (sourced, Cboe VIX1D methodology PDF, read 2026-12-11)
- VIX1D is annualized over 252 business days x 6.75 h x 60 = 102,060 business minutes ("Myear").
- From 16:00 to 16:15 ET it is computed from the next-term (next-day) expiry only. So the 16:15 close value prices the move to the next day's 16:00 PM settlement, overnight included, and counts time in RTH business minutes.
- **Implied SD of the return from the close of t-1 to the 16:00 close of t:** sigma_imp = VIX1D(t-1 close) / 100 x sqrt(390 / 102060).
  - An ATM straddle is worth about 0.798 x sigma_imp x S under a normal distribution.
  - VIX-style variance includes the tails (skew), so the real ATM straddle is somewhat cheaper. Money figures are shown at c = 1.0 and c = 0.9 (straddle = c x 0.798 x sigma_imp x S).
  - **This is an index-level screen, not option quotes.** A pass means buying real quote history next.

## Data
- VIX1D daily closes (`scratch/iv/iv_daily_VIX1D.csv`, Cboe), 2022-05-13 onward.
- ES (the S&P 500 future) from the quant panel (`scripts/quant/panel.py`): daily 16:00 marks (`ret_log`, same contract) and hourly bars.
- The sealed window 2025-05-17..2026-06-14 is excluded (panel `load()` drops it); vault years are not read.
- The VIX1D 16:15 close vs the ES 16:00 mark is a 15-minute mismatch. It is disclosed, and the same for every arm.

## Our forecast (frozen before the test period, no fit inside it)
- HAR on ES hourly realized variance:
  - RV(t) = the sum of squared hourly log returns over the hourly bars of trade date t;
  - log RV(t) is regressed on log RV(t-1), log mean RV(t-5..t-1) and log mean RV(t-22..t-1);
  - fit once by OLS on 2016-09..2022-05-12 (before VIX1D exists), then applied unchanged.
- **Forecast SD** for t = exp(fitted log RV / 2). Only its ratio to sigma_imp is used, through ranks, so its scale doesn't matter.
- **Signal** s(t) = log(forecast SD) - log(sigma_imp).
  - The tercile is its rank within the trailing 120 trade days (minimum 60), so it is causal.
  - HIGH = top third ("we expect more than the options price"), LOW = bottom third.

## Outcome
- u(t) = |ES 16:00 to 16:00 log return| / sigma_imp. A fairly priced straddle under a normal distribution gives E[u] = 0.798.
- Long straddle P&L in premium units: u / (c x 0.798) - 1. Short is the negative.
- Round-trip cost: 4% of the premium. SPX 0DTE ATM spreads run about 1-2% of the premium; 4% is conservative for XSP / SPY in a small account.

## Tests
- **P1 (primary, route a):** mean u on HIGH days minus mean u on LOW days > 0.
  - Day-block stationary bootstrap (mean block 5), one-sided p.
  - The sign does not depend on c or on the VIX1D scale.
- **P2 (secondary, route a):** in a regression of log|y| on log sigma_imp and log forecast SD over the test period, the forecast's coefficient > 0. Day-blocked CI. This is the "information beyond the options" check.
- **Described (route b):** the volatility premium, mean(0.798 - u) on all days, and the short straddle every day at c = 1.0 / 0.9 after costs; by year and by weekday.
- **Money (described):** long straddle on HIGH days plus short on LOW days, in premium units after costs, at c = 1.0 / 0.9; by halves and by year.

## Pass
- **P1** one-sided p < 0.05, both chronological halves > 0, and P2's coefficient CI lower bound > 0.
- **Then:**
  - the money arm described > 0 at c = 0.9 after 4% costs;
  - the next step is real quote history (SPX / XSP 0DTE option prices) and a forward paper log;
  - the instrument decision is the user's (options in the personal account).
- **If P1 fails:**
  - our forecast adds nothing the options market lacks;
  - route (b) alone is the well-known premium with crash risk. It is reported, not recommended, and never in a small account without defined risk (spreads, not naked straddles).

## Priors
- The literature finds implied volatility usually subsumes most of the information in HAR-type forecasts. Combinations help modestly.
- VIX1D has been described as trading "curiously stable", which may leave room on big days.
- 0DTE premia are debated.
- So P1 passing is not expected to be easy.

## Results
(appended below after the run, never edited above this line)

### Result, look 1292 (2026-12-11 evening): NOT SHOWN
- **Sample:** 877 ES days, 2022-05-16..2026-12-10 excluding the sealed window; 817 with a ranked signal.
- **HAR coefficients**, fit 2016-09..2022-05: -0.85, 0.46, 0.32, 0.14.
- **P1 (does our forecast know something the options don't): NOT SHOWN.**
  - Normalized move by tercile: LOW 0.797, MID 0.699, HIGH 0.760.
  - HIGH minus LOW: -0.037 (90% CI -0.126 to +0.052). Both halves negative (-0.053 / -0.024).
- **P2: NOT SHOWN.** With VIX1D in the regression, our forecast's coefficient is +0.018 (CI -0.265 to +0.305); VIX1D's is 1.08 (CI 0.77 to 1.40). The options price already contains what our forecast knows.
- **Volatility premium (described):**
  - Realized |move| averages 0.755 x the implied SD against 0.798 if fair: realized runs about 5% under implied.
  - Short straddle every day after 4% costs:
    - +1.4% of premium at c = 1.0 (2023 +6.7%, 2024 +3.6%, 2022 / 2025 / 2026 negative);
    - -9.1% at c = 0.9.
  - Worst day -6.6 premiums; 1 day in 20 worse than -1.4 premiums.
  - Too thin and too fragile to call an edge.
- **Money pair (long HIGH / short LOW):** -6.3% of premium per trade, negative every year except 2026 H2.
- **Reading:** route (a) fails, since the options market already prices our size information. Route (b) is too thin at index level. No options build.
