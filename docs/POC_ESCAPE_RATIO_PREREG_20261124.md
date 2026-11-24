# Pre-Registration: POC-escape ratio (the user's range-to-liquidity ratio with a directional numerator)

Written 2026-11-24 (from `date`) BEFORE any script exists and before any outcome is read. Family `poc_escape_ratio_20261124`; claim slug `poc_escape_ratio_20261124`. Origin: user 2026-11-24, "take our bid/ask depth idea and change the numerator to try and give us a direction to lean on", plus bar-based POC / value area; Argon's reply proposed the POC-escape numerator; Claude's review chose the design below and the user said "ok". EXPLORE only: a pass is a LEAD (co-024). The liquidity pull itself stays parked; this is a new signal built on the same ratio, reopened on the user's word.

## 1. Data
- **Ticks:** the per-date tick store `scratch/msm/ticks/NQ/<date>.parquet` (`scripts/msm/tick_store.py`: front-month contract per date, aggressor side per trade, unknown-side share 0 on checked dates). Streamed one date at a time (hr-028).
- **Bars:** 5-minute bars built from those ticks, stamped at their START (a bar is known at start + 5 min, cv-118). Per bar: O, H, L, C, volume, AskVol (buyer-aggressor volume), BidVol (seller-aggressor volume), and the bar's own volume-at-price histogram at the 0.25 tick.
- **Bar POC:** the price with the most volume inside the bar; ties go to the price closest to the middle of the bar's range, then to the lower price. **Value area (descriptive only):** grown one tick at a time from the POC toward the side with more volume until it holds 70 percent of the bar's volume (equal sides: add both).
- **Sessions:** RTH anchored 09:30 ET (78 bars), Globex anchored 18:00 ET through 09:30 (186 bars), never mixed (hr-002). No indicator crosses a session.
- **Window:** explore 2023-04-10..2025-05-16 for signals; ticks from 2023-03-07 only seed the 20-session baselines (no outcome read there). Sealed and forward windows are not touched.
- **Rolls / bad data:** a signal is dropped when its date or the previous trading date has a different tick-store contract (roll), or touches a `bad_dates` entry of `scripts/lib/data/nq_roll_stitches.json`.
- **Cost:** 2.0 points round trip (MNQ $2/pt, $2 commission from `server/config/instruments.js` plus 1.0 point assumed slippage); 3.0-point sensitivity.

## 2. The score (one primary form, fixed now)
- Numerator, the escape from the bar's own POC: `Up = max(0, C - POC)`, `Dn = max(0, POC - C)`.
- Denominator, executed liquidity on the side being attacked: `muUp = EMA5(Up) / max(EMA5(AskVol), F)`, `muDn = EMA5(Dn) / max(EMA5(BidVol), F)`, with `F = max(0.1 * EMA5(Volume), 1)` (a divide-by-small guard from the review, not a trading threshold). EMA period 5 bars, seeded at the SMA of the session's first 5 bars, reset each session.
- `V = (muUp - muDn) / (muUp + muDn)`, and `V = 0` when both are 0. Range -1..+1.
- **Cutoffs (no fixed number, hr-003):** LONG when `V[t]` is at or above the 80th percentile, SHORT when at or below the 20th percentile, of `V` at the same bar-of-session (plus or minus 1 bar) over the previous 20 same-arm sessions (strictly earlier dates; at least 15 sessions with values, else no signal).
- **Signal windows:** RTH bars starting 09:50..15:25 ET (the EMA is valid from the 5th bar; the 09:30-09:34 dead zone is inside the warm-up), Globex bars starting 18:30..08:25 ET.
- **Entry / exit:** enter at the next bar's open `O[t+1]`, exit at the close of bar `t+3` (15 minutes; fixed now, not chosen from data). One position per model and arm: a signal blocks new signals until bar `t+3`.

