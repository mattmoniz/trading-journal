# C5 forward skip arm: skip fires when the fresh 2-hour forecast is unusually big for that hour. Pre-registration (row 258, mining C5)

Status: PARKED 2026-12-03 ~06:40 ET by the user (option A2 on decision `c5_forward_freeze_or_park_20261203`): the skip calms the book but
removes ~96% of B0's window profit and a forward verdict would take ~2-3.5 years (section 8). Never frozen, nothing scored. Built pieces kept.
(Claude; Gemini paused by the user 12-03 02:15, so the design critique is Claude's own, section 9.)
Family: `size_skip_forward_20261203`. Registry: `c5_size_forecast_risk` (cohort 2027-Q1, class B, weight 1). Slot: the 8th forward
slot (user chose option A, 2026-12-03 ~02:45 ET, decision `free_forward_slot_choice_20261203b`). Supersedes the history design in
`docs/SIZE_FORECAST_RISK_PREREG_20261203.md` (J211 = REDESIGN). Scorer: `scripts/stat_model/c5_skip_forward.py`.

## 1. Why, in plain words
The T5A 2-hour move-size forecast works (it predicts how BIG the next two hours are; it does not predict direction). This arm asks
whether that can make the book CALMER: when the forecast says the next two hours are unusually big for this time of day, skip the
fire. Not an edge claim. The user's objective is the payoff distribution (smaller swings and drawdowns at the same mean, a better
chance to pass a prop evaluation). The user trades 1 MNQ (cv-064), so the lever is skip / take, not a contract count.
History cannot judge it: about 104 sessions, already used by B0 tuning and row 241 (J211: about 4% power). Descriptive only,
0 tests (looks 801 / 803, same spent window): see section 8.

## 2. The rule (frozen)
- Forecast at a fire = the latest NQ T5A forecast with decision_ts <= the fire's minute (fired_at floored to the minute), of the
  SAME trade date, at most 60 minutes old. Older or none: the fire is untouched (BASE behaviour).
- pct_hour = the forecast's share above the same-ET-hour forecasts of the prior 60 trade dates (at least 30 of them). This is row
  241's definition, re-derived in the scorer and checked equal on 8,769 history fires (max difference 0.0).
- SKIP the fire if pct_hour >= 2/3 (top tercile for that hour). Nothing else changes: stops, targets, gates, order of gates.
- Source of forecasts: the T5A walk-forward predictions to 2026-11-30, then the nightly forward forecasts
  (`v3/forward/NQ_t5a_forecast.parquet`); identical where both exist (parity 0.0).

## 3. Population and engine
- Sessions from 2026-12-04 (the first session wholly after the freeze) on; all sessions (RTH and Globex parts) (hr-002).
- The B0 card engine itself: `unified_account.build` (every live gate, hr-073), the skip applied through its default-off
  `extra_stand_down_ids` hook AFTER every live gate (identity test: no ids = the card book, byte-identical).
- Pool (fires the rule may skip, and the twins draw from): forward fires, LONG / SHORT, not DEMOTED / SIM1_REFUSED /
  GUARD_EXPANSION_FADE / blind-masked, not 16:00-17:59 or 09:30-09:34 ET, with a fresh forecast and a pct_hour.

