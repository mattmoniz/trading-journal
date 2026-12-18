# ONE-SHOT VAULT & SEALED PREREG — First-Hour `PDH` Trap Short (`ES` VAULT + `RTY` SEALED)

- **Date:** 2026-12-17
- **User Go:** Explicit `"Do 1-3 in order"` at 2026-12-17 16:49 ET
- **EXPLORE Reference (`2016-09-09..2025-05-16`, `look 1773`):**
  - `RTY` (`10:30–15:58` Short): `N = 258`, `mean_r = +0.0850 R`, excess over unconditional short (`+0.0042 R`) = **`+0.0808 R`**, `t = +3.17`, `WR 52.3%`, `H1 +0.093 / H2 +0.078`, `8/9` yrs, `ex-top5 = +15.37 R`.
  - `ES` (`10:30–15:58` Short): `N = 238`, `mean_r = +0.0353 R`, excess over unconditional short (`-0.0123 R`) = **`+0.0476 R`**, `WR 50.4%`.

## Locked Rule (Zero Optimization)
- **Trigger:** On a non-roll session with valid causal `ADR20`, `PDH` (prior RTH high), and `PDL` (prior RTH low):
  1. First hour (`09:30–10:29 ET`) trades strictly above `PDH` (`h1_hi > pdh`),
  2. First hour does NOT sweep `PDL` (`h1_lo > pdl`),
  3. `10:30 ET` open (`p1h`) is strictly back below `PDH` (`p1h < pdh`).
- **Trade:** Short at `10:30 ET` open (`p1h`), exit `15:58 ET` (`pend`).
- **Costs:** `ES = 0.25 pt` (`TODAY_ADR = 80.0`), `RTY = 0.20 pt` (`$1.00 / M2K` at `$5/pt`).

## Part 1 — `ES` One-Shot VAULT (`2010-03-11..2016-09-08`, 1 counted test)
- **Claim slug:** `es_pdh_trap_short_vault_20261217`
- **Pass rule:** `excess_over_bench_r > 0` and one-sided bootstrap `p <= 0.05` on excess (or raw `mean_r_today > 0` in both halves).

## Part 2 — `RTY` One-Shot SEALED (`2025-05-17..2026-06-14`, `END = 2026-06-14`, 1 counted test via `spendSealedLook()`)
- **Claim slug:** `rty_pdh_trap_short_sealed_20261217`
- **Pass rule (`HELD ON SEALED`):** `mean_r > 0`, `excess_over_bench_r > 0`, one-sided bootstrap `p <= 0.05`, and `ex_top1_r > 0`.
- **Described only:** `ES` mirror on SEALED.

## Script
- `scripts/edge_plan/pdh_trap_short_validate.py`

## Results
- **Step 1 — `ES` VAULT (`look 1774`, `2010-03-11..2016-09-08`, `N = 195`):** **`NOT SHOWN`** (`mean_r_today = -0.0369 R`, `mean_r_hist = -0.0469 R`, `bench = -0.0151 R`, `excess = -0.0218 R`, `WR = 45.1%`, `t = -1.25`, halves `-0.0555 / -0.0214`, `3/7` yrs).
- **Step 2 — `RTY` SEALED (`look 1775`, `2025-05-17..2026-06-14`, `N = 43`):** **`POSITIVE, CONSISTENT (LOW POWER)`** (`mean_r = +0.0255 R`, `bench = -0.0176 R`, `excess = +0.0431 R`, `+1.13 pts`, `+$5.67 / M2K`, `+$244.00` total, `Max DD $252.50`, `WR = 58.1%`, `t = +0.52`, `p_one = 0.2955`, `ex_top1 = +0.45 R`, `ex_top2 = -0.15 R`). Described `ES` mirror on SEALED: `N = 33`, `+0.0468 R`, `WR = 60.6%`.
- **Conclusion:** Too small/noisy to trade standalone (`+$5.67/M2K`, `p = 0.30`, and `ES` failed `2010–2016` VAULT). Parked.
