# After price crosses one edge of a range, what are the odds it then crosses the other edge?

Register row 322. Family / claim `range_traverse_20261205`. Runner `scripts/edge_plan/range_traverse.py`.
Drafted 2026-12-05 18:57 ET. User, about 18:50: "I also want to see with the right shape for odds that if price crossess ovn
low it then crossess ovn high or vice versa and same for ib low and ib high and val and vah". Sections 1 to 8 are FROZEN at
the commit that adds this file, before the script reads an outcome. Section 9 (outcome-free counts and power) is added and
committed before the look. Results go in section 10.

## 1. The question

Three ranges a Market Profile trader watches: the overnight range, the initial balance (first cash hour) and the prior day's
value area. When price trades through one edge, how often does it go on to trade through the other edge in the same session,
and is a trade toward the far edge worth taking? The value-area case entered from outside is the textbook "80% rule".

Plain odds alone mislead: a narrow range is crossed back and forth more easily than a wide one, and an early cross has more
day left. So each case is also scored as a trade whose shape comes from the range itself: target = the far edge, stop = a
fraction of the distance to the target. That is the "right shape" here: the range sets the size, not the daily range.

## 2. What has already been seen (disclosed)

- 2026-10-28, `scripts/amt_80rule/`: a full mechanical 80%-rule strategy from a pasted spec (acceptance bars inside value,
  order-flow filter, 15-point stop cap, two-leg scale-out) on NQ 2023-03..2025-05: negative in all 27 configurations (baseline
  N 603, about -$7 a trade for 2 MNQ). That was one strategy with many filters, not the plain odds asked for here.
- Rows 310 / 317: FADING a first touch of a prior-day value-area edge, with the cash shape (0.25 ADR20, 120 minutes), lost or
  was flat.
- Row 308 (level touches, cash shape): fading the overnight extremes in cash hours was flat (-0.015 morning, +0.004 afternoon);
  fading the IB extremes lost (-0.042, so the IB BREAK leaned +0.042, under the floor, about zero in 2022-2025). That row
  ended with "no further level cells on this history"; this test is run because the user asked for it, and it differs in what
  it measures.
- None of these measured the traverse to the far edge, or used a shape set by the range.

## 3. Data

NQ (counted) and ES (sign check) stitched one-minute bars, 2016-09-09..2025-05-16, through
`opening_half_hour_vault.frame(root, 'calib')` (asserts no held-back bar). Sessions: one contract, not thin-front (roll week),
at least 385 cash bars (half days out), ADR20 available. Value area = the app's `computeProfile` on the prior cash session
(`good_list.profiles`, the same tables as row 310, which equal `level_prices`).

## 4. Ranges and the event

| Range | Edges | Known at | Watch |
|---|---|---|---|
| ON | the session's overnight high / low, 18:00-09:29 (at least 300 bars) | 09:30 | cash hours 09:30-15:59 |
| IB | high / low of 09:30-10:29 | 10:30 | 10:30-15:59 |
| VA | prior cash session's VAH / VAL | the prior close | cash hours 09:30-15:59 |
| VA_O (described) | the same VAH / VAL | the prior close | overnight 18:00-09:29, first cross by 07:29 |

- **Cross:** a bar that trades at least one tick through an edge. Touching the edge exactly is not a cross.
- **Event:** the FIRST cross of the watch, one per session and range, and only if its bar starts before 15:00.
  - **BO (break out):** the prior close was inside the range. The far edge is behind the move.
  - **RE (re-entry):** the prior close was outside and price comes back in through the near edge. Only the value area can
    start outside. The far edge is ahead: this is the 80%-rule case.
- A bar that does two of these at once is not used. Ranges under 1 point are not used.

## 5. What is measured

**Plain odds** (bars after the cross bar, to the last bar of the watch): the share of events where price later trades through
the far edge; the share where it reaches the **mirror** (one full range width beyond the crossed edge); which comes first.

**Trades.** Entry at the open of the bar after the cross bar. D = the distance from the entry to the far edge.

| Trade | Target | Stop | Win rate needed before costs |
|---|---|---|---|
| TOWARD, even (f = 1.0) | the far edge | D the other way | 50% |
| TOWARD, half stop (f = 0.5) | the far edge | 0.5 D | 33% |
| TOWARD, quarter stop (f = 0.25) | the far edge | 0.25 D | 20% |
| AWAY (the mirror, same three stops) | D away from the range | f x D toward the far edge | same |

