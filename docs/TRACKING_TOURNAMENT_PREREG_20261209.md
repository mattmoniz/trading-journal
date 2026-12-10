# Row 431: the tracking tournament, v1 (forward paper log, no orders; frozen 2026-12-09 night, before any forward day)

Family / claim `tracking_tournament_20261209`. User 2026-12-09: 'The tournament sounds great', 'Could we see a separate tournament?',
'I just want to track it', then on the plan (big moves, reasons not patterns, size forecast as backbone, judge only forward): 'Yes
continue'. Separate from the shadow tournament (B0-B8). Tracking only: no orders, no Sim1, no promotion path; a later step is the user's call.
Script (to build) `scripts/edge_plan/tracking_tournament.py` (stages selftest | freeze | log | read), modelled on
`scripts/edge_plan/vol_control_forward.py`; every entry's signal code is IMPORTED from its research script (hr-022), never re-typed.

## Forward window
FORWARD_FROM = 2026-12-10 (the first session after registration). Only sessions on or after it are scored. History is used only to
freeze each entry (rules, references, the trained net); no new history look is spent here.

## Entries v1 (each exactly as tested; NQ; 1 MNQ paper, $2/pt, $4.00 a round trip; one position at a time per entry)
- T1 SQUEEZE_1H: row 430 Part S S1 on 1-hour bars (TTM release, momentum-sign direction, 1 ATR stop / target, 12 bars, flat clock).
  History: +$0.71 gross, -$3.29 net a trade, 2.3 a week (look 1174).
- T2 SQUEEZE_4H: the same on 4-hour bars. History: +$1.44 gross, -$2.56 net, 0.36 a week (look 1174).
- T3 CVD_DIV_LEVEL: row 430 Part C at levels, flagged arm (confirmed divergence at a level touch, bounce side, 15m ATR exit). RTH only.
  History: -$4.56 a trade, +$0.57 vs other touches (look 1174).
- T4 DELTA_FLIP_LEVEL: row 430 Part F, F-bar at levels (the user's stars as described: the bar's delta flips sign, within 3 bars of a
  touch, bounce side). RTH only. History: -$4.23 a trade, -$0.29 vs no-flip touches (look 1174).
- T5 SEQ_NET_4H: row 429 learner B, the fold-2020 model frozen as trained (deterministic seed; retrain bit-identically and save, no new
  label read beyond look 1173's), its fold-2020 tau; 4-hour bars. History 2017-2020: +$3.59 a trade on 192 fires (p 0.36, look 1173).
- Planned, NOT in v1 (needs its own prereg and build first): T6 CONTEXT_MODEL (levels distance, volatility state / higher-timeframe
  trend, cumulative flow, sized by the move-size forecast; Neon's three inputs).

## What the board shows (Models tab, own section 'Tracking tournament', phone and app; cv-110)
Per entry: one-line plain description, forward trades so far, trades a week, mean net $ a trade and total, hit rate, (T5) confidence
vs realised, RTH / Globex split, days since FORWARD_FROM, the read date, and its next-step line. Not blind (the user wants to watch);
every number carries 'not judged until the read'.

## The read (one per entry, written now)
At max(60 forward trades, 13 weeks) for T1, T3, T4; at 26 weeks for T2 and T5 (slow fire rates). Logged as a FORWARD look before
reading. 'Holding up' = mean net > 0 with a one-sided day-block p < 0.10, Holm across the entries read in the same month. 'Not holding
up' = mean net < 0 at the read. Either way the user decides what happens next; nothing changes automatically.

## Next steps (co-022)
Holding up -> the user decides (paper longer, Sim1, size); not holding up -> stays on the board as a reference until the user removes
it; a broken feed or a parity gap -> fix the wiring, do not judge the entry.

## Addendum 1 (frozen 2026-12-10 03:48 ET, before the first forward session is logged; the forward log has 0 rows)

- **T5 re-frozen.** The first T5 freeze was made on the cache that was not in time order (rows 429 / 430 bug). T5 is frozen again from row 429's bug-fix rerun (learner B, 4h cell, fold 2020; look 1176). The old `frozen_t5*`, `frozen_rules.json` and `parity.json` files are moved to `scratch/edge_plan/tracking_tournament/prefix_20261209/`, not deleted. No forward day was scored with the old weights.
- **T3 and T4 follow row 430's fixed code** (Addendum 4 of that prereg): T3 uses the strict new-extreme CVD divergence, T4 the zero-carry flip rule. Changed before any forward day.
- **History numbers** shown beside each entry are replaced by the bug-fix reruns (rows 429 and 430) once those are recorded; until then the board marks them as superseded.
- **Review fixes (commit 330bde96):** the read sample is fixed at its cut date with Holm by month; the board shows code-drift and history-change warnings and an ERROR state first; forward FOMC dates come from `tracking_tournament_fomc_forward.csv` (its 2027 dates are to be re-checked against the Fed's published calendar before 2027).
- **Parity** is re-run after the re-freeze and must pass before the first `log`.
- **Unchanged:** paper only, no orders, no Sim1, no automatic promotion; one read per entry as written above.
