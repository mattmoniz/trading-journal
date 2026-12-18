# High-Vol Final-Hour Leveraged-ETF Flow on NQ (15:00-15:58 ET): ONE Look at 2011-2016 VAULT (2026-12-17; ONE counted test)

**Origin (EXPLORE 2016-09-09..2025-05-16, look 1759):**
- Rule: Elevated volatility (`VIX9D/VIX >= 1.0` OR `VIX >= 67th pct` of prior 250 days, strictly prior close) AND NQ moved `|NQ_1500_open - prior_close_1558| >= 0.50 * ADR20` -> enter **1 MNQ** at `15:00 ET` open **WITH** the day's move, exit at `15:58 ET` open.
- EXPLORE result (`look 1759`): `N = 389`, `+0.0285 R` (`+$15.78/MNQ` in 58 min, `+$6,138` total), `t = +2.17`, `Sharpe = +1.75`, `7/10` yrs positive, `H1 +0.038 / H2 +0.020 R`, Long `+0.020 R` (210) & Short `+0.038 R` (179), `ex-top5 = +6.1 R`, Max DD `$1,692` (`2P / 0B` on Lucid). On Low-Vol days the same rule lost `-0.015 R`.

**Frozen VAULT Rule (ZERO tweaks):**
- **Window:** `2011-01-04..2016-09-08` VAULT (earliest `VIX9D` date through end of VAULT), canonical stitched 1m NQ bars (`scratch/quant/roll/stitched_1m_NQ.parquet`), excluding roll days. `2025-2026` SEALED stays 100% untouched.
- **Cost:** `COST_TODAY = 1.0 / 698.2` ADR20 (per `afternoon_carry_vault.py`); historical fixed `1.0 / day_ADR20` cost reported beside it.
- **Primary Counted Test (ONE test):** `mean_R > 0`, day-blocked bootstrap one-sided `p <= 0.05` (2,000 resamples), AND both VAULT halves (`< 2013-11-01`, `>= 2013-11-01`) `> 0`.
- **Verdict (frozen):** `HELD ON 2011-2016` (all pass) | `POSITIVE, NOT CLEAR` (`mean_R > 0` otherwise) | `NOT SHOWN` (`mean_R <= 0`).

**Described:** historical 1pt cost, Long vs Short split, `Low-Vol` contrast on VAULT, `VIX9D/VIX >= 1.0` alone, year-by-year, `ex-top5`, 400x random-direction placebo, and `ES` mirror.

## Result 2026-12-17 (VAULT look 1765, 2011-01-04..2016-09-08): `POSITIVE, NOT CLEAR`
- **Primary (`N = 261`):** `+0.0079 R` today-cost (`+$11.03/MNQ` today; `-0.0118 R` hist 1pt cost), `t = +0.54`, `p_one = 0.283`, `dir placebo p = 0.254`, halves `+0.0083 / +0.0075 R`, `4/6` yrs, `ex-top5 = -1.23 R`.
- **Structural notes (described):** Short side held (`+0.0280 R`, N=112) while Long lost (`-0.0072 R`, N=149); Low-Vol contrast was negative in both halves (`-0.0149 R`, halves `-0.027 / -0.004`, N=263); `ES` High-Vol mirror was `+0.0310 R` (N=277).
- **Action:** Parked (does not clear VAULT; `2025-2026` SEALED untouched).

