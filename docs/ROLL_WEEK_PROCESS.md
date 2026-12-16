# Roll-week process (NQ / ES quarterly roll)

Written 2026-12-14 after the December 2026 roll went wrong; revised the same day on the user's point that the switch should follow the volume. This is the standing checklist for every quarterly roll from March 2027 on.

## Why December 2026 went wrong when earlier rolls didn't

- **Earlier rolls (March, June, September 2026): no live orders.** Sim1 placed its first order on 2026-09-28. The Sierra chart was moved the weekend after roll Thursday, every time; the bar table switched contracts on 2026-03-15, 06-14 and 09-14. The bars sat on the old contract for two to four days after roll Thursday, but nothing traded off them, so nobody saw it.
- **December 2026 was the first roll with live orders.** The order side switches automatically. `resolveQuarterlyFrontMonthSymbol()` moves orders to the next contract 8 days before expiry, which is roll Thursday. The bar side needs a person to move the Sierra chart.
  - Thursday 12-10: Sim1 orders moved to March (MNQH7 / MESH7).
  - The bars stayed on December until Monday 12-14 07:42.
  - Fills on 12-10 and 12-11 were 255-293 points away from the levels and stops that the December bars priced.
- **Sierra wasn't recording March ahead of time.** The flag `sierra_add_nqh27_esh27_vxg27_20261201` asked for it on 12-01. `NQH27.scid` was last written 12-03 and only resumed on 12-14.
- **The mid-session chart move on Monday caused a second fault.** The contract calendar ranks contracts by the day's volume in our export files. So for the rest of the morning it kept picking December, whose file had stopped. Fixed 2026-12-14: for today only, a contract with no bar in 10 minutes ranks below one that is live (`reconcileContractCalendar()`).

## When the market actually rolls (measured 2026-12-14)

Sierra daily files (exchange volume and open interest per contract), 21 rolls: NQ 2024-12 to 2026-09, MNQ 2024, ES 2023-06 to 2025-09. The day the next contract first out-trades the old one: the **Monday of expiry week** (the Monday after roll Thursday) in 18, the Tuesday in 3, never earlier. New-contract share of the day's volume: roll Thursday NQ 3-8% / MNQ 2-6% / ES 9-24%; Friday 9-26% / 4-11% / 27-37%; Monday 45-60% / 48-62% / 50-57%; Tuesday 61-80%. Claim `roll_volume_crossover_monday_20261214`; script `scripts/roll/roll_volume_crossover.py` (re-measured nightly; the `rollReady` item warns if a roll ever crosses earlier than the switch day).

So the order switch moved from roll Thursday to the **Monday of expiry week, from the Sunday 18:00 ET open** (the CME session date). Until 2026-12-14 the code switched on roll Thursday, when the March micro had about 2% of the volume.

## Dates for the next rolls

Orders switch at the **Sunday 18:00 ET open after roll Thursday** (the start of Monday's CME session; code built 2026-12-14, LIVE since the 2026-12-14 09:12 ET restart). Move the charts over that weekend, any time before Sunday 18:00 ET.

| Roll | Roll Thursday (no change any more) | Charts move (weekend, before Sun 18:00 ET) | Orders switch (Sun 18:00 ET open) | Readiness checks start |
|---|---|---|---|---|
| H27 -> M27 | 2027-03-11 | 2027-03-13 / 03-14 | 2027-03-14 (session 03-15) | 2027-03-08 |
| M27 -> U27 | 2027-06-10 | 2027-06-12 / 06-13 | 2027-06-13 (session 06-14) | 2027-06-07 |
| U27 -> Z27 | 2027-09-09 | 2027-09-11 / 09-12 | 2027-09-12 (session 09-13) | 2027-09-06 |
| Z27 -> H28 | 2027-12-09 | 2027-12-11 / 12-12 | 2027-12-12 (session 12-13) | 2027-12-06 |

These dates come from the code: `nextOrderFlip()` in `server/services/feedContractHealth.js` and `resolveQuarterlyFrontMonthSymbol()` (expiry minus 4 days), tested in `scripts/test_feed_contract_health.mjs` and `scripts/test_contract_symbol.mjs`. Don't type them by hand somewhere else.

## Checklist

**The Monday a week before (the `rollReady` health item turns yellow on the phone's Health tab)**
1. The user opens charts for the NEXT contract in Sierra: NQ and ES, so their `.scid` files start recording. The item turns red (DOWN) from the Friday (2 days before the switch) if `NQ<next>.scid` or `ES<next>.scid` has not been written in 4 days. Also VX (monthly), CL and ZN if a paper log uses them (KNOWN_ISSUES #23).

**The weekend (Saturday, or Sunday before 18:00 ET)**
2. The user moves the chart that exports the NQ bars (`NQ<next>-BarData.txt`) and the ES chart to the next contract, and closes the old contract's charts (with both open, the bar database keeps serving whichever traded more that day, the old one on Sunday evening, and the entry block below holds every MNQ / MES entry until it serves the new one: that looks like an outage on the switch Monday until the old chart is closed). The seat tick readers (expiry week, noise band, opening-range break) are pinned to the order contract, so they need the new contract's `.scid` recording (step 1).

**Sunday evening / Monday before 09:30 ET**
3. `feedContract` reads OK for NQ and ES (the contract the bar database serves = the order contract). If it reads DOWN, the **entry block** (`GUARD_CONTRACT_MISMATCH`, built 2026-12-14) is already holding new MNQ / MES entries; nothing to halt by hand.
4. `price_bars_contract_calendar` shows the new contract for today and `price_bars_primary` has bars from the last couple of minutes.
5. **Levels.** Prior-day / prior-week / longer levels are built from old-contract bars. With the level back-adjust live (`scripts/compute_levels.js` shifts old-contract bars by the measured roll gap), check PD_CLOSE sits next to the new contract's price after the Monday 08:00 level run; the Sunday runs still see the old contract (the calendar has no Monday row yet), so the Globex session's levels are corrected only at 08:00.
6. If any Sim1 row traded on a mismatched basis, flag the day's rows as a roll-basis day (as 2026-12-10/11/14 were).

**After the roll**
7. For a week after the switch the old contract stays under reconciliation and in the MNQ position sample, so a position held over the weekend in it stays visible.
8. The research helper `scripts/lib/nqRollStitch.mjs` flags the stitch; backtests must not compute a move across it.

## What is automatic and what isn't

- **Automatic:** the order contract switch (Sunday 18:00 open); the entry block on a bars-vs-order contract mismatch; the `rollReady` countdown and `feedContract` alarm; the contract calendar's freshness rule for today; the nightly re-measure of where volume crossed; `forward_shadow.data_health()` for missing next contracts.
- **The user:** opening next-contract charts a week ahead; moving the bar chart and closing the old one over the weekend.
- **Open gaps:** level back-adjust (built, review fixes in progress 2026-12-14); `getNqRollWeekDates()` (the detectors' roll-week dates, KNOWN_ISSUES #25; next affected 2028-09); the order switch no longer uses it.

## Seen 2026-12-15: the gap reversal seat skips the first session on the new contract
On the first session after the chart roll, the reader writes FLAT with NO_PRIOR_SAME_CONTRACT: the prior close is on the old contract, so there is no same-contract gap. It sends no order and nothing gets stuck. This is a deliberate fail-closed, and it costs one possible trade a quarter. The next roll is March 2027; expect it again then.
