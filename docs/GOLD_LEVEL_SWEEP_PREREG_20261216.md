# Row 607: gold sweeps of prior highs and lows that close back inside (failed breakouts), five level families

Registered 2026-12-16 ~10:00 ET, before any outcome was read for it. Family / claim `gold_level_sweep_20261216`. Script `scripts/edge_plan/gold_level_sweep.py`.
The user, 2026-12-16 after row 606: "can we test more structure setups? Conceptually, liquidity sweeps / failed breakouts around prior highs and lows are a real, testable hypothesis on Gold (and make more structural sense than blindly fading touches)." The 10-point checklist below was shown first; the user: "Yes" (2026-12-16 ~09:47 ET).

## 1. The question, in plain words

When gold trades through an obvious prior high (or low), the stops resting beyond it fill and breakout traders join. If price then closes back inside within the hour, do those trapped buyers (sellers) push it back the other way enough to pay a trade against the sweep, after costs, better than the continuation side and better than the same rule at made-up levels?
Mechanism: resting stops and breakout orders sit just beyond widely watched highs and lows. A sweep fills them; if no new buyers follow, the breakout buyers are trapped and their exits add to the move back. The opposite story is gold's own confirmed rule (row 392 / stage E): at a fresh monthly level, gold tends to keep going (stage E: "a new month-to-date high or low in pit hours continuation"; arbitrary prices showed the same). This test asks which wins, level family by level family.

## 2. Related work (read before registering)

- Row 392 / stage E (gold, monthly levels, pit hours): trade WITH the first fresh touch, +$19.31 a trade on 1 MGC, held-out 2019-2025, Holm 0.047. Stage H / E read gold 2011-03..2018-12 on monthly levels: so the PRIOR-MONTH family's PICK years are NOT fresh (say so beside its result).
- Row 606 (this morning, gold / NQ / ES): a running-highest-high ceiling, tick-tight stop one tick past the poke: NOT SHOWN on 2016-2020 (gold -0.057 ADR20, about two thirds stopped, median stop 1.95 points); the parity check showed it did not describe the user's local ceiling. This row's stop buffer (0.05 ADR20) was chosen knowing that; family 5 is row 606's version 2.
- NQ sweeps: rows 80, 86 (weekly / monthly overnight-breakout reversal: NOT SHOWN, the lean was continuation), 101, 136, 144. STOP_SWEEP_* / FAILED_SWEEP_REVERSAL are blind forward tests on NQ (untouched here; no blind P&L is read).
- No gold sweep test of daily, overnight, weekly or swing levels is on file.

## 3. The rule (frozen)

Data: gold 1-minute front-month bars `scratch/stat_model/stitched_1m_GC.parquet` (raw contract prices) with `roll_GC.parquet`, thin-front days dropped, prices snapped to 0.1 (cv-142); bars stamped at their start (cv-118); one continuous sequence (cv-098). ADR20 = mean full-session range of the prior 20 sessions (at least 15 usable; `screen_lib.sessions`), known before the session. Trade date = the 18:00-17:00 ET session.
**Same contract**: a level made in an earlier session counts only while the trade's session is on the same contract as every session the level was built from (stage E's convention: each contract's stretch has its own levels). A level dies at a roll.

Five level families, each its own test (highs; lows are the mirror):
1. **PD**: the prior session's high (prior session with 900+ bars). Watched the whole session.
2. **ON**: the current session's 18:00-02:59 high (300+ bars). Watched from 03:00.
3. **PW**: the prior calendar week's high (3+ sessions). Watched all week.
4. **PM**: the prior calendar month's high (12+ sessions). Watched all month.
5. **SWING** (row 606 v2): a local swing high = a bar whose high is above the 60 bars before it and at least the 60 bars after it (confirmed 60 bars later; watched from then). It lives up to 5 sessions after the session it was made in. **Turn-backs** are counted from the bar it was made: starting "armed", a bar whose low reaches H - w (w = ADR20 / 6 of that bar's session) counts one and disarms; a bar whose high reaches H - w/2 (the upper half of the band) re-arms. Counted events need 3+ turn-backs on 2+ different sessions, and the level made in an earlier session. (The re-arm at the upper half of the band was chosen with the user's 12-14/15 example in view: its five pushes reached 5-10 points under 3739.7, dips 15-47 under. That is the parity target, not a history read.)

For every level: it must be **fresh** when watching starts (the first watched bar opens below it), and only its **first poke** counts. A **poke** = a bar's high above the level. If a bar CLOSES back below the level within 60 minutes of the poke bar's start (the poke bar included) = a **sweep** (event); otherwise a **breakout** (no event). Either way the level is used up. Several levels of one family swept on the same bar = one event (the level with the most turn-backs; a tie, the higher level).

Trade (against the sweep): **entry** short at the open of the next bar, same session, before 16:55. **Stop**: the sweep's extreme (highest high from the poke bar to the close-back bar) + 0.05 ADR20, rounded up to the tick; a bar that opens beyond it fills at its open (cv-030); a bar touching stop and target = the stop. **Target**: entry minus max(risk, half of the day's expected range left: ADR20 minus the session's range so far, floored at 0). **Clock exit**: the open of the 16:55 ET bar (flat before the close, the prop rule). **Cost** 0.4 points (4 ticks) a round trip on MGC; results in ADR20 units after cost; dollars at today's full-session ADR20 x $10.

## 4. Windows, tests and verdict

