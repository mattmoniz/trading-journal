# Prereg: Multi-Instrument POC Rotation Join — Market-Native Clean Discovery (2026-12-15)

Frozen 2026-12-15 14:05 ET, before any non-NQ outcome is read. Family / claim `poc_join_multi_instrument_20261215`. Script `scripts/edge_plan/poc_join_multi_instrument.py`. **25 counted tests** (5 primary prop-approved markets × 5 tests, Holm 0.10 across all 25).

## Goal
Test whether the POC Rotation Join (`detectSignalEvents`, scaled to each market's own `ADR20` and `tick`) works on the other tradeable instruments we hold stitched 1-minute data for, **without** forcing NQ's exact lens onto them — letting each market tell us both its own base edge and which (if any) of four clean within-session context lenses separates its winners from losers.

## Data (Calibration Only — Held-Back Untouched)
- `scratch/stat_model/stitched_1m_<ROOT>.parquet`, filtered strictly to `2016-09-09 .. 2025-05-16` (`2017-06-08 .. 2025-05-16` for `RTY`). Held-back months (`2025-05-17+`) are NEVER loaded or read.
- **Primary tier (5 prop-approved micro markets, counted in Holm 0.10):**
  1. `ES` (`MES`: tick `0.25`, `$5/pt`, RT `$2.00`, main `09:30–16:00 ET`, `L1` = `VIX_exp / ADR20`)
  2. `RTY` (`M2K`: tick `0.10`, `$5/pt`, RT `$2.00`, main `09:30–16:00 ET`, `L1` = `VIX_exp / ADR20`)
  3. `GC` (`MGC`: tick `0.10`, `$10/pt`, RT `$3.60`, main `08:20–13:30 ET`, `L1` = `ATR5 / ADR20`)
  4. `SI` (`SIL`: tick `0.005`, `$1000/pt`, RT `$11.60`, main `08:25–13:25 ET`, `L1` = `ATR5 / ADR20`)
  5. `CL` (`MCL`: tick `0.01`, `$100/pt`, RT `$3.00`, main `09:00–14:30 ET`, `L1` = `ATR5 / ADR20`)
- **Secondary tier (3 non-Lucid-micro markets, described beside with the same code path):**
  6. `6E` (`M6E`: tick `0.0001`, `$12,500/pt`, RT `$2.00`, main `08:00–15:00 ET`, `L1` = `ATR5 / ADR20`)
  7. `6J` (`MJY`: tick `0.000001`, `$12,500/pt`, RT `$2.00`, main `08:00–15:00 ET`, `L1` = `ATR5 / ADR20`)
  8. `ZN` (`MTN`: tick `0.015625`, `$100/pt`, RT `$2.00`, main `08:20–15:00 ET`, `L1` = `ATR5 / ADR20`)

## Signal & Exit (Uniform, Market-Scaled)
- Real `detectSignalEvents(R, 'standard', theta, ..., 'fixed', tick)` via `r2b_js_events.mjs` (hr-022; exact NQ parity verified before running).
- `R = 0.14 × ADR20` (each market's own causal 20-session full-session range), `theta = max(theta_base, 0.05 × R)` where `theta_base` is the 60-session median 1-min bar range floored at `1 × tick`.
- **Outcome `Y_clean`:** Entry at next bar's open, stop `0.12 × ADR20`, else mark-to-market at close `120` bars later, in ADR20 units.
- **Within-session causal ranking:** Each context variable is ranked strictly against the prior `1,500` fires **in the same session** (main vs overnight); first `500` fires dropped as warm-up.

## 25 Counted Tests (5 Primary Markets × 5 Tests, Holm 0.10)
Per primary market:
1. `BASE_MAIN`: two-sided day-blocked bootstrap of `mean(Y_clean) != 0` in that market's **own primary session**.
2. `L1_VOL_EXP`: top vs bottom causal within-session tercile of vol expansion (`VIX_exp / ADR20` for ES/RTY, `ATR5 / ADR20` for GC/SI/CL).
3. `L2_USED`: top vs bottom causal within-session tercile of `range_so_far / ADR20`.
4. `L3_SPEED`: top vs bottom causal within-session tercile of `30-min range / ADR20`.
5. `L4_SIGNED_TREND`: top vs bottom causal within-session tercile of `s × (close − session_open) / range_so_far`.

## Survival Bar (Frozen)
- Holm `q < 0.10` across all 25 primary tests;
- Same sign in both halves (`< 2021-01-01` vs `>= 2021-01-01`);
- Good arm mean > 0 in both halves;
- `top5_share < 50%`;
- Net USD > 0 per micro after that market's real round-trip cost at its 2024–25 median ADR20.

## Beside (Described, Every Market)
- Overnight / off-pit session separately (`hr-002`, `cv-033`).
- Daily P&L correlation with NQ's `C4_IMPLIED_WIDE` survivor (`part_a_fires.parquet`).
- Win rate, stop-out rate, fires/session, halves, and net micro `$`.
