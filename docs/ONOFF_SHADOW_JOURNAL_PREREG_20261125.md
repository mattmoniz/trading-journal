# Forward SHADOW journal: day-level come-and-go switch + level lock (prereg, 2026-11-24 22:15 ET)

User 2026-11-24: "Yes do it and make prudent decisions. Wire them up for the morning." Prudent call (Claude): live order changes need hr-031's three phases (J81 design done; builds pending), so tonight the engines start as a FORWARD SHADOW RECORD with no order change; live Sim1 control follows the builds (J83+ per J81's plan, user decisions in docs/FLUID_EDGE_PLAN_20261125.md).
Script: `scripts/fire_sim/onoff_shadow_journal.py` (nightly, scripts/msm/nightly.sh, after simulate_fires.py). Rules reused from `switch_day_replay.py` (J82) and `intraday_brakes.py` (J79).

## Frozen before any forward outcome
- Units: J82 units (mm_family x session for market mechanics; kind|bet_class x session for level / structure). All units are recorded, including exempt ones (A30 / ODTE_ORB / tell / liquidity pull rows are blind-masked by the loader where applicable).
- Day switch: ONE arm, W_down = 5, C_min = 5, W_up = 7 (the middle of J82's grid; NOT the best-of-6 per unit, which is optimistic). Decision for the next session from data resolved before 09:25 (RTH) / 17:55 (Globex) of that session, on fire_sim LIVE dollars.
- Level lock: L2 (2 resolved losses on a level per session) tags every clean fire of each session; a seeded RANDOM-SKIP arm with the same count per (unit, session) is the placebo.

## Read (forward only, first sessions from 2026-11-25)
At >= 30 sessions (about 2027-01-08) and again at 60: (1) day switch: per unit, ON-day mean $ vs BENCHED-day mean $ (shadow), switched vs always-on, vs a random day-bench with the same on-share; (2) level lock: mean $ of would_lock fires vs random_skip fires vs the rest. Three buckets (works / doesn't work with enough data / can't tell yet). Success for wiring a unit live: switched beats always-on AND the random arm's 90th percentile, both halves of the forward window. Any live wiring still needs the user's go.

## Addition 1 (2026-11-25 07:20 ET, before any forward outcome of it): first-two tell family rule (register row 179)
Separate file `scratch/onoff_journal/first_two_tags.jsonl` (so row 177's files stay frozen): every fire of LEVEL|VALUE_FADE|RTH in each completed session gets its causal class (WORKED / FAIR-FIGHT / RUN_OVER / NEUTRAL, J84 spec, RO_2D) and would-block flags for BASE_2LOSS, BASE_PLUS_RO1 and BASE_PLUS_FF1 (scripts/fire_sim/first_two_tell.py, J85). Read with row 177 once >= 20 run-over sessions per half exist; same success rule as row 179's prereg.

## Addition 2 (2026-11-25 07:30 ET, before any forward outcome of it): direction split + the user's off-for-the-day rule on every setup
User: "lets do that [split by direction] but again if a setup is getting run through once or twice, or in a big way, we turn it off". Separate files so rows 177 / 179 stay frozen:
- `decisions_by_direction.jsonl`: the same frozen day rule (W5/C5/U7) per unit = switching_family x LONG/SHORT x session; next-session ON / BENCHED call.
- `inday_rule_tags.jsonl`: every clean fire of the last completed session, all families, unit = family x direction x session. Causal class from first_two_tell (J84 spec, RO_2D). BIG loss = a loss larger than the 90th percentile of that dist_pool's losses from PRIOR sessions (needs >= 15 prior losses; causal). A big loss counts as a run-over. `would_turn_off` = blocked by BASE_PLUS_RO1 (off for the rest of the session after 1 run-over / big loss OR 2 losses in that unit). `random_skip` = seeded random skip of the same count per unit-session (placebo).
- Read with row 177 at 30 / 60 sessions: mean $ of would_turn_off fires vs random_skip fires vs the rest, both halves; three buckets. Note at registration: on 2026-11-24 the rule would have skipped 121 of 159 signals, so it is aggressive; it is judged against the random arm before any live use.

## Amendment 3 (2026-11-26, Claude; user go for the Sim1 switch 2026-11-25 "Yea add the switch")
From session 2026-11-27 the journal's day rule is the J95 winner S2 (W5/C5/U7 with fire-count floors scaled to each unit's own
rolling-60d fire rate, k = 0.75, capped at 15/20; switch_day_replay.simulate_day_switch rate_scaled=True), the SAME rule the live
Sim1 switch gate and the unified paper account use (one implementation, hr-022). Reason: J94 (look 549) showed the fixed floors
starve slow units (the tell benched 369/398 days). The 2026-11-25 calls stay as written under W5/C5/U7 (2 sessions); the 11-27
W5 rows written 11-25 evening were replaced before that session opened (backup in the session scratchpad). Reads count S2 sessions
from 2026-11-27.

## Amendment 4 (2026-12-06 22:48 ET, Claude, after the user's "edges come and go" and "has the switch ever helped?"): ONE unit named in advance for the read

The read above is per unit, and with about 50 units a few will pass by chance. So one unit is named now as the PRIMARY call, before the
journal's forward outcomes are opened: **`LEVEL|VALUE_FADE|RTH`** (file `decisions.jsonl`, the frozen day rule W5 / C5 / U7, unchanged), the cash-hours
value-area fades. Reason: it is the one family where the look back found real help from switching (register row 176, look 543: always on
-11,336 dollars, +13,483 with the slow bench / return rule, on 10% of the time, both halves, 96th percentile against a random switch;
day-to-day results streaky, lag-1 0.25). The same success bar applies, to this one unit, at the 30-session read and again at 60: switched
beats always-on AND the random arm's 90th percentile, in both halves. Its direction split (`decisions_by_direction.jsonl`) and every other
unit are shown beside it as before and count as "one of many".
Limits, stated now: (1) the forward rule is the day switch, not the slow rule the look-back result was found with, so a pass says the
family is switchable by the frozen day rule and a fail does not cleanly refute the slow rule; (2) I have not opened the journal's outcomes,
but routine Sim1 and dashboard figures for level fades since 2026-11-25 were visible in earlier sessions, so the naming rests on row 176
alone and is not provably blind; (3) since 2026-12-05 these fades only log on Sim1 (the fade log-only gate), so the read is on paper
fills. Nothing is wired live by this; a pass still needs the user's go.

**Note, 2026-12-06 23:44 ET (states only; no forward outcome opened).** What the read can say, checked after the outside critique J221
said the 30-session read has almost no power: in the 8 sessions decided so far (2026-11-25..12-07) the primary unit has been BENCHED on
8 of 8; across the 31 units of `decisions.jsonl` there are 7 state changes in all, and 74 of 229 unit-sessions are ON. A unit benched
throughout cannot pass (the switched arm then equals the random bench with the same on-share), so unless the primary unit comes ON,
its read at 30 sessions (about 2027-01-08) will be "cannot tell", and the read that can speak is the one at 60. Not a rule change: the
success rule above already gives that answer. Neon's opinion (J221 section E), not adopted and not the user's: stop timing setups by
recent P&L; stop a trade with a pre-set statistical line instead and switch on only after a long shadow record.

