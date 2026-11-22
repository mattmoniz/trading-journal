# Walk-Forward Scope Note: Individual `N >= 20` Setup Selection vs. Pooled Families on Held-Out `H2` (`2026-09-09..2026-11-18`)

**Date:** 2026-11-19  
**Family / Claim Slug:** `individual_vs_pooled_wf_h2_20261119`  
**Window:** `FORWARD` (`2026-06-29..2026-11-18`; causal training / selection strictly `< 2026-09-09` or strictly `< trade_date`; out-of-window scoring strictly on **`H2: 2026-09-09..2026-11-18`**). `hr-023` sealed window `2025-05-17..2026-06-14` strictly untouched.

---

## Arms Compared Apples-to-Apples on Held-Out `H2` (`2026-09-09..2026-11-18`)
1. **Pooled Core (`VX2 - VX1 + .depth`):** Same pooled setup families (`Sim1 Fwd`, `Liq Pull` RTH, `FAILED_SWEEP`, `OR5_FADE`, `OR30_HIGH_FADE`) without picking individual winners from `H1`.
2. **Individual `H1`-Frozen (`N >= 20`, `EV > $0`, Unrouted):** Trade on `H2` ONLY individual `setup_type`s across all 262 types that had `N >= 20` and `EV > $0` strictly inside `H1` (`06/29..09/08`).
3. **Individual `H1`-Frozen (`N_reg >= 12` & `EV_reg > $0`, `VX`-Regime Specific):** Pick `setup_type` × `{Stress, Contango}` pairs that met `N >= 12` and `EV > $0` strictly inside `H1`, and trade them on `H2` only inside their qualifying `VX` regime.
4. **Causal Rolling Daily Individual (`N >= 20`, `EV > $0`, strictly prior dates):** On each `H2` trade date `d`, take any individual `setup_type` (or `setup_type × VX_regime` at `N >= 15`) whose cumulative resolved real trades from `06/29..d-1` have `N >= 20` (or `15` per regime) and `EV > $0` (both unrouted and `VX`-regime-matched).
5. *(Reference comparison only — explicitly tagged non-causal):* In-sample hindsight `21`-setup list scored on `H2` to show the size of hindsight selection bias vs. real causal selection.
