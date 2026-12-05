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
