# Poor session highs / lows: touch-and-extend (Test 1) and approach-to-target (Test 2), preregistration

Register row 438. Family / claim `poor_extremes_touch_target_20261210`. Written 2026-12-10, FROZEN before any outcome is read. Script to be built: `scripts/edge_plan/poor_extremes_touch_target.py`.

## Why

The trader (2026-12-10): "Let's test the session, poor session high and low as a target", then chose "tes 1 nd 2" from Neon's critique (J287, `scratch/hydrogen_queue_reports/J287.md`). Row 82 (run 2026-11-24, NQ RTH 2023-04..2025-05-16) asked whether the next session revisits a poor extreme more than a clean one. Raw it did (63-69% against 51%), but only because poor extremes sit nearer the next open; at the same distance the gap was -2 to -8 points, on 50 poor extremes (36 highs / 14 lows), detectable gap 23 points. Neon showed that test asked the wrong question for the mechanism, and that my first redraft had four biases (exit one tick before the stops, neither-scored-0, side mix against a coin, dollars across a 6x range change). This plan follows Neon's redesign.

## Mechanism: who is forced to trade, and when

A poor high (flat top, no single-print tail) is an auction that stopped without a responsive seller's excess. Shorts who sold the flat top keep buy-stops just above it; breakout traders keep buy-stop entries there. When price returns to the level, those stops are the forced buyers (mirror for a poor low). A clean high (single-print tail) had a real seller, so fewer resting stops sit just above it and a fade there has a real seller behind it.

Prediction 1: on a return to the level, price extends beyond a poor extreme more often than beyond a clean one (a fade at a poor extreme loses more).
Prediction 2: a move already heading toward a poor extreme reaches it (and prints through it) more often than the same move toward a clean extreme of the same distance.

## Data and windows

- `scratch/stat_model/stitched_1m_NQ.parquet` and `stitched_1m_ES.parquet` (minute bars, stamped at START, cv-118); roll days (`roll`) and the session after each roll excluded; half days excluded.
- Discovery: sessions 2016-10-03..2020-12-31 (never read for this idea).
- Confirmation: 2021-01-01..2023-03-06, ONE look, only on the trader's go, only if discovery passes. 2023-03-07..2025-05-16 was spent by row 82. Sealed 2025-05-17..2026-06-14: never read.
- Bars after 2023-03-06 are never loaded by this script (assert).

## Definitions (reuse row 82's code, hr-022)

- RTH profile 09:30-16:00 ET, thirteen 30-minute periods A..M (row 82's `classify_rth_tpo`, imported or copied verbatim with a parity test against row 82's examples). Sensitivity, reported only: 09:30-16:15.
- ADR20 = mean RTH high-low of the prior 20 sessions (excluding the session itself).
- POOR (primary): at least 2 periods reach within `tol` of the session extreme, tol = 0.010 x ADR20, floored at 1 tick. POOR at 0.005 x ADR20 (floored at 1 tick) is reported only; the dry prints the tick size of both tolerances by year (Neon: the floor binds in 2016-17).
- CLEAN: exactly 1 period reaches within tol of the extreme AND the single-print tail is at least 0.02 x ADR20. Everything in between = AMBIG, excluded.
- Descriptive only (no test): late (K/L/M involved) against early; 3+ periods against 2.
- Weak highs (single print stopping at another reference) are out of scope; a null here says nothing about them.

## Test 1 (primary H1): touch and extend

