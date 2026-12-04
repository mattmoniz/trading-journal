# Trend or fade, chosen by the regime: size forecast (expansion) + variance ratio (persistence), RTH, MNQ (PROP). Prereg FROZEN (2026-12-03 19:59 ET)

Family `regime_switch_20261203`, register row 276. The user: "Go 1" (12-03), after Claude's reading of Narang, *Inside the Black Box* (2009:
trend and reversion take turns, Exhibit 3.4; act on one signal only when a second agrees, Exhibit 3.9) and Halls-Moore, *Successful
Algorithmic Trading* (ch. 10: measure trending vs mean-reverting with the Hurst exponent / variance ratio). Bucket **PROP** (Lucid; MNQ
traded, flat by the close; ES / MES replication). Runner `scripts/quant/regime_switch.py` (reuses the stat model's events and T5A forecasts,
F2.load_minutes / summ / sha, evaluate.instrument, validate.py; hr-022). Selftest 9/9 (`scratch/quant/regswitch/selftest.log`). Gemini paused:
the critique is Claude's own (section 8).

## 1. Why
- Every direction rule tested here alone came out flat: trend (row 262), opening drive (63), displacement (56), break follow-through (269-271,
  retired), end-of-day momentum (259). If trending and reverting sessions both exist and roughly cancel, a rule that is right ON AVERAGE
  will look like nothing; a rule that knows WHICH session it is in could still work. That is the claim tested here, and it is new.
- It uses the one confirmed skill (size forecasting: T5A, rows 233 / 240 / 267) plus a direct measurement of persistence. Row 59 mapped the
  variance ratio by time of day (continuation 09:30-11:00, mild reversal 14:00-16:00) as an average; it was never used as a reading per day.

## 2. The rule (fixed before any look; nothing tuned)
- Decision points = the stat model's own RTH events (`events_<ROOT>`: a CUSUM move fired; d = `cusum_side`, the direction of that move),
  09:35-13:59 ET.
- E (expansion) = the T5A walk-forward out-of-sample 2-hour size forecast (`pred_model`) vs the median of the previous 250 forecasts in the same
  30-minute clock bucket (at least 100): high = above.
- P (persistence) = variance ratio VR(6) (30-minute vs 5-minute variance, uncentred, 6-sums never cross a session) of 5-minute RTH returns over
  the last 5 completed sessions plus today up to the bar before the decision, vs the median of the previous 250 VR readings in the same clock
  bucket (at least 100): high = above. Rank against its own past (hr-003), not against 1 (the 5-minute VR sits near 0.92 here).
