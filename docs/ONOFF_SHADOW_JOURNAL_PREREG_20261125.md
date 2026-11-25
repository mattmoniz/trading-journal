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
