# Prereg: Silver (`SI` / `SIL`) Overnight POC Rotation Join on Held-Back Months `2025-05-17..2026-12-14`

Frozen 2026-12-15 14:16 ET, before any held-back Silver outcome is read. Family / claim `poc_join_si_on_held_back_20261215`. Script `scripts/edge_plan/poc_join_si_on_held_back.py`. **1 counted test**, authorized by the user ("Yeah, check out silver").

## Frozen Rule (unchanged from Look 1562)
- **Data:** `scratch/stat_model/stitched_1m_SI.parquet`, `SIL` micro (`$1,000/pt`, tick `0.005`, RT cost `$11.60`).
- **Detector:** Real `detectSignalEvents(0.14 * ADR20, 'standard', max(theta_base, 0.05 * R), ..., 'fixed', 0.005)` via `r2b_js_events.mjs` (hr-022).
- **Session:** Overnight / off-pit (`NOT` in `08:25–13:25 ET`, i.e., `main == 0`).
- **Exit (`Y_clean`):** Entry at next bar's open, stop `0.12 × ADR20` from entry, else mark-to-market at close `120` bars later, in ADR20 units. Net dollars = `pts × 1000 − 11.60` (1 SIL).
- **Reference bars:** Loaded from `2025-01-01` solely for ADR20 and 60-session `theta_base`; **no outcomes are computed before `2025-05-17`**.

## Held-Back Window (pinned, cv-021)
- `2025-05-17 .. 2026-12-14` (logged as `SEALED` `2025-05-17..2026-06-14` + `EXPLORE` `2026-06-15..2026-12-14`, read together as one result, both parts reported side by side).

## Counted Test (1 test, alpha 0.05)
- **H1:** `mean(Y_clean) > 0` on Silver overnight fires (`one-sided day-blocked bootstrap p < 0.05`) **AND** mean actual net USD per SIL `> 0` (after `$11.60` RT cost).

## Beside (described, not counted)
- Sealed year (`2025-05-17..2026-06-14`) vs post-sealed (`2026-06-15..2026-12-14`).
- Main pit session (`08:25–13:25 ET`) for comparison.
- Long vs Short (cross-checked against calibration).
- Non-overlapping (1 open trade at a time) and 1-trade-per-session caps (Max DD, worst day, total actual 1-SIL `$`).
- Note on quote/slippage: Silver spreads can be wider than 1 tick overnight (row 568); any pass still requires a quote-fill / paper check before Sim1.
