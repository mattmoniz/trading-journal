# ONE-SHOT SEALED PREREG — Gold (`GC`) Post-COMEX Overnight Long (`13:30 → Next 08:20 ET`)

- **Date:** 2026-12-17
- **User Go:** Explicit `"Check out gold overnighy"` at 2026-12-17 16:56 ET
- **Family / Claim:** `gc_post_comex_overnight_sealed_20261217`
- **Window:** `SEALED` `2025-05-17` .. `2026-06-14` (`END = 2026-06-14`, hard-asserted, zero peek beyond `2026-06-14`)
- **EXPLORE Reference (`2016-09-09..2025-05-16`, `look 1777`):**
  - `GC` `13:30 → Next 08:20 ET` Long: `N = 2,125`, `mean_r = +0.0212 R`, `t = +2.02`, `Sharpe = +0.70`, `WR 53.2%`, `H1 +0.024 / H2 +0.019 R`, `7/10` yrs positive, `ex-top5 = +32.76 R`.
  - Note: `GC` stitched 1m data begins `2016-09-09` (no `2010–2016` VAULT).

## Locked Rule (1 Counted Test, Zero Optimization)
- **Trigger:** Every non-roll trading day whose following trading day is also non-roll (`~roll & ~next_roll`), with valid causal `ADR20`.
- **Trade:** Long 1 `MGC` (Micro Gold, `$10/pt`) at `13:30 ET` (`m_810`, COMEX settlement), exit next trading session `08:20 ET` (`next_500`, COMEX pit open).
- **Cost:** `0.20 pt` (`$2.00` round-trip per 1 MGC).
- **Primary Metric:** `mean_r = mean((next_500 - m_810 - 0.20) / adr20)` vs `0`, one-sided bootstrap `p <= 0.05`, and `ex_top5_r > 0`.
- **Honesty Benchmark (Described, not counted):**
  - Compare `GC` Overnight (`13:30 → Next 08:20`) vs `GC` Pit Daytime (`08:20 → 13:30`) on the exact same SEALED window to verify whether returns come disproportionately from overnight vs 24h bull-market drift.
  - `SI` Silver `13:30 → Next 08:20` mirror on the same SEALED window.
- **Decision Rule:**
  - `HELD ON SEALED`: `mean_r > 0`, `p_one <= 0.05`, `ex_top5_r > 0`, AND `overnight_r > pit_day_r` (not merely daytime drift).
  - `POSITIVE, DRIFT-CONFOUNDED`: `mean_r > 0`, `p_one <= 0.05`, `ex_top5_r > 0`, but `overnight_r <= pit_day_r`.
  - `POSITIVE, NOT CLEAR`: `mean_r > 0` but `p_one > 0.05` or `ex_top5_r <= 0`.
  - `FAILED ON SEALED`: `mean_r <= 0`.

## Script
- `scripts/edge_plan/gc_overnight_sealed.py`

## Results (Populated Once After `spend_look` + `run_sealed`)
- **SEALED Look ID:** `1778` (`spendSealedLook()`, `2025-05-17..2026-06-14`)
- **Verdict:** **`HELD ON SEALED` (`CONFIRMED`)**
- **Primary (`GC` Long `13:30 → Next 08:20 ET`, `0.20 pt` cost, 1 MGC = `$10/pt`):**
  - `N = 261` nights
  - `mean_r = +0.0693 R` (`sum_r = +18.08 R`)
  - `+5.67 pts/night` (`+1,479.5 pts` total), **`+$56.69/night`** (**`+$14,795.00` total** on 1 MGC)
  - `WR = 55.2%`, **`t = +2.04`**, **`Sharpe = +2.01`**, **`p_one = 0.018`**, 90% CI `[+0.0158, +0.1263] R`
  - **Both SEALED halves identical:** `+0.0707 R` (May–Nov 2025) / `+0.0678 R` (Dec 2025–Jun 2026)
  - `ex_top5_r = +10.25 R`
  - **Risk / Drawdown Caveat:** `Max DD = $9,334.00`, `Worst single night = -$2,764.00` on 1 MGC (requires personal/swing account capital or smaller equity proxy like `GLD`, NOT a tight-DD prop eval unstopped).
- **Honesty Benchmark (Described — NOT just 24h bull drift!):**
  - **`GC` NY Pit Daytime (`08:20 → 13:30 ET`) on SEALED (`N = 260`):** **`-0.0080 R`** (`-3.33 pts/day`, **`-865.8 pts` = `-$8,658`** on 1 MGC!). In EXPLORE (`2016–2025`, `N = 2,125`), NY Pit Daytime was ALSO negative (**`-0.0174 R`**, `-37.05 R` cumulative) while Overnight was **`+0.0212 R`** (`+45.01 R`).
  - **`SI` Silver Overnight (`13:30 → Next 08:20 ET`) Mirror on SEALED (`N = 264`):** **`+0.0807 R`** (`WR 53.8%`).
- **Artifact:** `scratch/edge_plan/gc_overnight_sealed/sealed_result.json`
