# Row 606: a ceiling that keeps turning price back, then a failed poke above (and the mirror floor), on gold, NQ and ES

Registered 2026-12-16 ~09:50 ET, before any outcome was read for it. Family / claim `ceiling_failed_poke_20261216`. Script `scripts/edge_plan/ceiling_failed_poke.py`.
The user, on the gold chart of 12-14..12-16 (MGC turned back about six times in 3720-3740 over two sessions, poked to 3748 on 12-15 13:00-15:00, fell about 80 points): "this was a great short. and a good pattern to consider if price keeps having a hard time to bust through". The checklist below was shown to the user first; the user: "yea sounds good" (2026-12-16 ~09:35 ET).

## 1. The question, in plain words

When price has been turned back from the same high again and again over more than one session, and then pokes above it but cannot stay above, does it pay to go short as it falls back under (and the mirror: long when a floor that held several times is pierced and price comes back above)?
Mechanism: (1) a seller defends the ceiling (a large resting seller, or a hedger with a fixed level); each turn-back shows they are still there. (2) The poke above triggers buy stops and breakout buyers; when price falls back under, those buyers are trapped and must sell, adding to the move down.

## 2. Related work (read before registering)

- Row 366 (the user's "second or third test", NQ, intraday levels, 2026-12-07): later tests BROKE more often than they held (a powered null for "the level holds"). This row differs in two ways: the ceiling spans sessions, and the trigger is the FAILED break (trapped buyers), not a touch.
- Row 363 (failed breaks the other markets do not join, NQ): NOT SHOWN; a different trigger (other-market agreement), no multi-session ceiling.
- Neither tested gold.

## 3. The rule (frozen)

Data: 1-minute bars, one continuous sequence per market (cv-098), front month by the house roll (NQ / ES `screen_lib.load`; gold `scratch/stat_model/stitched_1m_GC.parquet` with `roll_GC.parquet`), thin-front days dropped, prices snapped to the tick (NQ / ES 0.25, gold 0.1; cv-142). Bars are stamped at their start (cv-118). ADR20 = mean full-session range of the prior 20 sessions (at least 15 usable; `screen_lib.sessions`, no mask), known before the session. w = ADR20 / 6.

The ceiling (walked bar by bar, causal):
1. **Ceiling H**: the highest high since the ceiling was last set. It is set (a) at the start, (b) by a breakout (below), (c) after an event (H = the poke's high), (d) when H is more than 5 sessions old: H = the highest high of the last 5 sessions, failures cleared.
2. **A failure (turn-back)**: price is in the band (high >= H - w) and then drops clearly out of it (low <= H - 2w). Counted once per visit; the next one needs a new visit to the band. The drop away from a freshly made high counts as the first.
3. **A poke**: a bar's high above H. Within 60 minutes (bars starting no later than 59 minutes after the poke bar's start), a bar CLOSES back under H = a **failed poke** (event); otherwise a **breakout**: H = the highest high since the poke, failures cleared.
4. **Event (counted)**: a failed poke with at least 3 failures, the failures on at least 2 different sessions, and H made in an earlier session than the event.
5. **Entry**: short at the open of the next bar (same session). **Stop**: one tick above the poke's high; a bar that opens beyond it fills at its open (cv-030). **Target**: entry minus max(risk, half of what is left of the day's expected range: ADR20 minus the session's range so far, floored at 0). A bar touching both = the stop. **Clock exit**: the open of the 16:55 ET bar of the same session (flat before the close, the prop account's rule).
6. **Mirror (floor)**: the same rule on the price series turned upside down: long after a failed poke below a floor that held 3+ times.
7. **Cost** per round trip (micro, Lucid fees + one tick of slippage each way): MNQ 1.5 points (6 ticks), MES 0.75 points (3 ticks), MGC 0.4 points (4 ticks). Results in ADR20 units after cost; dollars at today's full-session ADR20 (printed beside the cash one).

## 4. Windows, tests and verdict

