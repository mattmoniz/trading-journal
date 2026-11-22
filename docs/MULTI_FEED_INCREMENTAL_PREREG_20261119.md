# Pre-Registration: Multi-Feed Incremental Ablation & 1-Minute Path Stop/Target Comparison (`2026-06-29..2026-11-18`)

**Date:** 2026-11-19  
**Family / Claim Slug:** `multi_feed_incremental_ablation_20261119`  
**Window:** `FORWARD` (`2026-06-29..2026-11-18` Forward Delayed-`VX` Era; `2026-06-15..2026-06-28` post-seal warmup only for rolling windows; evaluation `2026-06-29..2026-11-18`; split `H1 = 2026-06-29..2026-09-08`, `H2 = 2026-09-09..2026-11-18`; sealed window `2025-05-17..2026-06-14` strictly untouched).

---

## 1. Data, Exact Feed Latencies & Causality (`hr-003`, `hr-005`)
Every feature is aligned strictly prior to trade decision minute `floorMinute(ts)`:
* **`VX` (`VX1`, `VX2 - VX1`):** `15m` delay (`cutoff = floorMin - 15m`), forward-only `18:00 ET` RTH-volume/expiry rolls (`scratch/vx_1m_2026_forward.json`).
* **`ZN` (`ZNU26 -> ZNZ26`, CBOT):** `10m10s` delay (`cutoff = floorMin - 610s`), forward-only `18:00 ET` RTH-volume roll. Tick `.scid` records (`O` sentinel filtered, aggregated cleanly from trade `C` and `V` into 1m OHLCV).
* **`FESX` (`FESXU26 -> FESXZ26`, EUREX):** `15m` delay (`cutoff = floorMin - 15m`), forward-only `18:00 ET` RTH-volume roll. Aggregated from trade `C` and `V`.
* **`ES` (`price_bars_es` front contract):** Real-time causal (`cutoff = floorMin`, strictly completed bar `< cutoff`).
* **Nasdaq-100 Market Stats (`TICK-NQ`, `UDVR-NQ`, `NISS-NQ`, `ABVDIFF-NQ`):** Real-time causal (`cutoff = floorMin`, evaluated only at `minOfDay >= 575` i.e. `09:35+ ET` after RTH stats stabilize).
* **Rolling Distributions (`hr-003`):** Zero static numeric cutoffs. All regime thresholds (`P33`/`P67`) come strictly from rolling 20-day / prior-window distributions evaluated *before* pushing the current bar/trade.

---

## 2. Counted Tests (`8`, Holm-Bonferroni α = 0.10, Day-Blocked Bootstrap, 3,000 Resamples)
1. **T1 (`ZN` Rates Shock on `Sim1 Fwd (12)`):** `ZN_ATR15 <= P33` (Calm Rates) vs `ZN_ATR15 >= P67` (Rate Shock) mean `$` P&L.
2. **T2 (`FESX` Europe Expansion on Globex `02:00..09:30 ET` `Sim1 Fwd + FAILED_SWEEP`):** `FESX_ATR15 <= P33` vs `>= P67` mean `$` P&L.
3. **T3 (`ES` 30m Relative Leadership `|NQ_ret30 - β·ES_ret30|` on RTH Fades `OR5_FADE + Sim1 RTH`):** `<= P33` (Aligned) vs `>= P67` (NQ Divergent) mean `$` P&L.
4. **T4 (`UDVR-NQ` Volume Skew `|ln(UDVR)|` on RTH Fades `OR5_FADE + OR30_HIGH_FADE + Sim1 RTH`, `09:35+ ET`):** Balanced (`<= P33`) vs Extreme Trend Skew (`>= P67`) mean `$` P&L.
5. **T5 (`TICK-NQ` 5m Max `|TICK|` Burst on `Liq Pull` RTH Stress, `09:35+ ET`):** High Burst (`>= P67`) vs Low (`<= P33`) mean `$` P&L.
6. **T6 (Incremental Stepwise Gain on Held-Out `H2 = 2026-09-09..2026-11-18`):** Best `H1`-discovered single external filter layered onto `Arm 2` (`VX2 - VX1 + .depth`) vs `Arm 2` alone, paired daily `$` P&L difference.
7. **T7 (`1m`-Path `VX1`-Adaptive Stop/Target vs Baseline on `Liq Pull` RTH Stress):** Paired `$` difference (`VX1 >= P67` widens stop `1.25×` & target `3.0×ATR15` or hold 30; `VX1 <= P33` tightens stop `0.8×` / cap `1.5×ATR15` target) vs baseline `2.5×ATR15` stop / 30-bar exit, conservative stop-first.
8. **T8 (`1m`-Path Partial Profit-Lock Scale-Out vs Fixed `2 MNQ` Hold on `Liq Pull` RTH Stress):** Paired `$` difference (`2 MNQ` base: close `1 MNQ` at `+1.25×ATR15` profit-lock, trail `1 MNQ` by `1.5×ATR15`, conservative stop-first) minus `2 MNQ` baseline 30-bar exit.

---

## 3. Descriptive & Decision Diagnostics (Reported Alongside, Never Cherry-Picked)
* **1-by-1 Setup Impact Matrix:** Each of `ZN`, `FESX`, `ES`, `TICK-NQ`, `UDVR-NQ`, `NISS-NQ`, `ABVDIFF-NQ` tested individually across `Sim1 Fwd (RTH & GBX)`, `Liq Pull RTH`, `OR5_FADE`, `FAILED_SWEEP`, `OR30_HIGH_FADE` (plus `AMT Tell` note).
* **Incremental Ladder (`H1` vs `H2` Stability Check):** Sequential portfolio equity, Max DD, Breaches, and Calmar (`1 MNQ` & `$4,500` DD `15%` VaR) adding feeds one by one to check whether extra feeds lift out-of-half `H2` Calmar or just add curve-fit noise.
* **1-Minute Path Stops/Targets Benchmark:** Compare DB fixed exits vs 1m-bar replay across BOTH `Liq Pull` RTH and `active_setups` (`entry_zone`, `stop_level`, `target_1`) using volatility-adaptive stops/targets vs partial profit-lock vs `UDVR`/`TICK` early exits.
