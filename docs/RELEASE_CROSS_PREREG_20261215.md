# Row 603 prereg: cross-market reads on announcement days (does one market's reaction call the index futures?)

Frozen 2026-12-15 ~20:55 ET, before any cross-market outcome is read. Register row 603; family / claim `release_cross_20261215`; script `scripts/edge_plan/release_cross.py`.

## Why

On 2026-12-15 the user asked whether "all correlations" had been run. Rows 592-602 tested every report against every market, but always with each market's own signal. Cross-market transmission is untested: does the bond, currency or commodity reaction to a release call the next move in the index futures the prop account trades?

## Part A: the counted test

- **Signal markets (A):** ZN, 6E, 6J, GC, SI, CL.
- **Traded markets (B):** NQ, ES, RTY (MNQ / MES / M2K, the prop account's instruments).
- **Windows:** the row 595 signal windows, with the signal taken from A and the trade taken in B. The entry, exit, ADR20 scaling and dollars are B's own.
  - UNWIND: signal = A's move over the hour before the release; trade = B from c+5 to c+60.
  - AFTER_1H / AFTER_2H: signal = A's first 5 minutes; trade = B from c+5 to c+60 / c+120 (FOMC: c+115).
  - REST_OF_DAY: signal = A's first hour; trade = B from c+60 to 15:55.
  - NEXT_DAY: signal = A's report-day close-to-close move; trade = B's next session, 09:30 to 15:55.
- **Reports:** the 17 of rows 595 / 596, on the `release_ism.calendar()` dates, all listed dates.
- **Cells:** 17 x 6 x 3 x 5 = 1,530. The direction (WITH / AGAINST A's sign) is picked in PICK (to 2021-12-31) and judged in CHECK (2022-01-01 to 2025-05-16).
- **Data:** to 2025-05-16 only; the held-back window stays unread.
- **Machinery:** `release_windows.run_all`, unchanged, with `seed_tag` 603. Only its per-cell values are swapped for the cross-market ones (hr-022: `window_values` / `xs` are the real functions).
- **Verdicts, as row 595:**
  - PASS = CHECK t above the null's q90 of the max over all 1,530 cells, both halves > 0 and $ > 0.
  - LEAN = the t >= 2 count is above the null's q90.
  - Otherwise NOT SHOWN.
- **Trial cells** ($ > 0, both halves > 0, t >= 1) are frozen to `scripts/edge_plan/data/release_cross_trial_cells_20261215.json` for the paper log.

## Part B: overlap among the 146 paper cells (descriptive, not a test)

The per-date net dollars of each paper cell are computed on CHECK report dates. For every pair of cells sharing at least 15 dates, the Pearson correlation is computed. Cells whose correlation is at least 0.6 are grouped (union-find). The output is the number of independent bets, overall and on the prop instruments. These outcomes were already read by looks 1600 / 1602 / 1607 / 1609; Part B logs its own EXPLORE look and decides nothing.

## Context splits (standing user rule)

The volatility and relative-volume splits are described beside the result, never counted, and judged on forward data only.
