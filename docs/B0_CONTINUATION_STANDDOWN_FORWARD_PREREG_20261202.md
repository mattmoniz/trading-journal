# B0 without CONTINUATION setups: forward test (register row 242)

Status: **DRAFT 2026-12-02**. Needs an Opus xhigh critique before it is frozen. The user gave the go on 2026-12-02 ("Both": test a CONTINUATION
stand-down AND sizing for the $2k account). Family `b0_continuation_standdown_20261202`. Nothing here changes Sim1. The arm is a
paper replay, and any live change needs hr-031, hr-073 and the user's go.

## Why
- B0 (today's Sim1 rules replayed by the account card's engine) lost -$1,303 over 805 trades, 2026-07-09..12-01, with a -$10,048 max
  drawdown.
- CONTINUATION setups lost -$4,637 over 224 trades: -$20.7 per trade, day-block 95 % CI -$46..+$2.
- MEAN_REVERSION made +$890 over 470 trades; UNCLASSIFIED made +$2,443 over 111.
- This was found by READING the window (descriptive, after the fact). Testing it on the same months would be circular.
- No fire history exists before 2026-07-08; the older rows are synthetic BACKFILL with a different engine (hr-006).
- So the judge is FORWARD data only.

## 1. Arms (combined B0 replay, hr-073; the card's engine, every live gate)
- **U:** B0 exactly as the card computes it.
- **G:** B0 with ONE more stand-down: every fire whose strategy_family is CONTINUATION, as stored at fire time, is not taken (reason
  GUARD_NO_CONTINUATION).
  - It goes through the same engine, so the day switch, off-for-day, the $1k DLL, BUSY_OPPOSITE and L1 interact exactly as live would.
  - A stood-down fire never occupies the book.
- **Window:** forward sessions from 2026-12-02, as the card scores them (blind streams excluded upstream, as the card does).

## 2. Statistic and reads (group-sequential, fixed now; cv-006)
- **Unit:** the trading day.
- **Statistic:** d = daily P&L of G minus daily P&L of U, with a 5-session moving-block bootstrap.
  - Each read reports the mean of d and its one-sided p for mean(d) > 0.
  - It also reports G and U totals, max drawdown, the worst day, and the trade counts.
- **Reads** at the first nightly after 30, 60 and 120 forward sessions (O'Brien-Fleming-type boundaries, one-sided):

  | Read | PASS if p < |
  |---|---|
  | 1 | 0.0005 |
  | 2 | 0.014 |
  | 3 | 0.045 |

- **Harm stop:** at reads 1 and 2, if mean(d) < 0 with one-sided p(mean(d) < 0) < 0.01, stop as HARMFUL.
- **Between reads:** counts only. No P&L of either arm is shown.

## 3. Next steps
- **PASS:** a Sim1 proposal (stand CONTINUATION down) through hr-031 and hr-073, with the user's go.
- **HARMFUL or read-3 FAIL:** CONTINUATION stays. Recorded with the detectable size at each read.
- **Reported only:** the same arm per CONTINUATION setup type, and per session. No per-type promotion follows (cv-006).

## 4. Build (Hydrogen)
- A nightly step that runs the combined B0 replay with and without GUARD_NO_CONTINUATION over the forward sessions. It reuses
  unified_account.build, j146 run_live_like_book and stand_down_mask (hr-022). Counts-only summary.
- A read() that refuses before the boundaries' dates.
- Identity test: an empty stand-down reproduces the card's B0 exactly.
