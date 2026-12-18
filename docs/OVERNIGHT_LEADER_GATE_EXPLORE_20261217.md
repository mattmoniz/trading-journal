# Can an overnight setup's results that night gate every other setup's longs / shorts, for the rest of the day or the next 2 hours? — EXPLORE scan, written 2026-12-17 08:08 ET before any outcome

Family `overnight_leader_gate_20261217`. Script `scripts/fire_sim/overnight_leader_gate.py`. Register row 628. Research only: any wiring is a trade-prevention gate (hr-073) and would be
judged with docs/TRADE_PREVENTION_REGISTER.md on the combined B0 replay first, then the user's word.

## Why (the user, 2026-12-17)
"Can any of our setups that do well overnight act as a gate for all other long or short setups either the rest of the day or for the next period of time". Follows row 627 (an
overnight fall says the cash session leans UP, not down) and the POC join card (its Globex shorts paid because NQ fell).

## Data
The scorecard's own loader (`setup_priority_conflicts.load_all_clean_fires`: realistic fills, ACTIVE / SHADOW real rows, blind types masked, cv-051 flood out), cluster primaries,
window 2026-07-09..2026-12-16. y = dollars per fire (unfilled = 0). Direction from the setup name (_LONG / _SHORT; others skipped).

## Leaders and the gate
- Leader = each Globex setup type (fires 18:00-09:29) with >= 20 such fires in the window and a direction.
- Leader state at time t in a session = sign of the summed $ of the leader's Globex fires that have EXITED before t (0 = none resolved: no gate).
- Targets = every other setup type's fires in the same session after the state exists (RTH and later Globex), with a direction.
- Gate score per target fire = (y - that target setup's window mean) x s x a, where s = leader state, a = +1 if the target trades the leader's direction, -1 if against.
  > 0 means: when the leader is paying, trades its way do better and trades against it do worse (and the reverse when it is losing).
- Windows: W1 = rest of the session to 16:00; W2 = targets fired within 120 min of the leader's latest exit.
- Statistic: per-day sum of gate scores; mean over days, t over days.

## Controls (same pass, hr-041)
- PRICE gate: s = sign(price at the target fire - the session's 18:00 open), same targets, same score. A leader matters only if it beats the price gate.
- Shuffle null: leader states moved to other days (day-label permutation, 500 draws); the scan's max t across leaders compared with the max t of each draw (family-wise).

## Bar
A leader is a CANDIDATE only if: family-wise shuffle p <= 0.10, its gate beats the price gate on the same targets (paired per day), and both halves of the window agree.
A candidate gets its own frozen check on forward days, written first. Nothing is wired from this map.

## Result (2026-12-17 08:10 ET, look 1698; 11,965 cluster-primary fires with a direction, 115 sessions, 473 blind fires masked; 33 leaders; table in scratch/fire_sim/overnight_leader_gate_explore.csv)
- No leader passes. Family-wise shuffle: best W1 POC_ROTATION_JOIN_LONG +$473 / day of other setups (+$3.7 a target fire, t 2.0, fw p 0.54; vs price gate t 1.4; halves +$68 / +$580);
  best W2 PW_VAH_FADE_LONG_OVERNIGHT (9 days, t 2.3, fw p 0.35). The shuffle's max t is 2.9 (90th) / 3.2 (95th): 33 leaders give a t ~2 by chance.
- POC_ROTATION_JOIN_SHORT as a leader runs the WRONG way: when its Globex shorts paid, other setups' shorts did worse the rest of the day (-$325 / day, t -1.2; W2 -$85, t -1.2),
  same direction as row 627 (after an overnight fall the cash session leans up).
- No leader beats the plain price gate on its own targets with p <= 0.10 in both windows; per-target effects are $2-6 (W1) / $2-16 (W2) a fire either way.
VERDICT: NOT SHOWN. No overnight setup's results gate the rest of the book better than chance or than price itself. Nothing wired.

## Addendum — the REVERSE gate (2026-12-17 08:11 ET, look 1699; the user: "maybe we use it in reverse ... if cash session finishes up, we gate it in reverse")
Row 627's 10-year cutoffs (big fall ON <= -0.23 ADR20, big rise >= +0.30), cash-session fires of the live book (fire_sim LIVE, 111 sessions: 35 big-fall, 22 big-rise days):
LONG $/fire big fall -5.01 / other -2.29 / big rise -4.55; SHORT +6.04 / -3.14 / -6.00. A reverse gate (no shorts after a big fall, no longs after a big rise) would have REMOVED
2,386 fires netting +$4,624 (+$81 per gated day, t +0.7, 34/57 days positive): it would have cost money. Since July the falls kept going (Oct-Dec), the opposite of the 10-year
bounce. The two windows disagree in sign: no fixed gate either way. NOT SHOWN.