- **PICK read** 2009-01-02..2016-09-08 (gold's earliest years; no sweep test read them; the PM family overlaps stage H's 2011-2018). Look logged first. The 2016-09-09..2020-12-31 years (read by row 606) are shown **beside** in the same look, never in the verdict.
- **CHECK read** 2021-01-04..2025-05-16, ONCE, after the PICK read, a review-only pass (hr-031) and the power printed before the spend. Nothing after 2025-05-16 is read (gold 2025-05-17..2026-12-11 was spent by row 536's family).
- **Counted: 5 tests** (the five families; highs and lows pooled per family): mean net R > 0, one-sided bootstrap p (`screen_lib.one`, day blocks), Holm over the 5 at 0.10.
- **Controls, in the verdict**: (a) the **continuation side** on the same events with the mirrored bracket (paired excess); (b) **shifted levels**: the same rule at the level +/- 0.15 ADR20 (prices with no meaning, same freshness and first-poke rules; for SWING the turn-backs are recounted against the shifted price) - the real minus shifted difference, month-blocked (`screen_lib.diff_boot`).
- **Verdict per family (frozen)**: **PASS** = CHECK mean > 0, CHECK Holm p <= 0.10, CHECK excess over continuation > 0, CHECK real minus shifted > 0, both CHECK halves (split 2023-01-01) > 0, and PICK mean > 0. **LEAN** = CHECK mean > 0, raw p <= 0.10, PICK mean > 0. **NOT SHOWN** = otherwise. The CHECK is spent only for families whose PICK mean is above zero (otherwise they cannot pass).
- Described, no verdict: highs vs lows; pit hours (08:20-13:29 entries) vs the rest (hr-002); sweep depth in thirds; turn-backs 0 / 1-2 / 3+ (all families); a random side on the same events; holding into the next session's 16:55 (same stop and target); without the best 10 trades; by year; before cost; the user's context splits (prior-day VIX9D/VIX and VXN/VIX ranked against the prior 250 days; the 60-minute volume before the entry against the same clock's prior 20 sessions), in thirds.

## 5. Checks before any read

1. **Parity first**: on gold 2026-11-02..2026-12-16 (events only, no prices after entry, no outcome), the SWING family must find the user's 12-15 sweep: level 3739.7 made 12-14 07:52, poke 12:56, close back under at 13:29, 3+ turn-backs over 2 sessions, counted. If not, nothing else is read; the rule is fixed and re-registered.
2. Selftest on hand-made bars (each family's level and freshness, a breakout, a sweep and its prices, turn-back counting with the re-arm, the same-contract kill, the dedupe, stop gap fill, both-touched = stop, the clock exit, the next-session hold, the mirror's sign).
3. Random walks: every family reads about minus the cost.
4. A second build written separately (its own level builders, per-level searches, lows coded natively, its own exit walk) must give the same events, exits and counted flags (0 mismatches) on every window read, or no result is computed.

## 6. What follows

- PASS: Leads to watch card from the result file + a forward paper log the same session; an MGC Sim1 seat is the user's call (gold data on Sierra is delayed: paper until real-time COMEX).
- LEAN: lead card + forward paper log, counts only.
- NOT SHOWN: parked with the side, hour and depth splits described; if the CONTINUATION side is what pays, that is said plainly and offered as its own registered test (not counted here). Retire only per co-025.

## 7. PICK read (look 1626, 2026-12-16 ~10:00 ET): NOT SHOWN in all five families; the CHECK is not spent

Parity PASS first (look 1625): SWING finds the user's 12-15 trade (3739.7, swept to 3748.2, back under 13:29, 5 turn-backs on 2 sessions, counted). Selftest 14/14; random walks (40) every family about minus the cost; second build 0 mismatches on PICK (52,924 trades incl. shifted levels) and beside (31,852).

| Family | PICK 2009-16 trades | net R (ADR20) | before cost | continuation side | real minus shifted levels | beside 2016-20 net R |
|---|---|---|---|---|---|---|
| PD | 1,262 | -0.016 (p 0.998) | +0.004 | -0.024 | -0.000 | -0.018 (before cost +0.008) |
| ON | 2,202 | -0.022 | -0.002 | -0.026 | -0.008 | -0.022 |
| PW | 222 | -0.046 | -0.026 | +0.007 | -0.016 | -0.056 (continuation -0.006) |
| PM | 32 | -0.052 | -0.030 | -0.004 | -0.012 | -0.041 (n 24) |
| SWING | 1,710 | -0.021 | -0.001 | -0.021 | -0.001 | -0.023 |

Read: before cost the trade against a sweep is a coin flip (within about +/-0.004 ADR20 on the three big families, i.e. about +/-$5 a trade at today's range); the continuation side is no better; and real levels do no better than prices 0.15 ADR20 away, so the level itself adds nothing on these definitions. Stops (median 2-3 points) are hit about 62% of the time. The dollar figures in the output (-$18 to -$60) take a 4-tick cost that was 0.016 ADR20 in 2009-16 and scale it to today's range; at today's 117-point range the same 4 ticks is about $4 a trade, so the honest dollar line is "about zero before a $4 cost".
Described, nothing to carry: PD pit-hours entries +0.001 (n 350; beside -0.005); turn-backs 3+ less bad in PD / ON (-0.003 / -0.009); deep PD sweeps -0.009 / +0.005 beside. PW continuation +0.007 / -0.006: nothing.
**Verdict (frozen rule): no family has a PICK mean above zero, so none can pass; NOT SHOWN x5; CHECK 2021-2025 unread.** First pre-registered null for each family (co-025 needs two before retirement). The order-flow conditioning the user asked about next is row 608 (`docs/GOLD_SWEEP_TAPE_PREREG_20261216.md`, frozen before this result was opened).
