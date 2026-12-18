# Edge machine build item 3: the replay. Does the book alarm + ladder, switched on, help the 50K race? Register row 687

**Status: FROZEN 2026-12-18 ~04:00 ET after the design critique (scratch/antigravity_response_20261218_034300.md; changes listed in 'Critique changes' at the end). The calibration half runs after freezing; the score half only after the look is logged.**

Family `edge_machine_replay_20261218`. Script `scripts/edge_machine/replay.py`. 0 counted tests on seat edges: this tests the machine, not any seat (co-023). Plan: docs/EDGE_MACHINE_DESIGN_20261217.md section 9.

## Question

Does the machine (layer C book alarm driving the ladder) raise the pass odds or lower the fail odds of the Lucid 50K race, compared with the same book with the machine off? Does it do that without false cuts when nothing is broken?

## The book (OFF)

- **Series:** row 651's Q1 book: nb, so, vcc, oob, gap and down-week brk; one MNQ position (row 579); stacking off. Today's dollars on 1 MNQ.
- **Built with:** `down_week_sizing_race.q1_series()` (the real walk, hr-022).
- **Healthy world:** each seat carries its FRESH haircut (`trimmed_book.cut`, shares nb 0.19, so 0.0, vcc / oob / gap / brk 0.25).
- **Gate:** the whole-sample FRESH race reproduces row 651 Q1, 30.7% pass / 68.8% fail.
- **Known gap:** stacking has been live on Sim1 since 2026-12-17, but Q1 is stacking off. The replay tests the alarm on Q1; a stacked book is a re-run.

## The machine (ON)

**Alarm input.** The FULL book's paper day sum, every session, whatever level the ladder is at. Paused seats keep their paper logs, so the alarm keeps seeing the whole book.

**Alarm.** `evidence.cusum_vs_zero` (scripts/mining/evidence.py) on those day sums:
- delta = the FRESH book's mean day sum on the calibration half;
- sd = the calibration half's day-sum SD (fixed, not trailing);
- winsor 3.5.

**Ladder (state changes only at the session end, hr-020):**

| Level | When | The next session trades |
|---|---|---|
| L0 HOLDING | S < h1 | the full book |
| L1 | h1 <= S < h2 | the CORE book: the seats with the highest FRESH share (vcc, oob, gap, brk); nb and so step aside. The core book is RE-WALKED with the one-position rule (a dropped seat frees the slot), not the full book with columns deleted |
| L2 | S >= h2 | nothing (all NQ seats to paper) |
| Recovery | S falls back below h1 / 2 (the CUSUM resets when the paper book earns above delta / 2) | the level that S now implies |

In the live account, recovery is the user's word. The replay recovers automatically, so it measures what an automatic rule would cost or save. A never-recover variant is printed beside.

**Bounds**, chosen on the calibration half only, before scoring:
- h1 = the smallest h in {4, 5, ..., 40} whose world-1 (healthy) paths trip L1 within 84 sessions at most 10% of the time;
- h2 = the same at most 2%.

## Windows

- Calibration (sets delta, sd, h1, h2): sessions before 2021-01-01.
- Score: sessions from 2021-01-01 to 2025-05-05.
- Not 2010-16 and not after 2025-05-17.

## Episodes

- **Race:** 84 sessions (the 4-month deadline) and 63 sessions; +$3,000 target, $2,000 end-of-day trailing floor (`opening_half_hour_prop.run_path`).
- **Funded setting:** 252 sessions, no target, sum of dollars and worst drop; reported apart.
- **Paths:** 2,000 per world. Joint block bootstrap of session indices from the score half (`noise_band_prop.BLOCK`), the same indices for every seat and for the full and core books, so seat correlations and the one-position walk stay intact. Paths are PAIRED: ON and OFF see the same path.

## Worlds

Each is applied per seat to both the full and the core book series.

| # | World | Manipulation |
|---|---|---|
| 1 | Healthy | FRESH as is |
| 2 | Never worked live | every seat demeaned from session 1 |
| 3 | One seat to zero | a random seat, demeaned from a random session in 1..60 |
| 4 | One seat reverses | as 3, edge sign flipped (x − 2·mean) |
| 5 | One seat decays | as 3, edge falls linearly to zero over 60 (5a) / 120 (5b) sessions |
| 6 | All seats break together | zero (6a) / reversed (6b) from a random session in 1..60 |
| 7 | The trap | spread doubled, edge intact: mean + 2·(x − mean) |
| 8 | The clock moves | cannot be built from day sums. A seat whose clock stops paying is world 3 for that seat, so world 3 stands in for it |
| 9 | Real bad stretches, nothing put in | rolling 84 / 63-session windows over the score half in true order (every start), FRESH as is |

