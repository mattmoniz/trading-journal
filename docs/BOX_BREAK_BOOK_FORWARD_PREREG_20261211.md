# Forward test: Globex box break when the broken side PULLED and the breaking side printed BUBBLES (row 454): pre-registration

- Family / claim: `box_break_book_forward_20261211`.
- Script: `scripts/tape_state/box_break_forward.py`.
- Frozen 2026-12-11 08:40 ET. The forward window opens with the 2026-12-11 session.
- Nothing here is ever re-fitted.

## Why
- **The user** (2026-12-11 ~08:20): "sometimes big buyers carry it when brokers pull sells".
- **Row 453** (docs/BACK_BREAK_PREREG_20261211.md, look 1215, 96 book days, DISCOVER only, described): at Globex box breaks, the broken side's resting orders pulled in the 15 minutes before the break AND net bubbles (70-lot orders) on the breaking side gave:
  - follow-through 61.5% vs 37-45%;
  - the break trade +$26.84 on 65 trades;
  - same-day difference vs other breaks +$31, t 3.7.
- **RTH showed the opposite.** The 15-minute window was the better of two (5 min: +$20.57, t 1.65).
- So this is a selected lead from many cells. Expect the true edge to be much smaller.
- The book exists only from 2026-07, so history cannot confirm it. Only forward days can.

## Frozen rule (code = `scripts/tape_state/back_break.py` v2 + `bubbles.py` + `whole_story.book_feats`, imported, never copied)
1. **Boxes and breaks** exactly as row 453 v2:
   - `find_episodes` on minute bars;
   - same-slot 20-session references;
   - FIGHT = 20-min range <= 0.8 x reference and volume >= 1.0 x reference;
   - break = a minute close beyond the box by 0.25 H.
   - Context from the 30 prior trade dates of the tick store.
2. **GLX breaks only** for the decision: decision time outside 09:30-16:00 ET.
3. **FIRE** when both hold:
   - (a) PULL_BAL over the TapeLens 500-volume bars whose last trade falls in [decision - 15 min, decision), multiplied by the break direction, is > 0 (the side being broken pulled more than the other side);
   - (b) BUB_IMB at the break decision, multiplied by the break direction, is > 0 (net bubbles on the breaking side).
4. **Trade:**
   - enter at the open of the next minute bar (+1 tick against us);
   - stop at the box middle; target 1:1;
   - out after 90 minutes or at the session cut (`tug_of_war.walk`);
   - MNQ $2/pt, $2 round trip.
   - Placebo twin: the opposite side at the same distance (`back_break.trade`).
5. **Per-session sums** (trade date = the session ending 17:00 ET). Sessions with no fire count 0. A session counts once its ticks, its ES ticks and its book bars exist.

## Decision (anytime-valid; checked nightly through `scripts/mining/outcome_gate.py`, which shows only counts and a verdict)
- **Evidence score:** `betting_block5` (shape `symmetric_or_right`, 1:1 payoff), bar 20, plus `placebo_difference` >= 5. Both crossed = PASSED.
- **PASSED means:** propose a paper / Sim1 trial to the user. It is not a live change by itself.
- **PARKED** at n_max = 270 sessions, meaning "no edge of $15 / trade or more".
  - Power (`evidence.n_max_sessions`): trade sd $46 (all GLX breaks, DISCOVER 2025-26), 0.68 fires a session, 55% zero sessions.
  - At a true $15: median 165 sessions, p80 270.
  - At $25: median 110, p80 140.
  - At $10: median ~300, p80 ~595, so a $10 edge will usually be PARKED.
- **One FORWARD look** is logged at registration and covers the nightly anytime-valid scoring. The e-path is stored hidden (chmod 600) and never printed while the arm is open.
- **Described only, no decision:** the RTH twin cell; FT rates; counts of breaks and fires. The board shows counts and the verdict only.

## Known limits
- The rule was picked from 2 windows x 4 cells x 2 sessions on 96 days. Its DISCOVER effect is inflated.
- The book bars are our replay of Sierra .depth (`replay_tape_state.py`). If a .depth file is missing, that session is skipped and counted as missing, not as zero.
- After the Dec 2026 roll the replay matches the depth file by the tick-store contract; a roll day with mismatched files is skipped.
- Bubbles use the user's 70-lot setting. Their frequency changes with market size.

## Amendment log
- (none)
