# Gold's written clock effects on the reserved years: prereg (register row 513)

**FROZEN 2026-12-14 03:57 ET** (drafted 02:24 ET; a design critique by Gemini Hydrogen was folded in before freezing, section 8), written before any signed outcome of the reserved years was read. Family / claim `gold_clock_confirm_20261214`. Script `scripts/gold_crude/gold_clock_confirm.py` (self-test 25/25). It reuses row 497's functions unchanged (`gold_clock_times.py`: `load`, `adr20`, `table`, `profile`); only the date window differs.

## 1. Why this, why now
- Row 497 (2026-12-13, look 1380) found real patterns in gold at its written clock times on 2011-03..2018-12: gold slips in the 30 minutes before the 10:30 London auction (-0.0081 of ADR20, t -4.8, both halves), and the 15 minutes after the 13:30 New York settlement undo part of the 15 before (+0.0074, t +5.0, both halves). Who is forced: producers, refiners, funds and central banks transact at the London benchmark and dealers hedge the imbalance in futures; funds are marked to the COMEX settlement (the volume-weighted price of 13:29-13:30) and "trade at settlement" orders are hedged into it.
- Both were smaller than the cost of a market-order round trip on one micro gold (3.60 dollars = 0.021 of ADR20 at the 2011-18 median range of 17.2 points), so the reserved years 2019-01..2025-05-16 were NOT spent.
- What changed the picture: the cost is fixed in ticks, the effect was measured as a share of the day's range, and gold's range has multiplied (median ADR20 by year, unsigned count: 2019 12.8 points, 2020 30.4, 2022 26.2, 2024 33.4, 2025 to May 42.6; larger still since). If the share of the range held, the same trade costs 0.0085 of ADR20 in 2025 and less today. So the question worth the reserved years is no longer "did it pay at the old range" (it could not) but "is the pattern still there as a share of the range". Whether it pays NOW is then arithmetic on today's range and today's spread, and a forward paper log.
- Challenge fit: micro gold is on the firm's approved list (0.80 dollars a side); these trades last 15 to 30 minutes at 05:30 and 13:30 New York and do not depend on an NQ trend day (row 509's lesson: only a seat whose money comes on other days moves the pass odds).

