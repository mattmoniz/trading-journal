# Gold's last five minutes before the London auction, entered with a resting order (register row 516)

Status: FROZEN 2026-12-14 06:41 ET, before any fill was simulated (section 8).
Family: `gold_auction_limit_entry_20261214`. Script: `scripts/gold_crude/gold_auction_limit_entry.py` (to be built).

## 1. Why

Row 514's lead: gold fell 0.44-0.46% of its 20-day range in the five minutes ending at the 10:30 London
auction, in two periods with no day in common (looks 1380, 1414). At today's range that is about 4.8 dollars a
micro against about 5.60 for a market round trip (3-tick spread). Row 497 noted it could pay only with a
resting order. This row asks the execution question on tick data: if the short is entered by a SELL LIMIT
resting at the ask at 10:25 London (earning the spread instead of paying it), what does it make once the
fills that only happen when price is rising against it (adverse selection) are counted?

This is an execution study on years already read (2019-01-01..2025-05-16, row 513's confirm years); it
does not re-prove the step. It decides whether row 514 is worth a seat if the held-back months (on the user,
decision `gold_auction_last5_held_back_go_20261214`) hold.

## 2. Data

Gold tick files (Sierra, `GC<m><yy>.scid`; trade records o == 0, h = ask, l = bid, c = trade), read only in
the window 10:24:00-10:31:00 London per day by binary search (reuse `scripts/gold_crude/gold_auction_forward.py`
helpers). Contract per day = `contract_at()` on the study bar store (the newest bar of that day that started
before 10:25 London). Days = the gold sessions 2019-01-01..2025-05-16 that row 513 used. ADR20 from the same
`gold_clock_times.py` function.

## 3. Arms (one GC-equivalent position; money per MGC = points x 10)

- **M (market, the baseline):** sell at the bid of the last trade record at or before 10:25:00; buy back at the
  ask of the last record at or before 10:30:00.
- **L (resting sell limit at the ask):** limit = the ask at 10:25:00. FILLED only if a trade prints ABOVE the
  limit (strictly through it, so queue position does not matter) at or before 10:28:00; fill price = the limit.
  Exit: buy at the ask at 10:30:00. No fill = no trade.
- **L-control:** the same L arm at a control clock with no written event: 12:25 -> 12:30 London (row 497's
  control clock family), same days.

Commission: 0.80 a side on MGC (Lucid) = 1.60 a round trip, charged on L and M; M also pays its spread through
the prices used. Fill model note: trade-through on GC is a conservative fill on GC's own book; MGC's book is
thinner, so the fill rate on MGC is NOT known from this and is stated as such.

## 4. Reading rule (decided now)

Per-fill dollars x_L (points x 10 - 1.60). Bar for "the resting order makes the lead tradeable":
- mean x_L > 0 with one-sided stationary-bootstrap p <= 0.10 (scripts/quant/validate.py), AND
- mean x_L beats the L-control's mean x per fill (difference > 0, bootstrap p <= 0.10), so the result is the
  auction step and not just the spread captured on any rising tick, AND
- both chronological halves of the years > 0, AND
- fill rate >= 20% of days (fewer fills cannot move the challenge).

Printed beside (not counted): M's mean (should reproduce row 514's loss after cost), fill rate by year, x_L
by ADR20 third, the money per DAY (fills x mean / days), a version filled on touch (trade AT the limit:
optimistic), and a version with the limit one tick above the ask.

## 5. What each result does

- Meets the bar: row 514's design note gains a resting-order entry; the held-back look (the user's go) is then
  worth spending; still no orders without the user's word.
- Fails: row 514 stays a paper lead only; the resting-order lever is recorded as tried.

## 6. Said before the look

Expected: the fill rate will be low and filled days skewed toward days the price rose into 10:25 (adverse
selection), which may cancel the spread saved. Either way it settles whether row 514 can ever be a seat.

## 8. Freeze record

Frozen 2026-12-14 06:41 ET. Script `scripts/gold_crude/gold_auction_limit_entry.py` (sha256 prefix 3a0748d72e3cff5c), built by a Sonnet worker
that ran only `selftest` (19/19) and `counts` (availability: 1,645 days, valid quotes at both instants on 1,640 auction / 1,638
control days); audited by Claude (fill only on a trade strictly through the limit in (10:25:00, 10:28:00], prices on the tick
grid, quotes from the last trade record at or before the instant and at most 60 s old, look logged before any read, result
saved before judging, day set = row 513's). The 'beyond control' test is the unpaired difference of per-fill means (two
stationary bootstraps), as section 4 is worded; the day-paired difference is printed beside it, not counted.

## 9. RESULT (the one look: ledger look 1416, run 2026-12-14 06:42 ET, exit 0)

**FAILS.** Per MGC, after 1.60 commission, 2019-01-02..2025-05-16 (1,640 usable days):

| Arm | fills / days | per fill | notes |
|---|---|---|---|
| L: sell limit at the 10:25 ask (counted) | 1,258 (77%) | **-1.83** | p 1.0; halves -0.81 / -2.83; CI90 [-2.28, -1.37] |
| M: market sell at the bid | 1,640 | -1.50 | the baseline: about +0.10 before commission |
| L-control at 12:25 London | 1,286 (79%) | -3.26 | |
| L on touch (optimistic) | 1,492 (91%) | -0.93 | |
| L one tick above the ask | 1,006 (61%) | -1.92 | |

Beyond control: +1.43 (p 0.0005; paired on 997 days both filled +1.59): the auction step is real at the tick
level too. But the resting order is WORSE than the market order: it fills on 77% of days, mostly the ones
where price keeps rising (adverse selection), and that costs more than the spread it saves. By range third
(per fill): low -2.53, mid -1.31, high -1.71: no range where it pays. Per day -1.40.

Consistency: M's gross (+0.10 a trade before commission) matches row 514's step (about 0.0044 of a 2019-25
ADR20 of roughly 25 points = 0.11 points = 1.10 dollars mid-to-mid, less about one tick of spread paid).

What it means: row 514 cannot be made a seat by entering with a resting order. It stays a paper lead; only a
much larger range (the step scales with it, the costs do not) could make it pay, and the paper log at today's
range (about 110 points, 4x the 2019-25 level) is the place that is measured. The resting-order lever is
recorded as tried.
