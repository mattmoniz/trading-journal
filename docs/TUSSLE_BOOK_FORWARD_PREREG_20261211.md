# Forward paper log: RTH tussle breakouts that ATE THROUGH the book vs ones that were PULLED (row 468): pre-registration

- Family / claim: `tussle_book_forward_20261211`.
- Script: `scripts/tape_state/tussle_book_forward.py`.
- Frozen 2026-12-11 22:30 EST. The forward window opens with the 2026-12-14 session (the first session after this freeze).
- Paper only: no orders, no Sim1. Nothing is re-fitted.

## Why
- **The user** (2026-12-11 night) asked whether the TapeLens readings (pulling, stacking, the bar colors) were part of the tussle trades, and whether they would help. They were not: rows 466 and 467 used trade prints only (2016-2026), and the order book is recorded only since 2026-07-24.
- **Row 467:** print-based flow inside the tussle only echoes where price sits in the box (74% "calls the side" = 75% from position alone). The order book shows what prints cannot: whether the broken side STEPPED AWAY (pulled, an easy move) or was EATEN THROUGH (real size).
- **User, same night:** "Sure paper log it but I'm not done with this model."
- **Described before this freeze** (look 1215, row 453, Jul-Dec 2026, 73 RTH days, 211 breaks, 15-min window):
  - pulled + bubbles: follow-through 37% (71 breaks);
  - pulled only: 35% (68);
  - bubbles only: 42% (41);
  - neither: 58% (31).
- That is "not pulled" ahead, on few breaks that were already seen. Only forward days can judge it.

## Frozen rule (imported code: `box_break_forward.day_breaks(extra=True)` -> `back_break.py` v2 + `whole_story.book_feats`; `tussle_scaled_bracket.trade`)
1. **Tussles and breakouts** exactly as rows 453 / 454 / 466: a contested 20-minute box; a breakout = a minute close beyond the box by 0.25 × its height. Context comes from the 30 prior trade dates.
2. **RTH breakouts only** (decision 09:30-16:00 ET).
3. **The print flow agrees** (row 466): OI_EP > 0, ROUNDS > 0 and EDGE > 0, each signed by the breakout side.
4. **FIRE = the book was EATEN THROUGH, not pulled:**
   - PULL_BAL over the TapeLens 500-volume book bars of the 15 minutes before the decision, signed by the breakout side, is ≤ 0. That means the side being broken did NOT cancel more than the other side.
   - Missing book bars count as no fire, and the breakout is logged as "no book".
5. **Trade (the user's ADR-sized bracket, row 466 B1):**
   - enter at the next minute's open, paying 1 tick;
   - stop and target each 0.10 × ADR20 (prior days only);
   - out at 90 minutes or the session cut;
   - MNQ $2/pt, $2 round trip.
   - Placebo twin: the opposite side, same bracket.
6. **Per-session sums** of fires (0 when none). A session counts once its ticks, ES ticks and book bars exist.

## Decision (anytime-valid; nightly through `scripts/mining/outcome_gate.py`: counts and a verdict only, the e-path hidden)
- **Evidence:** `betting_block5`, shape `symmetric_or_right`, bar 20, plus `placebo_difference` ≥ 5. Both crossed = PASSED.
- **PASSED means:** propose a paper / Sim1 trial to the user. It is not a live change by itself.
- **PARKED** at n_max = 305 sessions, meaning "no edge of $15 / trade or more".
  - Power (`evidence.n_max_sessions`): trade sd $52 (row 466 RTH B1, all-agree), about 0.69 fires a session, about 50% zero sessions.
  - At $15: median 180 sessions, p80 305.
  - At $25: median 115, p80 150.
  - At $35: median 95, p80 115.
- **One FORWARD look** is logged at registration.
- **Described only (no decision), stored per breakout:**
  - the PULLED arm (same trade, PULL_BAL > 0);
  - the gold bracket (0.10 / 0.30 E to the cut) for both arms;
  - STACK_BAL, BIG_PULL_NET, ABSORB_NET, REFILL_NET, DEPTH_IMB, FLOW;
  - bubbles; and "no book" counts.
  - The board shows counts only.

## Known limits
- The "not pulled" lean was seen on 73 days before this freeze, and it is a selected cell. Expect a smaller true effect.
- The book bars are our replay of Sierra .depth (`replay_tape_state.py`). A missing .depth means that session is skipped, not counted as zero.
- The print-flow filter keeps about 73% of RTH breakouts (row 466), so it is a light filter.

## Amendment log
- **A1, 2026-12-11 22:35 ET (before any forward session; FORWARD_FROM 2026-12-14 unchanged, no forward outcome seen).** The power above assumed 0.69 fires a session, but the counts-only dry run and recent sessions show fewer.
  - RTH box breakouts since October run about 1.43 a day (not 2.77), so fires are about **0.354 a session** (Poisson, about 70% zero sessions).
  - Re-run of `evidence.n_max_sessions` (sd $52, bar 20):
    - $15: median 270, p80 485.
    - $20: median 175, p80 290.
    - $25: median 140, p80 210.
    - $35: median 112, p80 145.
  - **n_max stays 305 sessions.** A PARK now means "no edge of **$20** / trade or more" (not $15). The script is unchanged.
  - The dry run on 2026-12-03/04 (counts only, before the window) found and fixed a bug: row 454's own `fire` column shadowed this rule's flag. Selftest 7/7 after the fix.
