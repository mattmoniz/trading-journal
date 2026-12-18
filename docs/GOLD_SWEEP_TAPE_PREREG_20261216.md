# Row 608 (frozen 2026-12-16 10:02 ET, BEFORE row 607's PICK result was opened; REGISTERED 10:11 ET on the user's "yes run it"): does absorption or delta divergence at a gold sweep pick the sweeps that turn?

Family / claim `gold_sweep_tape_20261216` (registered 10:11 ET; the user: "yes run it"). Builds on row 607 (`docs/GOLD_LEVEL_SWEEP_PREREG_20261216.md`).
The user, 2026-12-16 ~10:00 ET: "Is there a way to test also for absorption in delta divergence at turning points? You already built all these absorption things in my Sierra chart".
Written before row 607's PICK output was read, on purpose: row 608 conditions on row 607's events, so which families or sweeps paid must not shape these rules. Any change after the user reads this is recorded here as a dated amendment.

## 1. The question

At a gold sweep that closes back inside (row 607's events), do the sweeps where the aggressive side was ABSORBED (heavy buying at a swept high, yet price did not follow), or where DELTA DIVERGED (price above the level, cumulative delta below where it stood when the level was made), turn more than the sweeps without it?
Mechanism: a sweep that runs stops but meets a seller who takes all the buying (absorption), or a push to a new high made with less net buying than the last one (divergence), says the breakout buyers ran out; trapped buyers then exit.

## 2. Data limits (said up front)

- Gold bid / ask volume in the stitched 1-minute file: none in 2009-2010, 86% of 2011, 100% from 2012. So the reads start 2012-01-03.
- No gold tick history or order-book history is on disk (only Sierra's forward files since GCZ26). The memory rule says flow ideas go to tick-built bars first; for gold that is impossible without a download (which the user ruled out), so this uses 1-minute time bars, where TapeLens's rule runs in its time-bar mode (activity = volume). Coarser than the tape: a NOT SHOWN here does not close the tick-level question.
- TapeLens's book parts (Book Fuel, pulls, refill) need recorded depth: not available for history; only the bar-only ABSORBED state is used.

## 3. The readings (frozen; all known by the close of the close-back bar, before the entry at the next open)

- **T1 ABSORBED**: TapeLens's own rule, the REAL function `scripts/tape_state/states.py classify(series, 'time')` (hr-022), default parameters (activity >= 70th pct, |delta / volume| >= 80th pct, price did not follow: move against the delta or move <= 40th pct, not a big move; ranks against the same 30-minute slot of the prior 10 sessions, else the last 300 bars). Gold bars fed in integer ticks of 0.1. **Present** = at least one bar from the poke bar through the close-back bar is BUYERS ABSORBED for a swept high (SELLERS ABSORBED for a swept low).
- **T2 DIVERGENCE**: running cumulative delta (ask volume minus bid volume, summed bar by bar along the contract, restarted at a roll). **Present** = CVD at the bar of the sweep's extreme <= CVD at the bar that made the level (for a low: >=), with the making bar on the same contract and at most 5 sessions earlier. Defined only for PD, ON and SWING levels (PW / PM making bars are often weeks back; reported n/a).

## 4. Tests and verdict

- Events = row 607's counted real events (all five families pooled for T1; PD + ON + SWING for T2), its trade unchanged (entry next open, stop past the extreme + 0.05 ADR20, target, flat 16:55, 0.4 point cost).
- **Counted: 2 tests** (T1, T2): the difference WITH minus WITHOUT in mean net R (ADR20 units), month-blocked bootstrap (`screen_lib.diff_boot`), one-sided, Holm over 2 at 0.10.
- **PASS** = CHECK difference > 0 with Holm p <= 0.10, CHECK mean of the WITH group > 0, both CHECK halves of the WITH group > 0, and the PICK difference > 0. **LEAN** = CHECK difference > 0 with raw p <= 0.10 and PICK difference > 0. Else NOT SHOWN.
- Windows: **PICK** 2012-01-03..2016-09-08; **beside** 2016-09-09..2020-12-31 (described); **CHECK** 2021-01-04..2025-05-16 ONCE, after a review-only pass, with the power printed first. The CHECK is spent only if a PICK difference is above zero.
- Described: per family; highs vs lows; pit hours vs the rest; number of absorbed bars (0 / 1 / 2+); the poke window's delta / volume in thirds; T1 and T2 together; the continuation side's R in the WITH groups (if absorption marks where gold keeps going instead, that shows here); the user's context splits.

## 5. Checks before any read

Selftest (hand-made bars where T1 / T2 must be on and off; the CVD restarts at a roll; nothing after the close-back bar is used). The user's 12-15 sweep (3739.7, back under 13:29) printed with T1 / T2 and the absorbed bars' times, no outcome. A second computation of T2 written separately; T1 is the real function (its own parity with Sierra was checked when TapeLens was built).

## 6. Clarifications written before any row 608 outcome was read (10:11 ET)

- Script `scripts/edge_plan/gold_sweep_tape.py`. Events = row 607's saved, second-built trade rows (`scratch/edge_plan/gold_level_sweep/{pick,beside}_trades.parquet`), counted and real, trade date in the window; halves of PICK split at 2014-06-01.
- "The bar that made the level" = the first bar at the level's price after the last bar beyond it, before the poke (the same for every family; for SWING it is the swing bar itself).
- T1 runs `states.classify` on each event session's chunk plus its 10 prior sessions: classify ranks a bar only against the prior 10 sessions' same slot and the last 300 bars, so this equals one pass over all history (selftest: identical states on synthetic minutes). T1 is read only on events whose poke window has buy / sell volume.
- The CHECK read (if spent) re-runs row 607 on 2021-2025 to get its events; that reads row 607's own outcomes there, which cannot change row 607 (no family can pass).

## 7. PICK read (look 1628, 2026-12-16 ~10:30 ET): absorption looked good on 2012-16, did not repeat on 2016-20; divergence nothing. CHECK held.

T2's second computation: 0 mismatches on both windows. Net R in ADR20 units after cost (the 4-tick cost was about 0.016 ADR20 then, about $4 a trade at today's range).

| Reading | Window | Sweeps WITH | WITH net | WITHOUT net | Difference (p) | WITH before cost |
|---|---|---|---|---|---|---|
| T1 absorbed bar | PICK 2012-16 | 76 (2.2%) | +0.014 (halves +0.029 / -0.002) | -0.023 | +0.037 (0.096; Holm 0.19) | +0.034 |
| T1 absorbed bar | beside 2016-20 | 76 (2.4%) | -0.030 | -0.023 | -0.007 (0.63) | -0.005 |
| T2 CVD divergence | PICK | 1,387 (45%) | -0.019 | -0.022 | +0.003 (0.33) | +0.002 |
| T2 CVD divergence | beside | 1,276 (45%) | -0.015 | -0.023 | +0.008 (0.19) | +0.010 |

Described: T1 in PICK held on both sides (highs +0.016 n 39, lows +0.013 n 37) and in ON / SWING (+0.018 / +0.021), but in 2016-20 lows -0.046, SWING -0.078 (n 15). The sweeping side's own aggression in the poke (delta / volume thirds) runs the wrong way for the theory: the most aggressive third is the worst for the trade back (PICK -0.024, beside -0.030) - heavy one-sided buying into a swept high more often keeps going than turns, on 1-minute bars. T1 + T2 together +0.025 (n 30) / -0.019 (n 25).
**Verdict status**: the frozen rule allows the CHECK (both PICK differences > 0), but its power is low (T1: se about 0.030 on ~70 trades; a pass also needs the WITH group above zero in both halves) and the 2016-20 years reversed T1; T2's difference is a third of what the CHECK could find. **CHECK HELD** (decision `gold_sweep_tape_check_held_20261216`, LOW, the user may override): 2021-2025 stays unread for a better version (tick-built bars, if gold tick history is ever on disk; or the user's book read). On 1-minute bars: absorption at a gold sweep NOT SHOWN as repeatable; divergence nothing.

