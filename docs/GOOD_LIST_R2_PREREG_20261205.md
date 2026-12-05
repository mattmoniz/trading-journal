# The good list, round 2: the setups never run on the long history (PREREG, row 317)

**Written 2026-12-05 13:51 ET, before any of its outcomes was read.** Family / claim `good_list_r2_20261205`. Runner
`scripts/edge_plan/good_list_r2.py`. User, 2026-12-05 ~13:40, on the plan (continuation-type setups first, both sides, execution
reworked where it clearly helps, survivors to one look at 2011-2016): "Go forit". Standing permission (2026-12-05 ~11:16): "Feel free
to modify how a particular setup is executed if you see it greatly improves the odds".

## 1. Recipe (the same as round 1, row 310)

NQ, stitched one-minute bars, 2016-09-09..2025-05-16. Each cell = one setup's trigger as the live code defines it, taken in the
setup's OWN direction at the open of the bar after the trigger bar, +-0.25 ADR20, up to 120 minutes, 1.0 point a round trip; the
statistic is targets minus stops per trade. Two-sided (a clearly negative cell says the other side is the trade). Benjamini-Hochberg
q 0.10 across all counted cells of the batch; a SURVIVOR also needs |effect| >= 0.05, both halves (split 2021-01-01) the same sign and
dollars today > 0 at ADR 637.9 on its side. 2023-01..2025-05 is printed beside every pooled figure. For a survivor only, the shape
stage tries +-0.10 / 60 min and entry 1 and 5 minutes later; a reworked form replaces the base form only at 1.5 times the dollars with
both halves (round 1's "greatly" rule). All survivors of all batches go to ONE look at 2011-2016 at the end (the user's go is given);
no batch opens it alone.

Point thresholds in the live code are written at 2026 prices; here they are scaled to the day's range (15 points = 0.03 ADR20,
5 points = 0.01 ADR20 at an ADR20 near 500). Filters that need other live state (the 30-minute trend state, day-type and order-flow
gates, per-setup suppression) are left out and named below: a cell tests the trigger, not the whole live gate stack.

## 2. Batch A: the opening and ACD family (7 counted cells)

Opening range (OR) = the first 5 minutes; live settings read from the database: A multiplier 0.25, A must hold 2 minutes.
- **OD5_GO:** the live opening call (`classifyACDOpeningCall` on the first 15 minutes against the 5-minute OR) says OPEN_DRIVE
  (one side extended by more than half the OR, the other by less than 9% of it); with the drive from 09:45.
- **OD5_PB (the live entry):** after that call, the first bar to 15:00 that closes in the pullback band at the OR edge on the drive's
  side (from 0.03 ADR20 inside to 0.01 beyond); with the drive. Left out: the 30-minute trend-state veto.
- **OD15_GO:** the 15-minute version (15-minute OR, the call on 09:30-10:14); with the drive from 10:15. The live magnitude split
  (immediate entry at 0.479 OR or more) is printed, not counted.
- **OD15_PB:** its pullback entry, same band, after 10:15.
- **A_FIRE:** price reaches OR high + 0.25 OR and does not trade back below the OR high for 2 minutes (mirror for A down), 09:35-11:00,
  the live state machine; with the A.
- **C_PAIRED:** after an A, the first bar at or after 10:00 (and after the A) that closes beyond the OR edge on the A's side; with it.
  (The live summary function marks C with hindsight of a later A; here it is causal.)
- **TRT:** after A and C one way, the first bar that closes beyond the OPPOSITE OR edge; the reversal's direction.

## 3. Batches to follow in this family (their cells are frozen in this file before each is run)

B: bracket breakout, VWAP reclaim, major pivot defended break, stack volume break, POC rotation join, stop sweep, failed sweep reversal,
failed auction. C: the level fades round 1 did not hold (Globex VWAP, weekly / monthly VWAP and opens, daily open, multi-day POC,
opening-range and IB mids), on round 1's level engine.

## 4. Power and odds

About 2,100 sessions. A cell with 500 trades sees an effect of about 0.12, with 1,500 about 0.07. My odds that batch A leaves a
survivor: about 1 in 4 (the nearest relative, the strong open at 10:00, is already on the list; the 2016-2025 read-time curve of that
rule was looked at in row 296, so OD15_GO is not fully fresh and is flagged as such).

## 5. Batch A result (look 918, 2026-12-05 13:51): nothing survives

| Cell | Trades | Targets minus stops | Won / lost | Halves | 2023-25 |
|---|---|---|---|---|---|
| OD5_GO | 883 | +0.010 | 345 / 336 | -0.011 / +0.034 | -0.009 |
| OD5_PB (live entry) | 670 | -0.021 | 229 / 243 | -0.076 / +0.041 | -0.006 |
| OD15_GO | 850 | +0.018 | 297 / 282 | -0.030 / +0.059 | +0.061 |
| OD15_PB (live entry) | 555 | +0.032 | 188 / 170 | -0.045 / +0.105 | +0.118 |
| A_FIRE | 2,110 | -0.003 | 772 / 778 | -0.028 / +0.021 | +0.010 |
| C_PAIRED | 2,018 | 0.000 | 685 / 685 | -0.016 / +0.016 | +0.011 |
| TRT | 945 | -0.002 | 263 / 265 | -0.023 / +0.019 | 0.000 |

