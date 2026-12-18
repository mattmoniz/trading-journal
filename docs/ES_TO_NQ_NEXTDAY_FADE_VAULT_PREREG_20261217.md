# Broad-ES Big Day -> Fade NQ Next Cash Session: ONE Look at the 2010-2016 VAULT (2026-12-17; ONE counted test)

**Origin (EXPLORE 2016-09-09..2025-05-16, look 1760):**
In the 9-year x 9-market institutional flow scan (1,381 cells), `ES -> NQ` prior-day RTH reversal (`|ES prior RTH return| >= 0.65 ADR20` -> fade on NQ `09:30 -> 15:58 ET`) was the #1 surviving two-sided lead:
- `N = 419`, `mean_R = +0.0867` (`+$54.24/MNQ`), `t = +2.70`, `Sharpe = +2.09`, `9/10` years positive, `H1 (16-20) = +0.099 R / H2 (21-25) = +0.077 R`, Long `+0.128 R` (216) & Short `+0.043 R` (203), `ex-top5 = +24.4 R`, Max DD `$2,652`, Lucid `6P / 1B`.
- Smooth monotonic stability across `0.45..0.75` thresholds (`+0.050 R` to `+0.105 R`).
- Mechanism: broad S&P 500 (`ES`) big one-way RTH sessions reflect macro/index-fund flow overextension rather than single-sector tech news; the next cash session that flow unwinds and higher-beta `NQ` snaps back hardest.

**Why ONE look on 2010-2016 VAULT first (prudent discipline):**
- Because the lead emerged from a 1,381-cell exploratory scan, it MUST be treated as unproven until tested once, frozen, on untouched out-of-sample data.
- `2010-03-11..2016-09-08` VAULT (~1,650 sessions) is completely untouched, and `2025-05-17..2026-06-14` SEALED stays 100% untouched for final confirmation if VAULT passes.

**Frozen Rule (ZERO parameter choices on VAULT):**
- **Data:** canonical stitched 1-minute bars (`scratch/quant/roll/stitched_1m_ES.parquet` and `stitched_1m_NQ.parquet`), `2010-03-11..2016-09-08`, excluding roll days on either ES or NQ.
- **Signal (strictly prior trading day's completed RTH):** `es_pd = (ES_open_1558 - ES_open_0930) / ES_ADR20` (where `ES_ADR20` = prior-20-session mean full-day high-low range, strictly causal).
- **Entry & Exit:** when `|es_pd| >= 0.65`, enter **1 MNQ** at `09:30 ET` open **AGAINST** `es_pd` (`SHORT` if `es_pd >= +0.65`, `LONG` if `es_pd <= -0.65`), exit at `15:58 ET` open.
- **Cost:** `1.0 pt` per MNQ (`$1` Lucid RT fee + 1 tick/side slippage) divided by that session's causal `NQ_ADR20` (conservative historical cost; today's ADR-scaled cost also reported in described).

**Primary Counted Test (ONE test):**
- `mean_R > 0`, day-blocked bootstrap one-sided `p <= 0.05` (2,000 resamples), AND both VAULT halves (`< 2013-06-01` and `>= 2013-06-01`) `> 0`.
- **Verdict (frozen):**
  - `HELD ON 2010-2016`: `mean_R > 0` AND `p <= 0.05` AND both halves `> 0`
  - `POSITIVE, NOT CLEAR`: `mean_R > 0` otherwise
  - `NOT SHOWN`: `mean_R <= 0`

**Described (not counted):**
- `|es_pd| >= 0.50` threshold, Long vs Short split, year-by-year (`2010`..`2016`), AM (`09:30–11:30`) vs PM (`11:30–15:58`), `ex-top5`, today's-ADR cost (`1.0 / 698.2`), unconditional NQ RTH drift on the same days, and 400x random-direction placebo.

## Result 2026-12-17 (look 1761): POSITIVE, NOT CLEAR
- **VAULT (`2010-04-09..2016-08-25`, N=274, primary `|es_pd| >= 0.65`):**
  - Historical 1-pt cost: **`+0.0315 R`** (`t = +0.83`, `p_one = 0.212`, 90% CI `-0.032..+0.093`, halves `-0.0087 / +0.0624`, `4/7` yrs positive, `ex-top5 = +0.15 R`).
  - Today's ADR-scaled cost (`1 pt / 698.2`): **`+0.0539 R`** (~`+$75/MNQ` today; historical 2010-13 ADR was ~42 pts so 1 pt ate `0.022 R`).
  - Both sides positive: Long `+0.0251 R` (145), Short `+0.0387 R` (129) vs Always-Long same days `-0.0279 R` (`p_dir_placebo = 0.080`).
  - Era split: flat/negative `2010-2013` (`-0.34, -2.77, +0.54, -1.82 R`), positive every year `2014-2016` (`+8.75, +0.43, +3.86 R`).
  - Described `>= 0.50` (N=456): `+0.0165 R` hist / `+0.0389 R` today's cost (`p = 0.264`, halves `-0.0037 / +0.0343`).
- **Action (prudent):** Does NOT pass `HELD ON 2010-2016`. No live orders, `2025-2026` SEALED untouched; eligible only for a zero-risk forward paper watch or parked until user decides.

