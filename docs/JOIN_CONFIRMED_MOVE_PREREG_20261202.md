# Join a confirmed move when there is room left: pre-registration (row 250)

Status: DRAFT 2026-12-02, amended after the J196 design critique (AMEND; section 10), before any outcome of this rule was computed or read.
Freezes after the build review (section 9).
Family: `join_confirmed_move_20261202`. Claim: `join_confirmed_move_20261202`.
User (2026-12-02): "I have no idea how to trade with this. Like, when, what's the trigger?", "do I wait for the move to become apparent and
just hop on", then (after row 249) "Next build: your 'join a confirmed move with room left' trading rule, now with this break probability
as a pre-registered input."

## 1. Question
When price breaks the session part's high (or low) so far, is joining that break in its direction, held up to 2 hours, profitable after
costs, and is it better on the breaks where (F1) the row-249 break probability was above the part's usual rate and / or (F2) there was room
left in the usual range for the part? Direction comes from the break itself (no ROC, user 2026-11-24); size inputs only from tested forecasts.

## 2. Data and windows
- Bars: `scratch/stat_model/stitched_1m_{NQ,ES}.parquet` (start-stamped, cv-118). Forecast points: v3 T5A walk-forward OOS
  `scratch/stat_model/v3/t5a_preds_{NQ,ES}.parquet` (`pred_model`) with `events_{root}.parquet` times.
- Break probability p: row 249 model B, WALK-FORWARD by fold as in `t5a_break_inside.py` (imported: labels, design, walk_forward; hr-022).
  Each fold's base rate per part = the break rate of its own training rows.
- Discovery: 2021-01-01..2024-12-31 (EXPLORE, the tested window).
- Post-discovery hold-out: 2025-01-01..2026-11-30, EXPLORE and NOT sealed (row 249's look 787 read break labels there and v3 / T5A read its
  price ranges). Run ONCE, only for discovery survivors, with model B and the base rates FROZEN at folds < '2025' (fit on data
  <= 2024-12-13). It can show a rule holding out on later data; it cannot confirm it.
- True confirmation is prospective: the forward SHADOW logger from its start date (section 6).

## 3. Trades (fixed now)
- Parts: RTH 09:30-16:00, Globex 18:00-09:30 (row 249: part of the bar). Scheduled ends from `scratch/stat_model/halt_calendar_NQ.csv`
  EARLY_CLOSE rows (never the realised last bar): 13:14 last bar = RTH ends 13:15; 12:59 (CME holiday half day, no NYSE cash) and 09:14
  (Good Friday) = NO RTH part that day (as `break_inside_live.py`); 09:14 = Globex ends 09:15. Otherwise RTH 16:00, Globex 09:30.
  A part whose first bar starts > 5 minutes late is skipped (roll evenings; 0 cases 2021-26 per J196).
- Break bar: a closed 1-minute bar of the part whose high > the high of all EARLIER bars of the part (long) or low < their low (short), at
  least 30 minutes after the part start (RTH bar starts from 10:00, Globex from 18:30) and with >= 120 minutes from its close to the scheduled
  part end. A bar breaking both sides is skipped. R = range of the part's bars BEFORE the break bar (prevH - prevL).
- Inputs at the break: the latest same-part T5A point with decision_ts <= the break bar's close and <= 120 minutes old: its pred_pts =
  exp(pred_model) x ADR20 and its p. NO such point = NO trade in ANY arm (all arms share one base population).
- Population: per (day, part), the FIRST eligible break that has such a point. U trades it. F1 / F2 / F12 are TAKE / SKIP gates on that
  same break (never a later break), so every arm's trades are a subset of U's with identical entries.
- Entry: market at the NEXT bar's open, plus slippage against: REALISTIC 1 tick; STRESS 3 ticks RTH / 4 ticks Globex (house
  `scripts/msm/fills.py`; its 90 s delay cannot be modelled on 1-minute bars, stated).
- Stop: entry -/+ round_to_tick(0.5 x pred_pts), minimum 1 tick; active from the entry bar; a later bar opening beyond it fills at its
  open (cv-030); stop fills get the same slippage as entry.
- Exit: the stop, else the close of the bar 120 minutes after entry, else the scheduled part end's last bar close. No target.
- Costs: NQ traded as MNQ $2 / pt, $2 round trip; ES as MES $5 / pt, $2 round trip (`server/config/instruments.js`, train_v2 POINT_USD).

