# Footprint: does an unfinished auction get revisited? (register row 435)

**FROZEN 2026-12-10 04:51 ET, before any code exists and before any outcome is read.** Family / claim `footprint_unfinished_auction_20261210`. Script (to be built): `scripts/edge_plan/footprint_unfinished.py`.

## Where this comes from

The user (2026-12-09 night) asked about footprint charts: "I dont have footprint its too scarey but i hear its useful". They have no settings of their own, so this tests the best-known footprint reading built from our own tick data, on the chart they already use (500-volume bars).

## The reading and its claimed mechanism

A footprint shows, at each price inside a bar, how much traded at the bid and how much at the ask. Sierra Chart's Numbers Bars study highlights "a nonzero Bid Volume and Ask Volume at the High or Low" of a bar (setting "Highlight Nonzero Bid&Ask Volume at High/Low", threshold 0). Footprint traders call that an **unfinished auction**.

- **Unfinished high:** at the bar's highest price, both bid volume > 0 and ask volume > 0. Claim: the auction did not run out of buyers there, so price tends to come back to that high and trade through it.
- **Finished high:** at the bar's highest price one side is zero. Claim: the move exhausted; no pull back to it.
- Lows are the mirror image.

## Data and bars

- NQ, the explore window 2016-10-03..2020-12-31 only (the tick-era build window of rows 427 / 428 / 430). Nothing after 2020-12-31 is read.
- 500-volume bars from ticks, the same bars row 430 uses (`squeeze_flip_cvd.load_500v` / `next_move_seq.bars_500v`), with each tick's side from the tick store.
- Sessions separately (hr-002): RTH = bar ends 09:35..15:45 ET, Globex = 18:05..09:25 ET. Signals at or after 15:45 ET are not taken; every trade is flat by 16:58 ET.

## The event (known at the close of bar t+1, no lookahead)

A **swing high**: bar t's high is strictly above the highs of the 20 bars before it (same session, at least 20 earlier bars), and bar t+1's high is strictly below bar t's high. The swing is labelled from bar t's own ticks only: UNFINISHED if bid volume > 0 and ask volume > 0 at bar t's highest price, else FINISHED. Swing lows mirror it.

## The measurement (same geometry for both arms, so 50% is the fair baseline for each)

At the close of bar t+1, let d = (bar t's high + 1 tick) minus that close, the distance needed to trade through the high. Events with d under 8 ticks (2.0 NQ points) are dropped: finer than that is inside the bid-ask bounce and the $4 cost (hr-044). Paper trade toward the extreme, entered 2 seconds after bar t+1 closes at the next tick: **target** = bar t's high + 1 tick, **stop** = the same distance d the other way, **time exit** = after 20 more 500-volume bars or 16:58 ET. Walked on ticks; a stop that is already through fills at the market (cv-030). One position at a time per arm.

- **Revisit rate** = share of trades that hit the target before the stop (time exits count as not hit, and are also reported separately).
- **Counted tests (2):** `U_RTH` and `U_GLOBEX`: revisit rate of UNFINISHED minus FINISHED, one-sided (unfinished higher), day-block bootstrap (`validate.py` kit, days resampled once per draw for both arms), Holm over the 2 tests at 0.10. Both halves of the window must have the same sign.
- Because unfinished and finished swings may differ in d, the difference is also reported inside d terciles (cut on the pooled events of the session) and as the d-matched difference (finished arm reweighted to the unfinished arm's tercile mix). The counted p is the LARGER of the plain and the d-matched p (lesson of row 428: a geometry gap must not pass as a finding).
- **Reported, not counted:** net dollars a trade at 1 MNQ ($2 a point, $4 a round trip, $7 stress) for each arm; highs and lows separately; time-exit share; a threshold variant (both sides at least 5 contracts); by year.

## Verdict (written now)

- **MECHANISM SHOWN:** a counted test passes Holm at 0.10 with both halves positive.
- **TRADEABLE LEAD:** mechanism shown AND the unfinished arm's net after $4 is above zero with uncorrected p < 0.10. Earns one look on 2021-01..2025-05-16 with the user's go, then a paper log.
- **NOT SHOWN:** otherwise. State which part failed: no revisit gap, or a gap too small to pay $4.

## Power (stated before the look)

The outcome-free `dry` stage prints, per session, the number of UNFINISHED and FINISHED events and trading days, and the smallest revisit-rate gap detectable at 80% power (one-sided 0.05, binomial standard error inflated by the day-cluster design effect measured on the event counts). A session whose detectable gap is above 5 percentage points is labelled UNDERPOWERED in the result and a null there is not read as evidence against the idea. A gap of 5 points at d near 5 NQ points is worth about $1 a trade before costs, so even a real mechanism of that size would not pay $4 on its own: the honest prior is that this is more likely useful as context than as a stand-alone trade.

## Next steps (co-022)

- Mechanism shown and tradeable: one 2021-2025 look (user's go), then a paper entry in the tracking tournament.
- Mechanism shown, not tradeable: test it as a filter on the break trade and strong open (new prereg), since those already pay.
- Not shown, powered: parked under co-025 (null 1); the stacked-imbalance and absorption footprint readings are separate ideas, not tested here.
- Not shown, underpowered: say so; no verdict on the idea.

## Known limits

- The tick store's side flag is the exchange aggressor side as Sierra records it; a trade with no side is counted on neither side and its share is printed by `dry`.
- 500-volume bars are small, so many highs carry only a few contracts at the top price; the share of UNFINISHED swings is printed by `dry` before any outcome is read. If one arm is under 10% of events in a session, that session is labelled UNDERPOWERED.

## Addendum 1 (frozen 2026-12-10 06:56 ET, after the outcome-free dry run, before the look): the builder's calls, accepted as built

Built by Gemini (J282) as `scripts/edge_plan/footprint_unfinished.py`; audited by Claude (selftest 15/15 rerun; bid / ask extraction at the extremes, the swing rule, the tick walk and the one-position sequencing read line by line). No outcome was read.

- **Dry counts:** RTH 46,965 events kept (17.3% dropped by the 8-tick floor), UNFINISHED 8,026 (17.1%); Globex 13,243 kept, UNFINISHED 1,954 (14.8%). Both POWERED: detectable gap at 80% power 3.13 points (RTH) and 4.45 points (Globex). Threshold-5 variant: UNFINISHED 5.1% (RTH), 3.1% (Globex).
- **No-side volume is 0%:** verified by Claude on a raw tick file (every trade in the store carries side +1 or -1).
- **Sessions:** Globex = bar ends 18:05..09:25 ET inclusive, RTH = 09:35 to before 15:45 ET; all 22 bars t-20..t+1 must be in the same session block.
- **Design effect:** DEFF = 1 + 0.05 x (m_eff - 1), m_eff = sum(m_d^2) / sum(m_d) over event counts per day (an assumed intra-day correlation of 0.05; the day-block bootstrap, not this formula, gives the counted p).
- **Stop and target:** fixed prices set at bar t+1's close (target = extreme + 1 tick, stop = close minus the same distance); the 2-second entry drift is not re-centred. An entry already at the target counts as a hit with 0 points; an entry already through the stop counts as a stop with 0 points; an event with no tick before its time exit is not a trade.
- **Unfinished arm is smaller at large distances** (RTH top tercile 2,257 of 15,950): the d-matched difference is needed, as written.
