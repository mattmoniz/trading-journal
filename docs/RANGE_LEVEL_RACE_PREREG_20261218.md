# Check B of the 1 to 3 month outlook: do the book's results and the 50K race odds change with the range level? Register row 685 (FROZEN 2026-12-18, before any outcome is read)

Family `range_level_race_20261218`. Script `scripts/edge_machine/range_level_race.py`. EXPLORE.

## Why

The edge machine plan, section 7c, check B. The outlook job (build item 2c) now says how wide the next 1 to 3 months' days are likely to be. The planning question is what that means for the account. Two separate parts:

1. **Does the book earn differently, per unit of range, when ranges are wide vs quiet?** This is a question about the market. Every seat is sized in ADR20 units, so a 'per unit of range' edge could still change with the regime. This is the one counted test.
2. **What do the race odds look like when every dollar grows with the range but the $2,000 floor does not?** This is arithmetic on the simulator, described and not tested.

## Book and money

- **Book:** row 651's Q1 (five seats + down-week break and run, one position, stacking off), built with `down_week_sizing_race.q1_series()` (hr-022). Today's dollars on 1 MNQ.
- **Haircut:** the race uses the plain FRESH haircut (`trimmed_book.cut`).
- **Gate:** the whole-book race must reproduce row 651 Q1's 30.7% pass / 68.8% fail, within 0.6 points.
- **Window:** NQ 2016-10..2025-05, 2,132 sessions. This window was opened before for this book (rows 579, 651, 653).

## Range level, known before the session

- **Reading:** each session's sizing ADR20 (the `adr` column of the book's session table; it uses earlier sessions only), as a percentile of the 252 sessions before it.
- **Thirds:** QUIET below 1/3, NORMAL, WIDE above 2/3. This is the same reading the outlook job uses for its word.
- **Warm-up:** sessions with fewer than 126 earlier readings get no reading and are left out of part 1.

## Part 1: the counted test (1 test)

- **Statistic:** the book's raw $/session in WIDE sessions minus QUIET sessions (today's dollars, so per unit of range).
- **Placebo:** the third labels circularly shifted along the session sequence (500 shifts, minimum shift 126). The two-sided p is the share of |placebo difference| >= |real difference|.
- **CI:** a 90% stationary-bootstrap interval for the difference (`validate.block_ci` on the WIDE and QUIET session series separately, printed beside).
- **Halves:** split at 2021-01-01.

**Verdicts:**
- **DIFFERS:** placebo p <= 0.05 and both halves have the same sign as the whole.
- **LEAN:** p <= 0.10 with both halves the same sign.
- **NOT SHOWN:** anything else.

## Part 2: described only

- **Race by third:** the FRESH 50K race (63 sessions, the block bootstrap of `noise_band_prop.race`) run inside each third's own sessions, pass / fail.
- **Scale curve:** the whole book's FRESH series times s = 0.7, 0.85, 1.0, 1.15, 1.3, 1.5. Each s is a month whose ranges are s times today's. Pass / fail for each s.

## Power, stated before the run

- Thirds are about 670 sessions each. The day SD of the book is about $500, so the SE of the difference is about $27 and the 80% MDE at two-sided 0.05 is about $77 a session.
- The book's whole mean is about $62 a session at full backtest. So only a large regime effect (the book losing all its edge in one third) can be seen.
- NOT SHOWN is the likely result, and it would not mean 'no effect'.

## Not done here

- No 2010-16 vault look and no sealed window.
- No per-seat splits: that is check C.
- No sizing rule: nothing changes on Sim1 or the prop account from this test.

## Result (look 1805, 2026-12-18)

The gate passed: the whole book's FRESH race is 30.7% pass / 68.8% fail, the same as row 651 Q1.

**Part 1: NOT SHOWN.**
- WIDE minus QUIET was +$7.1 a session in today's dollars, placebo p 0.84 (the placebo's 5-95% range was −$49 to +$56). The halves disagree: −$6.3 and +$24.8.
- Per unit of range, the book earns about the same at every range level:

| range level | sessions | $/session | 90% CI | FRESH race inside it |
|---|---|---|---|---|
| QUIET | 572 | +$61.7 | +24 to +100 | 22.9% pass / 76.8% fail |
| NORMAL | 542 | +$73.0 | +30 to +116 | 32.4% / 67.4% |
| WIDE | 892 | +$68.8 | +36 to +104 | 32.0% / 67.7% |

The weaker race inside QUIET is described only. Its first half has just 169 sessions.

**Part 2 (described): the fixed-floor worry is not supported.** Scaling every dollar by s with the $2,000 floor fixed:

| s | pass | fail | undecided |
|---|---|---|---|
| 0.7 | 30.3% | 62.3% | 7.4% |
| 0.85 | 31.1% | 66.9% | 2.1% |
| 1.0 | 30.7% | 68.8% | 0.4% |
| 1.15 | 33.1% | 66.8% | 0.1% |
| 1.3 | 33.6% | 66.5% | 0.0% |
| 1.5 | 34.0% | 66.0% | 0.0% |

Wider months mostly decide the race sooner (fewer undecided); they do not tilt it toward failing. With a thin FRESH edge the race is close to a coin walk between the target and the trailing floor, so the scale changes the speed, not the odds.

**Audit by a second method:** pandas rolling percentiles gave the same thirds on 2,006 of 2,006 sessions, and the same three means.

**Consequence for the plan:** section 7c point 3 ('a wide-range outlook is a reason to cut seats') is withdrawn. The outlook stays a planning read: how big the days will be, and how fast the race decides. It is not a reason to change the seats.
