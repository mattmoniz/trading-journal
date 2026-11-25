# Pre-registration: Sim1 Switch Gate (Engine B day switch + off-for-the-day live)

**Status:** FROZEN (build J89, 2026-11-25)  
**Profile scope:** `DTC_AUTO_REARM_SAFE=true` (Sim1 only). Evaluator and real accounts remain completely unchanged (`LIVE_ROSTER_GATE` / `SETUP_STATUS` / `SETUP_STATUS_DOW`).  
**Kill switch:** `SIM1_SWITCH_GATE = { enabled: true, addedDate: '2026-11-25' }` (`server/services/sierraChart/sim1SwitchGate.js`).

## 1. Hypothesis & Design
Previously on Sim1, an empty `LIVE_ROSTER` silenced ~34 of 36 setup fires to `SHADOW`, leaving only the A30* forward-test streams and `MARKET_MECHANICS_SIM1` exempt types live. J89 activates the unified paper account's causal switching rules (`scripts/fire_sim/unified_account.py`) across all non-exempt setups on Sim1 so the switch judges from every eligible setup what trades on Sim1.

For a non-exempt fire, live execution on Sim1 requires ALL three conditions:
1. **Day switch ON** (J95 `S2` rate-scaled `W5/C5/U7` hysteresis by `switching_family|DIR|SESS`, `floor_down = min(15, max(5, round(0.75 * med_5d)))`, `floor_up = min(20, max(7, round(0.75 * med_7d)))` over trailing 60 prior active days): the latest row for the current CME session in `scratch/onoff_journal/decisions_by_direction.jsonl` (written nightly ~17:45 ET before the 18:00 ET Globex open by `scripts/fire_sim/onoff_shadow_journal.py`) has `state = 'ON'`.
2. **Not off-for-the-day:** among taken live Sim1 trades (`origin_status='ACTIVE'`, `FILLED` `ENTRY` in `order_placements`, closed prior to `fired_at`, `resolution <> 'NOT_FILLED'`) in the same `(unit, session)`, none of the stop criteria have tripped:
   - fewer than 2 resolved losses (`FAIR-FIGHT` or `RUN_OVER`), AND
   - zero `RUN_OVER` losses (`mfe_R < ro_p50_mfe_r` AND `dt_sec <= ro_p33_dt_sec` from trailing-60 `dist_pool` distributions), AND
   - zero big losses (`-COALESCE(broker_pnl, actual_pnl) > big_loss_usd`, trailing P90 of prior losses per `dist_pool` with `>= 15` prior losses).
   Cutoffs are exported nightly by `onoff_shadow_journal.py` to `scratch/onoff_journal/sim1_switch_thresholds.json`.
3. **All hard safety gates preserved:** kill switch, `dllGate`, `eventBlackout`, `checkEntryGates` (position cap / opposite direction), `entryFeedGate`, `entryDriftGuard`, time windows (`isLiveTimeWindowBlocked`), dead zones (`isInNewEntryDeadZone`, `isInRthOpenDeadZone`), `CAPITAL_EXPOSURE_OVERRIDE`, `SIM1_STEPDOWN`, `MARKET_MECHANICS_SIM1_EXCLUDED` (`BRACKET_BREAKOUT_`), `is_cluster_primary`, no `BACKFILL`, valid geometry, unexpired.

## 2. Exemptions (Untouched)
Neither opened (`SHADOW -> ACTIVE`) nor closed (`ACTIVE -> SHADOW`) by the switch:
- `SIM_FORWARD_TEST` (`A30`..`A30e`, including `sim1: false` blind streams)
- `ODTE_ORB_*` (`isOdteOrbType`)
- `AMT_TELL_*` (`isAmtTellType`)
- `VACUUM_EXP_*` (`isVacuumExpType`, demoted to shadow per user)

## 3. Mechanism & Fail-Closed Guarantees
Single choke point in `server/services/sierraChart/orderSweep.js` (`sweepEntries()`):
- Non-exempt `ACTIVE` rows failing the switch convert atomically via `convertGuardSkipToShadow` (`GUARD_SWITCH_BENCH`, `GUARD_SWITCH_OFFDAY`, `GUARD_SWITCH_UNAVAILABLE`).
- Fresh non-exempt `SHADOW` rows (`<= 180s` old, promotable suppression/shadow cause, passing every hard safety gate + switch gate) convert atomically via `convertShadowToActive` (`origin_status='ACTIVE', status='ACTIVE', suppression_reason='SWITCH_PROMOTED'`) and enter through the shared placement path.
- Missing/stale/unparsable decisions or thresholds, or unmapped/absent units fail closed (`GUARD_SWITCH_UNAVAILABLE`, zero promotions) and log one `SERVER_ERROR` alarm per session to `scratch/server_errors.jsonl`.

## 4. Evaluation Plan & Kill Rule
- **Primary read (at 30 sessions):** Compare cumulative real `COALESCE(broker_pnl, actual_pnl)` of live Sim1 switch-traded rows (`origin_status='ACTIVE'` non-exempt trades, including `SWITCH_PROMOTED`) against the paper account's forward curve (`scripts/fire_sim/unified_account.py`), reporting execution slippage / overlap differences (`orderSweep` vs unblocked paper fills).
- **Execution kill rule (at 20 sessions):** If Sim1 switch-traded real broker P&L trails the paper account's forward curve over the same 20 sessions by more than the paper account's own 20-session day-block bootstrap CI90 half-width, halt and audit execution / overlap friction (position blocks, fill misses, opposite-direction blocks, MFE proxy drift).
