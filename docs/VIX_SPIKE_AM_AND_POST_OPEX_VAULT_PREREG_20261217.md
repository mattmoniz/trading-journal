# T+1 Morning Bounce After VIX +12% Red Day & Post-OPEX Monday Unpinning: ONE Look at 2010-2016 VAULT (2026-12-17; TWO counted tests, Holm)

**Origin (EXPLORE 2016-09-09..2025-05-16, look 1766):**
- **T1 (`VIX +12%` Red Day -> `NQ` Next-AM Long `09:30->11:00`):** `N = 128`, `+0.1038 R` (`+$31.22/MNQ`), `t = +2.59`, `Sharpe = +3.63`, `8/10` yrs positive, `H1 +0.099 / H2 +0.109 R`, `ex-top5 = +7.6 R`, `pl_p = 0.010`.
- **T2 (`Post-OPEX Monday` -> `NQ` RTH Long `09:30->15:58`):** `N = 87`, `+0.0995 R` (`+$41.85/MNQ`), `t = +1.83`, `Sharpe = +3.12`, `9/10` yrs positive, `H1 +0.099 / H2 +0.100 R`, `ex-top5 = +3.6 R`, `pl_p = 0.015`.

**Frozen VAULT Rules (2010-03-11..2016-09-08, ZERO parameter tweaks; 2025-2026 SEALED untouched):**
- **Data:** canonical stitched 1m NQ bars (`scratch/quant/roll/stitched_1m_NQ.parquet`), excluding roll days + causal prior-day `VIX` close (`scratch/lab/store/iv_daily.parquet`, strictly `< trade_date`).
- **T1 (`vixSpk12_NQ_AM_LONG`):** prior trading day had `VIX_1d_chg >= +12%` AND `NQ_prior_day_ret < 0` -> LONG 1 MNQ `09:30 ET` open to `11:00 ET` open.
- **T2 (`postOPEX_Mon_NQ_LONG`):** Monday immediately following 3rd-Friday monthly OPEX (`dow == 4` and `15 <= dom <= 21` on prior trading day) -> LONG 1 MNQ `09:30 ET` open to `15:58 ET` open.
- **Cost:** `COST_TODAY = 1.0 / 698.2` ADR20 (per `afternoon_carry_vault.py`); historical fixed `1.0 / day_ADR20` cost reported beside it.
- **Counted Tests (2 tests, Holm at 0.05; 2,000 day-blocked resamples):**
  - `HELD ON 2010-2016`: `mean_R > 0`, Holm `p <= 0.05`, both VAULT halves (`< 2013-06-01`, `>= 2013-06-01`) `> 0`, AND beats unconditional same-window NQ Long drift on VAULT!
  - `POSITIVE, NOT CLEAR`: `mean_R > 0` otherwise.
  - `NOT SHOWN`: `mean_R <= 0`.

**Described:** historical 1pt cost, unconditional same-window NQ Long benchmark on VAULT (critical drift control!), `ex-top5`, year-by-year (`2010..2016`), and `ES` mirror on VAULT.

## Result 2026-12-17 (VAULT look 1767, 2010-03-11..2016-09-08): T1 DEAD / **T2 `HELD ON 2010-2016` (Holm p = 0.0030)**
- **T1 (`VIX +12%` Red Day -> NQ AM Long `09:30->11:00`, N=89):** `+0.0001 R` today-cost (`-0.0210 R` hist), `p = 0.499`, `ex-top5 = -5.96 R`, `ES` mirror `+0.0289 R` -> **DEAD / NOT SHOWN** (retired).
- **T2 (`Post-OPEX Monday` -> NQ RTH Long `09:30->15:58`, N=68):** **`HELD ON 2010-2016`**!
  - **`mean_R = +0.1726 R`** today-cost (`+$240.98/MNQ` today; **`+0.1505 R`** even at historical 1pt cost), **`+0.1656 R` excess over unconditional VAULT NQ RTH drift (`+0.0070 R`)**.
  - **`t = +2.74`, `Sharpe = +5.27`, `WR = 64.7%`, `p_one = 0.0015`, `Holm p = 0.0030`**, 90% CI `[+0.0689, +0.2727] R`.
  - **Both VAULT halves strong:** `2010-13 +0.2374 R` / `2013-16 +0.1115 R`, **`6/7` VAULT years positive** (`15/17` years across 2010-2025!), **`ex-top5 = +6.04 R`**.
  - **`ES` mirror on VAULT confirmed:** `+0.1125 R` across `N = 76` Post-OPEX Mondays.
- **Next step:** `2025-2026` SEALED stays 100% untouched until user explicitly gives the go for the final one-shot SEALED confirmation (or puts T2 directly on a forward paper log).

