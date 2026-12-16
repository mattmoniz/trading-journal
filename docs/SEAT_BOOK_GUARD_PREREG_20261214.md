# Drawdown guard for the 50K race: skip big-forecast days when the cushion is thin (register row 532)

**Frozen 2026-12-14 10:31 ET, before any run.** Family / claim `seat_book_guard_20261214`. Script `scripts/edge_plan/seat_book_guard.py`, to be built and run by Hydrogen (Gemini) on the user's word ("You can have hydrogen run that test for you"); audited by Claude (hr-034).

## 1. Why

The volatility and volume tools forecast HOW BIG a day will be, not which way (rows 267, 384, 529). In a prop race the real danger is a big day hitting while the account sits near its trailing floor. The question: does standing aside on forecast-big days, only while the cushion is thin, raise the pass odds without giving up more than it saves?

## 2. Book and race (reuse, hr-022)

- **Book:** row 509's saved per-seat session dollars (`scratch/edge_plan/seat_book_today/sessions.parquet`, 2,132 sessions), the same seats and versions row 509 / the gap addendum used for the 56.0 / 43.8 book. Plus the gap seat exactly as `scripts/edge_plan/seat_book_gap.py` adds it.
- **Race:** the 63-session race of `combined_book_nb_oob.run_race` (`NP.race`, its seed and draws), with +3,000 to pass and the 2,000 trailing loss. Mirror it exactly.
- **Gate 1:** with the guard OFF, the rebuilt race reproduces row 509's / seat_book_gap's pass / fail / undecided to 4 decimals, in the measured and quarter rows.

## 3. The guard (fixed now)

- **Big day:** NQ overnight range (high - low of 1-minute bars 18:00 prior evening .. 09:29) divided by that session's `adr` (the sessions table's column), above the 80th percentile of the previous 250 sessions' ratios (at least 120). It is known before 09:30, so before every seat's entry.
- **Cushion:** inside each race path, the account balance minus its trailing loss floor before the session starts.
- **Rule:** if cushion < $1,000 AND big day, every seat stands aside that session (0 dollars).

## 4. Shown

Base vs guard, for the measured, quarter-edge and no-edge rows:
- pass / fail / undecided;
- the share of paths where the guard fired at least once;
- the guarded days' average base dollars.

**Beside, not judged:**
- cushion cut-offs 750 / 1,250;
- the big-day flag alone with no cushion condition;
- the implied-move flag (prior-close VXN / 100 / sqrt(252) × prior close / adr, top quintile of its trailing year) in place of the overnight range.

## 5. Reading rule (fixed)

**SUPPORTED ON PAPER** only if both hold:
- (a) row 509's `reading()` says SUPPORTED: the pass share rises in BOTH the measured and the quarter rows, by more than the fail share rises.
- (b) A placebo: the same rule with the big-day flag replaced by a random flag at the same rate (500 draws, seed 7). The guard's measured pass share must be at or above that of >= 90% of the draws.

Otherwise NOT SUPPORTED. In-sample and described only; no counted test.

## 6. Next

- **SUPPORTED:** a live-guard prereg, shown on the phone first (shadow), switched on only on the user's word.
- **NOT:** the gauges stay display and risk notes.

## 7. RESULT (look 1442, Hydrogen run 2026-12-14 10:34 ET, audited by Claude 10:37): NOT SUPPORTED

- **Gate 1 passed:** the rebuilt race reproduces row 509 + gap to 4 decimals (measured 0.5583 / 0.4390, quarter 0.3225 / 0.6753, no-edge 0.2532 / 0.7462).
- **With the guard:**
  - Measured: 0.5565 / 0.4412 (pass -0.18, fail +0.22 points; fired on 37% of race paths).
  - Quarter edge: 0.3175 / 0.6793.
- **Placebo:** the guard's measured pass share is at or above only 72.8% of 500 random-day draws (needs 90%).
- **Why:** the days it skips are the book's BEST days, averaging +$178 on the measured book. Big days are when the trend and opening seats earn, so standing aside on them hands back more edge than it saves in risk.
- **Beside:**
  - The big-day flag with no cushion condition gives 0.5740 / 0.4083, a little better on paper. But it skips 20% of all days, it is in-sample, and it was not the rule tested.
  - The VXN implied-move flag does worse: 0.5323 / 0.4557.
  - Cushion cut-offs 750 / 1,250 change little.
- **Audit (Claude, hr-034):** the base numbers re-read from seat_book_gap/result.json match; look 1442 and the hash 6229ea3471e51ba6 are correct; the flag excludes the current session; the overnight range uses only 18:00-09:29 bars. Hydrogen's answer file came back partly interleaved (co-015), but result.json is complete and agrees.
- **Reading:** the forecasts stay display and risk notes. Skipping big days is the wrong way round for this book.
