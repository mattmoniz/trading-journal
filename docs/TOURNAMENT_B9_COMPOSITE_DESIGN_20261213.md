# Tournament B9: a combined challenger built from what the tournament has shown (design, NOT BUILT)

Written 2026-12-13 14:52 ET for the user's sign-off (register row 491). Nothing here is live, slotted or built.
Basis: row 490 diagnostic (look 1370, `scratch/lab/b0_vs_random_diagnostic/report.md`) and the layer-overlap check
(look 1371, `scripts/fire_sim/b9_composite_overlap.py`, `scratch/lab/b9_composite/overlap.json`).

## 1. What the diagnostic found (row 490)
B0 loses to its day-matched random placebo in both windows because of WHICH days each setup unit is on.
- Trades B0 took: replay -$8.73 a trade (945), forward -$16.82 (97). Fires it benched: -$1.68 (7,598) and -$1.31 (1,448).
- First fire of a unit-day, ON minus benched: replay -$7.71 (95% CI -27.82 .. +13.90, spans zero), forward -$85.76
  (95% CI -159.60 .. -13.19; 52 ON vs 37 benched unit-days, positive benched days on 8 of 12 sessions).
- LEAD (both windows, replay N >= 20, survives dropping the best and worst day): a unit does worse the day AFTER a winning day.
  B0's taken trades after the unit's previous ON day won: replay -$14.76 (354), forward -$104.75 (24). After a losing or flat
  day: -$3.71 (508) and +$13.41 (69). The same shows in the whole candidate pool, not only B0's picks (first fire after a
  winning first fire -$7.65 / -$22.20; after a losing one -$2.85 / +$15.12), so it is a property of the setups, and the S2
  switch, which turns a unit on after good days, selects into it.
- Also LEAD: long ON runs (4-7 and 8+ consecutive ON days) lose in both windows; fresh ON days (run 1-3) do not lose forward (thin).
- Not a lead: time of day, session / style / side (forward cells too thin or signs disagree).
- Found on the way: `daily_lean_skip.lean_at_fires` reads `fired_ts` (America/New_York wall clock, no zone) as UTC, so slot B6
  uses the lean known about 4-5 hours before each fire. No lookahead (it is staler, not fresher). 588 of 5,780 skip decisions
  differ from the intended rule. Decision flagged (`b6_lean_clock_20261213`).

## 2. Layer-overlap check (context only; the replay is in-sample for the VIX1D and lean layers)
Net dollars, max drawdown, trades. Replay 2026-07-09..11-25, forward 2026-11-26..12-11. Parity: B0, B3, B4, B5, B6 rows equal the board.

| Book | Replay net | DD | N | Forward net | DD | N |
|---|---|---|---|---|---|---|
| B0 (S2 switch) | -5,358 | 13,920 | 970 | -1,498 | 3,358 | 125 |
| S2 + refire cooldown (B4) | -6,343 | 13,909 | 884 | -1,202 | 2,974 | 121 |
| S2 + VIX1D stand-down (B5) | -1,509 | 9,483 | 634 | -664 | 1,952 | 87 |
| S2 + lean skip (B6, as it runs) | -1,132 | 9,641 | 542 | -502 | 2,968 | 99 |
| Slow tier, no day timing (B3) | -3,241 | 8,216 | 1,040 | -602 | 2,493 | 161 |
| Tier + VIX1D | -1,252 | 5,869 | 634 | +419 | 1,691 | 89 |
| **Tier + lean skip (as it runs)** | **+319** | 5,379 | 568 | **+745** | 1,906 | 122 |
| Tier + lean skip (clock corrected) | +1,513 | 4,927 | 568 | +87 | 1,673 | 124 |
| Tier + cooldown | -3,581 | 8,149 | 900 | -526 | 2,417 | 157 |
| Tier + VIX1D + lean | -1,477 | 4,980 | 334 | +1,279 | 1,072 | 73 |
| Tier + VIX1D + lean + cooldown | -727 | 3,900 | 291 | +1,190 | 1,194 | 73 |
| S2 + VIX1D + lean + cooldown | +387 | 5,578 | 333 | -14 | 1,302 | 71 |

Reading: the layers are not additive. The VIX1D and lean layers remove many of the same fires (207 shared of 481 / 546), and stacking
both on the tier flips sign between replay (-1,477) and forward (+1,279). The cooldown adds nothing on the tier. The only combination
positive in both windows that also stays inside the tournament's 3-layer cap is tier + lean skip. Every positive number here is small
(+$0.6 to +$6 a trade), in-sample for the lean layer in the replay, and not a result.

## 3. Proposal
**B9 = slow tier setup choice (B3's layer) + off-for-the-day + $1k DLL + daily lean skip.** Three layers, inside the frozen cap
(`MAX_GATING_LAYERS = 3`), so no rule of the tournament changes; it needs one amendment that allows a challenger to replace two layers
at once (day switch and the third layer) and says what promotion replaces (both).
- Lean clock for B9: the corrected clock (the rule as designed: latest 4-hour lean no older than 5 h). The evidence does not separate
  the two clocks; the corrected one is the rule that was meant and uses fresher information.
- Judged like every slot: forward sessions after its slot start only, same kill / promote / Holm rules, disagreed fires vs B0.
  Expected about 10-12 disagreed fires a session (tier alone is 11), so the 25-fire / 15-session promote floor is reachable in 3 weeks.
- Not in B9: VIX1D stand-down and refire cooldown (kept running alone in B5 / B4).

**Second candidate from the diagnostic, as its own row and slot later (B10): "rest a unit the day after it wins".** It is the direct
test of the row 490 lead. It was found on this data, so it gets a frozen rule, an engine layer and forward-only judging; no replay
number for it is computed before that registration.

## 4. Order of work (hr-031, three phases)
1. User sign-off on this design (B9 as above; B10 yes / no; B6 clock decision).
2. Design critique (one reviewer, outcome-free) -> Amendment 10 text frozen -> build: `build_challenger_book_spec` two-layer overlay,
   lean clock fix behind a parameter (B6 unchanged unless the user says otherwise), tests, dry run on a state copy reproducing B0-B8 exactly.
3. Review-only pass, then slot from the next session.

## 5. Next-step tree and failure autopsy
- PROMOTE_READY -> report to the user; promotion replaces B0's day switch and third layer (Sim1 roster changes are a separate user decision).
- KILL (z < -1.5 or drawdown worse by more than $500 at 12+ disagreed fires) -> autopsy in the state file; the tier and the lean skip keep running alone in B3 / B6.
- Neither by 40 sessions -> park with the numbers; no re-tuning of the same pair.
- If B3 alone is killed first, B9 keeps running: it is judged on its own disagreed fires.
