# Dealer gamma (SqueezeMetrics GEX) as an NQ regime: expansion and trend-vs-revert (explore prereg, 2026-11-24)

Family: `gex_regime_nq_20261124`. Script: `scripts/vx_flow/gex_regime_explore.py`. Data: `data/external/squeezemetrics_DIX.csv` (free public CSV, https://squeezemetrics.com/monitor/static/DIX.csv, S&P 500 aggregate, daily 2011-05-02..2026-11-23, columns date,price,dix,gex; upstream may revise history).
Origin: user 2026-11-24: "Its not an isolated instrument. Its played with based on the options that derive it." First options-positioning data in the repo (row 120 was blocked for lack of it).

## Causality
Trading day D uses the GEX row of the previous CSV date (< D). Regime = percentile of that GEX within the trailing 250 CSV rows (causal). LOW = bottom third, HIGH = top third. Controls known before D's open: VIX close of the previous date (`iv_daily_history`), NQ trailing-5-day mean of RTH range / trailing-20 median (vol clustering).

## Windows
Explore days: 2022-12-14..2025-05-16 and 2026-06-15..2026-11-24 (outcomes in 2025-05-17..2026-06-14 are NEVER computed here). Sealed confirm 2025-05-17..2026-06-14, one look, frozen cell written first. Features may use earlier data (no outcomes).

## Outcomes (NQ 1-min closes, start-stamped; a day whose window spans an NQ contract change is dropped)
- O1 RTH expansion: (max - min of closes 09:30..15:59) / trailing-20-day median of the same. 
- O2 RTH trend vs revert (tradeable): m1 = close[10:29] - close[09:29]; follow = sign(m1) * (close[15:59] - close[10:29]) - 2 pts.
- O3 Globex expansion (hr-002): overnight range (closes 18:00 D .. 09:29 D+1) / trailing-20 median; uses GEX known before D's open (lag 1 day, conservative).

## Statistic
OLS per outcome: y ~ LOW + HIGH dummies (middle = base) + z(prior VIX) + z(trailing vol) ; primary contrast = LOW minus HIGH coefficient. 90% moving-block bootstrap over days (block 20 trading days; GEX and volatility are persistent). Chronological thirds of the contrast. Expected: O1 > 0, O2 > 0 (low gamma trends, high gamma reverts), O3 > 0.

## Tests
Primary (Holm 0.10): O1, O2, O3 (3). Secondary (counted): same three without the VIX / vol controls (raw), and GEX sign (< 0 vs >= 0) instead of terciles for O1/O2 (2). Ledger tests 8.

## Next-step tree
- O2 passes -> GEX is a fade-vs-follow switch: frozen sealed confirm, then tag live fires (fade vs follow setups) by GEX regime as a SHADOW gate prereg.
- O1/O3 pass but O2 not -> GEX times expansion beyond VIX: use for size / exit width (prereg), and combine with row 160 'ready to boogie'.
- Raw passes but controlled fails -> GEX = VIX / recent vol in disguise: park.

## Result (look 517): NOT SHOWN beyond VIX (raw effect = VIX in disguise)
618 explore RTH days (LOW 172, HIGH 285), Globex 470. Primary (controlled for prior VIX + trailing vol), LOW minus HIGH: O1 RTH range -0.015 x median (CI90 -0.21..0.20, p 0.95); O2 follow-the-first-hour -15.4 pts (-50..25, p 0.52); O3 Globex range +0.10 (-0.03..0.24, p 0.22). None Holm.
Raw (no controls): O1 +0.25 (0.13..0.36, p 0.001), O3 +0.25 (0.12..0.38, p 0.002), O2 +14.5 (-10..40, p 0.32). Spearman(GEX percentile, prior VIX) = -0.72: per the tree, park.
Side observation (NOT tested, no placebo): following the first hour 10:30 -> close averaged +11..+25 pts/day net in every tercile on this window (likely drift + known intraday momentum); negative-GEX days (26) range 1.6x and follow +79/day (thin, probably clustered, e.g. April 2025).
