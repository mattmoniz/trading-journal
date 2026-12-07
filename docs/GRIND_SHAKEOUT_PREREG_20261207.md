# The shakeout in a quiet grind up, and value migrating as a sign. Pre-registration (row 362)

Frozen 2026-12-07 09:03 ET, before any outcome of this rule was read. The user, 2026-12-07, picking from the field guide
(`docs/FIELD_GUIDE_DECISION_POINTS_20261207.md`, situation 4): **"4 sounds good. Also for some of these keep an eye on value migrating
to confirm certain moves or not."** Family / claim `grind_shakeout_20261207`. Script `scripts/edge_plan/grind_shakeout.py` (shared
loader `scripts/edge_plan/screen_lib.py`).

## 1. The situation and its mechanism (written before the data)

On a day that grinds up with defended pullbacks, a sudden dip below the day's average price (VWAP) invites late sellers. If the wider
market does not go with the dip (the S&P future holds its low, the VIX future does not jump), the sellers are alone. When price closes
back above VWAP they are stuck short under a rising market and must buy back. The read is plainly wrong just under the dip's low, so
the risk is small against the room above.

- **Who is stuck:** shorts who sold the dip below VWAP. **What shows it:** the other markets refuse. **Where it is wrong:** one tick
  under the dip's low.
- This is a SITUATION, not a clock time: it is taken only when all its signs are present.

## 2. The check list (row 359's), done first

| Check | Result |
|---|---|
| Register and `scripts/` searched for the market with the mechanism | The grind-up state itself: row 221 (long at the 2nd+ higher low in a quiet tape: LEANING, not shown, +0.226 U, p 0.066; flat on 2016-2022), row 224 (VIX state leaning, not passed; hold to the close), rows 336 / 340 (Sim1 trial; day shape no help). VWAP rows 11, 38, 56, 72, 257 are other ideas. **No row tests a flush below VWAP and reclaim inside a grind, with or without another market's refusal.** |
| On Lucid's list; cost first | MNQ, yes. 1.5 NQ points a round trip = 0.165% of today's range (ADR20 910.4); against a median risk of 5.3% of the range that is 0.026 of the risk. |
| Screen matched to the mechanism | A tight-stop, far-target trade: target-before-stop against its no-skill rate (a third), in the trade's own risk units, with the result as a share of the range and the stop-only version beside. |
| Tick arithmetic, session ends | Integer quarter points; entries by 15:30, out by the open of the 15:59 bar; self-test. |
| No-skill yardstick checked | On 24 made-up random-walk series with true bar extremes (6,270 trades) the trade form averages +0.010 R (standard error 0.018) and reaches its target 33.5% of the time. The first six series read +0.08 (chance). The library's made-up bars add wicks that are not on the path and read -0.18: an artifact of those bars, so they are used only to exercise the code. |

## 3. Exact signs (each known at the close of the bar that completes it)

- **Data:** NQ and ES one-minute bars, the front VIX future's one-minute bars, 2016-09-09..2025-05-16. Nothing later is read.
- **State:** the grind-up rule's own state is on: the latest confirmed swing low today is a 2nd or later strict higher low in a quiet
  tape. Reused unchanged from the grind-up rule's outcome-blind event file (`scratch/grind_up/events_10y.parquet`; hr-022).
- **Flush:** between 10:00 and 15:00 New York a one-minute bar closes below the cash session's VWAP after a close at or above it.
- **Reclaim:** within 30 minutes of the flush start a bar closes back above VWAP.
- **Refusal (both needed), read from the flush start through the reclaim bar:** ES does not undercut its lowest low of the hour before
  the flush; the front VIX future does not exceed its highest high of the half hour before.
- **Trade:** long at the open of the next minute (by 15:30). Wrong one tick under the flush low. Target twice the risk. Otherwise out
  at the open of the 15:59 bar. A bar that touches target and stop counts as the stop; a bar that opens through the stop fills at its open.
