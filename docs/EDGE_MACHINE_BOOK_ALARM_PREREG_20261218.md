# Edge machine build item 4: the layer C book alarm, REPORT-ONLY (2026-12-18)

## What it does

A nightly word (HOLDING / FADING-1 / FADING-2) on the weekly page. It is computed from the live Sim1 book's pooled day sums, using the replay's own alarm and bounds (row 687). It cuts nothing. The replay showed it cannot act inside an evaluation (the race is decided first). In a funded account it saves money only on a real break. So it is a note for the user, not a trigger.

## Inputs

- **Seats:** the NQ book seats that are live on Sim1, matching row 651's Q1 book:
  - NOISE_BAND_*, STRONG_OPEN_*, VOL_CONTROL_CLOSE_LONG/SHORT, OOB_ORB_LONG/SHORT, GAP_REVERSAL_*, BREAK_RUN_*;
  - MES / gold / crude / report-day seats are out.
- **Trades:** real Sim1 rows only: `origin_status = 'ACTIVE'`, a terminal status, `actual_pnl` not null.
- **Day sums:** one number per session (stacked or same-moment trades count once, cv-025). Sessions with no trade count as 0, as in the backtest book.
- **Start:** 2026-12-03, the roster start used by layer B. The roster grew inside the window (hr-063): the page prints the seat count per week beside the word.

## The alarm

- **Function:** `evidence.cusum_vs_zero`, the same as the replay (`replay.alarm`, hr-022).
- **Reference and bounds:** delta and h1 / h2 from `scratch/edge_machine/replay/calibration.json` (delta $5.74 a session, h1 18, h2 23).
- **SD warm-up:** the trailing SD warms up on the last 200 calibration-half sessions of the backtest book, exactly as in the replay.

## The blind (plan section 10)

- The job reads blind seats' results inside the job and prints only the pooled word, S and the session count. No seat-level number is printed or stored.
- The word does leak the book's pooled direction. That is a planned harm stop, accepted here.

## Not done

- No action of any kind.
- No per-seat alarm: that is layer D, build item 6.
