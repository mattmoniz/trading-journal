# ONE-SHOT SEALED PREREG — Post-OPEX Monday NQ RTH Long

- **Date:** 2026-12-17
- **User Go:** Explicit `"1 and 3"` at 2026-12-17 16:15 ET
- **Family / Claim:** `post_opex_monday_nq_long_sealed_20261217`
- **Window:** `SEALED` `2025-05-17` .. `2026-06-14` (`END = 2026-06-14`, hard-asserted, zero peek beyond `2026-06-14`)
- **Prior chain:**
  - EXPLORE (`2016-09-09..2025-05-16`, `look 1766`): `N = 87`, `+0.098 R`, `WR 61.4%`, `9/10` yrs positive, halves `+0.093 / +0.103 R`.
  - VAULT (`2010-03-11..2016-09-08`, `look 1767`): `N = 68`, `+0.1726 R` today-cost (`+0.1505 R` hist-cost), `WR 64.7%`, `t = +2.74`, `Holm p = 0.0030`, `6/7` yrs positive, halves `+0.2374 / +0.1115 R`, `ex-top5 = +6.04 R`, `ES` mirror `+0.1125 R` (`N = 76`). **Verdict: `HELD ON 2010-2016` (`CONFIRMED`).**

## Locked Rule (1 Counted Test, Zero Optimization)
- **Trigger:** First non-roll trading day immediately following 3rd-Friday monthly OPEX (`dow == 4` and `15 <= dom <= 21` on prior session; typically Monday, or Tuesday after a Monday holiday), with valid prior-20-day causal `ADR20`.
- **Trade:** Long 1 `MNQ` at `09:30 ET` open (`m_570`), exit `15:58 ET` (`m_958`).
- **Cost:** `1.0 pt` real cost (`$2.00` per 1 MNQ).
- **Primary metric:** `mean_r = mean((m_958 - m_570 - 1.0) / adr20)` vs `0` and vs unconditional SEALED NQ non-roll RTH drift (`bench_all_days_r`).
- **Described only (not counted):** `ES` mirror on the exact same SEALED window.
- **Decision rule:**
  - `HELD ON SEALED`: `mean_r > 0`, `mean_r > bench_all_days_r`, one-sided bootstrap `p <= 0.05`, and `ex_top1_r > 0`.
  - `POSITIVE, CONSISTENT (LOW POWER)`: `mean_r > 0` and `mean_r > bench_all_days_r` (expected given small `N ~ 11–13` over 13 months).
  - `POSITIVE, BELOW BENCHMARK`: `mean_r > 0` but `<= bench_all_days_r`.
  - `FAILED ON SEALED`: `mean_r <= 0`.

## Script
- `scripts/edge_plan/post_opex_monday_sealed.py` (reuses `vix_spike_and_post_opex_vault.load_window` per `hr-022`).

## Results (Populated Once After `spend_look` + `run_sealed`)
- **SEALED Look ID:** `1768` (`spendSealedLook()`, `2025-05-17..2026-06-14`)
- **Verdict:** **`POSITIVE, CONSISTENT (LOW POWER)`** (`PROVISIONAL`)
- **Primary (`NQ` Long `09:30–15:58`, `1.0 pt` cost, 1 MNQ):**
  - `N = 12` (Jan 19, 2026 MLK Day had no RTH session)
  - `mean_r = +0.1896 R` (`sum_r = +2.27 R`), vs unconditional SEALED NQ benchmark `+0.0063 R` (**`+0.1833 R` excess**)
  - `+60.35 pts/trade`, `+$120.71/trade`, `+$1,448.50` total, `Max DD = $1,472.50`, `WR = 58.3%` (7W / 5L)
  - `t = +1.34`, `Sharpe = +6.13`, `p_one = 0.0965`, `p_vs_random_days = 0.1129`, 90% CI `[-0.0424, +0.4007] R`
  - `ex_top1_r = +1.49 R`, `ex_top2_r = +0.74 R`
- **Described `ES` Mirror (`N = 12`):** `mean_r = +0.1971 R` (`+13.83 pts/trade`, `WR = 58.3%`) vs `ES` SEALED benchmark `-0.0006 R`.
- **Honest Regime Caveat:** All 7 wins occurred May–Nov 2025 (`+$2,921.00`), followed by 5 consecutive losses Dec 2025–May 2026 (`-$1,472.50` drawdown). Consistent positive effect across all 3 eras (VAULT `+0.1726 R`, EXPLORE `+0.098 R`, SEALED `+0.1896 R`, `ES` positive in all 3), but low frequency (~11/yr) and unstopped RTH hold carries multi-month streak variance.
- **Artifact:** `scratch/edge_plan/post_opex_monday_sealed/sealed_result.json`
