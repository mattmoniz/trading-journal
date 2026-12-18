# Frozen Spec — Gold (`GC` / `MGC`) Post-COMEX Overnight Long (`13:30 → Next 08:20 ET`)

- **Date Stored:** 2026-12-17
- **Status:** Confirmed on SEALED (`gc_post_comex_overnight_sealed_20261217` = `CONFIRMED`); forward paper watch. **Not yet an edge beyond gold's own trend** (audit below), so not for real money until the forward read clears the trend check.
- **Evidence Chain:**
  - **EXPLORE (`2016-09-09..2025-05-16`, `look 1777` & `look 1779`):**
    - Baseline (`13:30 → Next 08:20`, all nights, `N = 2,125`): `+0.0212 R` (`+45.01 R`), `WR 53.2%`, `t = +2.02`, `Sharpe +0.70`, `H1 +0.024 / H2 +0.019 R`, `7/10` yrs, `ex-top5 = +32.76 R`.
    - NY Pit Daytime (`08:20 → 13:30`) contrast: **`-0.0174 R` (`-37.05 R`)** — 100% of gold's 9-year gain occurred overnight.
    - **Anatomy upgrades (EXPLORE only, never re-tested on SEALED):**
      - **Mon–Thu ONLY (drop Fri→Mon weekend hold):** `N = 1,701`, **`+0.0290 R`** (`+49.34 R`), **`t = +2.51`**, **`Sharpe +0.97`**, `H1 +0.028 / H2 +0.030 R`, `Max DD` cut from `15.42 R` to **`10.24 R`**. (Weekend hold `Fri 13:30 → Mon 08:20` was `-0.0102 R`.)
      - **Entry MUST be `13:30 ET` (not `18:00 ET`):** `13:30 → 18:00` captures `+36.5 R` raw (roll-free verified) before Asia open; entering at `18:00` drops Sharpe from `+0.70` to `+0.11`.
      - **Overnight Stop Works:** `1.00 ADR20` stop preserves 100% of return (`+0.0212 R`, `Sharpe +0.72`, stopped `4.4%`) while capping worst night from `-3.06 R` to `-1.02 R`. `0.50 ADR20` stop maintains `+0.0200 R`, `Sharpe +0.73`, worst night `-0.77 R`, stopped `23.1%`.
  - **ONE-SHOT SEALED (`2025-05-17..2026-06-14`, `look 1778`, `gc_post_comex_overnight_sealed_20261217` = `CONFIRMED`):**
    - Baseline (`13:30 → Next 08:20`, `N = 261`, 1 MGC = `$10/pt`, `0.20 pt` cost): **`+0.0693 R`** (`+18.08 R`), **`+5.67 pts/night`** (`+1,479.5 pts`), **`+$56.69/night`** (**`+$14,795.00` total**), `WR 55.2%`, `t = +2.04`, **`Sharpe +2.01`**, **`p_one = 0.018`**, halves `+0.0707 / +0.0678 R`, `ex-top5 = +10.25 R`.
    - NY Pit Daytime (`08:20 → 13:30`) on SEALED (`N = 260`): **`-0.0080 R`** (`-3.33 pts/day`, `-865.8 pts` = `-$8,658` on 1 MGC).
    - `SI` Silver mirror on SEALED (`N = 264`): **`+0.0807 R`** (`WR 53.8%`).

## Audit (Claude, 2026-12-17, looks 1783 / 1784, claim `gc_post_comex_overnight_audit_20261217`)
- The EXPLORE numbers reproduce exactly with independent code (N 2,125, +0.0212 R, t 2.02; NY pit day -0.0174 R).
- **Most of the EXPLORE edge is the 2024-25 gold bull run:** 2016-2023 alone is +0.010 R, t 0.89 (not distinguishable from zero). 2024 +0.060 R and early 2025 +0.134 R carry it. The SEALED year (2025-26) was also a strong gold up year, so the SEALED pass does not separate the rule from gold's trend.
- **A causal trend filter does not rescue the older years:** with gold's 60-session trend up, 2016-2023 is +0.015 R, t 0.91; down/flat +0.003 R, t 0.21.
- **13:30 is not special:** long from 10:00, 11:40, 15:00 or 16:00 to the next 08:20 earns +0.018 to +0.026 R, the same as 13:30. The pattern is "long gold overnight", not a settlement effect.
- **The held-back year has 47 SEALED looks spent on it;** a single p = 0.018 among them is weaker than it reads.
- **The pit-day contrast is mostly cost (look 1786):** the NY pit day's GROSS move 2016-2025 is -0.0084 R (t -0.82, not different from zero); the 0.20 pt cost is 0.0102 R a trade, so the quoted -0.0174 R pit day is more than half cost. A short of the NY day earns -0.0018 R (NOT SHOWN, docs/GC_NY_DAY_WEAKNESS_EXPLORE_20261217.md).
- What stands: gold's gain sits mostly at night (gross night about +0.03 R); the NY day is about flat before cost. Whether the night pays without a gold bull market is the open question.
- **Forward read addition (built into `gc_overnight_forward.py`):** every night is tagged with gold's causal 60-session trend and the same day's NY pit return. The read reports Mon-Thu by trend (up vs down/flat) and night-minus-day. It counts as an edge beyond gold's trend (`beyond_trend`) only if the down/flat-trend nights are >= 0 with at least 15 of them AND the night beats the same days' pit session. With fewer than 15 down/flat nights the read cannot tell the rule from the trend and says so.
- Account fit: the prop account must be flat by 16:59, so an overnight hold cannot run there; on the $4k personal account 1 MGC unstopped (Max DD $9,334, worst night -$2,764) is too large.

## Exact Rules
- **Validated Baseline:** Every non-roll trading day whose following day is non-roll → Long at `13:30 ET` (COMEX settlement), exit `08:20 ET` next session (COMEX pit open).
- **Forward-Watch Refinement (from EXPLORE anatomy):**
  - **Mon–Thu nights only** (flat over weekends).
  - **Catastrophe Stop:** `1.00 ADR20` (or `0.50 ADR20` for tighter single-night risk).
  - **Sizing:** Because 1 `MGC` unstopped took `$9,334` Max DD (`-$2,764` worst night) in high-price 2025–2026 gold, size in a personal account with `GLD`/`IAU` shares (e.g., `10–25` shares `GLD`) or `1 MGC` with the `0.50–1.00 ADR20` stop and adequate capital cushion — NOT unstopped in a tight-DD prop eval.
- **Next Verification Gate:** Forward paper log only (do NOT re-read `2025–2026` SEALED).

## Related Artifacts
- `docs/GC_POST_COMEX_OVERNIGHT_SEALED_PREREG_20261217.md`
- `scripts/edge_plan/gc_overnight_sealed.py`
- `scripts/edge_plan/gc_overnight_anatomy_explore.py`
