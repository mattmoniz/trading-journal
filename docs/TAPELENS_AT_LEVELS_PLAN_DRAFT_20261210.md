# DRAFT plan: the tape read at marketwide levels, as a way to take the app's own level fades (2026-12-10)

Status: DRAFT, not frozen, nothing run. **OVERLAP FOUND 2026-12-10 19:10: register row 255 (2026-12-03, look 800, 104 validated .depth days) already tested 'level defenders stacked vs pulled' (T4: -0.008 ADR20, a POWERED null) and 'breakout holding vs pulled' (T3: +0.004). This plan differs only by using the app's own fades and a looser read; do not run it without a reason row 255 could not see.** Was: Waiting on the user's word (they are looking at the TapeLens chart page first).
Asked by the user 2026-12-10: "It might just be a better way to execute near known levels because those are the areas that are recognized marketwide", then "you're being too strict with your implementation".

## Why it could work (who is forced to trade, and when)
Resting limit orders sit at levels everyone watches, and stop orders sit just past them.
- If the defenders' resting size gets pulled as price arrives, nobody is holding the level and the stops behind it are exposed, so a fade there should fail more often.
- If the defenders keep refilling while the other side's aggression goes nowhere, someone with size is holding the level, and the fade should do better.

## What changes from row 439 (looser, as the user asked)
- The trade keeps its own reason: the app's fade at the level, with the fade's own entry, stop and exit (its logged result). No stop of mine 1 tick past a bar.
- The tape is only a lean, read with simple signs and middle-of-the-pack splits. No 80th/70th-percentile gates.
- It is judged on the WATCH bar first (a lean worth a free paper log). The strict bar applies only before any money.

## Trades
- The app's fade fires (`setup_type ~ '_FADE_(LONG|SHORT)'`, REAL_TRADE_FILTER, cluster primary, the 16:00-18:00 rows excluded), 2026-07-10..2026-12-09 (the days with a recorded NQ book).
- Levels fixed now, before any tape result is seen. The list is the marketwide levels, NOT the best rows of look 1187:
  - Prior day: high, low, close, value area high and low, and POC.
  - Overnight: high and low.
  - Today: IB high and low, RTH VWAP, overnight (Globex) VWAP, daily open.
  - Week: weekly open, and prior week high, low, value area high and low, and POC.
- RTH and Globex are read separately (hr-002; Globex is assumed different, hr-039).

## The read at the level (only bars that closed before the fire, cv-118)
Taken over the last 3 closed 500-volume bars before the fire. The defending side is the bids for a long fade and the offers for a short fade.
1. Defenders' book: did their resting size on 10 levels rise or hold, or did it fall (pulled share above or below the day's middle)?
2. Push vs progress: was the attacking side's net aggression heavy while price barely moved toward the level (a lean toward absorbed), or did price move easily?

Groups:
- HELD: book held or rose, and the push did not get through.
- PULLED: book fell, and price moved in easily.
- MIXED: everything else.

## What is reported
- Main: the logged result per trade, HELD vs PULLED, and "skip PULLED" vs "take all". Near-duplicate fires are counted once, and the range comes from resampling whole days.
- Nearby settings, all reported: windows of 2, 3 and 5 bars. A lean must keep its sign across them (a plateau, not one lucky setting).
- WATCH bar: HELD minus PULLED has the right sign at about t 2, with the plateau. That earns a paper log on new days at half the size seen. It is called a lean, never an edge.
- MONEY bar: forward days only, before any Sim1 order.

## Honest limits
- Only about 107 days have a recorded book, and the fades' overall results on these days were already seen (look 1187, by level). What is new is the split by the tape read.
- Power is computed from the group counts (no results) before the run. If it can only see gaps above about $8 a trade, the user is told that first.
- Look ledger first, register row, and claim at the start (co-023) once the user says go.
