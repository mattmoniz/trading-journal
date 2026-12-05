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

## 6. The live form: design, build and review (user 2026-12-05 ~14:00: "Push ahead"; hr-031's three phases; written 14:17 ET)

**Design, and what could go wrong (phase 1).**
- One predicate, `isSim1FadeLogOnly(type)`: the name contains `_FADE` and the type is not in `SIM_FORWARD_TEST`. It is the replay's
  own definition, so what was measured is what is built. Too broad? Every such name is a fade by construction. Too narrow? Fades
  without `_FADE` in the name (the VWAP magnets, value-area responsive, failed auction) are NOT covered, exactly as in the replay.
- Where: the Sim1 switch only (`isSim1SwitchActive`), so an evaluator or live profile is untouched. A SHADOW fade is skipped silently
  in `isPromotableShadowRow` (no per-poll log lines for about 200 fade rows a day). A native ACTIVE fade reaches
  `evaluateSwitchDecision`, where the check is LAST, as in the replay: a fade another gate holds keeps that reason, and the count of
  `GUARD_FADE_LOG_ONLY` rows is the count of trades the change removed. `passesSwitchHardSafetyGates` and `isOrderEligible` refuse
  the same types (defence in depth; the second is what the order placer asks last).
- Rows are still written and resolved, so the forward trackers, the day switch's inputs and SETUP_STATUS keep feeding (cv-125 / 127).
- The paper champion must equal Sim1: `export_sim1_refusals.mjs` marks the same types refused, so B0 stands them down as
  SIM1_REFUSED with no change to the engine. Checked on a scratch export: 208 fade types carry the new reason, the 4 live forward-test
  fade types stay tradable, the 4 switched-off ones keep their own reason, no non-fade type changed.
- Side effect to know: with fades held, the L1 gate (no Globex fades in expansion) has nothing left to block. It stays in place and
  becomes live again if this gate is switched off.
- Undo: `SIM1_FADE_LOG_ONLY.enabled = false` and a restart. The switch and L1 test suites now run with it off and pass, which is the
  proof that off = the old behaviour.

**Build (phase 2).** `server/services/setupEligibility.js` (the constant and predicate), `sierraChart/sim1SwitchGate.js`,
`sierraChart/orderEligibility.js`, `scripts/fire_sim/export_sim1_refusals.mjs`, two labels in `server/public/quick-check.html`.

**Review (phase 3, Claude; outside reviewers are paused).** New suite `scripts/test_fade_log_only_gate.mjs` 4 of 4 (predicate,
promotability, hard gate, decision with precedence against the bench and L1). Order-path harness 92 of 92 with a new scenario (an ON-unit
SHADOW fade is not promoted, a native ACTIVE fade becomes SHADOW `GUARD_FADE_LOG_ONLY`, no broker order). Switch suite 9 of 9 and L1
suite 6 of 6 with the gate off; step-down suite 9 of 9. Invariants: the same 136 standing data-state items with and without the edit.
The diff was re-read line by line before the commit. After the restart: one server process, no KILL in the journal, the boot
self-test, then the real refusal export and a B0 rebuild that must equal the replay's "after" book (+1,796 USD on 398 trades).

## 7. Live since the 2026-12-05 14:18:26 restart (commit bc3b91b1)

- Flat before the restart by the database: no ACTIVE row, no working order, every order of 12-04 filled or cancelled. The reconciliation
  call could not run: Sierra's order link had been down since 11:32:00 (a logoff from Sierra, then connect timeouts on port 11199),
  hours before and unrelated to this change. With the link down nothing could be in flight.
- After the restart: one `node server/index.js`, no KILL or exception in the journal, boot self-test PASSED (6 checks), the detection
  endpoint answers. The order switch reads DISARMED (the fail-closed default after any restart); it re-arms itself when the Sierra link
  reconnects and reconciles clean. Nobody re-armed it by hand.
- The paper champion follows: after `export_sim1_refusals.mjs` (265 of 310 types refused, 208 of them for this gate) a rebuilt B0 is
  +1,796.30 USD on 398 trades, deepest dip -3,731, first 2,000 breach 2026-08-19: EQUAL to the replay's "after" book; it takes 0
  fade fires.
- To watch: the count of `GUARD_FADE_LOG_ONLY` rows is the number of trades the gate removes (expected about two a session);
  `scripts/fire_sim/fade_log_only_replay.py run` re-measures the before / after at any time. Retire rule: if a later ten-year or
  forward result shows a fade family with an edge, that family leaves the gate by name, not the whole gate.