## 2. Data
GC 1-minute stitched bars, the reserved years only: 2019-01-01..2025-05-16 (ADR20 warm-up from 2018-10). Nothing after 2025-05-16 is loaded (asserted). Clock times in their own time zone; a price = last trade before the instant, at most 5 minutes old; a day is kept only if every 5-minute offset from -60 to +60 has a price (row 497's rule). ADR20 = mean of the 20 prior sessions' ranges.

## 3. Counted tests (2, Holm at 0.10, one-sided; the sign of each is fixed by row 497)
- **T1, the slip before the 10:30 London auction:** x = -(price at 10:30 - price at 10:00 London) / ADR20. Tested: mean > 0.
- **T2, the give-back after the 13:30 New York settlement:** x = the move 13:30 -> 13:45 taken against the move 13:15 -> 13:30, / ADR20 (days with no move in the last 15 minutes dropped). Tested: mean > 0.
- **Guard on T2 (added from the critique, before the look; it can only take a verdict away, so it is not a third counted test):** the 13:30 price sits on both sides of T2 (it ends the first move and starts the second), so noise in that one print fakes a give-back. T2 is therefore recomputed with the trade running 13:31 -> 13:45 (the side still from 13:15 -> 13:30). T2 keeps a PERSISTS / LEAN only if that version also has mean > 0 with one-sided p <= 0.10; otherwise it reads "NOT CONFIRMED (only in the clock print)". This version is also the only one a trader could take (the side is not known until 13:30 has printed).
- p = centred stationary bootstrap (house kit `validate.py`), Newey-West t beside it. Halves: 2019-01..2022-02 and 2022-03..2025-05.
- Both counted values are recomputed day by day by a second code path (searchsorted on bar end times, no `merge_asof`); the run refuses a verdict if the two differ.

## 4. Described beside them (not counted)
The 15:00 London auction (slip before, move after); the last-10-minute slip at 10:30 London; the same two numbers at the two control clocks with no written event (12:30 London, 11:45 New York) and the paired difference event minus control; the 5-minute profile; years; dollars on ONE micro gold after 3.60 at each day's own range, by year and by thirds of the range.

## 5. Reading rule (fixed now)
- **PERSISTS:** Holm p <= 0.10 AND the mean has the discovery sign in both halves.
- **LEAN:** raw p <= 0.10 AND both halves. Otherwise **NOT CONFIRMED**.
- **Clock effect (added from the critique):** a PERSISTS / LEAN counts as a clock effect only if the number is also beyond the same number at its control clock with no written event (paired difference, one-sided p <= 0.10). A verdict without it is reported as "an ordinary move present at any clock" and does NOT go down the paper-log path of section 7.
- Reported with each verdict, not part of it: whether the trade paid after cost at its own range in these years.
- **Said before the look:** at these years' ranges the trade is NOT expected to pay after cost even if the pattern held in full (cost 0.0085 to 0.028 of ADR20 by year against effects near 0.008). "Did not pay in 2019-25" is therefore not a failure of the pattern and "persists" is not "tradeable".

## 6. Unsigned counts and power (read before freezing; `scratch/gold_crude/clock_confirm/counts.json`)
- T1: 1,645 days (816 / 829 by half), spread of the daily value 0.0806 of ADR20; the sample finds 0.0056 or more 80% of the time; power 0.99 if the effect equals the discovery mean (0.0081), 0.78 at the weaker discovery half (0.0048).
- T2: 1,565 days (768 / 797), spread 0.0636; finds 0.0045; power 1.00 at 0.0074, 0.96 at the weaker half (0.0054).
- Median ADR20 over the window 25.7 points; cost 0.014 of ADR20 at that range.
- **Odds said before the look (Claude):** T1 persists about 40 in 100 (it halved between the two discovery halves, and the auction went electronic in 2015); T2 persists about 55 in 100 (it grew between halves, but a weaker version showed at a control clock); at least one about 65; either paying after cost at its own range in these years about 5; a lead that is worth a paper log at today's range about 30.

## 7. What happens next (fixed now)
- **PERSISTS or LEAN on either test:** (only if it is a clock effect, section 5) compute, with no further look at these years, net dollars per trade at TODAY's range = the share of ADR20 measured on the HIGH third of these years' ranges (not the all-years mean: today's range is above every year here, and an effect that shrinks as the range grows must not be scaled up; that share must itself be positive; for T2 the 13:31 version's share is used) x the ADR20 of the next session (the rule's own range function on the latest bars; ranges only) x 10 dollars - today's cost (the measured median bid-ask spread at that clock in the live gold tick file + one tick of slippage + 1.60 fees). If that is positive: freeze the trade as written in section 3, start a forward paper log the same session, put it on the leads card as a lead, and ask the user for one look at the held-back months (2025-05-17 on), which hold the big-range regime. Sim1 only on the user's word.
- If it is not positive at today's range: parked as "real, still under the cost".
- **NOT CONFIRMED on both:** parked; the reserved years are spent; no re-cut of them (no other window, hold, clock or size band). Not a retirement (co-025 needs two nulls).
- Limits said now: the spread is measured on the full-size contract's quotes (no micro tick file on disk; the micro's own spread is usually wider); 1-minute bars cannot say what a resting order would have got; the trade at 10:00 London is 05:00 New York, in thin hours.

## 8. Design critique (Gemini Hydrogen, 2026-12-14 02:24 ET; `scratch/antigravity_response_20261214_022429.md`) and what was done with it
Verdict "freeze after edits". No blocking script bug found (window guard, signs, halves, second route and the reading rule matched the plan). Claude audited each point:
- **T2 shares the 13:30 print on both sides: taken.** The 13:31 version is now a guard (section 3). The self-test proves it: noise on the clock print alone gives t > 5 in the shared version and nothing in the 13:31 version; a planted give-back survives both. The critique's own estimate of a one-tick bounce is tiny (about 0.00006 of ADR20), so the guard matters only if the settlement minute is noisier than one tick; it costs nothing to have.
- **No control gate: taken** as the "clock effect" condition for the paper-log path (section 5). Row 497 saw a weaker give-back at the 12:30 London control (+0.0040, t 2.6), so ordinary 15-minute give-back is a live alternative.
- **Scaling to today's range: taken** (section 7 uses the high-range third's share and requires it positive).
- **Dropped days and 5-minute-old prices:** unchanged, same rule as row 497 (changing it now would make the confirm a different test). The count of kept days is in section 6.
- **Ledger kind:** the look is logged as EXPLORE because the ledger's kinds are EXPLORE / FORWARD / SEALED; these years are in-sample by date, were reserved by row 497 and are read once (the script refuses a second run).
- **Odds restated with the guards in place (still before the look):** T1 a clock effect about 30 in 100; T2 a clock effect that survives the 13:31 version about 35; either one worth a paper log at today's range about 22.