Every q is 1.0. Neither side of any cell pays. The 15-minute drive leans positive after 2021 (+0.06 to +0.12 on 170-260 trades), in
the same direction and hours as the strong open already on the list; pooled it is +0.02 to +0.03, so it is noted, not a lead. The
live magnitude split of OD15_GO: at or above 0.479 OR +0.039 (n 489), below -0.011 (n 361). No shape stage (no survivor).

## 6. Batch B1, frozen 13:53 ET before its outcomes (3 counted cells; the same recipe and survivor rule, BH across these three)

- **BRACKET_BO:** the bracket = the highest 5-minute opening-range high and the lowest opening-range low of the previous 5 sessions
  (at least 3). The first cash-session bar after 09:35 that closes more than 0.01 ADR20 (5 points) beyond the bracket; with the break.
  Left out: the live 30-day trend-state condition (the break must agree with it).
- **VWAP_RECLAIM:** cash-session 5-minute bars and their running VWAP (typical price x bid + ask volume, the live function's
  formula). A 5-minute close on the far side of VWAP twice in a row after a close on the near side two bars earlier, and price more
  than 0.03 ADR20 (15 points) from VWAP (the live exclusion against the VWAP fade); with the cross. The live setup is short-only;
  here both directions are pooled and printed apart. Triggers of one direction at least 30 minutes apart.
- **STOP_SWEEP:** levels = overnight high / low, prior cash-session high / low, initial-balance high / low (from 10:30). Within the
  last 10 one-minute bars price went beyond the level by more than 0.006 ADR20 (3 points) and less than 0.10 (50 points), the bar
  closes back inside, and the close is more than 0.03 ADR20 (15 points) off the extreme; the reversal's direction. First trigger per
  level per session, from the 30th cash bar. Left out: the live confluence condition (another key level within 30 points).

Deferred to batch B2 because their triggers hang on more live state than one sitting can port faithfully: major pivot defended
break, stack volume break, POC rotation join, failed sweep reversal, failed auction. They stay log-only with no verdict until then.

## 7. Batch B1 result (look 919, 2026-12-05 13:54): nothing survives

| Cell | Trades | Targets minus stops | Two-sided p / q | Halves | 2023-25 | Long / short (described) |
|---|---|---|---|---|---|---|
| BRACKET_BO | 1,570 | +0.043 | 0.041 / 0.088 | +0.058 / +0.030 | +0.002 | +0.002 / +0.106 |
| VWAP_RECLAIM | 6,539 | +0.017 | 0.059 / 0.088 | +0.012 / +0.022 | +0.021 | -0.004 / +0.040 |
| STOP_SWEEP | 5,811 | +0.008 | 0.49 / 0.49 | +0.020 / -0.004 | +0.020 | -0.020 / +0.033 |

The bracket breakout is the nearest (q under 0.10) and fails the 0.05 floor; it was a short-side effect of 2016-2019 (+0.245, then
+0.064 in 2020-22 and -0.006 in 2023-25). In all three the short side wins more targets than stops (+0.03 to +0.11) and the long
side does not, but for VWAP reclaim and stop sweep the short side's dollars are below zero (-4 and -6 USD per MNQ at ADR 637.9): the
trades that reach neither barrier lose. No shape stage.

## 8. Batch C, frozen 13:56 ET before its outcomes: the level fades round 1 did not hold (12 counted cells)

Round 1's engine and form exactly (`good_list.touches` rule: a fresh touch, the FADE's side at the next bar's open, +-0.25 ADR20,
120 minutes; cash window 09:35-15:29, overnight window 18:05-07:29), two-sided, BH across the twelve.
- **GVWAP_O / GVWAP_C:** the running 24-hour VWAP from 18:00 (typical price x volume, through the previous bar), the level the live
  Globex VWAP fade trades. Because it moves with price, a touch counts only after a close at least 0.10 ADR20 away from it.
- **WOPEN_O / WOPEN_C, MOPEN_O / MOPEN_C:** the week's first print (the first week-session's own overnight is left out, the live
  no-trade window) and the month's first print (by trade-date month).
- **WVWAP_O / WVWAP_C, MVWAP_O / MVWAP_C:** the weekly and monthly VWAP as they stand at the start of the session (the live levels are
  fixed for the session), from the week's / the month's first session.
- **ORMID_C:** the mid of the 5-minute and of the 10-minute opening range, from their completion. **IBMID_C:** the mid of the initial
  balance, from 10:30.
Not in this batch (named so they are not mistaken for tested): the daily open, the 2-day POC, prior-day IB levels and the prior-day
session mid.

## 9. Batch C result (look 920, 2026-12-05 13:56) and Amendment A1, written 13:58 ET before 2011-2016 is opened