## 4. The score (anytime, checked nightly, e-path hidden)
- Per session s: BASE_s, SKIP_s = the book's day P&L ($, 1 MNQ, the engine's own costs).
- Yardstick: 20 random TWINS (`c5_skip_forward.twin_ids`). Forward sessions are cut into consecutive 5-session blocks from
  2026-12-04. In each block, twin k shuffles which session gets which of the RULE's per-session skip counts (capped at the session's
  pool; any excess goes to random sessions of the block with room) and skips that many random pool fires (seed (3000 + k, the block's
  first session)). So per block the twin skips exactly as many fires as the rule, with the rule's clustering shape (most sessions
  none, some nearly all), and only the choice of day and of fires is random. The score's 5- or 10-session blocks start on the same
  session, so every scored block is count-matched. What this credits: the forecast picking WHICH days (within a week or two) and which
  fires to skip. What it does not credit: skipping more in busy weeks than in calm ones (that alone makes any book calmer).
  Twins rejected on the way (design checks, section 9): same-count-same-session twins (pick nearly the same fires on big days);
  evenly spread twins (any day-clustered rule beats them, about 2x, with no information); fractions borrowed from the prior
  60 sessions (skipped 3x the rule's count in a calm week: a volatility-regime bias that could fake a PASS).
- y_s = mean_k |TWIN_k,s| - |SKIP_s|: the swing the rule removes BEYOND random skipping of the same shape. (|BASE_s| - |SKIP_s|
  is positive for ANY skip; scoring it, random twins passed 11-22% in the design check, so it is reported, not scored.)
- `outcome_gate.score_arm(y, SHAPE_TBD, bar 80, N_max)`: PASS the first night the e-value >= 80 (class B in a K = 8 cohort at
  q 0.10, opus_design 3.2). Under 'the forecast is no better than random skipping', the chance of ever passing is <= 1/80.
- N_max = NMAX_TBD sessions (section 8: p80 sessions to the bar under the history effect). Reached without a PASS = PARKED.
- Blind while running: the phone / Edge search card shows counts only (sessions, fires, skips, pool) and the verdict.

## 5. The same-mean condition (read at PASS or at N_max)
mean_s (SKIP_s - BASE_s) with a 5-session block bootstrap 90% interval: if the WHOLE interval is below 0 the rule costs money
beyond noise and does not pass, whatever its swing score.

## 6. Decision tree (co-022)
- PASS (the e-value and the same-mean condition): a candidate Sim1 SKIP gate. It still needs hr-031 (design critique, analysis,
  review), the combined B0 replay with every gate (hr-073) and the user's go. Nothing goes live from this file.
- PARKED at N_max: "skipping big-forecast fires does not cut swings more than random skipping, by the MDE or more"; parked with
  this next step: retry only with a sharper size signal (e.g. a 30-minute forecast) or a different lever (stop width).
- NOT_DECIDED: continue blind; counts only.
- Kill / pause: the T5A forward model changes (scheduled retrain 2027-12-14, S1c) or the forecast feed stalls 3+ sessions:
  record the boundary; sessions after a model change are scored but reported apart.

## 7. What this does not do
No orders, no Sim1 change, no size change. No P&L on any card before the verdict (counts only).

## 8. Design numbers (spent window 2026-07-09..11-30, descriptive, 0 tests)
All on the B0 CARD engine (unified_account.build, every live gate), 103 sessions, 0 counted tests (looks 806, 807).
| Book | Total | Daily SD | Max drawdown | Mean abs(day) |
|---|---|---|---|---|
| BASE (card) | +$4,134 | $596 | $6,358 | $338 |
| SKIP rule (2,776 skips on 61 sessions) | +$159 | $340 | $5,270 | $233 |
| Block-permutation twins, median of 100 | +$1,262 | $412 | $5,946 | $262 |
- Calmer than random skipping of the same shape: lower SD than 92% of the twins, lower mean abs(day) than 95%; drawdown lower
  than 72%. Swing removed beyond the twins y = +$28.7 per session.
- But it removes profit: SKIP - BASE = -$38.6 per session (5-session block bootstrap 90% [-$102, +$19]), about 96% of the book's
  profit in this window; SKIP - twins = -$10.4 [-$49.5, +$24.5]. Random skipping also costs (-$28 per session): the skipped kind of
  fire is where B0 earned in this window (big-forecast fires / busy days).
- Power (block resampling of these sessions, 600 paths, the scorer's own score): sessions to the e >= 80 bar, median / p80:
  'left' 600 / 900; 'symmetric_or_right' 465 / 806 (N_max would be ~810-900 sessions, about 3.5 years).
- Null calibration (a random twin plays the rule, redrawn per block): false PASS 0.0% ('left'), 1.0% ('symmetric', bound 1.25%).
- Earlier descriptive (look 801, the older row 241 replay without SIM1_REFUSED, BASE -$1,303): same direction on swings.

## 9. Design critique (Claude, Gemini paused)
Fixed before freezing (each found by a check, not by assumption):
1. The scored series was trivially positive: |BASE| - |SKIP| rises with ANY skip, and with only a bar-5 placebo guard, random twins
   playing the rule passed 11-22% in the synthetic check. Now the scored series is the twin comparison itself (y), false passes
   0-0.5% in the same check (bound 1.25%).
2. Day-matched twins skip nearly the same fires as the rule on its big days (the forecast moves with the whole day: in 11-23..12-02
   the rule's 87 skips fell on 2 of 8 sessions), so they would test within-day selection only. Now fraction-resampled twins.
3. J211's points: the card engine with a default-off hook (identity test byte-identical), the same-hour rank instead of the all-hours
   pct60 (parity with row 241: 8,769 fires, max difference 0.0), a 60-minute same-date freshness rule, skip / take (cv-064).
Open caveats (accepted, reported):
4. Volatility drift: removed by construction (block-permutation twins skip the rule's exact count per 5-session block). The card still
   shows the rule's and the twins' total skips; a PASS with a ratio above 1.25 (only possible when a block's pool is too small to
   take the count) is held for the user's read.
5. Coverage: about a third of fires have no fresh forecast (Globex gaps between T5A events); they are untouched, so the rule acts on
   about two thirds of the book at most.
6. Knock-on: a skip changes later book decisions (one position at a time, the day switch, the $1k loss limit). This is part of the real
   effect (live would see it); the twins go through the same engine.
7. Sessions: one pooled arm over RTH and Globex (hr-002); RTH / Globex skip counts are shown apart; a split read is descriptive only.
8. Forecast source: the nightly forward replay of the T5A model (the same model as the live chip; live vs nightly parity checked
   nightly). The 2026-12-03 live-chip price-scale bug (fixed, edf2ba30) touched only the live chip, not this file.
9. The score shape ('left' registered at intake, or 'symmetric_or_right') is chosen in section 8 from the design data only, before any
   forward session exists, by the faster CALIBRATED one.