## 9. Amendment before the look (2026-12-14 04:02 ET; from a Sonnet review-only pass of the script; nothing of the reserved years had been read)
The review found no blocking bug in the measurement, signs, window or reading rule (verdict "ship after fixes"). Claude audited each point; four things are fixed here because the frozen text left them open. All of them can only take a verdict away or make the record safer.
- **T2's clock effect needs the control in BOTH versions.** Section 5 did not say which version of T2 is compared with the control clock. Fixed: T2 is a clock effect only if the plain version AND the 13:31 version are each beyond the same number at the 11:45 New York control (paired, one-sided p <= 0.10). T1 has one version.
- **Which p the control comparison uses:** the paired event-minus-control difference is read with the Newey-West one-sided p (as coded from the start); the two counted tests use the stationary-bootstrap p.
- **The result is saved before it is judged.** The run writes the measured numbers to disk first. If the two code paths disagree for a test, that test reads "NO VERDICT (second route disagrees)" and the years are still spent: no second read under any error.
- **Reported beside the verdicts:** whether the 13:31 version (the only one a trader could take) paid after cost at its own range in these years.
- Also added to the self-test: the real contract spec is one micro gold (10 dollars a point, 3.60 a round trip; the run refuses to start otherwise), and the bar-stamp convention is pinned directly (the price at the clock is the close of the bar that starts one minute before it; the 13:31 price is the close of the bar that starts at 13:30).
- **Limit kept, said now:** the second code path shares the first one's conventions (same ADR20 series, same 5-minute staleness rule, same time-zone mapping), so their agreement proves the arithmetic, not the conventions; those are pinned by row 497's own self-test and the new bar-stamp check.

## 10. RESULT (run 2026-12-14 04:03 ET, look 1414; `scratch/gold_crude/clock_confirm/result.json`; self-test 25/25; both counted series identical by the second code path)

**Not confirmed on both counted tests. The reserved years are spent.**

| | Days | Mean (share of ADR20) | t | one-sided p | Holm | Halves | 2011-18 |
|---|---|---|---|---|---|---|---|
| T1, 30-minute slip before the 10:30 London auction | 1,645 | +0.0003 | 0.12 | 0.47 | 0.47 | +0.0049 / -0.0043 | +0.0081 |
| T2, 15-minute give-back after the 13:30 New York settlement | 1,565 | +0.0026 | 1.60 | 0.045 | 0.091 | +0.0010 / +0.0042 | +0.0074 |
| T2 traded from 13:31 (the guard) | 1,565 | +0.0016 | 1.04 | 0.14 | | -0.0006 / +0.0037 | |

- **T1: NOT CONFIRMED.** The sample had power 0.99 at the 2011-18 size and its 90% range (-0.0036 to +0.0041) excludes it: the 30-minute slip is gone. Not beyond the 12:30 London control either (difference -0.0003).
- **T2: NOT CONFIRMED (only in the clock print).** The plain version would have read PERSISTS (Holm 0.091, both halves), at a third of its 2011-18 size. It failed both guards fixed before the look: from 13:31 it is not there (p 0.14, first half negative), and it is not beyond the 11:45 New York control (paired difference +0.0014, p 0.30; from 13:31 +0.0002, p 0.47). What is left is ordinary 15-minute give-back that a clock with no written event shows too.
- **Money, as said beforehand:** neither paid after 3.60 at its own range: T1 -3.48 dollars a trade on one micro gold, T2 -2.58 (from 13:31: -2.82). By thirds of the range T2 rises (share 0.0008 / 0.0023 / 0.0047; from 13:31: -0.0011 / 0.0014 / 0.0046) and 2025 to May was its best year (+0.0139; from 13:31 +0.0176, about 95 days): described, not a result, and the control clock was not split the same way.
- **Described beside them (section 4):** the 15:00 London auction shows nothing steady (30-minute slip +0.0032, t 0.69, halves +0.0099 / -0.0034). **The last 10 minutes before the 10:30 London auction slipped: +0.0042 (t 3.36, p 0.0005, halves +0.0053 / +0.0031); in the 5-minute profile the step ending at the auction is -0.00443 (t -5.42), against -0.00458 (t -6.34) on 2011-18.** In 2019-25 the 25 minutes before that step drifted up (two steps with t +2.5 and +2.1), which is why the 30-minute test reads zero. After the auction: +0.0040 over 30 minutes (t 2.02).
- **By the plan (section 7):** not confirmed on both, so parked; no re-cut of these years (no other window, hold, clock or size band). One null each: not retired (co-025).
- **What is carried forward, and why it is not a re-cut:** the last-10-minute slip was a pre-listed described item with its dollars coded before the look, and its final 5-minute step has the same size in two periods that share no day. That is a watch-bar lean, not a confirmed rule (it was not the counted test, and the 5-minute step was read off the profiles afterwards). It is saved as its own row with its own frozen plan: **register row 514, `docs/GOLD_AUCTION_LAST5_FORWARD_PREREG_20261214.md`** (forward paper log; the held-back months are the user's call). Today's size, from ranges and quotes only: ADR20 108.8 points; spread at that clock in the live gold tick file median 3 ticks; 4.8 dollars a trade on one micro gold if the share held, against 5.60 of cost: about break-even for a market order.
- **Claude's odds before the look, against the outcome:** T1 a clock effect about 30 in 100: did not happen. T2 a clock effect surviving 13:31 about 35: did not happen. A lead worth a paper log about 22: happened, but from a described item, not from either counted test.