**Fading lost or was flat in all twelve cells** (targets minus stops of the fade): GVWAP_O -0.012 (n 3,066), GVWAP_C -0.023 (2,955),
WOPEN_O -0.014 (485), WOPEN_C -0.047 (919), MOPEN_O -0.076 (356), MOPEN_C +0.008 (473), WVWAP_O -0.025 (844), WVWAP_C -0.030 (937),
MVWAP_O +0.007 (441), MVWAP_C +0.003 (588), ORMID_C -0.025 (5,591), IBMID_C -0.028 (2,144). The live Globex VWAP fade's level, on ten
years, is a small loser in both sessions; in the cash session its long fades are -0.068 and its short fades +0.026 (described).

**One cell survives on the OTHER side: MOPEN_O.** Fading the month's first print overnight: -0.076 (90% -0.115 to -0.037, two-sided
p 0.0016, q 0.019 across the twelve; halves -0.091 / -0.066; 9 of 10 years negative; 24 targets / 51 stops, 281 reach neither). So
the BREAK side (with the move through the monthly open) is the candidate: about 26 USD per MNQ at ADR 637.9, 356 events on 222
sessions, half of them in a month's first three trade days. Shape: every other form agrees (-0.065 to -0.110; entering 1 or 5 minutes
later is as good, so it is not the touch bar); none reaches 1.5 times the base dollars, so the base form stands. Recount from the raw
bars: 356 of 356 events have the level inside the touch bar, the right side and the right window; first-touch brute force 40 of 40.
Across all 22 cells of round 2 this is the only survivor (0.0016 x 22 = 0.035).

**Amendment A1.** (1) The 2011-2016 look is taken NOW for batches A, B1 and C. Batch B2 (major pivot defended break, stack volume
break, POC rotation join, failed sweep reversal, failed auction) is not built; when it is, it is its own family and its own look needs
its own go. (2) ONE test on NQ 2011-02-01..2016-09-08 (round 1's window): MOPEN_O, the break side, the base form (the fade's ride at
the next bar's open, +-0.25 ADR20, 120 minutes, mean BELOW zero, one-sided 0.05). CONFIRMED = p < 0.05 and the fade's ride at or
below -0.05 and the break side's dollars today above 0. Negative but short of that = SAME DIRECTION, UNDER THE BAR. Zero or positive =
NOT SUPPORTED. Described with it: by year, the +-0.10 / 60 form, entry 5 minutes later, 2011-2025 pooled.
(3) Power: about 230 events, most reach neither barrier (spread about 0.46), SE about 0.030: z 2.5 at the screen's effect, 1.3 at half.
My odds: about 1 in 3 (round 1's lone survivor, the overnight prior-day high / low break, scored 0.000 on these same years).
(4) The check on the screen years runs first as a separate command (cv-111) and must return n 356, -0.076.

## 10. The 2011-2016 look (look 921, 2026-12-05 13:58; the check reproduced n 356 / -0.076 first; user go "Go forit") and round 2 as a whole

**MOPEN_O on 2011-02-01..2016-09-08: NOT SUPPORTED.** 275 events, the fade's ride 0.000 (90% -0.048 to +0.046), 31 targets / 31
stops, the break side's one-sided p 0.52. By year +0.047, +0.057, -0.068, -0.068, +0.042, -0.027. 2011-2025 pooled -0.043 (55 / 82).
The break through the monthly open overnight paid in 9 of the last 10 years and in none of the pattern's earlier five and a half: one
period only, the same outcome as round 1's lone survivor. It stays a forward-only lead (the app already logs every monthly-open
touch, so the break side can be counted from those rows without a new detector).

**Round 2 so far: 22 cells, no setup joins the good list.** Batch A (the opening and ACD family, 7 cells): flat on both sides.
Batch B1 (bracket breakout, VWAP reclaim, stop sweep): nothing over the floor; the bracket breakout was a short-side effect of
2016-2019. Batch C (12 level fades round 1 did not hold): the fade lost or was flat in all twelve, which makes 28 of 28 level-fade
cells across both rounds with no fade edge; the live Globex VWAP fade's level is a small loser on ten years in both sessions.
Things seen on the way, described only: the short side of the three B1 setups wins more barriers than it loses (+0.03 to +0.11)
while the long side does not; the 15-minute opening drive leans positive after 2021 (+0.06 to +0.12 on 170-260 trades), the same
hours and direction as the strong open.

**Not tested, so no verdict:** batch B2 (major pivot defended break, stack volume break, POC rotation join, failed sweep reversal,
failed auction: its own family when built), the daily open, the 2-day POC, prior-day IB levels and the prior-day session mid; the
live gate stack around any trigger (trend state, confluence, day type, the day switch); ES. The 2011-2016 look is spent for family
good_list_r2_20261205.

**Autopsy.** A trigger taken on its own, on either side, at the next bar, with a symmetric stop and target, has no edge in this
library on ten years. What the long history has supported are a few continuation effects at session-structure moments, each tied to a
period. If the library's setups carry anything it is in what the live gates select (the day switch, confluence), which only the
recorded fires can show (row 316's replay: neutral for the fades) and the forward tests can prove.
