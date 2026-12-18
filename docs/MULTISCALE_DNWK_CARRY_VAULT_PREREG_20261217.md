# Multi-Scale Down-Week & Up-Day-After-Down-Week AM->PM Carry: ONE Look at 2010-2016 VAULT (2026-12-17; THREE counted tests, Holm)

**Origin (EXPLORE 2016-09-09..2025-05-16, look 1762):**
In the 9-year Multi-Scale Regime Atlas across 36 causal Month x Week x Day states, NQ AM->PM Carry (`09:30->11:30` morning move `>= 0.25 ADR20` -> hold WITH morning direction `11:30->15:58 ET`, 1 MNQ) separated sharply by prior-week and prior-day state:
- `PriorWk_DN`: `N = 467`, `+0.0615 R`, `t = +2.71`, **10/10 years positive**, Long `+0.055 R` (261) / Short `+0.070 R` (206), `H1 +0.080 / H2 +0.048`.
- `DnWk + UpDay` (up day after a down week): `N = 232`, **`+0.0869 R`**, **`t = +3.19`**, **10/10 years positive** (WR 56-80% every year), Long `+0.078 R` (131) / Short `+0.098 R` (101), `H1 +0.094 / H2 +0.082`.
- `PriorWk_UP`: `N = 551`, `-0.0109 R` (and `UpMo + UpWk`: `-0.0258 R`).
- `ES` confirmed the same sign (`PriorWk_DN +0.0256 R` vs `PriorWk_UP -0.0414 R`).

**Frozen Rule (ZERO parameter tweaks on VAULT):**
- **Data:** canonical stitched 1-minute NQ bars (`scratch/quant/roll/stitched_1m_NQ.parquet`), VAULT window `2010-03-11..2016-09-08`, excluding roll days. `2025-2026` SEALED stays 100% untouched.
- **Causal States (strictly prior completed periods):**
  - `PriorWk_DN` = prior completed ISO calendar week close-to-close return `< 0`.
  - `PriorWk_UP` = prior completed ISO calendar week close-to-close return `> 0`.
  - `DnWk_UpDay` = `PriorWk_DN` AND yesterday's close-to-close return `> 0`.
- **Trade (identical to EXPLORE):** when `|NQ_1130_open - NQ_0930_open| >= 0.25 * ADR20`, enter **1 MNQ** at `11:30 ET` open **WITH** the morning move, exit at `15:58 ET` open.
- **Cost (per afternoon_carry_vault.py convention):** `COST = 1.0 / 698.2 = 0.001432 ADR20` (today's Lucid `$1` RT + 1t/side slippage on today's ADR20). Historical fixed `1.0 / day_ADR20` cost is ALSO reported beside every test in described.

**Counted Tests (THREE tests, Holm-adjusted at 0.05; 2,000 day-blocked resamples):**
1. **T1 (`PriorWk_DN` AM->PM Carry > 0):** `mean_R > 0`, Holm `p <= 0.05`, and both VAULT halves (`< 2013-06-01`, `>= 2013-06-01`) `> 0`.
2. **T2 (`DnWk_UpDay` AM->PM Carry > 0):** `mean_R > 0`, Holm `p <= 0.05`, and both VAULT halves `> 0`.
3. **T3 (`PriorWk_DN` minus `PriorWk_UP` AM->PM Carry > 0):** regime gap `> 0`, Holm `p <= 0.05`, and gap `> 0` in both VAULT halves.

**Frozen Verdict (per test):** `HELD ON 2010-2016` (all pass) | `POSITIVE, NOT CLEAR` (`mean > 0` otherwise) | `NOT SHOWN` (`mean <= 0`).

**Described (not counted):**
- Historical fixed-point cost (`1.0 / day_ADR20`), Long vs Short split, year-by-year (`2010..2016`), `ex-top5`, 400x random-direction placebo, `ES` mirror (`PriorWk_DN` vs `PriorWk_UP`), NQ `IB_BO` (`10:30->15:58`) across `PriorWk_DN` / `DnWk_UpDay` / `UpMo_UpWk`, and `UpMo_UpWk_DnDay` RTH Long.

## Result 2026-12-17 (look 1763): ALL THREE `POSITIVE, NOT CLEAR` (T1 & T3 flat; T2 `DnWk + UpDay` strong lean across all 4 eras 2010-2025)
- **T1 (`PriorWk_DN` AM->PM Carry, N=328):** `+0.0007 R` today-cost (`-0.0211 R` hist), `p = 0.490` (Holm `0.845`), halves `+0.0265 / -0.0257`, `4/7` yrs, `ex-top5 = -5.87 R` -> **flat / did not hold pooled**.
- **T2 (`DnWk + UpDay` AM->PM Carry, N=149):** **`+0.0465 R`** today-cost (~`+$65/MNQ` today; **`+0.0239 R`** even at punishing 2010-13 fixed 1pt cost), `Sharpe +1.70`, `WR 56.4%`, **both halves positive (`+0.0729 / +0.0217 R`)**, **both sides positive (`Long +0.0532 R` [76] / `Short +0.0395 R` [73])**, `ex-top5 = +1.36 R`, `p_one = 0.096` (Holm `0.288`, `dir placebo p = 0.067`). Missed strict `p <= 0.05` bar on N=149, so official verdict stays **`POSITIVE, NOT CLEAR`**, though all 4 four-year periods from 2010-2025 are positive (`+0.073`, `+0.022`, `+0.103`, `+0.084 R`).
- **T3 (`PriorWk_DN - PriorWk_UP` gap, N=328 vs 387):** `+0.0054 R`, `p = 0.423` (Holm `0.845`), halves `+0.0275 / -0.0175`.
- **Described VAULT checks:** `ES PriorWk_DN` Carry `+0.0355 R` (N=294) vs `PriorWk_UP` `-0.0148 R` (N=339); `ES DnWk+UpDay` `+0.0139 R` (N=131); `NQ IB_BO DnWk+UpDay` `+0.0271 R` (N=299) vs pooled `PriorWk_DN` `-0.0138 R`; `NQ UpMo+UpWk+DnDay RTH Long` `+0.0187 R` (N=231).
- **Action (prudent):** `2025-2026` SEALED remains 100% untouched. No live orders; `T2 (NQ DnWk + UpDay AM->PM Carry)` is the single cleanest candidate for either a zero-risk forward paper watch or (only with user's explicit go) a one-shot `2025-2026` SEALED check.

