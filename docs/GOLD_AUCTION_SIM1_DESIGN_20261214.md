# Gold's last five minutes before the London morning auction on Sim1: design (register rows 514 / 536)

Written 2026-12-14 11:28 ET. The user, 2026-12-14: "Of course wire it in. There is alot more money going into gold the past few years", answering: "May I build the gold seat and turn it on for real Sim1 orders? It would short 1 MGC at 05:25 New York, buy back at 05:30, with a hard stop. It goes live only after tests, a review and a flat restart." Sim1 only, never the prop account.

## The rule (frozen in rows 514 / 536; nothing re-tuned)
- Every gold session: SHORT 1 MGC at 10:25:00 London, buy back at 10:30 London. That is 05:25 New York for most of the year, 06:25 or 04:25 in the few weeks when US and UK clocks change on different dates.
- The London clock is the rule. All times are computed in Europe/London, never as a fixed New York time.
- No price condition: the trade fires on every session that has a fresh gold price.

## Why it is wired
Row 536, the held-back look:
- HELD UP: +0.0119 of ADR20 (t 8.1, n 403), positive in every quarter.
- About +$6.30 per MGC a day after the measured spread.
- The tick files agree: +$8.46 executable per MGC before fees.

## Parts (the gap seat's shape: a reader plus a service on `strategyOrderCore.js`; the gold seat's MGC order path)
1. **Reader `scripts/gold_crude/gold_auction_live.py`:**
   - **prep:** ADR20 = `gold_clock_times.adr20` (the research's own function, hr-022) on the forward gold bar store; stop points; order contract.
   - **fire:** at 10:24:50 London it checks a fresh GC price (`gold_month_live.ref`, at most 20 s old) and writes ONE event row (`gold_auction_events`, append-only, hr-068): FIRE / STALE / NO_SESSION / ERROR.
   - Fail closed: any doubt is a non-FIRE row, never a trade.
2. **Service `server/services/goldAuctionOrders.js`:**
   - Turns a FIRE event into one active_setups row `GOLD_AUCTION_SHORT`: fired_at = 10:25:00 London, expires_at = 10:29:55 London (flat before the auction opens).
   - Every skip writes a SHADOW twin (cv-125 / cv-127).
3. **Orders:** no new submission code (cv-078). It uses the MGC market entry exactly as `GOLD_MONTH_` does: the order sweep, protection.js stop from the fill, the clock exit through `sweepExits()`.
4. **Entry age cap 30 s**, the same mechanism as the gap seat. The edge is the five minutes, so a late fill is not taken.
5. **Hard stop 0.10 x ADR20 from the fill** (about 9-11 points, about $100 on 1 MGC; inside the Sim1 prop-mirror $200 limit).
   - Derived from the held-back months: the move against a short inside 10:25-10:30 reached 0.10 ADR20 on 0.5% of 403 days (99th percentile 0.089, the worst 0.128).
   - So it is tail protection that does not cut the normal trade.
   - Recalibrated from the forward paper log at its read (hr-003).
6. **Busy family:** MGC. The gold month seat trades 08:20-13:30 New York, so the two never overlap. The service still checks `isBusyAcrossFamilies` for the MGC root.

## Judged record
- The forward paper log (row 514's read: 250 trades or 2027-12-17) stays the research record.
- Sim1 fills show whether a market order at 10:25:00 gets the price the test assumed. The micro's own book at that hour is unmeasured.

## Steps
1. Build (worker, Sonnet medium).
2. Review-only pass (hr-031).
3. Order-path harness run ALONE.
4. Load at a flat restart (exactly one server process).
5. The first live fire is checked the same morning.

## Considered and not taken (2026-12-14 11:38 ET): an earlier 10:20 entry
The held-back look's described 10-minute version paid more (+0.0158 vs +0.0119 ADR20). But the extra step, 10:20 -> 10:25, was +0.0012 in 2011-18 (price ROSE, t 1.6) and +0.0003 in 2019-25 (row 497 / 513 profiles). It shows up in the held-back months only. Its effect lives in the last five minutes, so the seat keeps the 10:25 entry.

## Added 2026-12-14 11:43 ET: skip London holidays
The LBMA auction runs on London business days only. On weekdays when London was closed (2011-25, n 79), the five-minute step was +0.0008 ADR20 (t 0.2), against +0.0046 (t 8.4) on auction days. This is a natural placebo that backs the mechanism. The reader skips any trade date that is not an `exchange_calendars` XLON session (reason LONDON_HOLIDAY), and fails closed if the calendar is missing. That is about 8 days a year. Sent to the build worker at 11:43.

## What it adds to the book, and the catch (2026-12-14 11:44 ET, look 1455, described, script `scripts/gold_crude/gold_seat_book_addition.py`)
- Over 2016-25 the step averages 0.0034 ADR20. At today's gold range (ADR20 113) that is about $3.80 a micro gross, **under the $5.30 measured cost of a market order**. At that size, adding gold LOWERS the pass odds: trend + close rule is 53.9 / 36.1 pass / fail; with 1 MGC 52.8 / 36.7; with 10 MGC 37.5 / 61.7.
- At 2.6 times that size (still under the held-back months' 0.0119): 3 MGC 63.7 / 28.5, 5 MGC 65.5 / 29.9, 10 MGC 61.2 / 38.3. That is the biggest single lift found. Correlation with the trend seat is −0.03.
- So the seat is a bet that gold stays in its 2025-26 regime ("more money in gold", the user). The Sim1 forward log answers it. Two things would loosen the catch: a cheaper entry (a resting order; row 497 said only a resting order pays the long-run size), and judging the forward months as they come in. Prop size stays the user's call.

## Decided after review (2026-12-14 12:32 ET)
Build: Sonnet worker. Review-only pass: a second Sonnet agent. Its clock check found zero differences between the Intl and zoneinfo conversions over 2026-2028, including 70 mismatch-week days.
- **Fixed:**
  - (1) A 05:25 ET row is `is_rth=false`, so the sweep routes it to `DTC_GLOBEX_TRADE_ACCOUNT`. The ladder now writes a `SKIPPED_ACCOUNT` twin when that is unset or differs from `DTC_TRADE_ACCOUNT` (today both are DTC-Live-Simulator). Harness case added.
  - (3) The health card now WARNs on a STALE / ERROR day and on no event after 10:26 London on a weekday. It used to show green.
  - (4) A stop-multiplier drift writes a `SKIPPED_STOP_MULT` twin. It and bad geometry raise a non-pausing `AUCTION_GEOMETRY` alarm. Harness case added.
  - (5) Comment added: an old FIRE gets no twin by design.
- **Open on the user:** (2) the first MGC order ever on this venue (exchange COMEX, 2-digit year MGCG27) is untested. A rejection is safe and recorded as a SIERRA_ENTRY_SKIP. A resting-then-cancel round trip like the 2026-10-07 MNQ one would settle it, on the user's go.
- **Not changed (nit):** the gold month seat's busy check lets a same-direction auction row through. The windows never overlap, the file is Gemini's live change, and the harness asserts that behaviour.
- **Blocker found while building:** the gold and crude data in the SierraChart-DTC instance (the live profile, port 11199) arrive about 10 minutes late (decision `sierra_comex_nymex_feed_delayed_20261214`, HIGH). The reader's 20 s limit makes every day STALE. That fails closed, and the card now shows it.
- Tests: harness 148 / 0 run alone; reader 28 / 28; unit 17 / 17; eslint clean. Table created; schema regenerated.

## Temporary: firing on the delayed feed (2026-12-14 13:02 ET, the user: "Can you still fire it in Sim as if it were real? Temporarily")
- The reader accepts a GC price up to 900 s old (hard ceiling in code) while `scratch/gold_crude/live_auction/DELAYED_FEED_OK.json` exists and the trade date is on or before its `until` (2026-12-31). Every such FIRE carries reason `DELAYED_FEED` on its `gold_auction_events` row (join `setup_id`), so those days are never mixed with real-time fires. A fresh price fires with no tag. Delete the file to go back to 20 s. Reader selftest 30 / 30 (override, ceiling, expiry, missing file).
- The trade is on the clock and the stop is measured from the fill, so a 10-minute-old price only moves the row's reference price.
- **Open question the first fills answer:** does the Trading Evaluator simulator fill MGC on the same delayed data? If yes, the Sim trade captures about 05:15-05:20 New York, not 05:25-05:30, and its P&L does not measure the rule. Check: the entry / exit fill prices against the GC tape at 10:25:00 / 10:29:55 London and at 10 minutes earlier. The first order is also the first MGC symbol test on this venue (a rejection is logged as a SIERRA_ENTRY_SKIP and harmless).

## Size and feed (decided 2026-12-14 14:17 ET; the user deferred to Claude, and real-time COMEX will come through the prop firm)
- **Sim1: 1 MGC.** Sim1 runs on the delayed feed under the DELAYED_FEED override, and its fills may follow the late data. Sim P&L sizes nothing until the first fills are checked against the tape (section "Temporary").
- **Prop account: 3 MGC** once the account has real-time COMEX. 3 is the race's safe end of the good range (3 MGC 63.7 / 28.5; 5 MGC 65.5 / 29.9 but more swing; 10 worse). Its correlation with the trend seat is -0.03.
- The catch stays: 3 MGC pays only if gold stays in its 2025-26 regime. At the long-run size the trade is under cost.
- Cut back to 1 MGC (or off) if the first 20 real-time prop fires average under the $5.30 cost a micro.
- Gold PM auction: no held-back look (16 in 100 power at its recent size, about $2 a micro at best); parked.

## Temporary: first live fire, Tue 2026-12-15 (checked 05:42 ET)
- FIRED: reason DELAYED_FEED (GC tick 629 s old, passed by the override file). SHORT 1 MGCG27; setup 220968, LINKED.
- FILLED: entry 05:25:01 at 3727.9 (broker info: bid 3727.9, ask 3728.2). The protective stop S220968 BUY 3739.5 was accepted at 05:25:02 and working.
- Real-time vs delayed (GCG27 .scid, read after the fact): 05:25:00 last 3727.7, while 05:15:00 last 3725.2. **The Trading Evaluator simulator fills on REAL-TIME prices.** The Sim P&L does measure the rule, even though our own chart and reader run on the ~10-minute-delayed feed.
- EXIT FAILED: at 05:29:56 the clock exit cancelled the stop, and the MARKET BUY exit (id 3845) was REJECTED with "Trade Order Error - Order is not allowed based on the symbol. Contact Sierra Chart support". Every later EXIT/STOP repair BUY was rejected the same way (124 rejects by 05:41).
- Result: an OPEN, UNPROTECTED SHORT 1 MGCG27 at 3727.9 since 05:30. Broker open P&L was +$36 at 05:41. The user was alerted by push at about 05:41 to flatten it by hand.
- The rule's own result had the exit worked: the tape at 05:29:55 was 3723.1, so +4.8 pts = +$48 before costs.
- Root cause NOT known (hr-027, no guessing). The same symbol and fields were accepted for the SELL entry and the 05:25 BUY stop, and refused from 05:29:59 on.
- Next step: no new MGC orders until the user flattens and the reject is explained (Sierra docs / support). Then decide whether this seat stays on.
- 06:13 ET recheck: STILL OPEN (broker -1 MGCG27 at 3727.9, open P&L about +$50, no working orders). The reject loop is still running: since 05:43, 161 EXIT + 169 STOP rejected. The user was pushed a second time.
- 07:58 ET: still open (about -$12). Likely cause, from Sierra's support board, not yet confirmed: the Trading Evaluator (real-time) service refuses symbols whose exchange's real-time data fee is not active on the account, which matches our ~10-min-delayed COMEX feed. Sierra's suggested fixes are to activate that exchange's real-time data, or to use 'Trading Evaluator - Delayed'. Sources: https://www.sierrachart.com/SupportBoard.php?ThreadID=99815 and https://www.sierrachart.com/SupportBoard.php?ThreadID=96731
- A second stuck short is already prevented: tomorrow's 05:25 fire SKIPS (SKIPPED_BUSY) while any MGC position is open (goldAuctionOrders.js busyBroker).
- The crude MCL seat (NYMEX, same fee question) must NOT load at today's restart until this is settled.
- 08:05 ET: the user's own Flatten in Sierra was REFUSED the same way (chart shows -1 @ 3727.9 on DTC-Live-Simulator, title 'Delayed', DD 00:10:09). So no client, app or hand, can close it. Next step: Sierra support closes the position or explains it; the alternative is the user activating COMEX real-time data. Today's flat restart (crude seat + AI-reports pause) is ON HOLD while this simulated position is open, and the crude seat does not load until the fee question is answered for NYMEX.

## 2026-12-15 08:58 ET: PAPER by the user's word
The user: 'leave delayed feed setups on paper'. Code default off (env switch default 'false'); the reader and paper log keep running. Back on only with real-time exchange data (prop feed or Sierra exchange fee), then a live round-trip rehearsal (cv-115 addendum).
