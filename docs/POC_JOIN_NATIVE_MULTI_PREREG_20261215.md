# Prereg: Native Multi-Instrument POC Rotation Join — Pick-on-First-Half, Check-on-Second-Half (2026-12-15)

Frozen 2026-12-15 14:28 ET, before any native grid outcome is read. Family / claim `poc_join_native_multi_20261215`. Script `scripts/edge_plan/poc_join_native_multi.py`. **3 counted tests** (Gold `MGC`, Crude `MCL`, S&P `MES`, Holm 0.10 over 3), with `RTY` (`M2K`), `SI` (`SIL`), `ZN` (`MTN`), and `6E` (`M6E`) run through the exact same pipeline as described secondary markets.

## Why this design
The prior uniform test forced NQ's `k=0.14`, `0.12 ADR20 / 120m` exit, and backward-looking `ATR5/ADR20` onto non-equity markets, and `R2B.live_exit_each()` had a contiguity lookahead bug on thin overnight bars. This design fixes all three:
1. **Zero contiguity lookahead (`walk_exit_clean`):** walks forward up to `H` wall-clock minutes on real bars (same contract only, stops before any `> 30 min` maintenance halt); never drops quiet/thin minutes.
2. **True CBOE Implied Volatility per market:** `GVZ` (Gold & Silver), `OVX` (Crude), `VIX` (ES), `RVX` (RTY), all fetched from CBOE (`2009..2026-12-14`), used strictly causally (`prior_close < trade_date`).
3. **Native physics picked strictly on `2016–2020`, checked ONCE on `2021–2025-05`** (held-back `2025-05-17+` is NEVER loaded).

## Native Grid (Searched on `2016-09-09..2020-12-31` ONLY)
- **Rotation size `k`:** `{0.10, 0.20, 0.30}` × `ADR20` (`theta = max(theta_base, 0.05 × R)`, real `detectSignalEvents` with per-instrument `tick`).
- **Horizon & matched stop `(H, stop_adr)`:**
  - `(60m, 0.10)`, `(120m, 0.12)`, `(240m, 0.18)`, `(360m, 0.22)` — allowing slower commodity/macro/bond trends 4–6 hours to develop.
- **Session:** `main` (market's own pit/cash hours), `overnight`, or `all`.
- **Context lens (within-session causal top tercile, prior 1,000 fires):** `none`, `IV_TOP` (`prior_IV / 100 / sqrt(252) * entry / ADR20` using each market's own CBOE IV), or `ADR5_TOP` (`ADR5 / ADR20`).
- **Frozen selection rule on `2016–2020`:** Among all cells with `n >= 80` and `top5_share < 50%`, pick the single cell with the highest day-blocked net micro `t`-stat (using that market's real micro `$/pt` and round-trip cost, scaled to its `2016–2020` median ADR20 so early/late price levels don't distort selection).

## Counted Test (3 Primary Markets: `GC`, `CL`, `ES` — Holm 0.10)
- Evaluate each market's **ONE frozen `2016–2020` winner** unchanged on **`2021-01-01 .. 2025-05-16`**.
- One-sided day-blocked bootstrap `p` of `mean(net_usd_at_2425_adr) > 0` (2,000 resamples).
- **SURVIVES** if: Holm `q < 0.10` (over `GC`, `CL`, `ES`), `mean_net_usd > 0` (both actual and at 2024–25 median ADR20), `top5_share < 50%`, and **no-overlap (1 open trade at a time)** net USD `> 0`.

## Beside (Described)
- `RTY`, `SI`, `ZN`, `6E` through the exact same pick-and-check pipeline.
- Horizon profile (`60m / 120m / 240m / 360m`) per market on `2021–2025-05` (described only, to see where each market's edge lives).
- No-overlap Max DD, worst day, win rate, and daily P&L correlation with NQ `C4_IMPLIED_WIDE`.
