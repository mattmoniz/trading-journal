# Tell Switch 2-Year Explore Backtest — Pre-Registration (2026-11-25)

**Family:** `tell_switch_2yr_20261125`
**Window:** EXPLORE ONLY (`2023-04-04..2025-05-16`, `scripts/amt_vbars/trades_V1_explore.csv`, 1,760 V1 tell trades, RTH 10:00–14:30 ET entry window, 15:55 ET flatten, 1 MNQ, $2/pt, $2 RT commission).
**Sealed window:** `2025-05-17..2026-06-14` is NOT extracted and NOT touched. Live forward test P&L stays blind.

## Units
Per direction as separate units, matching `scripts/fire_sim/unified_account.py`:
- `AMT_TELL|LONG|RTH` (`dir == 1`)
- `AMT_TELL|SHORT|RTH` (`dir == -1`)

## Arms (frozen before reading results)
1. **A0 (Always On):** All 1,760 trades taken.
2. **A1 (Day Switch Only):** Causal day-level hysteresis `W5/C5/U7` (`scripts/fire_sim/switch_day_replay.py` `simulate_day_switch(w_down=5, c_min=5, w_up=7)`), run independently per direction unit using only prior days' closed trades (`exit_abs < 09:25 ET` on day `d`).
3. **A2 (Off-for-the-Day Only):** Causal intraday rule per unit-day (`scripts/fire_sim/first_two_tell.py` `simulate_unit_session_arms` `BASE_PLUS_RO1` + `unified_account.py` big-loss rule), using only taken trades in that unit-day closed strictly before the next entry (`xj < ei`):
   - **2 losses**, OR
   - **1 big loss** (loss beyond causal trailing P90 of that unit's prior losses with `>= 15` prior losses), OR
   - **1 run-over** in the first two resolved non-neutral trades of the unit-day, classified causally via `first_two_tell.classify_signals_causally` (`mfe_R = mfe / risk`, `pnl_R = pts / risk`, `dt_sec` proxied by bar duration `xj - ei`, `reason == 'STOP'` mapped to `STOP_HIT`, else `TIME_EXPIRED`).
4. **A3 (Day Switch + Off-for-the-Day):** `A1 + A2` (live unified paper account default: day benched by A1, or off-for-the-day by A2).
5. **A4 (Slippage):** `A3` with 1 extra tick ($0.50) per side per taken trade ($1.00 extra RT per trade).

## Comparators & Placebos (fixed seed `20261125`)
- **Random day-bench placebo (1,000 draws):** For each unit (`LONG`, `SHORT`), randomly bench the exact same number of active days as A1 benched. Report percentile of A1 net (vs A1-placebo) and A3 net (vs A3-placebo = random day-bench + A2).
- **Static side comparators:** `SHORTS_ONLY` (all `dir == -1` trades) and `LONGS_ONLY` (all `dir == 1` trades), to test whether the switch beats picking a side in hindsight.
- **Uncertainty & Concentration:** Day-block bootstrap 90% CI (2,000 draws, clustered by `date`, seed `20261125`) of `A3 - A0` net $; top-5 days' share of `A3 - A0` gain and A3 net.

## Breakdowns & Reading Rule
- Report per arm: trades taken, net $, $/trade, max drawdown (trade-to-trade and daily-close), by year (`2023`, `2024`, `2025` partial) and by chronological half (H1 / H2 by active dates).
- **Verdict buckets (plain English):**
  - **WORKS:** `A3 > A0` with day-block bootstrap CI90 lower bound > 0, positive in both halves, beats random day-bench placebo (>= 90th pct), beats `SHORTS_ONLY` and `LONGS_ONLY`, and survives A4 slippage.
  - **DOESN'T WORK (enough data):** `A3 <= A0`, or `A3 - A0` CI90 includes 0 with narrow precision / fails placebo / fails half-split consistency.
  - **CAN'T TELL YET:** Positive directionally or beats one check but CI90 straddles 0 / fails placebo / split across halves.