Out at the close of the watch's last bar if neither. Fills: the barrier, or the bar's open if it opened beyond it. Stop and
target inside one bar: no result at f = 1.0 (out at that bar's close), the stop otherwise. 1.0 point of costs. Dollars are
gross points as a share of ADR20, restated at ADR 910.4 (ADR20 on 2026-12-04) and 637.9.

## 6. Tests and the rule (fixed now)

- Counted statistic: targets minus stops per trade for TOWARD at f = 1.0. Positive = the far edge is reached before an equal
  move the other way more often than not; negative = the break carries on.
- Counted cells: `ON_BO`, `IB_BO`, `VA_BO`, `VA_RE`, each only with 300 or more events. Two-sided, Holm at 0.10 across them.
  p = twice the smaller one-sided p, each the larger of the day-block and month-block bootstrap (`opening_half_hour_vault.p_one`).
- **LEAD** needs all of: Holm p under 0.10; effect at least 0.05 either way; both halves and 2023-2025 of the same sign; the
  winning direction's dollars positive after costs over the whole period and in 2023-2025; ES of the same sign.
- Everything else is description with no verdict: the plain odds, the half and quarter stops, AWAY, low edge first against
  high edge first, range width in thirds (width over ADR20), time of the first cross, `VA_O`.

## 7. Power

Filled in section 9 from the counts. Rule of thumb fixed now: with about 1,800 events an effect of about 0.06 either way is
found 80% of the time; with 700, about 0.10.

## 8. What each outcome leads to, and what this cannot show

- **LEAD:** these ranges were not picked on these years, so 2010-2016 is a clean second sample. I ask the user for the ONE
  look at 2010-2016 for this family (power stated first). Only after that the bars after 2025-05-16, then a forward count.
  No Sim1 order from this test.
- **NOT SHOWN:** the odds table stands as a description of how these ranges behave (context for reading a day, not an entry).
  Parked with the smallest effect the test could have found. No other stop fraction, cutoff or cross definition on these years.
- **A described cell that looks strong** (a width third, a stop fraction, a time of day) is reported as a description. It is
  not a lead and is not followed on these years.
- **Retire rule:** co-025 does not apply (first test of this question).
- **Limits:** the entry is the bar after the first cross, at the market. A resting order at the edge, a second cross later in
  the day, and crosses after 15:00 are not measured.

## Checks

- `selftest`: 31 synthetic checks (six cross cases; the three ranges and their first crosses on built sessions; bars after a
  cross bar change no event; the plain odds; five hand-built trades; the bar-by-bar recount equals the trade walker for every
  stop and direction). PASS 31 / 31.
- `audit` before the look: edges and first crosses of 200 random sessions per market against a plain recount from raw bars.
- `recount` after the look: 300 random trades per stop and direction against a bar-by-bar loop written from this text.

## 9. Counts and power (written 18:59 ET, before any outcome)

`describe` (counts only) and `audit` (no outcome) ran after the freeze commit 45385ac5.

| NQ cell | Events | Low edge first | High edge first | Median width / ADR20 | 2023-25 | First cross before 11:00 |
|---|---|---|---|---|---|---|
| ON_BO (counted) | 2,031 of 2,142 sessions | 910 | 1,121 | 0.49 | 567 | 1,841 |
| IB_BO (counted) | 2,032 of 2,142 | 936 | 1,096 | 0.42 | 563 | 1,324 |
| VA_BO (counted) | 678 of 2,108 | 287 | 391 | 0.41 | 201 | 616 |
| VA_RE (counted) | 846 of 2,108 | 349 | 497 | 0.33 | 237 | 688 |
| VA_O_BO (described) | 983 | 443 | 540 | 0.35 | 278 | |
| VA_O_RE (described) | 609 | 249 | 360 | 0.33 | 144 | |

- The cash session trades outside the overnight range on 95% of sessions before 15:00 and outside the IB on 95%. No cross at
  all: ON 87 sessions, IB 74, VA 547 (cash hours stayed wholly inside or wholly outside the value area). First cross after
  15:00, not used: ON 24, IB 36, VA 36.
- Width thirds (width / ADR20), fixed here: ON 0.413 / 0.596; IB 0.355 / 0.498; VA_BO 0.331 / 0.506; VA_RE 0.256 / 0.421.
- **Audit (no outcome):** edges and first crosses of 200 random sessions per market equal a plain recount from raw bars, 688 of
  688 (NQ) and 705 of 705 (ES). The value-area edges equal the app's stored `level_prices` on 47 of 47 sessions (2024-03..05).
- **Power** (four counted cells, Holm's first step): ON_BO and IB_BO find an effect of 0.058 either way 80% of the time;
  VA_BO 0.101; VA_RE 0.090. At the even stop one unit is the distance to the far edge, about 0.4 to 0.5 of ADR20.
- **My odds before the look:** the even race is close to a coin flip by construction, so a counted effect of 0.05 or more in
  any cell is about 1 in 3; one that also holds in both halves and 2023-25 about 1 in 6. The plain odds table is produced
  either way.
