# Longer-horizon trend following on NQ: DRAFT for Hydrogen High critique (2026-11-24)

Status: **DRAFT, nothing frozen, no look logged, no outcome read.** User 2026-11-24 ("Sure do it"), after the explanation that intraday order-flow direction keeps failing at 1 MNQ and that the most-researched direction effect in futures is time-series momentum.

## Why this one
Time-series momentum (TSMOM): a market's own past 1-12 month return predicts its next month's return. Moskowitz, Ooi & Pedersen 2012 (J. Financial Economics, 58 futures); Hurst, Ooi & Pedersen 2017 ("A Century of Evidence on Trend-Following Investing", J. Portfolio Management). It is what CTAs / managed futures trade. Known caveats: equity indices are among the WEAKER trend markets; single-market Sharpe is low (~0.2-0.5), the strength comes from diversifying across ~50+ markets; performance since ~2010 has been weaker; it pays mostly in long crises (crisis alpha). Related: volatility-managed sizing (Moreira & Muir 2017, J. Finance) uses a volatility forecast, which our Head 1 already provides. For 1 MNQ, a holding period of days-weeks makes the $2 round trip negligible.

## Data constraint (the main design problem)
Stored NQ: price_bars 1-minute from 2022-12 (rebuilt from Sierra ticks for 2023-03+), price_bars_es from 2023-02; explore 2023-03..2025-05-16, SEALED 2025-05-17..2026-06-14, forward 2026-06-15+. Four years cannot test 1-12 month lookbacks (maybe 4-40 independent signals). Options for the critique to rank:
- D1 an external long daily history (Nasdaq-100 index daily since 1985, or a continuous NQ futures series since 1999) from a free public source, used ONLY for the parts outside our sealed year (the sealed year excluded or spent via spendSealedLook); index vs futures difference (carry ~ rate minus dividend) stated.
- D2 shorter lookbacks that 4 years CAN test (e.g., 5-60 trading days), with the honest warning that this is a different, less documented effect.
- D3 no test at all: adopt the published rule as a slow overlay only after a paper-trade forward period.

## Candidate designs (critique: keep / change / drop)
- T1 classic TSMOM on NQ: sign of the past 12-month (and 1, 3, 6-month) return, hold 1 month, position scaled to a volatility target (ex-ante 60-day EWMA). Benchmarks: buy-and-hold NQ (the equity risk premium is itself a 'direction edge'), and always-long volatility-scaled.
- T2 long-only trend filter: long when the trend is up, flat otherwise (most retail-relevant; tests whether trend cuts drawdowns more than it cuts return).
- T3 trend as CONTEXT for the intraday setups: does the multi-week trend sign split the existing setups (with-trend vs counter-trend fires)? Overlap with earlier session-trend and 4-hour trend work (scripts/backtest_session_trend_counter_fade_phase0.mjs, scripts/study_mtf_trend_20261026.mjs, docs/REGIME_INTELLIGENCE_SPEC.md 'EMA overnight trend').
- T4 short-horizon cousins with direction evidence on equity indices: intraday momentum (first 30 minutes predicts the last 30: Gao, Han, Li & Zhou 2018 JFE), turn-of-month (Lakonishok & Smidt 1988; McConnell & Xu 2008), pre-FOMC drift (Lucca & Moench 2015 JF). All testable on our 4 years; none tested here yet (the 'end-of-day momentum' finding G was noted and dropped, docs/STRATEGY_REVIEW_V31_ANSWER_20261111.md).

## House rules that apply
Pre-registration, ledger look before outcomes, sealed year untouched except via spendSealedLook, MDE first, day/month-block bootstrap, placebo (random-sign or shuffled-lookback), both halves, $2/pt MNQ + $2 round trip, Holm across the family, co-025, nothing live without the user's go. Any external data download: no personal details in the request; record source and date.

## Questions for the critique
1. Which data option (D1-D3) is sound, and exactly how to keep the sealed year clean if D1 is used.
2. Rank T1-T4 for a 1-MNQ account: real chance, power with the available data, and what has already been done in this repo (grep; cite looks).
3. The single best first test, frozen construction (signal, lookback(s) fixed in advance, holding period, sizing, costs, benchmark, placebo, statistic, pass rule, MDE arithmetic).
4. Citation check; any closer evidence specific to Nasdaq-100 / NQ trend or the T4 effects after publication (decay).
5. Honest odds, and how a slow strategy would fit the prop-account rules ($2k trailing drawdown, $3k target).

## J64 Hydrogen High critique (2026-11-24 11:21 ET, scratch/hydrogen_queue_reports/J64.md), audited by Claude
Verdict: no multi-week trend version is viable at 1 MNQ under a $2k intraday-breach trailing floor (1 MNQ ~ $54k notional; a ~4 percent pullback = ~$2,000 = bust; 1 contract cannot be volatility-scaled). D2 / D3 DROP; T3 (trend as intraday context) DROP, tested 7+ times (e.g. mtf_trend_context_partB 0/32 cells, push_state looks 371-373, look 456); T4 DROP: intraday momentum already tested and null (look 88 LAST30_MOMENTUM, rho -0.011; look 277 reversed), turn-of-month weak (t 0.64), pre-FOMC drift unpowered and gone after 2015 (Kurov, Wolfe & Gilbert 2021). Only T2 (long-only 12-month trend filter on FRED NASDAQXNDX minus T-bills, 2000-2025, sealed year never downloaded) is a clean signal test (~35-45 percent odds it cuts drawdowns), with near-zero odds of fitting the prop rules.
Claude audit: (1) Hydrogen's 'user rule: no overnight holds' is WRONG per the user's 2026-11-02 rules: no holding through 17:00-18:00, but a trade can be closed and re-opened at 18:00, so multi-day holds are possible at two extra round trips a day; (2) its 'monthly prop fees' point is wrong: one-time fee, no deadline (2026-11-10). Neither changes the main verdict: the $2k trailing floor with intraday breach cannot carry a multi-week 1-MNQ position. Claude's own earlier statement that intraday momentum was untested here was wrong (look 88). DECISION: not run unless the user wants the T2 answer for its own sake (e.g. a long-term account outside the prop rules). Parked as a plan.
