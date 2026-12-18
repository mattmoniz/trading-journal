# Frozen Spec — Post-OPEX Monday Unpinning (`NQ` / `ES`)

- **Date Stored:** 2026-12-17
- **Status:** Banked for forward paper watch (validated across VAULT + EXPLORE + SEALED; ~11 trades/year).
- **Evidence Chain:**
  - **EXPLORE (`2016-09-09..2025-05-16`, `look 1766` & `look 1772`):**
    - `NQ 09:30–15:58`: `N = 88`, `+0.0916 R`, `WR 61.4%`, `9/10` yrs positive, `H1 +0.083 / H2 +0.100 R`.
    - `NQ 09:30–14:00` (anatomy upgrade): `N = 88`, `+0.0946 R`, `t = +2.05`, `Ann. Sharpe +0.76`, `H1 +0.085 / H2 +0.105 R`.
    - `ES 09:30–14:00`: `N = 88`, `+0.0718 R`, `t = +1.70`, `Ann. Sharpe +0.63` (last 2 hours `14:00–15:58` negative `-0.010 R` in both halves).
  - **VAULT (`2010-03-11..2016-09-08`, `look 1767`, `post_opex_monday_nq_long_vault_20261217` = `CONFIRMED`):**
    - `NQ 09:30–15:58`: `N = 68`, `+0.1726 R` today-cost (`+0.1505 R` hist), `WR 64.7%`, `t = +2.74`, `Holm p = 0.0030`, `6/7` yrs positive, `ex-top5 = +6.04 R`, `ES` mirror `+0.1125 R` (`N = 76`).
  - **SEALED (`2025-05-17..2026-06-14`, `look 1768`, `post_opex_monday_nq_long_sealed_20261217` = `PROVISIONAL`):**
    - `NQ 09:30–15:58`: `N = 12`, `+0.1896 R` (`+60.35 pts`, `+$120.71/MNQ`, `+$1,448.50` total, `Max DD $1,472.50`, `WR 58.3%`, `p_one = 0.0965`, `ex-top1 = +1.49 R`).
    - `ES 09:30–15:58` mirror: `N = 12`, `+0.1971 R` (`+13.83 pts`, `WR 58.3%`).
    - Streak note: 7W May–Nov 2025, then 5L Dec 2025–May 2026.

## Exact Rules
- **Trigger:** First non-roll trading day immediately following 3rd-Friday monthly OPEX (`dow == 4` and `15 <= dom <= 21` on prior session; normally Monday, or Tuesday after a Monday holiday). **Unfiltered** (works in both above-MA and below-MA regimes).
- **Entry:** Market Long at `09:30 ET` open (`1 MNQ`, or `1 MNQ + 1 MES` split).
- **Exit:**
  - **Validated baseline:** `15:58 ET` close (unstopped).
  - **Forward-watch refinement (from EXPLORE anatomy):** `14:00 ET` exit, with optional **`0.75 ADR20` catastrophe stop** on `MNQ` (never tight stops `<= 0.50 ADR`, which degraded both `NQ` and `ES` in EXPLORE).
- **Next Verification Gate:** Forward paper log only (do NOT re-read `2025–2026` SEALED).

## Related Artifacts
- `docs/VIX_SPIKE_AM_AND_POST_OPEX_VAULT_PREREG_20261217.md`
- `docs/POST_OPEX_MONDAY_SEALED_PREREG_20261217.md`
- `scripts/edge_plan/vix_spike_and_post_opex_vault.py`
- `scripts/edge_plan/post_opex_monday_sealed.py`
- `scripts/edge_plan/post_opex_anatomy_explore.py`
