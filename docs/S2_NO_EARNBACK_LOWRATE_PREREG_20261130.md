# Pre-registration (2026-11-30, FROZEN at registration): "no S2 earn-back for low-rate units" tournament challenger

Family `s2_no_earnback_lowrate_20261130`, register row 217, queue id `s2_no_earnback_lowrate`. FORWARD-ONLY (shadow
tournament; no live change; Sim1 untouched).

## Origin (post hoc leads, not findings)

- Look 637 (row 215, GLOBEX_FLUSH_SHORT review): for LOW fire-rate units (<= 0.46 fires/day over the window) the fires S2
  lets through average -59.48 vs -5.29 for the fires it benches (8 of 11 units; holds dropping any unit or the top-5
  days); for MID / HIGH units let-through and benched were about equal.
- Look 642 (row 216, regime re-entry): every faster re-entry lost (speed-only -5,928; V1 -5,797); the fires S2 benches are
  worth -12,902 on their own over 07-09..11-25.
- Both were found after looking at the data, so the replay of this rule is context only; the verdict is forward.

## Rule (frozen; code: switch_day_replay.simulate_day_switch no_earnback_days, adaptive_switch.run_s2_day_switch
## no_earnback, tournament.causal_low_rate_days, mode `s2_no_earnback_lowrate`; tests scripts/fire_sim/test_no_earnback.py)

The live S2 rate-scaled day switch, unchanged, except: if a unit is BENCHED on a date on which it is a LOW-RATE unit, the
bench is locked and S2's earn-back never re-enables it for the rest of the run. LOW-RATE on date d = the unit's fire
count over the 60 trading days strictly before d is at or below the 33rd percentile of the counts of all units with at
least one fire in that window (rolling cross-unit distribution, hr-003; no fixed 0.46). Fires are still logged and
shadow-scored; only B0-style orders are withheld. Every other live gate unchanged (hr-073: judged inside the tournament's
B0 book with all gates).

## Judgement (forward, the tournament's preregistered machinery; docs/SHADOW_TOURNAMENT_PREREG_20261125.md)

Slow clock. Forward disagreed-fire scoring vs B0 (tournament.score_challenger_vs_champion): PROMOTE_READY needs every
Amendment 1 condition AND the E1 direction rule (the forward delta > 0 on NQ up days AND on down days,
passes_both_directions, added 2026-11-29); KILL per Amendment 1 (z < -1.5 sigma or drawdown worse by > $500 at >= the kill
floor). Reported, not gating: the replay delta on the verified engine (rescore_challengers_verified.py), the standalone vs
cascade split (look 642 showed gate cascades can carry a gain), and the count of units ever locked.

## Next-step tree

- PROMOTE_READY -> hr-031 three phases (design critique, review-only pass) before any Sim1 change; the user decides.
- KILL -> parked with the autopsy (which units were locked, standalone vs cascade); co-025: one null does not retire.
- Still running at the six-week cap (docs/FORWARD_TEST_SIX_WEEK_CAP_AMENDMENT_20261123.md) -> the cap rule applies.
- Starvation check (hr-072): if the lock benches a unit that later shows N >= 20 positive shadow fires, report it as a
  starvation case in the autopsy.