- **PICK read** 2016-09-09..2020-12-31 (look logged first). **CHECK read** 2021-01-04..2025-05-16, ONCE, after the PICK read and a review-only pass (hr-031), with the power printed before the spend. Nothing after 2025-05-16 is read (the sealed year; gold's 2025-05-17..2026-12-11 was spent by row 536's family and is not used). Gold's 2008-2016 years stay unread.
- **Counted: 3 tests** (gold, NQ, ES; ceilings and floors pooled per market): mean net R (ADR20 units) > 0, one-sided bootstrap p (`screen_lib.one`), Holm over the 3 at 0.10.
- **Control (built in, counted in the verdict)**: the opposite side on the same events with the mirrored bracket ("both-sides control"). Excess = main minus control.
- **Verdict per market (frozen)**: **PASS** = CHECK mean > 0, CHECK Holm p <= 0.10, CHECK excess > 0, both CHECK halves (split 2023-01-01) > 0, and PICK mean > 0. **LEAN** = CHECK mean > 0, CHECK raw p <= 0.10, PICK mean > 0. **NOT SHOWN** = otherwise.
- Described, no verdict: ceilings vs floors; cash hours vs overnight (hr-002); failures 0-1 (the "no earlier failures" control), 2, 3, 4+; a random side on the same events; without the best 10 trades; by year; the user's three context splits (prior-day VIX9D/VIX and VXN/VIX ranked against the prior 250 days; the market's 60-minute volume before the event against the same clock's prior 20 sessions), in thirds.

## 5. Checks before any read

Selftest (hand-made bar paths: a counted event and its prices, a breakout reset, failures on one session only, the floor mirror's sign, a stop gap fill, both-touched = stop, the clock exit, the second build). Random walks: the rule reads about minus the cost. A second build of the whole engine written separately must give the same events and exits (0 mismatches) or no result is computed.

## 6. What follows

- PASS: saved as a lead (Leads to watch card from the result file, a forward paper log); a Sim1 trial seat is the user's call. Gold stays paper-only until real-time COMEX data.
- LEAN: lead card + forward paper log, counts only.
- NOT SHOWN: parked with the market and side splits described; retire only per co-025.

## 7. PICK read (look 1623, 2026-12-16 ~10:40 ET) and the parity check: the frozen rule did NOT test the user's pattern

Selftest 9 of 9; random walks (20 x 160 sessions, 15,216 failed pokes): mean R -0.070 against -0.062 for the cost alone (the cautious fill rules add about -0.008), second build 0 mismatches. PICK 2016-09-09..2020-12-31, second build 0 mismatches on all three markets (GC 2,576, NQ 3,665, ES 2,771 failed pokes). Today's full-session ADR20: GC 116.9, NQ 864.8, ES 159.1 points.

| Market | Counted trades | Mean after cost (ADR20) | $ a trade today (micro) | p | Halves | Excess over the opposite side |
|---|---|---|---|---|---|---|
| Gold | 54 | -0.057 | -$67 | 0.998 | -0.059 / -0.055 | -0.046 |
| NQ | 79 | -0.002 | -$3 | 0.58 | -0.015 / +0.023 | +0.033 (p 0.12) |
| ES | 61 | -0.020 | -$16 | 0.82 | -0.048 / +0.017 | +0.033 (p 0.21) |

Median stop 1.95 points on gold ($20), 4.25 on NQ, 2.0 on ES: about two thirds of the trades were stopped. The frozen verdict needs the PICK mean above zero, so no market can pass; **the CHECK read (2021-2025) is NOT spent** and stays unread for this family. Described: failures 0-1 (all failed pokes) also lose after cost on every market (-0.015 to -0.025); NQ floors +0.037 (n 25) and ES cash hours +0.014 (n 36) are noise-sized.

**Parity (look 1624, 0 tests; the user's own chart, 2026-12-14..15 gold):** the frozen rule finds NO event after 12-09. Two reasons, both in the rule, not the data: (1) its ceiling is the HIGHEST high of up to the last 5 sessions (3881.2 on 12-09, then 3867 / 3770), while the user's ceiling is a LOCAL high, 3739.7 at 12-14 07:52, inside a wider range; (2) a turn-back needed a drop of 2/6 ADR20 (about 39 points), while the user's five turn-backs dipped 15 to 25 points (to 3714-3718 three times, 3703 and 3693 twice). The bars of the example: pushes to 3729.8 / 3733.4 / 3730.3 / 3734.5 / 3731.4, poke above at 12:56, high 3748.2 at 13:02, first close back under 13:29 (33 minutes). **So this read is a NOT SHOWN for "the running highest high", and NOT a test of the user's pattern.** A version 2 (local swing-high ceilings, a turn-back = a drop below the band) must find this example before any history is read; it would re-read 2016-2020 (a second look, charged) and keep 2021-2025 for its one check.
