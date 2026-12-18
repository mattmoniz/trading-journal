# NQ Up-Day After Down-Week (`DnWk + UpDay`) AM->PM Carry: ONE-SHOT SEALED CHECK (2025-05-17..2026-06-14; ONE counted test)

**User explicit go:** 2026-12-17 15:45 ET ("Go").
**Prior evidence (zero parameter changes):**
- `EXPLORE (2016-09-09..2025-05-16, look 1762)`: `N = 234`, **`+0.0919 R`** (`~$128/MNQ` today), `t = +3.39`, `Sharpe = +3.52`, **10/10 years positive**, `H1 +0.103 / H2 +0.084 R`, Long `+0.087 R` (132) / Short `+0.098 R` (102), `p = 0.000`.
- `VAULT (2010-03-11..2016-09-08, look 1763)`: `N = 149`, **`+0.0465 R`** today-cost (`+0.0239 R` hist-cost), `Sharpe = +1.70`, `WR = 56.4%`, **both halves positive (`+0.073 / +0.022 R`)**, Long `+0.053 R` (76) / Short `+0.040 R` (73), `ex-top5 = +1.36 R`, `p = 0.096`, `dir placebo p = 0.067` (`POSITIVE, NOT CLEAR`).

**Frozen Rule (identical, zero tweaks):**
- **Window:** strictly `2025-05-17..2026-06-14` SEALED (`END <= 2026-06-14`, hr-023), canonical stitched 1m NQ bars (`scratch/quant/roll/stitched_1m_NQ.parquet`), excluding roll days.
- **State (strictly causal):** prior completed ISO calendar week close-to-close return `< 0` (`PriorWk_DN`) AND yesterday's close-to-close return `> 0` (`UpDay`).
- **Trade:** when `|NQ_1130_open - NQ_0930_open| >= 0.25 * ADR20`, enter **1 MNQ** at `11:30 ET` open **WITH** the morning move, exit at `15:58 ET` open.
- **Cost:** exact real historical `1.0 pt` per MNQ (`$1` Lucid RT fee + 1 tick/side slippage = `$2.00` total; evaluated directly in both `R = (pts - 1.0) / ADR20` and real `$` on 1 MNQ!).

**Counted Test (ONE test):**
- `mean_R > 0` after `1.0 pt` cost, day-blocked bootstrap one-sided `p <= 0.05` (2,000 resamples).
- **Power caveat (stated before reading):** 13 months yields ~20-35 trades, so only a large edge (`~+0.10 R`+) clears `p <= 0.05` alone; therefore we freeze a 3-tier verdict:
  - `HELD ON SEALED`: `mean_R > 0` AND `p_one <= 0.05` AND `ex-top1 > 0`
  - `POSITIVE, CONSISTENT (LOW POWER)`: `mean_R > 0` AND `p_one > 0.05` (eligible for zero-capital forward paper log, NOT live sizing)
  - `FAILED ON SEALED`: `mean_R <= 0` (retire / park immediately)

**Described (not counted):**
- Real `$` P&L and max drawdown on 1 MNQ, Win Rate, Long vs Short split, 400x random-direction placebo on exact same days, `ex-top1` / `ex-top2` jackknife, `ES` mirror on the same SEALED window, and trade-by-trade log.

## Result 2026-12-17 (SEALED look 1764, spendSealedLook): `POSITIVE, CONSISTENT (LOW POWER)`
- **SEALED (`2025-05-17..2026-06-14`, N=24):**
  - **`mean_R = +0.0618 R`** (`+$46.48/MNQ`, **`+$1,115.50` total**, Max DD `$1,177.50`), **`WR = 58.3%`**, **`Sharpe = +2.43`**, `t = +0.75`, `p_one = 0.240`, `dir placebo p = 0.267`, 90% CI `-0.058..+0.203`.
  - **Caveats (honest):** `ex-top1 = -0.13 R` (one big short day carried the 24-trade net), Long `13` (`-0.0417 R` / `-$52.50`) vs Short `11` (`+0.1840 R` / `+$163.45`), `ES` mirror `-0.0541 R` (`N=27`). Contrast: `NQ PriorWk_UP` on SEALED was `+0.0032 R` (`N=77`).
- **3-Window 16.5-Year Record (`N = 407` trades total):**
  - `2010-2016` VAULT (`N=149`): `+0.0465 R` (today-cost) / `+0.0239 R` (hist), WR `56.4%`, Sharpe `+1.70`
  - `2016-2025` EXPLORE (`N=234`): `+0.0919 R` (today-cost) / `+0.0867 R` (hist), WR `63.2%`, Sharpe `+3.52`
  - `2025-2026` SEALED (`N=24`): `+0.0618 R` (actual 1pt cost), WR `58.3%`, Sharpe `+2.43`
- **Action (prudent):** Eligible ONLY for a zero-capital forward paper watch (NOT live capital, due to low SEALED N=24 and `ex-top1 < 0`).

