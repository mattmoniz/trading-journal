# Prereg: NQ POC Rotation Join `C4_IMPLIED_WIDE` on Held-Back Months `2025-05-17..2026-12-14`

Frozen 2026-12-15 13:41 ET, before any held-back outcome is read. Family / claim `poc_join_c4_held_back_20261215`. Script `scripts/edge_plan/poc_join_c4_held_back.py`. **1 counted test**, authorized by the user ("Let’s spend it on the history. Let’s check how NQ does on the history and see if there’s anything else you can learn to improve it").

## Frozen Rule (unchanged from Look 1559)
- **Detector:** Real `detectSignalEvents(0.0022, 'standard', theta, ..., 'pct')` via `r2b_js_events.mjs` (hr-022).
- **Feature:** `C4_IMPLIED_WIDE = prior_close(VXN) / 100 / sqrt(252) * entry / ADR20`, ranked causally within each session (`Cash 09:30–16:00 ET` vs `Overnight 18:00–09:29 ET`) against the prior `1,500` fires in the same session.
  - Reference bars loaded from `2021-01-01` (explore history) purely to populate ADR20, `theta`, and the 1,500-fire causal rank buffer; **no outcomes are computed before `2025-05-17`**.
- **Outcome `Y_clean`:** Entry at next bar's open, stop `0.12 ADR20`, else mark-to-market at close `120` bars later, in ADR20 units.

## Held-Back Window (pinned, cv-021)
- `2025-05-17 .. 2026-12-14` (`stitched_1m_NQ.parquet` + `VXN`).
- Logged as `SEALED` (`2025-05-17..2026-06-14`, 1 counted test) + `EXPLORE` (`2026-06-15..2026-12-14`, 0 extra tests; read together as one result, both parts reported side by side).

## Counted Test (1 test, alpha 0.05)
- **H1:** `mean(Y_clean[top_tercile]) > mean(Y_clean[bottom_tercile])`, one-sided day-blocked bootstrap (`p < 0.05`), **AND** `mean(Y_clean[top_tercile]) > 0`.

## Beside (described, not counted)
- Cash (`09:30–16:00 ET`) vs Overnight (`18:00–09:29 ET`) separately (`top / mid / bot`, actual 1-MNQ dollars after `$2` RT cost, and normalized at ADR 638 / 910).
- Sealed year (`2025-05-17..2026-06-14`) vs post-sealed (`2026-06-15..2026-12-14`) separately.
- Non-overlapping position cap (at most 1 open trade at a time) and 1-trade-per-day cap (max DD, worst day, Sharpe, total `$`).
- Long vs Short, stop-out rate, win rate, and top-5-days share.