## 4. Arms
- U: every population break.
- F1: p >= the fold's base break rate for that part.
- F2: room left = expected part range (prior 20 sessions' mean of the same part, `t5a_break_inside.part_ranges`) - R >= 0.5 x pred_pts.
- F12: F1 and F2 (the user's rule).

## 5. Tests (discovery, NQ, each part separately: hr-002; Globex judged on its own, hr-039)
- 6 tests: F1, F2, F12 x {RTH, GLOBEX}: mean net $ / trade (REALISTIC) > 0, one-sided, 5-day-block bootstrap (10,000, seed 250),
  Holm m = 6 at 0.10. U is descriptive only (it cannot trigger anything by itself).
- A SURVIVOR also needs ALL of: both halves (2021-22, 2023-24) > 0; ES same arm and part > 0; STRESS mean > 0; mean > the random-direction
  placebo's 95th percentile (cv-029: same entries, stops, exits, direction from a seeded coin, 200 draws); n >= 100.
- Reported, not tested: U per part; TAKE minus SKIP of each filter on U's trades (the filter's own effect, same entries); points and $;
  win rate, average win / loss, exit mix; per year; F1 split by the point's age (0 = the break bar itself is the T5A point, so p is about the
  post-break range; > 0 = an earlier point); RTH split 10:00 bar breaks vs later (a 30-minute opening-range effect is not "waiting for a
  confirmed move"); the placebo on ES too.
- Hold-out (section 2, survivors only, once): same arm and part, frozen model: mean net $ > 0 at one-sided p < 0.05, STRESS > 0, above
  its placebo p95.
- MDE: 2.97 x block-bootstrap SE (Holm rank 1, 0.10 / 6, 80% power), in $ / trade and in ADR20 units (pts / median ADR20).

## 6. Verdicts and next steps
- Survivor that HOLDS OUT on 2025-26: a forward SHADOW logger of the rule on the live T5A scorer (Brk chip inputs + a live break detector),
  counts only until its read (100 trades or 3 months, whichever first); CONFIRMED only by that forward read. Never Sim1 orders without
  hr-031 + hr-073 (trade-prevention family check) + the user's go.
- Survives discovery, fails the hold-out: NOT CONFIRMED, park with the effect sizes; the forward logger may still log (no orders).
- Nothing survives: NOT SHOWN, state the MDE in $ and ADR20 units; co-025 retirement credit only if the MDE <= 0.015 x ADR20.
- Failure autopsy (co-022): is U itself negative (first breaks fade)? Do the filters move it (TAKE minus SKIP)? Is any RTH effect only
  the 10:00 opening-range bar? Globex vs RTH opposite signs = hr-039 again, reported as such.

## 7. Guards
- No lookahead (hr-020): break known at its bar's close; entry at the next open; p / pred_pts from a point at or before that close;
  expected range from prior sessions; walk-forward fits on earlier folds only; scheduled (not realised) part ends.
- Ledger: ONE EXPLORE look (tests = 6, discovery window) before any trade outcome; the hold-out is a second EXPLORE look (tests = number
  of survivors), only if survivors exist.

## 8. Power (stated before the look)
About 990 RTH and 1,000 Globex discovery part-days with a point (J196 counts), one U trade each; F12 fewer. The MDE is reported (section 5).

## 9. Reviews
J196 design critique (AMEND, applied, section 10) -> build fixes -> --dry (counts) + synthetic simulator checks -> review-only pass of the
build -> FREEZE -> ONE discovery look.

## 10. Amendment log
- 2026-12-02 J196 (design critique, before any outcome): hold-out relabelled EXPLORE (not sealed) with a frozen < '2025' model; scheduled
  part ends from the halt calendar, CME-holiday / Good-Friday days have no RTH part; R = pre-break range; one base population, F arms gate
  U's first break (paired TAKE / SKIP); STRESS 3 / 4 ticks; stop rounded to tick; ES at MES $5 / pt; placebo p95 is a pass gate (and on
  ES); MDE 2.97 x SE in $ and ADR20; age-0 and 10:00-bar splits; verdict names (HOLDS OUT vs forward CONFIRMED).
- 2026-12-02 J197 (review-only pass of the build, FIX, applied): looks filed under this row's own family / script / prereg (they would have
  gone to row 249's family); 2025-01-09 (closed 09:30, 09:29 EARLY_CLOSE row) has no RTH part; bars grouped once per part for the
  simulator (no numerical change; synthetic checks identical). Freeze waits for the user-requested Opus xhigh review of the day.