## Measures, ON vs OFF

Per world and horizon:
- pass, fail and undecided;
- median sessions to pass;
- false cuts per path (world 1 and 7: any L1);
- sessions to the first L1 after the break (worlds 3-6);
- dollars saved after the break;
- dollars given up in world 1;
- the share of paths ending at L1 / L2 while healthy.

Run-to-run error = the SE of the paired ON − OFF difference over paths.

## The bar (from the plan, frozen here)

ON ships, meaning the ladder may be wired behind a switch that stays off until the user's word, only if ALL of these hold on the score half at 84 sessions:
- (a) world 1: the pass rate falls by at most 1.0 point;
- (b) worlds 4 and 6b: the fail rate falls by more than 2 run-to-run errors;
- (c) world 7: the false-cut rate is no higher than world 1's by more than 2 errors;
- (d) world 9: pass − fail is not lower than OFF by more than 2 errors.

Anything less: layer C stays report-only (a HOLDING / FADING word on the weekly page).

## Selftest first

- A machine with h = infinity must reproduce OFF exactly on every path.
- A planted break must be caught: a synthetic book whose edge reverses at session 20 trips L1 in most paths.
- A synthetic healthy book trips at about the designed rate.
- The core re-walk must equal the full walk when no seat is dropped.

## Power, stated before the run

- With 2,000 paired paths, the SE of a pass-rate difference is about 0.5-1 point.
- Item (a)'s 1-point margin is therefore near the resolution. If (a) is inconclusive (CI straddling −1.0), the bar is read as NOT met.

## Open design questions for the critique

1. Is the core book (drop the two lowest-FRESH seats) the right L1, given 1 MNQ is the smallest size?
2. Is the automatic recovery at S < h1 / 2 sensible?
3. Is the fixed sd right, given world 7 doubles the spread? (The live alarm uses a trailing SD.)
4. Are the 10% / 2% false-trip targets for h1 / h2 right for an 84-session race?

## Critique changes (frozen with the rest; these override the sections above where they differ)

The critique came from Gemini (read-only). Each change is listed with its reason.

1. **SD: trailing, not fixed.**
   - The alarm calls `cusum_vs_zero(..., sd=None)`, its own predictable trailing SD (max of the trailing 200 and 30 sessions), as live would.
   - Each path is prefixed with the last 200 calibration-half sessions of the healthy FRESH book; S and the levels are read from the path's first session on. **Clarified 2026-12-18 ~04:15, after the first calibration attempt** (which read only calibration-half trip rates, and failed because S itself carried over from the warm-up): the warm-up feeds the trailing SD only. S starts at 0 on each path's first session. The SD rule is `cusum_vs_zero`'s own sd=None rule on [warm-up, path], with an exact-parity assert.
   - The calibration of h1 / h2 uses the same construction on calibration-half paths.
   - *Why:* a fixed SD makes world 7 fail by construction. The critique's check gave 51.6% false trips at a doubled spread.
2. **Control arm CORE-ALWAYS.**
   - The core book traded every session is reported beside ON and OFF in every world.
   - *Why:* dropping so (FRESH 0.0) and nb may help even when nothing is broken. Then a 'pass' would credit the alarm for a seat choice, not its timing (hr-042).
   - *Rule:* if CORE-ALWAYS beats OFF in world 1 by more than 2 errors, the replay says so and the seat choice goes to the user as its own decision. ON is then also judged against CORE-ALWAYS, by the same bar with CORE-ALWAYS in OFF's place.
3. **Bar (b) is world 6b only.**
   - World 4 (one seat reverses) stays reported but out of the bar: catching one seat is the seat alarm's job (layer D). The critique's check: a pooled book alarm trips under 10% within 84 sessions for one seat.
   - This is a deviation from the plan's bar, documented here (hr-035).
4. **Paths and bar (a).**
   - 10,000 paths per world.
   - (a) = the point estimate of the pass-rate change >= −1.0 point AND its lower 95% bound >= −1.5 points.
5. **New worlds** (reported, not in the bar):
   - **w10 cost shock:** −$8 on every seat-session with a trade, from a random session in 1..60.
   - **w11 mid-race volatility jump:** the spread doubles from session 30, edge intact.
   - *Not modelled:* intraday floor breaches. Lucid's floor is end-of-day trailing, which `run_path` models.
