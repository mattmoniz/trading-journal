# Pre-Registration: bar POC escape on 15-minute and 1-hour bars with 1- and 4-hour holds (sealed window)

Written 2026-11-24 (from `date`) BEFORE any script for it exists and before any outcome of this family is read. Family `poc_escape_long_hold_20261124`; claim slug `poc_escape_long_hold_20261124`.

**Origin:**
- Every short-hold test on 2026-11-24 (register rows 152-156) died on the 2-point round trip. The whole 280-setup pool is +$0.09 gross per fire.
- The user reads bar POC / value area on 4-hour charts.
- Argon proposed longer holds. Claude corrected its reading of row 154 (the 60-minute figure was a +0.02 ATR uncounted decay point, not a cleared cost), so this is a fresh hypothesis, not a confirmation.
- User 2026-11-24: "yep write it".

## 1. Hypothesis
When a bar closes far from its own volume POC (price escaped the bar's liquidity center), price keeps going in that direction over the next 1 to 4 hours by more than the 2-point cost. Longer holds make the cost a small share of the move.

## 2. Data and window
- **SEALED window 2025-05-17..2026-06-14**, spent ONCE under this family through `spendSealedLook()` (hr-023). No sealed look exists for this family. The explore years (2023-04..2025-05) were already read for POC escape at 5 minutes (row 154), and reading them again for a longer hold would be choosing after seeing.
- **Ticks:** the per-date tick store (`scratch/msm/ticks/NQ`), front-month per date, aggressor side known. The 2025-05..08 NQ bars were tick-repaired on 2026-11-10, and the tick store itself is unaffected.
- **Bars:** 15-minute and 60-minute bars built from ticks by the row-154 builder generalized to a bar length (same POC rule: max-volume price, ties to the range middle then lower; same 70 percent value area), stamped at their START.
  - RTH 15-minute bars: 09:30..15:45 starts (26 a session).
  - RTH 60-minute bars: 09:30, 10:30, ..., 14:30 starts (6 full bars; the 15:30-16:00 half bar is not used).
  - Globex 60-minute bars from 18:00 (18:00..08:00 starts).
- **Seed bars before 2025-05-17** (prices and volume only, no outcome) fill the first 20-session baselines.
- **Rolls and bad dates:** a signal is dropped on a session whose contract differs from the previous session's, or that touches a `bad_dates` entry (`nq_roll_stitches.json`; in this window 2025-06-15, 2025-09-17/18, 2025-11-27).
- **Cost:** 2.0 points ($4) round trip (MNQ $2/pt, $2 commission from `server/config/instruments.js`, 1.0 point assumed slippage). A 3.0-point sensitivity.

## 3. Signal (one primary form, fixed now)
- **Escape:** `E[t] = (C[t] - POC[t]) / TR_ref[t]`. `TR_ref` = median true range of the same bar-of-session over the previous 20 same-arm sessions (strictly earlier, at least 15).
- **Tail cutoff (rolling, hr-003):** over the previous 20 same-arm sessions at the same bar-of-session (plus or minus 1 bar), a LONG fires when `E` reaches the high percentile `P_hi` and a SHORT when it reaches the low percentile `P_lo`. The percentiles are fixed now so each bar size targets about 1-2 candidate fires per session:

  | Bar size | P_hi | P_lo |
  |---|---|---|
  | 15-minute | 95 | 5 |
  | 60-minute | 85 | 15 |

- **Entry:** the open of the first 1-minute bar after the signal bar closes (the next bar's open). **Exit:** the close of the 1-minute bar that ends at entry + hold. Holds of 60 and 240 minutes.
- **One position per cell:** a signal blocks new signals in that cell until its exit.
- **Last signal-bar close times:**

  | Session | 60-minute hold | 240-minute hold |
  |---|---|---|
  | RTH (exit by 15:55 ET) | 14:55 | 11:55 |
  | Globex 60-minute bars | 08:30 | 05:30 |

  No RTH signal bar closes before 09:45 (15-minute) / 10:30 (60-minute), the first full bar. The Globex bar starting 18:00 is excluded (cv-056).

## 4. Counted cells (10), Holm alpha 0.10
- RTH: bar {15m, 60m} x hold {60, 240} x side {long, short} = 8 cells.
- Globex: 60-minute bars x 240-minute hold x side = 2 cells (hr-002; hr-039, Globex tested from scratch and may reverse).
- **Statistic:** `sum(net_pts)/N` with `net_pts = side x (exit - entry) - 2.0`. Inference in points, not ATR units: the long holds make points the natural unit, and it avoids the unit disagreement seen in row 153. Day-block bootstrap, 10,000 draws, seed 20261124, one-sided (> 0).

## 5. Controls (same bars, same pass, same tail rule, hr-041; reported)
- **C1, open-anchored:** `E` with POC replaced by the bar's open. It asks whether the POC adds anything over the bar's own direction.
- **Placebo:** random direction on the signal bars, 1,000 draws (cv-029).
- **Value-area subgroup (descriptive):** the signals whose close is also beyond the bar's value area in the signal direction.

## 6. Power (stated before any outcome; co-025)
Expected about 200-300 signals per RTH cell. A 4-hour NQ move has a standard deviation of roughly 60-80 points, so the 240-minute cells' MDE is likely about 8-12 points: UNDERPOWERED by the 7-point bar. The 60-minute cells are likely 4-6 points. The script prints each cell's MDE before its mean. An underpowered null parks the cell and never retires it.

## 7. Rules
- **LEAD for a cell requires ALL of:**
  - Holm p < 0.10.
  - Day-block 95 percent CI above zero.
  - Positive in both chronological halves and without the 5 best days.
  - Above the placebo's 95th percentile.
  - Mean above the C1 open-anchored control in the same cell.
  - N >= 20 on >= 10 days.
- **LEAD next step:** a forward SHADOW log (no orders) of that exact cell, a bracket / stop addendum prereg, and a re-read after 60 forward signals. hr-003 note: the percentile cutoffs are already rolling.
- **NOT SHOWN:** park with N, CI and MDE. Short-to-medium-hold bar-POC escape would then be a second family null after row 154; with both powered and pre-registered, the idea can be retired under co-025 only for the powered cells.

## 8. Procedure (cv-111: check and sealed run are separate commands)
1. Generalize `scripts/poc_escape/build_bars_5m.py` to `--minutes {5,15,60}` (5 must reproduce the existing 5-minute files byte for byte), and build 15- and 60-minute bars for 2025-04-01..2026-06-14. Unit checks: OHLC and volume equal to the `price_bars_primary` aggregate on sample dates.
2. `scripts/poc_escape/long_hold.py` with `--signals-only` (counts, no outcome), lookahead tests (future-poison, same-session-poison, later-sessions-removed; synthetic or no outcomes), and `--check`: a full run on the EXPLORE window logged as an EXPLORE look with tests = 0, a pipeline check only. Its numbers are not read for decisions and are printed only as a pass / fail of the pipeline (non-empty cells, no NaN).
3. `--run`: `spendSealedLook()` first, then the report. Then `recordClaim()`, register row 157, index rebuild (co-023), and an independent SQL re-derivation of 2-3 trades (cv-020).

## 9. Amendment 1 (2026-11-24, after Argon's review, BEFORE any check, signal count or outcome of this family; supersedes sections 3, 4 and 6 where they differ)
1. **Score.** `E_VA[t] = (C[t] - POC[t]) / max(VAH[t] - VAL[t], 0.25 x TR_ref[t])`: how many value-area widths the close escaped from the bar's own volume node.
   - Section 3's `E = (C - POC)/TR_ref` is dropped: `|C - POC|` is bounded by the bar's range, so its top 5 percent is mostly exhausted giant bars, the same bars the open-anchored control picks.
   - The control C1 becomes `(C - O) / max(VAH - VAL, 0.25 x TR_ref)`: same denominator, open instead of POC.
2. **Not-exhausted gate.** The bar's range ratio `(H - L) / TR_ref` must lie between the 20th and 95th percentiles of that ratio over all eligible bars of the previous 20 same-arm sessions. These are rolling percentiles instead of the fixed 0.8x / 2.2x suggested (hr-003). The same gate applies to C1.
3. **Tail cutoffs pooled across the session.** `P_hi` / `P_lo` (15-minute: 95 / 5; 60-minute: 85 / 15) are taken over ALL eligible bars (signal-bar closes inside the cell's window) of the previous 20 same-arm sessions, not the same bar-of-session plus or minus 1. Still at least 15 prior sessions.
4. **Counted family = 4 cells, Holm alpha 0.10:** RTH, 60-minute hold, bar {15m, 60m} x side {long, short}.
   - Uncounted descriptive: all 240-minute cells (RTH 15m and 60m bars; Globex 60m bars) and a Globex 60-minute-bar 60-minute-hold cell (hr-002).
   - Consequence stated now: no 4-hour result from this test can be a LEAD; at most it motivates its own prereg.
5. **Expected N corrected.**
   - RTH 60m bars x 240m hold has only the 10:30 and 11:30 closes, so about 65-75 signals, not 200-300.
   - RTH 15m bars x 240m hold uses closes 09:45..11:45.
   - The counted 60-minute-hold cells are expected at roughly 150-300 each. The script prints each MDE before its mean.

Everything else (window, cost, controls, placebo, lead rules applied to the 4 counted cells, procedure) is unchanged.
