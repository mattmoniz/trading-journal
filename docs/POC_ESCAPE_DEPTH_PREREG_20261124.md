# Pre-Registration: POC escape scaled by RESTING book depth, tail events only (the user's depth idea)

Written 2026-11-24 (from `date`) BEFORE the signal script exists and before any outcome of this family is read. Family `poc_escape_depth_20261124`; claim slug `poc_escape_depth_20261124`. Origin: Argon's critique of row 154 (look 506): the executed-volume denominator is not the user's idea and an 80/20 cutoff is not a tail test. Argon's claim that the row-154 score cancelled to +/-1 was checked and is false (|V| = 1 on 0.2 percent of RTH bars); the other two points are accepted. User go 2026-11-24 ("yes if thats whats required").

## 1. Data and window
- **Window:** every date 2026-06-15..2026-11-23 that has a `.depth` file passing the checks below. This window has not been read for any POC or depth-ratio idea. It is ALL the depth data, so this test spends it. It is logged as a FORWARD look. The B2-fade test read this window for a different signal; that does not touch this family.
- **Bars:** 5-minute tick bars with per-bar POC and 70 percent value area (`scripts/poc_escape/build_bars_5m.py`, validated in row 154).
- **Depth:** `scripts/poc_escape/build_depth_5m.py` replays each file with the canonical `depth_reader.OrderBook` and records the committed book at each 5-minute boundary: the summed size of the 10 best bid levels (`bid10`) and 10 best ask levels (`ask10`). The snapshot at bar t's start is the book as bar t-1 ended, so it is causal. A date counts only if its depth contract equals the tick store's contract and its median mid is within 2 percent of the median trade price (wl-126). A snapshot with a crossed, locked or empty book gives no signal. Check on 2026-07-15: bar opens sit inside the snapshot's best bid/ask on 98.7 percent of RTH bars, and the spread matches the audited Stage-0 BBO builder.
- **Rolls and bad dates:** same `unsafe_keys` rule as row 154.
- **Cost:** 2.0 points ($4) round trip; a 3.0-point sensitivity.

## 2. Score (Argon's form, fixed now)
- `S[t] = (C[t] - POC[t]) / TR_ref[t] x D_ref[t] / D_opp[t]`, where:
  - `TR_ref` = the median 5-minute true range at bar t +/- 1 over the previous 20 same-arm sessions (as in row 154, addendum 1).
  - `D_opp` = `ask10` at bar t's start when `C > POC`, `bid10` when `C < POC`. When `C == POC`, `S = 0`.
  - `D_ref` = the median of that same side's depth at bar t +/- 1 over the previous 20 same-arm DEPTH sessions (at least 10, because depth history is short).
- **Tail cutoff (no fixed number, hr-003):** LONG when `S` >= the 97.5th percentile, SHORT when `S` <= the 2.5th percentile, of `S` at bar t +/- 1 over the previous 20 same-arm depth sessions (at least 10). That targets about 2 signals per RTH session.
- **Compaction gate:** `Compaction = 1 - (VAH - VAL) / max(H - L, 0.25)` must be at or above its rolling 60th percentile (same bar-of-session window, previous 20 sessions). This replaces Argon's fixed 0.40.
- **Entry / holds:** enter at `O[t+1]`, exit at `C[t+h]`, with h = 3 bars (15 minutes) and h = 12 bars (60 minutes). Each horizon has its own signal list and de-overlap (one position at a time per horizon).
- **Windows by bar start:** RTH 09:50..15:25 for h = 3 and 09:50..14:40 for h = 12. Globex 18:30..07:25 for h = 12.

## 3. Counted tests (6), Holm alpha 0.10
RTH long and short at h = 3 and h = 12, and Globex long and short at h = 12 (hr-002, hr-039: Globex from scratch, may reverse). Statistic: `sum(rNet)/N` with `rNet = (side * (C[t+h] - O[t+1]) - cost) / TR_ref[t]`. Day-block bootstrap, 10,000 draws, seed 20261124, one-sided (> 0).

## 4. Controls (same bars, same pass, same tail rule and gate, hr-041; reported, not counted)
- **S0, no depth:** `(C - POC) / TR_ref`. It asks whether the book adds anything at all.
- **S_exec, executed volume:** the same form with the opposing side's aggressor volume of bar t in place of resting depth (Argon's distinction).
- **Placebo:** random direction on the S signal bars, 1,000 draws (cv-029).
- **S minus S0:** day-block CI of the difference per cell.

## 5. Power and rules
- **Power:** expected N is about 1 signal per side per session per horizon over about 85 usable RTH sessions after warm-up, i.e. roughly 60-100 per cell. The MDE will be several points, above the 7-point bar for a 60-minute hold too, so this test is UNDERPOWERED by construction. A null PARKS it (with the MDE stated) and can never retire it. This is the only depth data; a re-read waits for more depth sessions (the nightly depth backup keeps accumulating them).
- **LEAD for a cell requires ALL of:**
  - Holm p < 0.10.
  - Day-block 95 percent CI above zero.
  - Positive in both chronological halves and without the 3 best days.
  - Above the placebo's 95th percentile.
  - The S mean above the S0 mean (the book must add something).
  - N >= 20 on >= 10 days.
- **LEAD next step:** a forward SHADOW log (no orders) and a re-read at +60 depth sessions.
- **NOT SHOWN:** park, with the next read due at +60 depth sessions.

## 6. Procedure
1. Depth snapshots built and checked (step 1 above). Lookahead tests (future poison, same-session poison, later sessions removed) pass as their own command.
2. `--signals-only` counts are printed with no outcome.
3. `--run` logs the FORWARD look (tests 6) before any number, then prints the report. Then `recordClaim()`, register row 155, an index rebuild, and an independent re-derivation of 2-3 trades (cv-020).

## 7. Addendum 1 (2026-11-24, after Argon's depth-reader checklist, BEFORE any outcome or signal count of this family)
- **PRIMARY depth changed to time-weighted:** `D_opp` = the time-weighted top-10 depth over bar t itself. It is sampled once per second (the committed book at each second boundary, 300 samples) and is known at bar t's close, when the signal is taken. It measures the book DURING the escape, which matches the user's contemporaneous EMA(depth). A bar needs at least 150 valid samples.
- On 2026-07-15 the single bar-start snapshot correlated only 0.42 with the bar's time-weighted depth, so the snapshot is too noisy to be primary. The bar-start snapshot version is kept as an uncounted sensitivity (`SSNAP`). `D_ref` uses the same field as `D_opp`.
- **Checklist coverage:**
  - (1) CLEAR_BOOK batches are committed atomically by `depth_reader.OrderBook`. Seconds sampled while a non-CLEAR batch is still open are excluded and counted (0 on 2026-07-15; 28 percent of records carry no end-of-batch flag).
  - (2) Zero-quantity levels are removed by `OrderBook` and filtered again in the top-10 sum.
  - (3) Crossed or empty samples are excluded and counted (0.06 percent on 2026-07-15). The trade-vs-quote validation is the audited claim `depth_book_valid_ms_resolution_20261117`, and bar opens fall inside the snapshot spread on 98.7 percent of RTH bars.
  - (5) Timestamps are int64 microseconds since 1899-12-30 UTC (depth_reader, verified against Sierra's docs), converted with zoneinfo America/New_York, the same as the tick bars. A DST or hour error would fail the bar-open check.
