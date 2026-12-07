# Break and run on the months it was never checked on (May 2025 to December 2026): plan written before any result (register row 358)

Written 2026-12-06, after 21:33 ET. Family / claim `break_run_held_back_20261206`. Script `scripts/edge_plan/break_run_held_back.py`.

The user's go, 2026-12-06 evening: "Go", in reply to "Decisions I need: go or no-go on the break and run look, the 10-trade
bar, grind-up, and the prop re-run." This plan covers the first of the four. It is step 1 of the trade's own plan
(`docs/BREAK_TRADE_OLDER_YEARS_PREREG_20261205.md` section 7: "one look at the bars after 2025-05-16, on a separate go, to answer
'is it true now'"), which was skipped when the trade went onto Sim1 (row 328). The outside review J218 asked for it first.

## 1. What is already known

- **The trade (row 325).** The first cash-hours break of the overnight range (from 09:30) or of the first hour's range (from
  10:30); in at the next bar's open; D = entry back to the far edge of the range; target 1 x D, stop 0.25 x D, out 15:59.
- **Where it stands.** Chosen on NQ 2016-2025 (4,007 trades, +24.66 dollars a trade on one MNQ at today's range, average over
  all trades, winners and losers together, after a 1-point cost; 2023-25 +16.7: 2023 -11.5, 2024 +49.4, 2025 +4.0). Checked
  once on 2010-2016: +20.03, p 0.019, longs +35.43 against shorts +2.04; at that era's range a 1-point cost was larger than the
  edge. ES weak. Its fills on Sim1 are unmeasured.
- **Never read:** its results on 2025-05-17..2026-12-04. Row 339's look computed the break trades of those months as a step
  toward another rule; their results were not printed or stored.
- **Speed into the break (rows 331 / 332).** Among break trades that pass row 329's rule, the ones entered after a fast last five
  minutes earned about 25 dollars a trade more than the slow ones on 2016-2025 (+25.01) and on 2010-2016 (+24.27, p 0.046,
  7 of 7 years), under that look's Holm bar. Never read after 2025-05-16.

## 2. Questions

1. Did the plain break and run trade make money on NQ from 2025-05-17 to 2026-12-04?
2. Read beside it on the same trades, no extra look: was the fast-against-slow gap there again?

## 3. Data (frozen)

