# Trend seat: does an entry with no strength behind the break do worse? (row 584, FROZEN 2026-12-15 16:41 ET)

**Asked by the user (2026-12-15, after the 14:00 NOISE_BAND_SHORT lost $327.50):** "Should there be more context input going into a decision to fire at the bottom like that, given there was no real strength pushing or driving down past that low".

**Trades:** the seat as it runs on Sim1. These are the row 505 stage-2 trades `scratch/edge_plan/noise_band_stop/trades_NQ_s025_cap2.parquet`: the published rule, a 0.25 x cash-hours ADR20 hard stop, and at most 2 stop-outs a session. NQ, 2016-09 to 2025-05-16 (explore years only; nothing later, no vault). 1,952 trades over 1,278 sessions; sd 63.7 points a trade.

**Measures** (each causal, from bars that START before the entry check T, cv-118; prices are the closes of those bars):
1. **REL_VOL (counted):** volume of the 30 bars T-30 .. T-1, divided by the mean of the same 30-minute window over the 20 prior usable sessions.
2. **PUSH (counted):** side x (close of bar T-1 - close of bar T-31) / ADR20 (RTH ADR20, `noise_band_momentum.adr20`, shift(1)). This is how hard price moved toward the trade in the 30 minutes before it.
3. Described only:
   - **EXTREME:** how far the entry sits from the session's extreme in the trade's direction, as side x (price - that extreme) / ADR20. Near 0 means "shorted right at the low".
   - **BEYOND:** how far past the band the entry is, in ADR20.

**Split:** a trade is WEAK on a measure when it sits in the bottom third of that measure. The cut is the 1/3 quantile of all EARLIER trades' values (expanding, at least 150 earlier trades), so the first 150 trades are only described. No fixed threshold (hr-003).

**Counted:** 2 one-sided tests, Holm 0.10. For each counted measure: mean points of WEAK trades < mean points of the rest. The p-value comes from a day-blocked bootstrap (5,000 resamples of sessions, seed 11).
- **PASS:** Holm p <= 0.10, the gap in the right direction, and the same sign in both halves (before / from 2021-01-01).
- **LEAN:** raw p <= 0.10 with both halves the same sign.
- **NOT SHOWN:** anything else.
- Power: with about 600 WEAK trades against about 1,200 others, the test detects a gap of about 8 points ($16) a trade 80% of the time. A smaller real gap is likely to come back NOT SHOWN.

**Described beside (not counted):**
- the money effect of dropping WEAK entries (dollars a session, total, worst drawdown), with the caveat that dropping a trade ignores a later re-entry;
- the effect by long / short;
- the 3 context splits (VIX9D/VIX above / below its prior 60-day median, VXN/VIX the same, and the day's relative volume so far);
- today's 14:00 trade's own readings (from DB bars, so volume is the live feed's).

**What a result means:**
- A PASS goes on the Leads card and gets its own forward check before it touches the seat; the seat is not changed on this test alone.
- NOT SHOWN: the seat stays as is, and the user's read is answered as "losses like this one are the price of the rule".

**Ledger:** family / claim `trend_seat_break_strength_20261215`; script `scripts/edge_plan/trend_seat_break_strength.py`.

## Row 584 result (2026-12-15 16:43, look 1575)
- **PUSH: PASS.** Holm 0.076; same sign in both halves (+6.1 / +4.6 pt). WEAK-push entries earned +3.5 pt gross a trade, against +8.9 for the rest.
- **VOLUME: NOT SHOWN.** Gap 1.5 pt, p 0.31.
- **But WEAK-push trades still pay after the $2 cost.** Dropping them cuts the seat from $17.17 to $14.97 a session and raises the worst drawdown from $1,788 to $1,929. Skipping them is not a money rule; the seat is unchanged.
- **The 12-15 14:00 short was WEAK on both:** push 0.12 against a cut of 0.17, and relative volume 0.82 against a cut of 0.96.

## Row 585 (FROZEN 2026-12-15 16:44 ET): WAIT for strength instead of skipping
- **Rule:** at a check where the seat would enter (from flat, or the entry leg of a reverse) and the push toward the trade is WEAK, the seat stays flat. The NEXT half-hour check then decides again from the flat logic, with the same weak test. This uses the walk's existing `busy` hook (`noise_band_stop.walk_stop`); held positions still exit as before.
- **Weak cut:** the 1/3 quantile of the push of the baseline seat trades on EARLIER days (expanding, at least 150 trades; none before that).
- **Baseline:** the seat exactly as row 505 stage 2 has it: 0.25 x RTH ADR20 stop, at most 2 stop-outs a session. It is rebuilt in the same pass and must match `trades_NQ_s025_cap2.parquet` (gate).
- **Counted: 1 test.** The daily dollar difference (wait arm minus seat) on 1 MNQ net of the $2 cost, one-sided > 0, HAC t-test.
  - **PASS:** p <= 0.10 with both halves > 0.
  - **LEAN:** p <= 0.20 with both halves > 0.
  - **NOT SHOWN:** anything else.
- **Described:**
  - dollars a session, total, worst drawdown, worst day, trade count;
  - how many waits turned into a later entry;
  - the 3 context splits on the daily difference.
- **If it passes:** a forward paper arm beside the seat first. No seat change on this test alone.
- **Ledger:** family / claim `trend_seat_wait_for_push_20261215`; script `scripts/edge_plan/trend_seat_wait_for_push.py`.

## Row 585 result (2026-12-15 16:45, look 1576): NOT SHOWN, and worse than the seat
- The gate passed: the rebuilt seat matches the saved trades exactly.
- **Waiting at a weak-push check made less money:**
  - -$1.43 a session over all 2,147 sessions (t -1.44);
  - both halves negative (-0.26 / -2.56), and it got worse in recent years (2023 -6.59, 2025 -13.02);
  - total $21,944 -> $18,872; drawdown 1,788 -> 1,742 (about the same).
- Only 145 of the 451 sessions with a wait ever got a later entry. Most of the time, waiting simply missed the trade.
- All 3 context splits are negative.
- **Answer to the user's question (rows 584 + 585):** a break with no push behind it is a weaker trade, but it still pays on average. Neither skipping it nor waiting for strength beats taking it. The seat is unchanged.