- Switch: **TREND (go with d) when E high AND P high; FADE (against d) when E low AND P low; otherwise no trade.**
- Trade: entry = close of the bar before the decision (cv-118), exit = close 120 minutes later (the forecast's horizon), same contract.
- x = (s x d x (exit - entry) - cost) / ADR20; cost = Lucid MNQ fee $0.50 x 2 + 1 tick per side = 1.0 point = $2.00 per round trip.

## 3. Data and counts (outcome-blind: events, readings, switch; `scratch/quant/regswitch/counts.json`)
T5A forecasts exist from 2019-12-16 (walk-forward folds). Stage 2019-12-16..2025-05-16 (the sealed year 2025-05-17..2026-06-14 never loads,
asserted; 2026-06-15..11-30 is NOT read: kept for confirmation). NQ: 27,696 stage events on 1,364 days; 13,972 traded (7,043 trend, 6,929
fade) on 1,124 days, median 11 per traded day; E and P are nearly independent (correlation of the high flags 0.04); VR median 0.92.
ES: 26,231 events, 13,652 traded (7,072 / 6,580) on 1,077 days, correlation 0.08. The first ~100 readings per clock bucket have no reference
(1,750 NQ events: no trade). The selftest printed one event's entry / exit prices (2022-09-01 13:05; not its switch value): disclosed.

## 4. Stage
ONE stage here (there are no forecasts before 2019-12, so no vault). Opened once; look logged before any outcome is read. A PASS goes to the
sealed year plus 2026-06-15..11-30 (spendSealedLook, only on the user's explicit go) before anything forward.

## 5. PASS rule
1. NQ: the per-day mean x (traded events) has stationary bootstrap one-sided p(mean > 0) <= 0.05 (mean block 5 days);
2. NQ: rotation placebo p <= 0.05: s rotated in time over the stage's events (all offsets: the calibrated form, cf. row 275), statistic = mean
   x over traded events, 10,000 draws. This is the control for "trend (or fade) is just better on average": rotation keeps the trend / fade
   mix and breaks only the timing;
3. ES: mean x > 0 (direction replication).
**Power (selftest: the REAL event structure and switch, one random-walk minute path per day so overlapping windows share it, 2-hour sd 0.20
ADR20, fat tails, real Lucid cost): 0.81 at +0.010 ADR20 per traded event, 1.00 at 0.015 / 0.02 / 0.03. Calibration on the null (300 runs):
placebo 0.033, bootstrap 0.05.** 0.01 ADR20 is ~3 NQ points (~$6 per MNQ trade) at a 300-point ADR. A null here is a POWERED null in co-025
terms (MDE <= 0.015 ADR20).

## 6. Reported, never gating
The four E x P cells (with-the-move result on every event: which cells trend, which revert); E alone and P alone as the switch; always-trend
on all events and on the traded events; trend side and fade side separately; by year; $ per traded event; the PROP form (one MNQ position at a
time, first traded event, next only after the exit: trades, $ per trade, total, win share); ES the same; deflated Sharpe at n_trials 1 and
the domain look count. Globex (hr-002): not run here (T5A Globex forecasts exist; a Globex version would be its own prereg, cf. hr-039).

## 7. Next-step tree
- PASS: sealed year + 2026-06..11 on the user's go; then a forward SHADOW log on the phone (regime + would-be trade per event, counts), then
  the second question: does routing the system's own setups by this switch (fades only in fade regimes, follows only in trend regimes) beat
  B0 on the combined replay (hr-073). No Sim1 change without the user's go.
- NOT SHOWN: powered null #1 for "regime-routed trend / fade"; PARKED with the cells table; a second powered null retires the idea (co-025).

## 8. Claude's own critique (Gemini paused)
1. Many overlapping events per day (median 11, 2-hour windows): the test unit is the DAY (per-day mean), bootstrapped in 5-day blocks; the
   placebo works at the event level but rotation keeps the within-day clustering of s.
2. The CUSUM side d already encodes a recent move; the stat model's v1-v3 / HTF direction work read these same events (domain looks counted,
   deflated Sharpe reported). What is new is the switch.
3. Both regime cutoffs are medians of each reading's own past in its clock bucket (no fitted thresholds); "both agree" was chosen from the
   book before any look, and the single-reading switches are reported only.
4. 120 minutes is the forecast's own horizon; shorter / longer holds are not run (one test).
5. VR from 5 prior sessions + today is noisy (sd ~0.1); a noisy P makes the switch weaker, never falsely strong (the placebo is calibrated).
6. In the PROP form most events are skipped (one position at a time); its $ are reported, not gated.

## 9. Change log
- 19:59 ET: FROZEN on the user's "Go 1" after the 9/9 selftest and the outcome-blind counts. No outcome read before the freeze except
  the one event's prices the selftest printed (section 3).

## 10. Result (post-freeze; nothing above was changed)
- Look 834 (19:59; `scratch/quant/regswitch/modern.json`): **NOT SHOWN, and backwards.** Powered null #1 (co-025). Sealed year and
  2026-06..11 not spent.
- NQ, 13,972 traded events on 1,124 days: day-mean x **-0.0105 ADR20** (t -2.8; 90% CI -0.017..-0.004; bootstrap p 0.998), 46% of days
  positive, -$5.26 per traded event. Rotation placebo: real -0.0116 vs placebo median -0.0039, one-sided p 0.997 (worse than random timing).
  Both sides lost: trend side -0.0115, fade side -0.0118. Every year 2020-2024 negative (2025, 78 days, +0.010).
- ES (replication): -0.0206 (t -5.5), placebo median -0.0122 (p 0.92: mostly the higher MES cost in ES ADR units); -$4.88 per event.
- The four cells (with-the-move result, gross, every event): NQ E-high/P-high -0.0076 (moves REVERSED), E-low/P-low +0.0081 (moves
  CONTINUED), E-high/P-low +0.0107, E-low/P-high +0.0009. ES: E-high -0.0024 / -0.0025, E-low +0.0060 / +0.0055 (the forecast side carries
  it, persistence does not matter). Always-trend on all events: NQ +0.0028, ES +0.0016 (gross).
- So the book's intuition ran the other way here: after a CUSUM move, in busy-and-persistent conditions price gave some back over 2 hours; in
  quiet-and-choppy conditions it kept going a little. Both markets agree on those two cells' signs, not on the other two.
- Post hoc only (NOT a finding): the reversed switch would earn about +0.008 ADR20 gross per NQ event, about +0.0035 after the Lucid cost
  (~1 point, ~$2 per MNQ trade), and about zero after cost in ES. The confirmation data (sealed year + 2026-06..11, ~370 days) would see a
  gross effect that size only ~1 time in 4; spending the sealed year on it is not recommended.
- PROP form (one MNQ position at a time, reported): 2,157 trades, +$2.52 per trade, 49.5% winners; MES -$3.29. Noise around zero.
- Audit (Claude): d agrees with the prior 30-minute move 71% of the time (sign convention right); VR re-derived from raw bars by separate
  plain code on 4 events: identical to 10 decimals; entry / exit / x on 3 traded events equal the raw bars; the day mean re-read from the saved
  events. Deflated Sharpe (reported) ~0.
- Plain terms: switching between following and fading by "is the market busy and trending" did worse than not switching, in both NQ and ES;
  the effect points the opposite way to the textbook intuition, and even reversed it is about a point a trade, too small to matter after
  costs. PARKED (powered null #1; a second retires regime-routed trend / fade, co-025).