Stitched 1-minute bars `scratch/quant/roll/stitched_1m_{NQ,ES}.parquet` through `opening_half_hour_sealed.load(..., held=True)`,
the registered path for held-back bars. Counted window: sessions of **2025-05-17..2026-12-04** that have their 15:59 bar (the
end is pinned; the trade's paper log starts 2026-12-07). Bars from 2024-01-02 are loaded only as history for the references
(20-day range, prior day, the inputs' look-backs); those are years already read. The window has two parts, reported side by
side: the sealed year 2025-05-17..2026-06-14 and the months after it, 2026-06-15..2026-12-04. Nothing of 2010-2016 is read.
No blind forward stream is read (the Sim1 break and run orders and the paper log start after this window).

## 4. Definitions (frozen, all from the code that made the earlier figures)

- **The trades:** `older_years_checks.book()`, the function behind rows 325 / 328 (tick-grid stop and target; a bar that opens
  beyond a barrier fills at its open; stop first when both are inside one bar). No parameter is changed.
- **A trade's result:** points with the trade divided by that day's ADR20, less a 1-point round trip at today's range
  (`globex_break_run.net`); dollars = 2 x 910.4 x that share (one MNQ at ADR20 910.4).
- **p and interval:** `opening_half_hour_vault.p_one` as in every earlier look: whole days resampled, then whole months; the p
  is the larger of the two; the 90% interval is the day-resampled one.
- **History's figure:** +24.66 dollars a trade (4,007 trades, 2016-11-18..2025-05-16).
- **Speed:** exactly row 332's test (`break_rule_older_years`): NQ and ES trades that pass row 329's rule; fast = the last five
  1-minute closes before the break bar moved more than 0.05 of ADR20 toward the break; each market-and-side's mean taken out;
  fast minus slow, one-sided, whole days resampled.

## 5. Counted tests (one look; ledger tests = 2, fixed order)

- **T1, NQ, the plain book:** the mean result of all break and run trades in the window is above zero (one-sided p).
  The verdict is the FIRST line below that is true:
  1. **HELD UP ON ITS OWN:** p under 0.05.
  2. **CLEARLY NEGATIVE:** the top of the 90% interval is below zero.
  3. **WEAKER THAN ITS HISTORY:** the top of the 90% interval is below history's +24.66.
  4. **NOT TOLD APART:** anything else (the interval holds both zero and history's figure).
- **T2, speed, counted only if T1 is HELD UP ON ITS OWN:** fast minus slow above zero at p under 0.05 = CONFIRMED ON NEW DATA.
  In every other case it is a described number with its interval, not a verdict.

Described beside them, not counted: the result as a share of the day's range; **as-traded dollars** (2 x points less cost, no
rescaling) at a 1 / 2.5 / 4-point round trip; overnight-range and first-hour-range trades apart; longs and shorts; how trades
end (target / stop / clock); overnight-range entries before 09:35 against later; the sealed year against the months after; by
quarter; without the best 20 trades; the worst peak-to-valley stretch; ES. The rule's and the picker's own gaps (rows 329 /
330) are not printed or stored.

## 6. Power and odds, said before the look

Exact figures go in section 8 from the dry run on old data. Expected: about 730 trades; standard error about 19 to 20 dollars
a trade; the look finds about 48 dollars a trade 4 times in 5, twice the trade's whole history average. So this is a weak
check, and the most likely answer is the fourth line:

| If the truth is | HELD UP | NOT TOLD APART | WEAKER | CLEARLY NEGATIVE |
|---|---|---|---|---|
| its history, +24.66 | 35% | 60% | 5% | under 1% |
| its 2023-25 size, +16.7 | 21% | 67% | 11% | under 1% |
| nothing, 0 | 5% | 60% | 30% | 5% |
| a loser, -20 | under 1% | 26% | 47% | 27% |

My own odds, shaded down because several leads found on 2016-2025 failed their checks and the strong open's own held-back read
came back weak: HELD UP about 1 in 5, NOT TOLD APART about 3 in 5, WEAKER about 1 in 6, CLEARLY NEGATIVE about 1 in 30.
T2 has less power still (expected standard error near 30 dollars against a gap of 25): about 1 in 5 to pass even if real.

## 7. What each outcome means (next-step tree, set before the look)

- **HELD UP ON ITS OWN.** Said as: "held up on May 2025 to December 2026 at X dollars a trade before live costs". Stays on Sim1.
  Next: measure real fills on its first 40 Sim1 entries (09:30-09:34 entries apart from later ones), then its forward read at 60
  paper trades. It enters a prop figure only with the measured cost.
- **NOT TOLD APART.** Said exactly so: the new months neither confirm nor reject it. Stays on Sim1 as a trial, to measure fills
  (fake money). In prop figures it appears only as a side case, never in a headline. The forward log decides (about 250 trades).
- **WEAKER THAN ITS HISTORY.** Stays on Sim1 only to measure fills; out of every prop figure; re-judged at its forward read.
- **CLEARLY NEGATIVE.** I recommend taking it off Sim1 orders (log only). That is a live change: it needs the user's word and a
  restart at a truly flat moment. Out of every prop figure. The paper log goes on.
- **In dollars:** CLEARLY NEGATIVE means an average near -32 a trade or worse over the window, about -23,000 on one MNQ over
  the 18 months; anything better than that cannot be told from noise on this sample.
- No second look at these months for this trade, and no variant of it (stop, target, range, time gate, side) on them.
- A failure gets its autopsy in the register row.

## 8. Amendment log

- 2026-12-06 21:39, before the look. Self-test 14 of 14 on made-up numbers (the four verdict lines, the as-traded cost ladder,
  the 09:35 split, the two parts, the worst stretch, the window filter, three hand walks of a trade, the odds arithmetic, the
  refusal to load bars after 2025-05-16 outside the spend). One fix of mine before any real number: the plain re-walk would
  have run past the end of the file on a trade held to the close of the file's last session; now bounded. Dry run on old data
  of the same length (look 1012, tests 0; 2023-10-25..2025-05-16, 408 weekdays against 405 in the held-back window): the
  spend's code path gives the saved book on 740 of 740 NQ trades, the plain re-walk equals the house walk on 100% of them, the
  speed tables equal row 331's on 740 NQ and 746 ES trades, and the 09:35 split gives the known 749 of 2,031 on the saved
  book. `break_rule_older_years.py` was split into reusable functions for this (no logic change): the split-out speed function
  returns the saved 2016-2025 figures to the last digit (+25.01, p 0.0287). **Power from the dry run:** expected standard error
  19.3 dollars a trade, so the look finds 48 dollars a trade 4 times in 5; CLEARLY NEGATIVE needs an average under -32 a
  trade. Odds of HELD UP / NOT TOLD APART / WEAKER / CLEARLY NEGATIVE: at history's +24.66: 36 / 59 / 5 / 0%; at the 2023-25
  size: 22 / 67 / 10 / 1%; with no edge: 5 / 59 / 31 / 5%; a 20-dollar loser: 0 / 25 / 48 / 27%. Speed gap: expected standard
  error 29.2, a 22% chance to pass if the true gap is 25. Section 6 stands. **For reading the result:** dollars "at today's
  range" are about three times the dollars as traded on old data (in the dry-run window ADR20 was 294 points against 910.4
  now: +29.19 at today's range was +8.70 as traded with a 1-point cost and +2.70 with a 4-point cost); the result shows both.
  In the dry run's printout the two parts carry the held-back labels; there they are only its first and second part.

## 9. Result (sealed look 1013 + post-sealed look 1014, 2026-12-06 21:44 ET; `scratch/edge_plan/break_run_held_back/result.json`, `run.log`, `audit.log`, `trades_NQ.parquet`)

By the frozen rule: **T1 = WEAKER THAN ITS HISTORY.** T2 was not counted (T1 did not hold up); its number is described below.
On NQ from 2025-05-17 to 2026-12-04 the plain break and run trade did not make money.

Averages are over all trades, winners and losers together, after a 1-point cost, one MNQ.

| | NQ, 715 trades on 381 days |
|---|---|
| **Counted: at today's range (ADR20 910.4)** | **-7.21 dollars a trade** (90% -37.14 to +23.18), p 0.68; history +24.66 |
| As traded (ADR20 then: median 447) | -7.21 a trade at a 1-point cost; -10.21 at 2.5 points; -13.21 at 4 points |
| As a share of the day's range | -0.29% before costs, -0.53% after 1 point |
| Total, worst stretch (as traded) | -5,152 dollars over the window; worst peak-to-valley -12,068 |
| A winner / a loser (as traded) | 27% of trades end above zero, average +314; the rest average -127 |
| How trades ended | target 12.3% (average +457), stop 70.1% (-129), clock 17.6% (+154) |
| The two parts | sealed year (503 trades) -8.2 a trade as traded; months after (212) -4.8 |
| By quarter (as traded) | 2025 Q2 -29.6, Q3 +15.4, Q4 -17.0; 2026 Q1 -15.8, Q2 -20.5, Q3 -32.9, Q4 +52.5 |
| Months above zero | 6 of 20; best November 2026 +3,188, worst July 2026 -3,198 |
| Overnight-range breaks / first-hour breaks | -18.72 (358 trades) / +4.34 (357), at today's range |
| Longs / shorts | -3.97 (387) / -11.02 (328), at today's range |
| Without the best 20 trades | -47.66 a trade, at today's range |

- **The verdict line is close.** The top of the 90% interval (+23.18) is 1.5 dollars under history's +24.66, so the rule says
  WEAKER and not NOT TOLD APART. Read plainly: the new months show no edge (a small loss), and they still allow a true average
  anywhere from about -37 to about +23.
- **By coincidence** the today's-range figure and the as-traded figure are the same to the cent (-7.2056 and -7.2063): the range
  in these months was about half of today's, but the losses sat in the higher-range days (points a trade -1.38 in the
  lower-range half of days, -3.83 in the upper half). In the parts and quarters the two differ, as the table shows.
- **Where it was strong before, it was weak now.** Overnight-range breaks carried the history (+61.6 a trade in the last 19
  months of 2016-2025) and lost here (-18.7); the target was reached on 12.3% of trades against 15.8% then.
- **Entry time (described; overnight-range breaks only):** in before 09:35: 124 trades, +8.9 a trade as traded; in from
  09:35: 234 trades, -28.8. The early entries are the ones whose real fills are most in doubt.
- **ES, the same rule (described; dollars on the NQ scale):** 729 trades, +25.47 (90% -4.14 to +57.06), p 0.10; +0.24% of its
  day's range after costs. It leaned up where NQ leaned down; in the history it was the weak market. Not a pass.
- **T2, speed into the break (described only):** fast minus slow **-44.87** dollars a trade (90% -99.91 to +7.64), one-sided
  p 0.92; 545 fast and 571 slow trades; NQ -38.5, ES -51.0; both parts the same way. The gap of rows 331 / 332 (+25) did not
  repeat; it leaned the other way.
- **Audit.** A plain re-walk of every trade from the bars (written from this document) equals the house walk on 100% of 715;
  plain pandas on the saved trades gives the same mean to four decimals and a plain day-level standard error of 18.47 (the
  bootstrap's 18.27); no trade sits on a holiday, half-day or thin-contract session (402 sessions: 16 not completed, 2 thin,
  3 with no break, 381 traded); no session mixes two contracts; four sessions' cash-hours high and low equal the database's
  bars to the tick; the largest one-minute moves are news minutes (2025-08-22 10:00 the largest). Before the look: the same
  code gave the saved book on 740 of 740 trades of old data, and an outside read-only code check (J219, Gemini Hydrogen High)
  found no defect (`scratch/hydrogen_queue_reports/J219.md`).
- **Against section 6.** I gave WEAKER about 1 in 6 and NOT TOLD APART about 3 in 5. If the truth were history's +24.66 this
  outcome or worse had about a 5% chance; with no edge about 35%.

Limits. One market counted and 18 months: a weak check, as said before it; the interval still reaches +23. Backtest fills
(next bar's open, 1 point), not live fills. November 2026 alone carries the window's best month. ES leaning up shows how
much one market's 18 months can wander.

Next (section 7, WEAKER THAN ITS HISTORY): break and run stays on Sim1 only to measure its real fills (fake money); it is out
of every prop figure; it is re-judged at its forward read (60 paper trades, 2027-01-18 at the latest). It is no longer called
a working trade: "held on 2010-2016, faded in 2023-25, a small loss on May 2025 to December 2026, live costs unmeasured".
Speed into the break is closed as a helper (it failed its Holm bar on 2010-2016 and reversed here). No second look at these
months for this trade and no variant of it on them.