6. **Recovery variants**, reported beside:
   - never recover;
   - a time-limited L1: back to L0 after 15 sessions whose paper sum is positive. It re-trips only when S rises h1/2 above its level at the release; it re-arms fully once S falls below h1/2 (specified 2026-12-18 ~04:10, before the calibration run).
   - The main ON keeps S < h1/2.
7. **The funded setting gets its own verdict, FUNDED-SHIPS.**
   - It needs (e): world 6b's 252-session dollars ON − OFF > 2 errors;
   - and (f): world 1's 252-session dollars ON − OFF >= −2 errors;
   - and (g): world 7's 252-session dollars ON − OFF >= −2 errors.
   - The evaluation verdict (a)-(d) stays EVAL-SHIPS. They are reported apart.
8. **Stated up front (the critique's point 8):** at the FRESH edge (~$10 a session against a ~$500 day SD), 84 sessions cannot reliably tell a broken book from a healthy one. An EVAL-SHIPS = NO is the expected result and does not mean the alarm is useless in a funded account.
9. **World 9 SE:** non-overlapping effective n (starts / 84), already in the code.

## Result (look 1807, 2026-12-18 ~04:30): EVAL bar NOT met (a pass, b fail, c fail, d pass); FUNDED bar NOT met (e pass, f fail, g fail). Layer C stays REPORT-ONLY; the ladder is not wired.

- **Calibration half (< 2021):** the healthy FRESH book is +$5.74 a session (SD $626). h1 = 18 (9.4% of healthy paths trip within 84 sessions), h2 = 23 (1.9%).
- **Gate:** the whole-sample FRESH race reproduced row 651 Q1 (30.7% / 68.8%).

**The evaluation: the alarm cannot act in time, in any world.**
- ON and OFF race outcomes were identical in all 12 worlds (pass and fail differences exactly 0.00%).
- Check (`scratch/edge_machine/replay/check_zero_diff.py`): races are decided in a median of 17 sessions (6 at a doubled spread). The alarm first reaches h1 at a median session of 52-68. A cut came before the race was decided in 0.00% of paths.
- This is structural. h1 = 18 trailing-SD units of shortfall is about $11,000 of cumulative under-performance, so the $2,000 trailing floor always acts first. Any pooled CUSUM tuned to a ~10% healthy false-trip rate is too slow for an evaluation; the account's own limits (layer A) are the faster alarm.
- Bar (b) failed because nothing changed. Bar (c) failed because world 7 tripped 11.2% vs 3.6% (after the race was over, so harmless here).
- The never-recover and time-limited recovery variants are also 0.00%.

**A funded account (252 sessions), ON − OFF dollars:**

| world | ON − OFF | SE |
|---|---|---|
| healthy (w1) | −$263 | 17 |
| all seats reverse (w6b) | +$403 | 32 |
| cost shock, −$8 a trade (w10) | +$1,397 | 40 |
| doubled spread (w7) | −$575 | 49 |
| mid-race volatility jump (w11) | −$650 | 49 |

- Worst drops are a little smaller ON (healthy $7,336 vs $7,509).
- The alarm saves money when the book really breaks, especially from costs, and costs money when it is healthy or just noisier. Bar (f) and (g) fail.

**The L1 action is wrong as built.** CORE-ALWAYS was worse than the full book in the healthy world:
- funded −$1,370 over 252 sessions;
- race 33.9% vs 35.0% pass.

Dropping noise band and strong open gives up more than it saves. In true order on 2021-25 (world 9) CORE-ALWAYS passed 33.2% vs 28.2%, but that is one stretch (n_eff 11) and not part of any bar.

**Consequences:**
1. No automatic cut is wired (plan section 3). Decision `edge_machine_auto_downsize_ladder_20261217`: the replay answered it; the ladder fails its own bar.
2. Layer C is built as a REPORT-ONLY word (HOLDING / FADING) on the weekly page. It is a funded-account tool: it would have flagged the cost-shock and whole-book-reversal worlds.
3. For the evaluation, protection is layer A (cushion sizing, day stop) and layer B (plumbing: the cost-shock world is the kind of break layer B sees first, in days, from fill gaps).
4. If a funded account comes, a better L1 is the open question. The critique's idea was fewer trades per session, not fewer seats; re-run this replay with that action before any wiring.
