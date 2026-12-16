# Crude oil during the commodity-index roll (register row 515)

Status: FROZEN 2026-12-14 06:19 ET, before any spread change was computed (section 8). Section 4a amends the controls of section 4; it was made before the look.
Family: `crude_index_roll_20261214`. Script: `scripts/gold_crude/crude_index_roll.py` (to be built; self-test before the look).

## 1. Who is forced to trade, and when

The S&P GSCI methodology rolls every energy position from the expiring contract to the next one over the
5th to 9th GSCI business days of each month, one fifth a day, valued at the daily settlement price. Funds
and swap dealers that track the index (and the Bloomberg Commodity Index, 6th to 10th business day, crude
in odd delivery months) execute much of this at or into the 14:28-14:30 ET crude settlement, often as
trade-at-settlement. On those days a known party sells the front contract and buys the second at a known
clock. Published work (Mou 2011, "Limits to arbitrage and commodity index investment: front-running the
Goldman roll") found the front-minus-second spread weakens over the roll window; the published sample
ends 2010 and later papers report the effect shrinking. Nothing in this repo has read crude's two-contract
spread at the roll (register grep 2026-12-14: no GSCI / index-roll row; row 392 read crude's settlement on
the single stitched front contract only).

## 2. Data

Per-contract crude 1-minute bars `scratch/stat_model/bars_1m/CL<m><yy>.parquet` (bar stamped at its START,
`ts_utc`; cv-118). Price at instant t = close of the bar starting at t-1 minute, at most 5 minutes old, else
the day is dropped for that test. Business days = New York dates with bars from both contracts in
09:00-14:30 ET. Day k of month = k-th such date in the calendar month.

Contracts for month M: F = the nearest contract whose last bar is after the 9th business day of M; N = the
next listed month after F. Spread S = P(F) - P(N), dollars per barrel. Money per micro (MCL, 100 barrels):
dollars = barrels-points x 100.

## 3. Windows

- Discovery (described, not counted): roll months 2009-01 .. 2014-12.
- Confirm (COUNTED, one look): roll months 2015-01 .. 2025-04 (whole months before 2025-05-17).
- Held back: 2025-05-17 onward. Not read; needs the user's go.

## 4. Counted tests (signs fixed now by the mechanism: the front weakens against the second)

Trade = SELL F, BUY N (one MCL each). Gain x = -(change in S) x 100 dollars per spread.

- **T1 (intraday, the prop account can hold it):** on each GSCI roll day (business days 5-9), x from 13:30 ET
  to 14:30 ET. Flat well before 16:59.
- **T2 (multi-day, personal bucket only, prop cannot hold it overnight):** per month, x from 14:30 ET on
  business day 4 to 14:30 ET on business day 9.

Pass, each test: mean x > 0, one-sided stationary-bootstrap p (scripts/quant/validate.py
`stationary_boot_p`, blocks by month for T1 day-rows) with Holm over the two tests <= 0.10; both
chronological halves of the confirm years > 0; AND beyond its control:
- T1 control = the same 13:30 -> 14:30 window on business days 12-16 of the same months (same F, N);
  pass needs roll-minus-control difference > 0 with bootstrap p <= 0.10.
- T2 control = 14:30 day 11 -> 14:30 day 16 of the same month (same F, N).

Pays: mean x > cost. Cost per spread round trip on MCL: 2 legs x (2 x 0.50 commission + 1 tick 1.00) = 4.00
dollars (Lucid MCL 0.50 a side, memory reference 2026-12-06). Also printed at a 2-tick-per-leg cost (6.00).

## 4a. AMENDMENT before the look (2026-12-14 06:18 ET): the controls

The availability counts (no outcome numbers) showed the front contract expires around the 20th, so the month
has about 14-15 business days with both contracts: the day 11-16 window existed in only 21 of 124 confirm
months, and days 12-16 often run into expiry days (2020-04-20 settled at minus 37 dollars). Two other controls
were rejected because each leans toward a pass: the next spread out (the index's buying lifts the second
contract) and the days just after the roll (a rebound after the selling stops).

Replacement, for BOTH tests: control days = the month's NON-roll business days, 1-4 and 10 onward, excluding
the front contract's last 3 business days in the month.
- T1 control: the same 13:30 -> 14:30 window on those days (confirm: 796 usable days).
- T2 control: 5 x the mean one-day 14:30 -> 14:30 change over consecutive pairs of control days, at least 3
  pairs (confirm: 119 months).
Days 1-4 can carry trading ahead of the roll, which works AGAINST a pass; that is accepted. Everything else in
section 4 is unchanged.

## 5. Robustness printed beside (not counted)

- T1 with the exit at 14:27 (before the settlement window) and at 14:31 (after); the 14:30 print can be
  stale or thin.
- T1 per roll day 5..9 and per year; T2 per year.
- Front-only flat-price change over the same windows (the index is flat-price neutral; a front-only effect
  is a curiosity, not this test).
- BCOM window (business days 6-10, odd delivery months) described.
- Contango vs backwardation split (sign of S at day 4) described.

## 6. What each result does

- T1 passes and pays at the measured cost: lead card + forward paper log the same session; design note for a
  Sim1 MCL spread seat; the user's word before any order.
- T1 passes, under cost: parked as real but under cost; a resting-order version is the next step.
- T2 passes: personal bucket lead only (not the challenge); paper log.
- Neither: NOT CONFIRMED with an autopsy in the register; no rerun on other windows (that would be a new row).

## 7. Said before the look

Expected: the published multi-day effect has shrunk since 2010 and may now be inside cost; the one-hour
settlement window is the less studied one and the one the challenge can use. Either answer is useful: crude
is on the prop list and pays on unrelated days from the NQ seats if it is real.

## 8. Freeze record

Frozen 2026-12-14 06:19 ET. Script `scripts/gold_crude/crude_index_roll.py` (sha256 prefix c49abf53e9c974b1),
built by a Sonnet worker that ran only `selftest` and `counts` (availability, no outcomes); audited by Claude
(price-at-instant uses only finished bars, sign, F/N choice, judge, look-before-read, result saved before
judging; one gap found and amended in 4a). Self-test 18/18 after the amendment. Counts: confirm 124 months,
618 usable roll days, 4 roll days dropped for stale prices across all years, 0 months dropped.

## 9. RESULT (the one look: ledger look 1415, run 2026-12-14 06:20 ET, exit 0)

Counted, roll months 2015-01..2025-04 (124 months), dollars per MCL spread (sell front, buy second):

| Test | n | mean | one-sided p (Holm) | halves | vs control | after 4.00 cost |
|---|---|---|---|---|---|---|
| T1 13:30 -> 14:30 on roll days 5-9 | 618 days | +0.97 | 0.003 (0.006) | +0.61 / +1.32 | +0.75 (p 0.021) | -3.03 |
| T2 14:30 day 4 -> 14:30 day 9 | 122 months | +6.76 | 0.027 (0.028) | +7.84 / +5.69 | +7.23 (p 0.052) | +2.76 (at 6.00: +0.76) |

Controls: T1 non-roll days +0.22 (796 days); T2 control -0.17 (119 months).

**Reading: T1 PASSES, UNDER COST** (real, about a quarter of the cost of a market round trip; parked as real
but under cost). **T2 ALSO PASSES** (personal-bucket lead only; the prop account cannot hold it overnight).

Checked by a second method (cv-020): an independent recompute of T1 (merge on bar end times, its own contract
choice) gives the same 618 days, mean +0.968, halves +0.615 / +1.320.

Described (not counted): discovery 2009-14 T1 +2.22 (p 0.008), T2 +10.10 (p 0.093): the effect is about half
its 2009-14 size. T1 by roll day 5-9 (confirm): +1.15, +0.52, +0.70, +1.12, +1.35 (no single day carries it).
Exit at 14:27 +0.99, at 14:31 +0.91 (not a settlement-print artifact). Index-B window (days 6-10, odd
delivery) +0.74. T1 in contango +1.03, backwardation +0.93. T2 by year 2015-25: +14.3, +5.2, -2.5, +16.9,
+3.9, +22.4, +2.4, +16.8, +2.2, -7.7, -13.5 (the two latest years are negative: fading).

What it means for the challenge: nothing tradeable. A forced flow at a written clock is visible in crude,
in both halves and by a second method, but at the size of the hour it is a quarter of the cost of crossing two
legs. Paper log from 2027-01 (registered as `crude_index_roll_forward_20261214`).
