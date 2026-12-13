# The user's tussle sequence as ONE setup, with a bracket sized to the day's expected range (prereg, row 466)

**Frozen 2026-12-11 21:45 EST**, before any outcome below was computed.

## The user's words (2026-12-11 evening)
- "The main thing is the tussle ... buyers and sellers were fighting, things are going back and forth, there's huge volume ... somebody wants to trade here."
- "OK, it's a tussle, but it's moving up. Let's get in."
- "What is the order flow doing?"
- "How does this compare to prior [fights] today, is this one more violent, less violent?"
- "The expected range kind of deals with a target ... a small expected range, a small target ... a huge expected range, maybe I'll go for gold here, but I should probably widen my stops as well because it's more volatile."

## Setup (every rule fixed here; nothing is fitted)
1. **Tussle**: a row-453 contested box. That is a 20-minute window whose range is ≤ 0.8× the same clock slot's 20-day reference range, on volume ≥ the same slot's 20-day reference volume. No level is needed. Built by `back_break.py` v2 and stored in `scratch/tape_state/back_break/{discover,confirm}_v2_breaks.parquet`. We reuse the stored boxes and do not rebuild them.
2. **Moving out**: a minute closes beyond the box by its buffer (0.25 × box height). Entry is at the next minute's open, on the side it left ("it's moving up, get in"). We pay 1 tick of slippage on entry and $2 round trip.
3. **Order flow agrees**: three single measures, fixed in advance. Each is signed so that > 0 means it agrees with the side price left on (computed in `back_break.py` up to the break minute; causal).
   - F1 `OI_EP`: buy minus sell aggressor imbalance over the whole box. "Who was hitting harder."
   - F2 `ROUNDS`: the staircase of higher lows or lower highs inside the box. "Who was gaining ground."
   - F3 `EDGE`: pressure on the edge price broke through. "Whose resting orders were getting eaten."
   - The baseline "every break, no flow filter" is reported but is not a test.
4. **Bracket sized to the day's expected range** (E = ADR20 from prior days only; the `adr` column):
   - B1 scaled base: stop = target = 0.10 E; exit by 90 minutes.
   - B2 go for gold: stop 0.10 E, target 0.30 E; hold to the session cut (RTH 15:58, Globex 09:29).
   - A stop that gaps through fills at the open (cv-030). If a bar touches both stop and target, the stop counts first.
5. **Violence vs today's earlier fights** (described only, not a test): this box's height divided by the median height of the earlier boxes in the same session today. Above 1 means more violent; at or below 1 means less violent; "first box of the session" is its own group. Volume isn't stored per box (every box already passed the heavy-volume rule), so swing size stands in for violence.
6. **Fair checks**:
   - The same entry, bracket and exit with the side flipped (opposite side). Pass needs the real side to beat it.
   - The baseline with every break.

## Data
- **CONFIRM** 2016-09..2022-12 (stored row-453 confirm boxes).
- **DISCOVER** 2023-03..2026-12 with the sealed window 2025-05-17..2026-06-14 removed (OPEN_DECISION tape_state_periods_cross_sealed_window_20261211).
- RTH and Globex are reported separately (hr-002).

## Tests and pass
- 12 cells: 3 flows × 2 brackets × 2 sessions.
- Statistic: the mean net points per trade over both windows pooled, with a day-blocked bootstrap (mean block 5 days, 4000 reps).
- **Pass**, all of these:
  - Holm-adjusted one-sided p ≤ 0.10 across the 12 cells;
  - mean > 0 in CONFIRM and in DISCOVER separately;
  - mean > the opposite side's mean.
- **Watch**: the pooled mean > 0 with both windows > 0 but Holm not met. That means a forward log only, never money.
- One look. A pass leads only to a forward log on live days. It never wires anything live directly.
- A null on all 12 cells counts as one powered null for "tussle + flow + scaled bracket" (co-025 counts it only if the MDE is ≤ 0.015 ADR20, which is reported).

## Known overlap, stated up front
Row 453 already tested two things on these boxes:
- a fitted follow-through model with stop at the box middle and a 1:1 target (T2): it failed CONFIRM;
- which side breaks the box.

This test differs in three ways:
- single fixed flow measures, not a fitted model;
- the bracket scales with the expected range;
- the violence split.

It is not independent of row 453's data.
