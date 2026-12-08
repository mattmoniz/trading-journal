# Row 389: a paper WATCH log of the delta tags on break and run's breaks

Registered 2026-12-08 07:18 ET, before the first session it counts (the cash session of 2026-12-08). Family / claim `rotation_delta_watch_20261208`. Script `scripts/edge_plan/rotation_delta_forward.py`. No order, no server change, no restart; Sim1 unchanged.

## 1. Why (the user, 2026-12-08)

After row 388 (the rotation's cumulative delta on short breaks: NOT SHOWN overall; two described cuts looked good): "Sound good wire it in where successful". Nothing in row 388 passed its test, so nothing is wired into orders. What is wired in is a tag on each break, so the user can see the reading live and it accrues forward days.

## 2. The tags (frozen)

- Events: break and run's own breaks (row 325's book), every completed cash session from 2026-12-08.
- Reading: `rotation_delta_breaks.flows`, imported unchanged (ask minus bid volume over their sum, signed with the trade).
- **Overnight-range SHORT breaks:** the rotation's delta (from the bar after the 240-minute high to the break bar).
- **LONG breaks (either range):** the trade date's delta so far.
- First-hour-range short breaks: not tagged (row 388: no difference).
- Thirds: each break is ranked against the 40 same-kind breaks before it (at least 20, else no tag): top third = flow WITH the break, bottom third = flow NOT with it. Row 388's own 2016-2025 cut-offs are not used: on July-December 2026 they tagged 3 of 44 overnight shorts as WITH, because delta shares are smaller on today's tape (readings only were checked, no results).

## 3. What it is, and what it is not

- A WATCH log, shown on request (`show`). Not evidence; it cannot change break and run's orders, size or roster.
- The dollars by tag are break and run's own paper results, which stay hidden until its one read (60 paper trades or 2027-01-18). Until then `show` prints each break's tag and the counts only.
- Power, said first: about 4 tagged overnight shorts and 8 tagged longs a month. Row 388's gap (about 90 dollars a trade on overnight shorts) against a spread of several hundred dollars a trade needs some hundreds of trades a side: years, not weeks. The forward log cannot confirm the lead; the 2011-2016 look (the user's go, one look) is the real check.

## 4. Next steps

- Six-week check 2027-01-19: counts, tag mix near a third each, anything broken; the user decides keep / stop.
- After break and run's read: dollars by tag shown as a description.
- Use as an order filter: only after its own registered test on years the trade was not found on.

## 5. Amendment 2026-12-08 07:30 (before any forward break was logged; the log held 0 breaks)

The user, after row 390's description of the long side: "Wire them in both direction". The tags now cover EVERY break, long and short, with four readings each, signed with the trade and ranked against the 40 same-side breaks before it:
- **flow:** the trade date's delta so far (replaces the long-only delta tag of section 2);
- **against yesterday's close:** how far the broken edge sits beyond yesterday's close in the trade's direction, / ADR;
- **prior day:** yesterday closed in the trade's direction or not;
- **range:** the broken range's width / ADR;
- overnight-range shorts keep the rotation's delta tag as well.
`against` = how many of the four sit on the side row 390 described as bad for longs (flow, place or width in the lowest third; prior day against).

Said first: row 390 described LONGS only. The mirror for shorts is untested (row 388 looked at delta alone on shorts), so a short's tags are a reading, not a finding. Everything in section 3 stands: no orders, not evidence, dollars by tag hidden until break and run's read.
