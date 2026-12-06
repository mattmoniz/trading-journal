# Three more trades from the break family: plan written before any result (register row 346)

Written 2026-12-06, after 10:59 ET. Family `break_more_trades_20261206`. Script `scripts/edge_plan/break_more_trades.py`.

User, 2026-12-06, after I offered to "hunt for a third whole trade of the same kind as the two that held (going with a day once it
is moving), not another filter": "Yes on 1 and please hunt for another trade".

## 1. Question

The break trade (row 325: go with the first cash-hours break of the overnight range or of the first hour, target one range distance
beyond the entry, stop a quarter of it, out at the 15:59 close) held on 2010-2016, years it was not chosen on. It takes one trade a
range a session. Eighty ways of sorting its trades did not pass (rows 327 to 335, 345): the base trade carries the money.

Are there MORE whole trades of the same kind, with the same frozen shape, that the one-trade rule leaves out?

## 2. The three candidates, and why these

Checked first against the register (rows 56, 259, 263, 299, 300, 307, 308, 310, 317, 318, 321, 322, 323): the move-from-the-open band
(row 56), the afternoon ride of a strong open (300), the last half hour (259 / 263), the strong-open recipe at other clocks (307), every
library trigger and plain level (308 / 310 / 317 / 318) and fresh overnight ranges (323) are done. Row 308 closed "no further level
cells on this history", so yesterday's high / low is not used here. Not tested anywhere: a second trade on the same range, and a cash
range later than the first hour.

1. **RE, the second try.** The first break trade of a range was stopped (71% are). The next time price breaks the SAME edge that day
   (a bar trades a tick beyond the edge while the prior bar closed inside the range), go with it again. Once a range a session: no
   third try. Idea: the day's real move through that edge can come after a first failed poke, and the one-trade rule misses it.
2. **OPP, the other side.** After the first break of a range, the first break of the OPPOSITE edge later that session, taken with
   that break. Once a range a session. Idea: a failed break one way followed by a full trip through the range is a day that has
   picked its direction.
3. **MID, the afternoon break.** A third range, built the way the first hour's is: the high and low of 11:30 to 13:29 (all 120 bars
   present), watched from 13:30; the first break of it, taken with the break. Idea: the two proven trades are morning trades; the
   afternoon has no trade of this kind. One window, the customary midday lull; no other window is read.

Everything else is row 325's own, through its own functions (hr-022): a break = `range_traverse.first_cross` semantics (prior close
inside, a tick beyond the edge; one bar through both edges is not used); no first break from 15:00 on; entry at the open of the next
bar; D = the distance from the entry back to the far edge; target D beyond the entry, stop 0.25 x D, on the tick grid, stop first when
both are inside one bar; out at the 15:59 close (`globex_break_run.trades`). Sessions as in `range_traverse.events` (complete, one
contract, not a thin-front day, ADR20 known, range at least 1 point).

## 3. Data

Stitched 1-minute bars 2016-09-09..2025-05-16 only (`opening_half_hour_vault.frame(root, 'calib')`, which refuses the held-back year).
NQ is the counted market; ES is a gate (same sign); RTY is reported. 2010-2016, the held-back year and the months after it are not
loaded.

## 4. Outcome

Row 325's measure: a trade's points with the trade over that day's ADR20, minus a 1-point round-trip cost charged at today's range
(`globex_break_run.net`), shown as dollars on one MNQ at ADR20 910.4.

## 5. Tests (one EXPLORE look, ledger tests = 3)

Three counted tests, one for each candidate, on NQ: the mean a trade is above zero, one-sided, by the house p (`p_one`: the larger of
the day-block and the month-block bootstrap). Holm across the three.

- **PASS:** Holm p < 0.05, dollars above zero, both halves of the window above zero, 2023-01..2025-05 above zero, ES above zero.
- **LEAN:** raw p < 0.05, dollars above zero and both halves above zero, but not a pass.
- **NOT SHOWN:** anything else.

Reported, not gating: RE and OPP by range (overnight / first hour); the share of targets, stops and time exits; long and short; the
twin (the opposite side with the same shape pointed the other way; with it, the average of the two sides is the coin-flip direction
check of cv-029 and should sit near minus the cost); a 1-tick-worse fill; without the best 20 trades; the best 5 trades' share; by
year; worst trade; RTY; the entry clock; how the new trades overlap the base trade's days (correlation of day totals, and how many
second tries enter within 5 minutes of the other range's first break); trades and dollars a year on one MNQ.

## 6. Power and odds, said before the read

The base trade on NQ has about 4,060 trades with a per-trade spread near $470, and averaged about +$25 a trade on this window. Rough
counts before the counts-only step: RE about 1,400, OPP about 1,000, MID about 1,300 on NQ, so a standard error near $12 to $15 (MID
less: a midday range is narrower). With Holm over three, a candidate as good as the base trade is found about half the time, and one
half as good is mostly missed. The real counts and the power go into section 8 before the look.

My odds: RE passes about 1 in 4 (same mechanism, but days where the first try failed lean toward choppy days); OPP about 1 in 5; MID
about 1 in 6 (afternoon continuation has failed here three times: rows 259, 263, 300). At least one outright pass: about 1 in 5. A
lean and no pass: about 1 in 5. Nothing: about 3 in 5.

This window is where the base trade was chosen, and the new trades share its days. A pass here is a lead that met its bar, not a
confirmed trade.

## 7. What each outcome means (next-step tree)

- **PASS (any candidate):** put to the user: ONE look at 2010-2016 for the passing candidate(s) with this exact rule (their explicit
  go; power stated first). Held there -> a Sim1 roster seat is proposed under rule (a) of the roster design. No Sim1 change before that.
- **LEAN:** recorded with its size. The candidate is added to the break trade's paper log as a tagged, hidden row only on the user's
  go; otherwise parked with its numbers.
- **NOT SHOWN:** parked (co-025), not retired. No third try, no other midday window, no other re-arm rule on these years. The autopsy
  says which bar failed and by how much.

## 8. Amendment log

- 2026-12-06, after 10:59 ET, counts-only step (`probe`; no candidate trade walked, no result read). Self-test 16 of 16 on made-up bars
  (the three event rules on a hand-built session, and a driftless tick walk on which the base trade and all three candidates earn
  nothing, t between -1.3 and +0.3). The range builder at 09:30-10:29 reproduces row 322's 2,032 first-hour rows exactly. NQ counts:
  base trades 4,063, of which 2,860 stopped. RE 1,885 on 1,409 days (overnight range 982, first hour 903; to 2022 1,334, 2023-25 551;
  40% before 11:00, 40% 11:00-12:59, 21% after). OPP 870 on 752 days (501 / 369; to 2022 615, 2023-25 255). MID 1,670 (to 2022 1,188,
  2023-25 482; median range 0.31 of ADR20, so a stop near $140 at today's range). ES 1,957 / 880 / 1,694; RTY 1,572 / 757 / 1,309.
  A first cross of the midday range that is a re-entry (possible only with an off-grid close) is not used, as in row 322.
- Power on the real counts (per-trade spread scaled from the base trade's $470 by the stop size): standard error near $11 to $12 for RE,
  $16 for OPP, $8 for MID. With Holm over three, the smallest p must be under 0.0167: RE needs about +$25 a trade, OPP +$34, MID +$17.
  Found 4 times in 5 only at about +$35 / +$47 / +$24. Odds unchanged.
