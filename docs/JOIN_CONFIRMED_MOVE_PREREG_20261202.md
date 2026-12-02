# Join a confirmed move when there is room left: pre-registration (row 250)

Status: FROZEN v3 2026-12-02 (the commit that adds this line): J196 + J197 + Opus xhigh redesign (section 11, which OVERRIDES sections 3-5) + J198 fixes (section 12).
No outcome of this rule computed or read.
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

## 11. Redesign v3 (Opus xhigh review 2026-12-02, section C; applied before any outcome; overrides sections 3-5 where they differ)
Why: outcome-blind counts showed F1 takes 99.6% (RTH) / 99.4% (Globex) of U's trades and F2 89% / 99% (price sits at the edge at a break,
so p ~ 0.99): six Holm tests were U counted three times. 42% of RTH / 22% of Globex "breaks" were wicks that closed back inside, not the
user's "wait for the move to become apparent". 31% of RTH breaks were the 10:00 opening-range bar, a window ODTE_ORB already read for
2023-24. And bar-open entries ignore the measured live lag (cv-121).
- Break (PRIMARY): a 1-minute bar that CLOSES beyond the high (low) of all earlier bars of the part (house ODTE_ORB / cv-128 rule).
  RTH break bars from 10:30 ET (bar start >= 10:30); Globex from 18:30. All other eligibility as section 3 (scheduled ends, 120 min left,
  same-part T5A point <= 120 min old for pred_pts; one population = the first such break per part-day).
- Entry (tick-resolved, `scratch/stat_model/ticks/<root>/<date>.parquet`): the first trade at or after the break bar's close + 12 s (the
  measured p50 lag of a tick-level live detector, `scratch/fire_sim/live_lag.json` sidecar family) priced 1 tick worse (REALISTIC);
  LAG90: the first trade at or after close + 90 s (a minute-bar detector's lag) priced 1 tick worse; STRESS: the +12 s entry with
  3 / 4 ticks (RTH / Globex) on entry and exit. Stop, time exit and costs as section 3; the bar walk starts at the bar containing the entry
  tick (the stop can trigger on that bar only by ticks after the entry: checked on the bar's high / low conservatively, i.e. if the entry
  bar's range reaches the stop the trade is stopped).
- Tests: Holm m = 2: U_RTH and U_GLOBEX, mean net $ / trade (REALISTIC) > 0, one-sided, 5-day blocks. SURVIVOR also needs: both halves
  > 0, ES same part > 0, STRESS > 0, LAG90 > 0, above the random-direction placebo p95, n >= 100.
- The user's filters become DESCRIPTIVE (no test): U's mean $ by tercile of (a) the break probability from the latest point at least
  30 minutes BEFORE the break ("a break was expected"), (b) room left / pred_pts, (c) the T5A size percentile vs the usual for that time;
  any tercile pattern that looks useful is a new prereg for the forward log, never a claim here.
- Reported: 2021-22 RTH separately (fresh for this kind of rule; 2023-24 RTH overlaps what ODTE_ORB read), wick-break version (the old
  rule) as a descriptive contrast, exit mix, per year.
- Hold-out 2025-01..2026-11 as section 2 (EXPLORE, survivors only, frozen model; only matters for the descriptive terciles).
- MDE stated in $ and ADR20 units; a null earns no co-025 credit unless MDE <= 0.015 ADR20.
- Next: Hydrogen High review-only of the v3 build -> freeze -> ONE discovery look (tests = 2).

## 12. J198 (review-only pass of the v3 build, FIX, applied before the look)
- size_hour_rank made causal: percentile vs EARLIER sessions' points of the same ET hour only (expanding, >= 20 prior values; it had
  ranked over all 2020-26 dates); carried through the point merge (no timestamp reindex).
- Guards: a part with no entry ticks reports n = 0; rth_2021_22 only on discovery; the entry tick must fall inside a bar of the part.
- Terciles record their coverage: Globex p_early exists for only ~16% (NQ) / ~19% (ES) of nights (most Globex breaks come right
  after 18:30, before any point 30 minutes earlier); those terciles describe late-breaking nights only.
- Re-checked: --dry counts identical (NQ 899 RTH / 1,002 Globex; ES 908 / 1,001); synthetic simulator cases identical; causal rank
  unit test (no future dependence).

## 13. Result (look 790, 2026-12-02, discovery 2021-24; `scratch/stat_model/next_tests/join_confirmed_move.json`): NOT SHOWN, no survivor
| Part | NQ net $ / trade | p (Holm) | halves | STRESS | LAG90 | placebo p95 | ES | Verdict |
|---|---|---|---|---|---|---|---|---|
| RTH (close-beyond, from 10:30) | +4.85 (n 899) | 0.13 (0.26) | +5.44 / +4.26 | +2.88 | +3.49 | +4.71 | -2.28 | fail: not significant, ES opposite sign |
| Globex | -4.48 (n 987) | 0.99 | -4.96 / -3.99 | -7.24 | -3.00 | -1.54 | -6.58 | fail: negative, below placebo |
- RTH NQ was positive every year (2021 +4.84, 2022 +6.03, 2023 +5.72, 2024 +2.80; 2021-22 fresh window +5.44), MDE $13 / trade =
  0.020 ADR20: under-tested, NOT a co-025 null. Globex: MDE $5.4 = 0.010 ADR20, a POWERED null (co-025 null #1 for joining Globex breaks),
  consistent with hr-039 (momentum reverses overnight).
- Descriptive only (no claim; a pattern here is a new prereg for the forward log): NQ RTH by the break probability 30+ min BEFORE the break:
  low +$1.44 / mid +$5.00 / high +$8.11 (ES -5.15 / -0.88 / -1.13, same order); by hour-relative size: +5.04 / -1.39 / +10.88 (ES flat);
  by room left / forecast: +13.90 / -1.46 / +2.08 (ES -3.44 / -4.86 / +1.46: opposite order, i.e. noise). Wick rule (old): NQ RTH +4.48,
  Globex -3.77 (close-beyond adds little).
- Next: no hold-out (no survivor). The one consistent thread (NQ and ES both improve with a higher EARLY break probability in RTH) can only
  be tested forward with a new prereg.