- **Floor:** the risk must be at least 3% of ADR20 (smaller dips are noise around VWAP, and the cost would be a large share of the risk).
- **One event a session:** the first that qualifies.
- **Value migrating (the user's sign):** the cash session's developing value area (the app's own profile function: each bar's volume
  spread over its range, 70% of volume around the busiest price) at the flush start, against the same 60 minutes earlier (or at 10:00).
  Its middle higher = value migrating UP.

The windows (30 minutes to reclaim, the hour and half hour of the refusals, 60 minutes for value, the 3% floor, 2 to 1) are my reading
of Gemini's page and of the user's words, fixed here before the data. They are not tuned and will not be re-cut on these years.

## 4. What is counted (2 tests, Holm at 0.10)

- **T1, the situation:** REFUSED events (state on, flush, both refusals, reclaim). The mean result after today's cost, as a share of
  ADR20, above zero (one-sided, the larger of the day-block and month-block bootstrap p).
  - PASSES: Holm p at or under 0.10, AND above the JOINED events (same flush and reclaim in a grind where ES or the VIX future did
    not refuse; difference above zero with p at or under 0.10), AND both halves (to 2020, from 2021) above zero.
  - LEAN: unadjusted p at or under 0.10, above JOINED, both halves above zero. Otherwise NOT SHOWN.
- **T2, value migrating:** among all grind flush-and-reclaims, value-up minus not-up above zero (months resampled together) and the
  value-up group itself above zero after costs. PASSES at Holm p 0.10, LEAN at unadjusted 0.10, otherwise NOT SHOWN.
- **Beside, counted 0:** the same flush and reclaim with the grind state OFF (does the state matter); each refusal alone; value above
  yesterday's value-area high; target / stop / timed shares; the result in risk units; the stop-only version held to the close; the
  cost at each session's own range; cost ladder 1 / 1.5 / 2.5 points; eras 2016-19, 2020-22, 2023-25.

## 5. Power, read before any outcome (stage `power`: entries, stops and signs only)

| | Count |
|---|---|
| Grind flush-and-reclaims, 8.7 years | 346 (about 40 a year) |
| REFUSED (the situation) / JOINED | 192 / 154 (the situation: about 22 a year, 8 to 30 in each year) |
| Value migrating up / not | 255 / 91 |
| Same flush and reclaim with the state off | 1,680 (1,193 refused) |
| Median risk, the situation | 5.3% of ADR20 (about 49 points, 97 dollars on one MNQ today) |
| Median minutes under VWAP | 3 |

- **T1 finds (80% of the time) an average of 0.22 of the risk a trade** (0.0152 of ADR20, about 28 dollars a trade today). With a
  2-to-1 target that is a win rate of about 41% against the no-skill 33%. A real but smaller edge (36 to 38% winners) would be missed.
- **T2 finds a gap of about 0.4 of the risk** between value-up and not-up (only 91 not-up events): it can see only a large difference.
- The cost is 0.026 of the risk at today's range, so costs do not decide this one.

**Odds, said now:** T1 passes about 1 in 12; T1 a lean or better about 1 in 6; T2 a lean or better about 1 in 10; anything at all,
about 1 in 5. Shaded down because the grind-up itself only leaned (and was flat on 2016-2022), and several leads here failed on fresh
data. Gemini's own confidence for this situation: medium, the highest of its eight.

## 6. Next steps, fixed now

- Whatever the verdict, the look's real cases (winners and losers in true proportion) become the picture examples of the field guide,
  and the situation gets a live flag in the app (Models tab, log only, no orders) so it can be watched as it forms.
- PASSES or LEAN: one check on data it was not found on before anything else (the months after 2025-05-16 need the user's go; the
  grind-up family's own held-back year is spent, so this would be a new go), then paper, then Sim1.
- NOT SHOWN: parked with the autopsy (was the situation no better than no skill, or better but too small to see). No other window,
  floor, target, refusal lookback or clock on these years.
- Retire rule (co-025): a second powered pre-registered null on this mechanism retires it; this test is NOT powered in that sense
  (it finds from 0.0152 of ADR20, just above the 0.015 line), so a miss parks it.

## 7. Limits

- One-minute bars: "heavy selling" inside the flush and "buyers in control" on the reclaim are not required (they need trade-level
  data); the close below and back above VWAP stand in for them. Gemini's page names them; a miss here does not test them.
- The grind state exists only from 10:00 (the rule's own window), so earlier dips are not events.
- Breadth signs are not used: the feed exists only since May 2026, inside held-back months.
- Fills are bar opens; a market order one minute after the reclaim is realistic for one MNQ, but no live fills back it yet.
- About 1,020 looks have been logged in this project; one positive result here is a lead until it holds on data it was not found on.

## 8. Build notes

- Self-test 16 of 16: the state turns on only when its confirmation is known; VWAP uses no later bar; a hand-made flush is found with
  its entry, stop and risk; target, stop, both-in-one-bar, open-through-the-stop and the 15:59 exit; no lookahead past the entry bar;
  the risk floor; the refusal arms and their windows; the value sign on a toy session; planning power; cost; the loader's date guard.
- Dry run of the whole path on made-up bars, made-up grind confirmations and a made-up VIX future: executes end to end.
- Events are built outcome-blind; outcomes are scored only after the look is logged; the run refuses if any counted arm has under 20
  events or a result file exists.
