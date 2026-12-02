# Join a confirmed move when there is room left: pre-registration (row 250)

Status: DRAFT 2026-12-02 (written before any outcome of this rule was computed or read). Freezes after the critique (section 9).
Family: `join_confirmed_move_20261202`. Claim: `join_confirmed_move_20261202`.
User (2026-12-02): "I have no idea how to trade with this. Like, when, what's the trigger?", "do I wait for the move to become apparent and
just hop on", then (after row 249) "Next build: your 'join a confirmed move with room left' trading rule, now with this break probability
as a pre-registered input."

## 1. Question
When price breaks the session part's high (or low) so far, is joining that break in its direction, held up to 2 hours, profitable after
MNQ costs, and does it get better when (F1) the row-249 break probability was above the part's usual rate and / or (F2) there is room left in
the usual range for the part? Direction comes from the break itself (no ROC, user 2026-11-24); size inputs only from the tested forecasts.

## 2. Data
- Bars: `scratch/stat_model/stitched_1m_NQ.parquet` (start-stamped, cv-118); ES replication `stitched_1m_ES.parquet`.
- Forecast points: v3 T5A walk-forward OOS `scratch/stat_model/v3/t5a_preds_{NQ,ES}.parquet` (`pred_model`), `events_{root}.parquet` for times.
- Break probability: row 249 model B rebuilt WALK-FORWARD exactly as `scripts/stat_model/next_tests/t5a_break_inside.py` (fit on years
  < Y, scored on year Y; imported, not copied, hr-022), so no point's probability used its own outcome.
- Discovery window: 2021-01-01..2024-12-31 (EXPLORE). Confirmation window: 2025-01-01..2026-11-30, spent ONCE via `spendSealedLook()`
  and only for arms that survive discovery. Both windows' prices were read by other studies (T5A, row 249); this family's outcome never was.

## 3. Trades (fixed now)
- Parts: RTH 09:30-16:00, Globex 18:00-09:30 (row 249 definitions, part of the bar). H / L = the part's high / low so far.
- Break bar: a closed 1-minute bar of the part whose high > H of all EARLIER bars of the part (long) or low < L (short), at least 30
  minutes after the part start (RTH from 10:00, Globex from 18:30) and at least 120 minutes before the part's end (scheduled end, early
  closes from `server/services/marketCalendar.js`). A bar breaking both sides is skipped.
- Inputs at the break: the latest T5A point with decision_ts <= the break bar's close and at most 120 minutes old (else no trade in F1 / F2
  arms; the unfiltered arm trades anyway): its forecast `pred_pts` = exp(pred_model) x ADR20 and its walk-forward break probability p.
- Entry: market at the NEXT bar's open, plus 1 tick against (REALISTIC) / 2 ticks (STRESS).
- Stop: entry -/+ 0.5 x pred_pts (the unfiltered arm uses the same stop from the latest point; no point = no trade in any arm, so all arms
  share one population). Stop takes effect from the entry bar on; a bar that opens beyond the stop fills at its open (cv-030); stop fill
  1 tick (REALISTIC) / 2 ticks (STRESS) worse.
- Exit: the stop, else the close of the bar 120 minutes after entry, else the part's last bar close, whichever is first. No target.
- Costs: MNQ $2 / pt, $2 round trip (`server/config/instruments.js`). Net $ = points x 2 - 2 - slippage.
- One trade per part per day per arm: the FIRST break of that part that passes the arm's filter.

## 4. Arms
- U (unfiltered): every part's first eligible break.
- F1: p >= the part's base break rate (the frozen file's base rate is NOT used: the walk-forward fold's own training base rate per part).
- F2: room left = expected part range (prior 20 sessions' mean of the same part, as row 249's exp_range) - R so far >= 0.5 x pred_pts.
- F12: F1 and F2 (the user's rule: confirmed move + likely to break on + room left).

## 5. Tests (discovery, NQ, each part separately: hr-002, and hr-039 Globex judged on its own)
- 6 tests: F1, F2, F12 x {RTH, GLOBEX}: mean net $ / trade (REALISTIC) > 0, one-sided, 5-day-block bootstrap (10,000, seed 250),
  Holm m = 6 at 0.10. A survivor also needs: both discovery halves (2021-22, 2023-24) > 0, ES same arm and part > 0, the STRESS mean > 0,
  and >= 100 trades.
- Reported, not tested: U per part (is breaking out alone positive?), each filter minus U on the same days (paired), points vs $,
  win rate, average win / loss, stop-out share, per year, and the random-direction placebo (cv-029): the same entries, stops and exits
  with direction from a seeded coin, 200 draws; the arm's mean vs the placebo's 95th percentile.
- Confirmation (sealed, once, survivors only): the same arm and part on 2025-01..2026-11: mean net $ > 0 at one-sided p < 0.05 and STRESS > 0.

## 6. Verdicts and next steps
- CONFIRMED: a forward SHADOW logger of the rule on the live T5A scorer (the Brk chip inputs + a break detector), counts only until its
  read (100 trades or 3 months); never Sim1 orders without hr-031 + hr-073 (trade-prevention family check) + the user's go.
- Survives discovery, fails confirmation: NOT CONFIRMED, park with the effect sizes; the forward logger may still log (no orders).
- Nothing survives: NOT SHOWN, state the detectable $ / trade (co-025 if powered); the chips stay display only.
- Failure autopsy (co-022): is U itself negative (breakouts fade), and do the filters move it at all (paired difference)? If U is
  negative in Globex and positive in RTH, that is hr-039 again, reported as such.

## 7. Guards
- No lookahead (hr-020): the break is known at the bar's close; entry at the next open; p and pred_pts from a point at or before that close;
  expected range from prior sessions; walk-forward fits use earlier years only.
- Ledger: ONE EXPLORE look (tests = 6, discovery window) before any trade outcome; the sealed spend only inside the confirm step.
- Reuse: break definitions, parts, design() and labels from `t5a_break_inside.py` (imported).

## 8. Power (stated before the look)
Roughly one trade per part per day per arm at most: ~1,000 RTH and ~1,000 Globex discovery days; F12 will be fewer. The MDE in $ / trade
is reported from the block-bootstrap SE (2.92 x SE for Holm rank 1 at 0.10 / 6, 80% power).

## 9. Critique
Review-only design critique (hr-031) of this document before the build; then the build, a --dry (counts only), a review-only pass, freeze,
ONE discovery look.