## 8. Amendment 2026-12-16 10:22 ET: the CHECK is spent on the user's word

- The user, after section 7 (CHECK held, power under 20%, 2016-20 reversed): "spend it". Decision `gold_sweep_tape_check_held_20261216` resolved by that override.
- CHECK halves split at **2023-01-01** (the `HALF['check']` already in the script hashed into `pick.json`; row 607's plan uses the same date; it was missing from this plan's text).
- Review-only pass (hr-031; a fresh reviewer, no edits): NO BLOCKING ISSUES; no lookahead in T1 (classify ranks before it adds), T2 (x in j..k, m before j) or row 607's events / trades. Minor notes kept: the file hash leaves out ceiling_failed_poke.py / validate.py (unchanged since before the PICK read); the look is logged before row 607's second build runs on 2021-25 (fail-closed); has_flow = volume > 0 (gold flow is complete after 2012); the volume-context thirds are ranked within the window (described only).
- Rehearsal of the exact check path (fresh row 607 run) on the already-read 2016-20 years: reproduces the saved beside numbers exactly (T1 76 / 3,097, -0.0071; T2 1,276 / 1,558, +0.0079), T2 second computation 0 mismatches.
- Stated before the spend: the odds of a PASS are under 20% (about 70 absorbed-bar sweeps; the 2016-20 years went the other way).

## 9. CHECK read (look on the check stage, 2026-12-16 ~10:35 ET, 2021-01-04..2025-05-16, ONCE): NOT SHOWN x2 (frozen verdict)

Row 607 re-run on 2021-25 with its second build matching (3,378 counted sweeps); T2 second computation 0 mismatches.

| Reading | Sweeps WITH | WITH net (halves) | WITHOUT net | Difference (p, Holm) | WITH before cost |
|---|---|---|---|---|---|
| T1 absorbed bar | 73 (2.2%) | -0.037 (-0.023 / -0.050) | -0.018 | -0.019 (0.77, 0.82) | -0.022 |
| T2 CVD divergence | 1,428 (46%) | -0.016 | -0.017 | +0.002 (0.41, 0.82) | -0.001 |

Over the three windows T1's difference went +0.037 (2012-16), -0.007 (2016-20), -0.019 (2021-25): the 2012-16 read was the lucky one. T2 never separated (+0.003 / +0.008 / +0.002). By the way, row 607's sweeps themselves on 2021-25 (described only, row 607 cannot pass): before cost about -0.002 ADR20, again a coin flip.
**Verdict: T1 NOT SHOWN, T2 NOT SHOWN** - first pre-registered null for each (co-025). On 1-minute gold bars, an absorbed bar or a delta divergence at a sweep does not pick the sweeps that turn; heavy one-sided aggression into a swept level leans toward the level breaking. Untested: the tick / book version (no gold tick history on disk).
