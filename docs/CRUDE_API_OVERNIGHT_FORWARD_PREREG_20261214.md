# Forward paper log: crude after the Tuesday 16:30 inventory report, held to Wednesday 10:25 (register row 542)

FROZEN 2026-12-14, before any forward bar was read. Family / claim `crude_api_overnight_forward_20261214`. Script `scripts/gold_crude/crude_api_forward.py`. The rule is the frozen one in `docs/CRUDE_API_OVERNIGHT_PREREG_20261214.md` (look 1458, PASS on 2019-01..2025-05-16). No orders, no setup row, nothing live reads this log.

## 1. What is logged
- Forward from Tuesday 2026-12-15. An event Tuesday is a Tuesday whose Monday-to-Thursday are all XNYS sessions (the study's own `event_days`).
- Reaction r = P[17:00] - P[16:30] New York on that Tuesday. Side s = sign(r), WITH the reaction (the side the 2011-18 pick chose). One micro crude (MCL), entry P[Tue 18:05], exit P[Wed 10:25].
- Prices and ADR20 come from the study's own functions (`crude_api_overnight.table`, `outcome`, `event_days`, `week_ok`, `vol_clock`; hr-022), on a forward bar store built nightly from Sierra's CL tick files by the same builder the crude index roll log uses.
- Counted value x = s x (P[Wed 10:25] - P[Tue 18:05]) / ADR20. Positive = the trade made money before cost.
- A Tuesday with r = 0 is stored, not counted (the study dropped those too).

## 2. Beside each trade, never counted
- The Wednesday 09:30 exit (x at 09:30).
- The Monday placebo, same clocks: Monday's 16:30-17:00 move, entry Monday 18:05, exit Tuesday 10:25, signed the same way.
- Dollars per micro after the $3.00 cost (`stage_ab.spec('CL')`).
- Whether the held position crosses a contract change (front contract at Tuesday 16:30 against Wednesday 10:24).

## 3. Clock check (outcome-blind, one per forward Tuesday)
Sierra's crude feed here is about 10 minutes behind, and it is not known whether its records carry exchange time or arrival time. If they carry arrival time, the 16:30 report volume spike would show up 10 minutes late and every price at a clock time would be 10 minutes stale.
- Ratio = CL volume in the bars starting 16:30-16:34 over CL volume in the bars starting 16:20-16:24, that Tuesday.
- Pass ratio = 1.06. Source: the 5th percentile of that same ratio over the 283 event Tuesdays 2019-01-01..2025-05-16 in the historical stitched CL bars (median 5.58, 10th percentile 1.73). `crude_api_forward.py calibrate` recomputes it and prints it; the constant in the script is that number rounded down.
- Rule: a Tuesday whose ratio is below 1.06 (or whose 16:20-16:24 volume is zero, or whose bars are missing) is stored with clock_ok = false and is NOT counted. A frozen row is never rewritten, so the flag stays.
- Limit, said plainly: 1.06 is a weak bar (a 5th percentile of a spiky ratio). A feed 10 minutes late would still show about 1 in the old-price window, so it fails; an on-time feed shows a median near 5.6. It separates those two cases and nothing finer.

## 4. Freezing
- A Tuesday is complete once the forward bars reach Wednesday 10:25 New York (a bar started at 10:24 or later). Earlier it is not stored. The first event, Tuesday 2026-12-15, completes Wednesday 2026-12-16 10:25.
- A session is frozen at its first insert and never rewritten. Counts written to `public/forward_shadow_counts.json` under key `crudeApiPaper` are blind: n, n_clock_fail, bars_through, target, read_by, first, read_done, updated. No mean, no dollars. The merge keeps every other key in that file (cv-130).

## 5. The ONE read
- At 84 counted trades (r not zero; clock_ok is beside only, amendment A1) or on 2029-01-31, whichever comes first. A second read is refused. A FORWARD look is logged to the ledger first (`scripts/msm/log_look.mjs`, family above, 1 counted test).
- The read uses the first 84 counted trades only.
- WATCH bar: mean x > 0.
- MONEY bar: one-sided stationary-bootstrap p <= 0.05 (`validate.stationary_boot_p`), with the mean above zero.
- Below the WATCH bar = NEGATIVE, with an autopsy in the register. Between the bars = a LEAN that stays on paper.
- Dollars per micro after $3.00, the 09:30 exit and the Monday placebo are printed beside the read and carry no verdict.

## 6. Power, stated before the read
- Study mean +0.054 ADR20, sd about 0.47. At n = 84 the expected t is 0.054 / 0.47 x sqrt(84) = 1.05, so the one-sided 0.05 MONEY bar has about 29% power if the study mean is the truth. The read is mostly a check that the sign did not reverse. The study's year-by-year means were all positive but 2025 (16 trades), so a first-year flip is not by itself surprising.
- The 2019-25 mean of +0.054 is the favourable end of what a pick-then-check study can give; the forward mean is expected to be smaller.

## 7. Next steps
- MONEY bar passed: held-back months look (2025-05-17 on) and a Sim1 seat design are the user's call; no order before the user's word.
- LEAN: keep logging on paper to 2029-01-31 only if the user wants; otherwise park.
- NEGATIVE: autopsy in the register, retire per the house rule (co-025).
- Retire rule is the house one. The held-back look and any Sim1 seat belong to the user.

## Amendment A1 (2026-12-14 13:28 ET, before any forward event exists; the first completes Wed 12-16 10:25)
- Change: the clock check is LOGGED BESIDE ONLY. Every event Tuesday with a non-zero reaction is counted, exactly the population the study and the held-back look counted. Section 3's 'NOT counted' rule and the clock_ok condition in section 5 are withdrawn.
- Why:
  - Claude checked the median Tuesday volume profile 16:00-16:59 by quarter, 2024Q3..2026Q4. The busiest minute is 16:30 in every quarter but 2026Q2. That holds on the bars from the delayed DTC instance (since 2026-10-21) too, so the records carry exchange time. The stamp worry in section 3 is answered.
  - The per-day ratio fails on ordinary days for two other reasons:
    - federal-holiday weeks (Columbus Day, Veterans Day) move the report while the stock exchange stays open;
    - the 16:30 spike has shrunk (about 8x a normal minute in 2024, about 2.4x in 2026, none in 2026Q2).
  - Gating on it would count a different set of days than the study did.
- Stamp guard kept: if, at any quarter's end, the Tuesday median busiest minute moves to 16:38-16:42 (a 10-minute shift), the log stops counting and flags it. Claude checks this by hand at the quarterly review; this is not automated.
- Noted for the read: the report's own market footprint is fading. The read should split by the clock ratio (above or below its forward median), as described data only.
