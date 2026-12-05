# Level fades outside the forward test go log-only on Sim1: the combined replay (PREREG, row 316)

**Written 2026-12-05 13:47 ET, after the counts below and before any result.** Family / claim `fade_log_only_switch_20261205`. Runner
`scripts/fire_sim/fade_log_only_replay.py`. User, 2026-12-05 ~13:40, on the plan "stop Sim1 from trading fades ... run the combined
replay first and bring before and after": "Go forit".

## 1. The change

Every setup whose name carries `_FADE` stops sending Sim1 orders and keeps logging, EXCEPT the 13 types of the registered Sim1 forward
test (`SIM_FORWARD_TEST`, read from the live map), which keep their own frozen rules. Reason: fading a level lost in all 16 cells of
row 310 on ten years and none of row 308's nine cells survived.

## 2. How it is judged (trade-prevention register, rule 2)

The champion's own engine (`unified_account.build`: day switch S2, off-for-the-day, the 1,000 USD daily loss limit, no opposite
stacking, overnight profit lock, Sim1 refusals, the L1 gate) is run twice on the recorded fires, once as it is and once with the fade
fires stood down through its `extra_stand_down_ids` hook (lowest precedence: a fire another gate already holds keeps that reason).
Reported: trades removed, overlap with other gates, side effects on other fires, account total, deepest dip, worst day, first 2,000
USD breach, for the whole window, the last 30 days and the tournament's forward window; a 90% day-block interval on the change.
Account-level figures only.

**Counts before any result:** 10,667 fires on 107 sessions (2026-07-09..2026-12-04). 7,204 are fade fires in the change, across 189
types. The champion already keeps 6,982 of them out (day switch 6,204, off-for-the-day 453, L1 gate 159, Sim1 refusals 128, opposite
position 38) and takes 222. So the change is about 222 trades, about two a session.

## 3. Reading, fixed now

- **HELPS** (change above 0, interval above 0) or **NEUTRAL** (interval spans 0): switch. With 222 trades the replay sees only a
  change of about 2,000 USD or more, so NEUTRAL is the likely reading; the ten-year result then decides, and a cleaner Sim1 record
  costs nothing.
- **HURTS** (interval below 0): the fades the champion's gates let through paid as a group. Do NOT switch now; the question becomes
  whether the day switch is what makes them pay, and round 2's fade cells get that split.
- Either way more than 10 other trades disappearing as a side effect is reported as a reason to look closer before any restart.

## 4. Live form if it goes ahead (not built here)

A force-SHADOW at signal time with a `GUARD_FADE_LOG_ONLY` reason, rows still written (cv-125 / cv-127: forward trackers keep
feeding), the forward-test types exempt, hr-031's three phases, register and changelog updated in the same commit, a restart only
when flat and on the user's go.

## 5. Result (look 917, 2026-12-05 13:48): NEUTRAL on the recorded window, the deepest dip clearly smaller -> SWITCH by the fixed reading

| Window | Before | After | Change |
|---|---|---|---|
| Whole recorded window, 107 sessions | +638 USD on 597 trades, deepest dip -5,762, first 2,000 breach 2026-08-12 | +1,796 on 398 trades, deepest dip -3,731, first breach 2026-08-19 | +1,158 |
| Last 30 days | +2,483 on 127 trades, deepest dip -2,676 | +2,265 on 98 trades, deepest dip -2,121 | -218 |
| Forward tournament window (from 2026-11-26) | -1,016 on 43 trades, deepest dip -1,470 | -908 on 31 trades, deepest dip -1,038 | +107 |

- The change removes 222 trades. 6,982 of the 7,204 fade fires were already held by another gate (overlap 97%).
- Side effects on other fires: 26 become trades (a fade had been holding the account busy or had put the day off), 3 stop being
  trades. Under the 10-trade line.
- Change in the account total, 90% day-block interval: -1,630 to +3,825 USD; it helps in 75% of resamples. That spans zero, so the
  recorded window alone does not prove the fades lose under the champion's gates; it does show the account is no worse without them
  and its deepest dip is about 2,000 USD smaller.
- By month, before -> after: July +2,286 -> +1,624, August -2,542 -> -1,866, September -1,539 -> -1,265, October +374 -> +1,252,
  November +2,242 -> +2,247, December -184 -> -196.

**Reading (section 3): NEUTRAL -> switch.** Not built yet: the live form of section 4, its three-phase review and the restart are the
next step, on the user's go. Precedence note for the build: in the replay the change sat AFTER every gate; live it sits first (at
signal time), which cannot take more than the same 222 trades because a row another gate would hold is already not an order.