## 3. Controls (same bars, same pass, same cutoff rule, hr-041)
- **C1, open-anchored:** the same score with the POC replaced by the bar's open (`Up = max(0, C - O)`, `Dn = max(0, O - C)`). It asks whether the POC adds anything over the open.
- **C2, ClosePos:** `(C - L) / (H - L)`, the same 80th / 20th percentile rule. It asks whether the POC adds anything over where the bar closed in its range.
- **C3, delta:** `(AskVol - BidVol) / Volume` of the bar, same rule.
- A random-direction placebo on the V signal bars (1,000 draws, cv-029).

## 4. Counted tests (8), Holm alpha 0.10 over all 8
- T1-T4: V signals, mean net `rNet = (side * (C[t+3] - O[t+1]) - cost) / ATR14_5m[t]` > 0, for RTH long, RTH short, Globex long, Globex short. `ATR14_5m` = EMA14 of the 5-minute true range within the session.
- T5-T8: for each same cell, V minus C2 (ClosePos) mean `rNet` > 0, a day-block bootstrap on the difference (days resampled jointly for both arms).
- C1 and C3 comparisons are reported, not counted.
- Statistic `sum / N` (hr-062); day-block bootstrap, 10,000 draws, seed 20261124, one-sided.

## 5. Lead / park rules
- **LEAD for a cell:** T(cell) and T(cell vs ClosePos) both pass Holm, AND the day-block 95 percent CI is above zero, AND the mean is positive in all three chronological terciles and without the 5 best days, AND N >= 20 on >= 10 days, AND the mean is above the placebo's 95th percentile.
- **LEAD next step:** a forward SHADOW log (no orders), a bracket addendum, the resting-depth version (section 6) read as support, and a stated re-read.
- **NOT SHOWN:** park with N, CI and MDE stated; the MDE is printed before any mean (co-025). A cell that beats zero but NOT ClosePos is reported as "direction comes from where the bar closed, not from the POC".
- Descriptive (uncounted): gross before cost, decay at 1 / 2 / 6 / 12 bars, the value-area metrics (close outside the value area, compaction) as a breakdown of the V signals, POC migration (`POC[t] - POC[t-1]`) as a breakdown, the first-hour share, and the per-arm V distribution.

## 6. Stage 2: resting book depth (user's original denominator), descriptive only
After Stage 1, the same score with `AskVol` / `BidVol` replaced by the resting ask / bid depth summed over the top 10 levels at the start of bar `t` (the `.depth` files via `scripts/depth_absorption/depth_reader.py` with `detect_price_scale` and the contract check, wl-126), on every depth session available. About 100 sessions, so it is UNDERPOWERED by construction; it gets its own ledger look and is reported only as agreeing or disagreeing in sign with Stage 1. No promotion can rest on it.

## 7. Procedure and ledger
1. Build `scripts/poc_escape/build_bars_5m.py` (ticks to 5-minute bars with POC / value area, one cache file per date) with unit checks: OHLC and volume equal to the 5-minute aggregate of `price_bars_primary` on sample dates; POC on hand-made tick sets.
2. Build `scripts/poc_escape/signals.py` with a `--signals-only` mode (counts, no outcome) and lookahead tests (future-poison, same-session-poison, later-sessions-removed), run as their own passing command first.
3. `--run`: `logLook` (EXPLORE, tests 8) before any number (hr-023), then the report; then `recordClaim()`, register row, index rebuild (co-023); an independent SQL / tick re-derivation of 2-3 trades (cv-020).

## 8. Addendum 1 (2026-11-24, written after `--signals-only` counts and BEFORE any outcome was computed)
- The in-session `ATR14_5m` (section 4) is undefined until a session's 14th 5-minute bar, which silently removed every RTH signal before 10:35 and every Globex signal before 19:05 (the "missing" counter, about 9 per session). That contradicts the signal window in section 2.
- Replacement return scale, for ALL cells and controls alike: `R[t]` = the median 5-minute true range at bar `t` plus or minus 1 over the previous 20 same-arm sessions (strictly earlier, at least 15 sessions). `rNet = (side * (C[t+3] - O[t+1]) - cost) / R[t]`. It is causal, and time-of-day matched. Points and dollars are reported unchanged beside it.
- Nothing else changes.
