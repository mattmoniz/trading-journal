# ONE-SHOT VAULT PREREG — Mid-Month 401(k) Payroll Inflow (`MidMo_1stDay`)

- **Date:** 2026-12-17
- **Family / Claim:** `midmonth_401k_inflow_vault_20261217`
- **Window:** `VAULT` `2010-03-11` .. `2016-09-08` (NEVER SEALED)
- **EXPLORE Reference (`2016-09-09..2025-05-16`, `look 1769`):**
  - `ES`: `N = 91`, `+0.1549 R`, `t = +2.92`, `WR 64.8%`, `H1 +0.216 / H2 +0.098`, `9/10` yrs, `ex-top5 = +8.38 R`.
  - `NQ`: `N = 88`, `+0.1318 R`, `t = +2.34`, `WR 60.2%`, `H1 +0.208 / H2 +0.062`, `7/10` yrs, `ex-top5 = +5.63 R`.
  - `RTY`: `N = 81`, `+0.1219 R`, `t = +2.31`, `WR 64.2%`, `H1 +0.129 / H2 +0.117`, `8/9` yrs, `ex-top5 = +5.12 R`.

## Locked Rule (1 Counted Test, `alpha = 0.05`)
- **Primary:** First non-roll trading day of each calendar month with `dom >= 15` (`is_midmo_1st`) and valid prior-20-day causal `ADR20` → **Long `ES` at `09:30 ET` (`m_570`), exit `15:58 ET` (`m_958`)**.
- **Cost:** Both today-scale (`0.25 pt / 80.0 ADR`) and historical (`0.25 pt / day_ADR`) reported side by side.
- **Described mirrors (not counted):** `NQ`, `RTY`, and `ES` excluding OPEX Friday.
- **Pass rule (`HELD ON 2010-2016`):** `mean_r_today > 0`, `excess_over_bench_r > 0`, one-sided bootstrap `p <= 0.05`, and both VAULT halves (`< 2013-06-01` and `>= 2013-06-01`) positive.

## Script
- `scripts/edge_plan/midmonth_401k_vault.py`

## Results (Populated Once After `look_vault` + `run_vault`)
- **VAULT Look ID:** `1770` (`2010-03-11..2016-09-08`, NEVER SEALED)
- **Verdict:** **`POSITIVE, NOT CLEAR` (`NOT_SHOWN` — parked, SEALED untouched)**
- **Primary (`ES` `MidMo_1stDay` RTH Long, `N = 61`):**
  - `mean_r_today = +0.0387 R` (`mean_r_hist = +0.0291 R`), excess over unconditional VAULT ES drift (`+0.0129 R`) = `+0.0258 R`
  - `WR = 52.5%`, `t = +0.60`, `p_one = 0.291`, 90% CI `[-0.0698, +0.1417] R`
  - Halves: `+0.0028 / +0.0839 R`, `4/7` years positive, `ex-top5 = -2.51 R` (driven mainly by 2015 `+2.61 R`)
- **Described Mirrors:**
  - `ES` excl. OPEX Friday (`N = 54`): `+0.0604 R`, `WR 51.9%`
  - `NQ` mirror (`N = 61`): **`-0.0158 R`** today-cost (`-0.0375 R` hist, `t = -0.23`, `3/7` yrs, `ex-top5 = -5.35 R`) — failed.
  - `RTY`: no VAULT data (starts 2017).
- **Artifact:** `scratch/edge_plan/midmonth_401k_vault/vault_result.json`