- Candidates: every RTH extreme (high and low, POOR or CLEAN) of session D, followed for sessions D+1..D+5 while unrepaired. Repaired = any later bar trades 1 tick beyond it; the candidate dies at its first touch whatever happens.
- Touch = the first minute bar, from 18:00 of session D+1 onward, whose high reaches the extreme (low for a low). Touches after 15:30 ET, and in the 16:00-18:00 gap, are not scored (dropped and counted).
- Gap-through: if the touch bar's OPEN is already beyond the extreme, the touch is scored from that open but flagged; reported with and without (primary: excluded, cv-019).
- Outcome, from the extreme price, walking from the bar AFTER the touch bar (the touch bar's own path is unknown): EXTEND if price trades k beyond the extreme before k back inside; REJECT if the reverse; k = 0.15 x ADR20 (of session D+n). Same-bar both = REJECT (against the hypothesis). Neither by 15:59 of that session = mark-to-market at the 15:59 close in R units, capped at +-1. Score in R: EXTEND +1, REJECT -1.
- Statistic: mean R(POOR) - mean R(CLEAN), computed WITHIN side (highs against highs, lows against lows) and within strata of age (1 session / 2-5 sessions) x touch time (overnight 18:00-09:29 / RTH 09:30-15:30); the pooled number weights the two sides 50/50 and the strata by POOR count.

## Test 2 (primary H2): approach to target

- Candidates: session D-1's RTH extremes (POOR / CLEAN), untouched through the trigger.
- Trigger: the first minute of session D whose close is beyond the 09:30-10:00 opening range on the side of the extreme (close above OR high for a high), between 10:00 and 14:00 ET, with distance d from that close to the extreme in [0.15, 0.50] x ADR20. One trigger per extreme.
- Entry reference = the next bar's open. Outcome: TARGET if price trades at the extreme + 0.02 x ADR20 (a repair print through it) before it trades d below the entry (mirror for lows); STOP the reverse; same bar both = STOP; neither by 15:59 = MTM R capped +-1. R: TARGET +(d + 0.02 ADR20)/d, STOP -1.
- Statistic: mean R(POOR) - mean R(CLEAN) within side and within strata of d (two bands: 0.15-0.30, 0.30-0.50) x overnight return sign ((RTH open - prior RTH close) toward or away from the extreme); pooled as in Test 1.

## Testing

- Pool NQ and ES; the bootstrap resamples 5-trading-day calendar blocks shared by both markets (same-day NQ and ES never independent), B = 10,000, seed 20261210. One-sided p (POOR > CLEAN).
- Family = {H1, H2}, Holm at family alpha 0.10. A test passes discovery if its Holm-adjusted p < 0.10, both chronological halves of discovery (split at 2018-11-30) show the same sign, and NQ alone shows the same sign.
- Money (reported, not tested): mean R net of cost, where cost in R = 2 points / (k or d in points) on NQ (4 dollars a round trip), and the same at today's ADR20 (from the last explore session, not the sealed window) to show what it is worth now.
- Placebo (reported): the same H1 walk at a random price level of the same distance class (a random level inside session D's range at 0.1 x ADR20 below the extreme, not touched since) to show the base EXTEND rate of any touched level.

## Power gate (outcome-free dry, before any look)

The dry prints, by year and market: counts of POOR / CLEAN / AMBIG per side, tolerances in ticks, overnight-repair rate, Test 1 touches (POOR / CLEAN, by stratum), Test 2 triggers, dropped / gap-through counts, and the blind MDE80 in R for each test (one-sided alpha 0.05, worst-case variance of an R score bounded by 1, effective N from the 5-day blocks). RULE: a test whose discovery MDE80 is above 0.25 R (about a 12-point gap in a 50/50 race) is NOT run; it is reported as "cannot be resolved on this data" and the plan returns to the trader. If both fail the gate, no look is spent.

## Words fixed now

- Discovery pass (both rules above): "LEAN, discovery only"; the confirmation look is then offered to the trader with its stated power.
- Discovery fail with MDE <= 0.25 R: "NOT SHOWN at the size we could see (MDE stated)". With co-025: a second powered null retires the idea.
- Right sign but not significant: "NOT SHOWN, right sign (lean)" - no paper flag on discovery alone.
- Nothing here reaches Sim1; a confirmed pass becomes a paper context flag (don't fade a poor extreme / hold a target through it) first.

## Next step tree

- H1 or H2 passes discovery -> offer the one confirmation look (2021-01..2023-03-06) with its power -> pass -> paper flag on the board, forward counts only.
- Both null at good power -> record; the poor-extreme idea is one powered null from retirement (row 82 was underpowered, so it does not count as the first).
- Power gate fails -> the trader decides: add RTY / extend to 2010-16 (vault, needs the go) or park.
- Failure autopsy: register row 438's last column.

## Addendum 1 (2026-12-10, Claude, after the outcome-free dry, BEFORE any look)

Hydrogen J288 built `scripts/edge_plan/poor_extremes_touch_target.py` (report `scratch/hydrogen_queue_reports/J288.md`). Two changes after its dry:

1. Resolution floor (hr-044). The dry showed the 1-tick floor binding on ES in 241 of 241 sessions of 2017 (0.010 x ADR20 below one tick, so 'flat' and the 0.02 ADR20 'tail' were each one tick: not a TPO shape). A session's extremes are candidates only when 0.010 x ADR20 >= 2 ticks (the clean tail is then >= 4 ticks); later sessions still serve as the touch / tracking path. This removes most ES before 2020 and part of NQ 2016-17.
2. Power formula. The dry deflated variance by (5-day blocks with an event) / (events), treating every event in a week as one; 2056 events counted as 218. Replaced, outcome-free: events sharing a date, side and arm (NQ and ES on the same day) count once. The run's bootstrap is unchanged (5-day blocks).

Dry after both changes (selftest 15/15): H1 912 touches (POOR 117 / CLEAN 795), MDE80 0.288 R -> FAILS the 0.25 R gate. H2 301 triggers (POOR 24 / CLEAN 277), MDE80 0.563 R -> FAILS. Per the gate, no look is spent; the choice returns to the trader.

## Addendum 2 (2026-12-10, on the trader's go "thats fine do that and add russell", BEFORE any look)

1. H2 is DROPPED (dry MDE80 0.56 R even with Russell: 46 poor triggers). Reported as "cannot be resolved on this data"; not run, not in the family.
2. The family is H1 alone: one-sided alpha 0.10 (FAMILY_ALPHA); the power gate for H1 is computed at that alpha. The ledger look logs 1 test.
3. Russell (RTY, `scratch/stat_model/stitched_1m_RTY.parquet`, from 2017-06-08, tick 0.10) is pooled with NQ and ES under the same rules (resolution floor of addendum 1 in its own ticks; blocks shared by date). "NQ alone same sign" stays a pass condition.
4. Dry after 2 + 3 (selftest 15/15): H1 1347 touches (POOR 189 / CLEAN 1158), eff ratio 0.629, MDE80 0.213 R -> PASSES the 0.25 R gate.
5. REPORTED ONLY (no test, no pass / fail), the trader's chart of 2026-12-10: OVERNIGHT poor highs / lows. Overnight profile = 18:00-09:30 ET in 30-minute periods; only ACTIVE periods (18:00-21:00 and 03:00-09:30 ET, 19 periods) count for the shape, and the overnight extreme must print in an active period, else not a candidate. POOR = >= 2 active periods within 0.010 x ADR20 of the overnight extreme (floor of addendum 1); CLEAN = exactly 1 and the next active period's extreme at least 0.02 x ADR20 away; else AMBIG. Candidates are followed from 09:30 of the same session through D+5 exactly as H1 (first touch, k = 0.15 x ADR20, same scoring); a touch before 09:30 cannot occur by construction. Reported: counts, POOR - CLEAN mean R with its own block bootstrap p, by market. It is computed in the same single look as H1.
