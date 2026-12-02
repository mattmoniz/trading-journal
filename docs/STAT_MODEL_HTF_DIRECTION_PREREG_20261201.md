# DRAFT pre-registration: does the bigger picture (4-hour / multi-day) tell which way the market leans next? (written 2026-12-01 ~14:35 ET)

Status: DRAFT v2 (reworked 2026-12-01 evening: Opus xhigh Part B replacement text, `opus_review_v3_build_and_htf.md`, merged with Gemini's
measured revision `reports/htf_prereg_proposed_revision_2026-12-01.md`). Needs an Opus xhigh check of this merge and the user's OK before anything is built or run on outcomes (user, 2026-12-01: "Design all the
tests and have Opus extra critique and review them before running the test"). Register row 238, family `stat_htf_direction_20261201`.

User, 2026-12-01: "Can it also consider multiple days on a bigger time frame? It can be four hour timeframe, but consider like how the market
has moved, where it is today, is it getting ready to move in a different direction? Sometimes it's easy to say from a higher ... time frame".

## Why a separate test

v3 (row 237) had to remove the day-level part of its score to pass its DRY (prereg section 8): with it, a planted +0.03 R intraday edge was
missed 2 times in 5; without it, a planted multi-day edge is found only 1 time in 5. A bigger-picture lean is a slow, day-level signal: its
evidence comes in DAYS, not in the 40-50 overlapping trades a day v3 takes. So it gets its own test, built for slow signals, judged in days.


> **Prior ES reads of this question (Opus v3 result review S4, 2026-12-01):** ES's day-level signal has already been read twice: look 709 (v3 fit with the HTF inputs on ES outcomes, s_raw saved) and look 712 (the UN-demeaned v3 score's hour-cell IC on ES: +0.031, p 0.0015, vs +0.020 demeaned). Any ES result of this test is EXPLORE at best; the judging read must be forward data. To be folded into the rework.

## 0. What changed from DRAFT v1, and why (measured before building, no ES outcome read for this target)
- Gate on the CENTRED move. In a drifting market, "beats momentum and mean reversion" on the raw move rewards always-long: it passes 46.5 %
  of zero-edge random walks (Opus) and 30-35 % (Gemini). Centred, the false-pass rates are 0-10.5 % (calibrated).
- Regularised model plus day weights. v2's 400 trees overfit 240-minute blocks on a null: train R2 +0.31 vs test R2 -0.07 (Gemini).
  Shallow trees cut that about 5x and doubled out-of-sample IC on planted signals.
- Honest power. NQ next-day move SD is 0.587 ADR20, SE_HAC20 0.016, 1,799 test days. A fitted model's smallest detectable lean is about
  +0.08 to +0.10 ADR20 a day. The v1 plants of +0.05 would fail by design (0/5).
- The plants no longer collide with the baselines. sign(htf_z_vwap20d) is mostly momentum. sign(htf_ret_5d) is exactly minus the
  reversal baseline.
- The block grid is anchored at each Sunday 18:00 ET reopen. Counting from the first bar of 2016 meant one missing bar shifted every later
  block: 0 % parity after a single deletion (Gemini).
- "Beats simple rules" no longer gates (it answers "does ML beat rules", not the user's question). It becomes a readable rule family.
- ES is no longer fresh for this question (see the prior-reads note above). The ES look is EXPLORE only, and the judging read is FORWARD.

## 1. Decision points
- A block ends every 240 traded 1-minute bars, counted from each Sunday 18:00 ET reopen. Halts and weekends are skipped.
- The reopen is a market boundary, not a clock cut-off, and has the same status as v3's 18:00 CUSUM reset.
- Every block of every session is a decision point: about 5.75 a session, and all 23 ET hours are populated. There is no session or
  time-of-day filter.

## 2. Target
- y = (adjusted close 1,380 traded bars after the block end - adjusted close at the block end) / ADR20 at the block end.
  - Prices use features_htf.adjusted with measured roll offsets.
  - A block whose window crosses an unmeasured roll is dropped.
- Centred target y_c = y - the mean y over the previous 250 sessions, using only blocks whose windows ENDED before this block's end
  (causal).
- y_c is the gating target. Raw y is reported. The next 240-bar move is reported only.

## 3. Inputs (frozen by name before any outcome)
- The 19 htf_* and 6 roll_* inputs.
- d_week_open, d_month_open, d_pw_high, d_pw_low and adr_regime, roll-masked.
- The VIX family (prior close) and COT (2023 ION releases at their real CFTC dates; features_v3_fix).
- All are computed at the block end from bars that start at or before block end - 1 min (cv-118).
- No intraday flow or tick inputs: those are v3's job.

## 4. Scores
(i) MODEL:
- LightGBM regression on y with 100 trees, num_leaves 7, min_child_samples 400, reg_lambda 25, learning_rate 0.03 and colsample 0.7.
- Subsampling is by trading day, with sample weight 1 / (blocks that day).
- Walk-forward Dec 14 - Dec 13 windows; the first test starts 2019-12-14.
- Purge: drop training blocks whose target ends at or after the fold start's open (UTC). One-session embargo.
- s_lean = the prediction minus the mean prediction over the previous 60 sessions (causal).
- A ridge model on the same standardised inputs (alpha 2000) is reported and never selects.

(ii) RULE FAMILY (fixed signs, no fitting):
- R1 trend: +sign(htf_ret_20d).
- R2 short-term reversal: -sign(htf_ret_5d).
- R3 stretch: -sign(htf_z_vwap20d).
- R4 structure: sign(htf_hh_hl - htf_lh_ll).
- R5 coil break: +sign(htf_ret_4h), only on blocks whose htf_range_5d_20d is in the lowest third of its trailing-250-session
  distribution; otherwise no position.

## 5. Tests
The unit is the trading day, with a one-sided 20-trading-day moving-block bootstrap. A score's daily return is the mean over that day's
blocks of sign(score) x y_c.
- **PRIMARY (row 238 PASS):** both of the following.
  - MODEL daily return > 0 at p < 0.10.
  - Rank IC of s_lean vs y_c > 0 at p < 0.05, in ET-hour-of-block cells with a day-block bootstrap.
  - Reported, never gating: MODEL vs R1 and vs R2 (paired), always-long, raw-y versions, long share, by year, both halves, the slice table
    (VIX tercile, weekday, month) and the decay check.
- **FAMILY (which part of the picture leans):** R1-R5 daily return > 0, Holm over the five at alpha 0.10. Reported with the MODEL result.
- **Random-walk check first** (synthetic, 20 seeds, drift 0 and +0.032 ADR20/day):
  - Run always-long, 65 %-long noise, R1-R5 and pure noise through the PRIMARY gates.
  - Accept if and only if each false-pass rate is <= 10 %.
- **DRY on NQ** (spent; at most 2 rounds):
  - 10 shuffles that move 20-day blocks of (y, y_c) together; at most 2 may pass.
  - 5 plants of +0.10 ADR20/day on sign(htf_ret_5d - 0.25 x htf_ret_20d), which is orthogonal to R1 and R2; at least 4 must pass the PRIMARY.
  - Reported: 5 plants at +0.08 and at +0.05, and 5 plants on sign(htf_z_vwap20d) at +0.10, judged on Gate A only.
  - Stated MDE = the smallest plant that passes in at least 4 of 5.
- **ES look:** kind EXPLORE, tests = 1 (PRIMARY), plus the family counted as 5 reported tests. Family `stat_htf_direction_20261201`.
  - Prior ES reads of the same paths: looks 709 and 712 (above). An ES PASS therefore earns ONLY the forward shadow, never "confirmed".
  - NQ results are description only.
- **Power, said before running:** a FAIL rules out only leans of about 0.08 ADR20/day or more. For scale, about 32 NQ points/day at an
  ADR20 of 400. Smaller leans cannot be seen with 7 years of test days.
- **Tradable translation (reported only):** 1 MNQ position per day at REALISTIC and STRESS costs, $2 round trip (hr-005). Sim1 does not
  hold through the 17:00-18:00 halt without a separate risk approval.

## 6. Next-step tree
- **The judging read is FORWARD.** The NQ + ES forward shadow places no orders and starts after the freeze, whatever the ES look shows.
  - Counts only, until ONE read at 2 years: the PRIMARY gates on forward days.
  - Kill: at 100 sessions, if the centred daily return is < -0.05 ADR20.
- **ES look PASS:** the forward read stays the judge. The lean becomes a candidate INPUT for v3 / v4, tested on forward data only.
- **FAIL (DRY accepted):** park with the stated MDE ("no lean >= X ADR20/day"); co-025 counts it only if the DRY was accepted.
- **If a smaller detectable lean is wanted:** the only lever is more days, e.g. a daily-bar version on earlier history. This applies only
  if such data exists in the user's archive, which must be checked, not assumed.

## 7. Build notes (written 2026-12-01 23:10 EST, after the user's go of 2026-12-01 evening, BEFORE any target / outcome was built)
Code: `scripts/stat_model/htf_direction.py` (selftest: hour-cell rank IC identical to train_v2.rank_ic; centring causal).
- Inputs (section 3), 55 by name: 19 htf_*, 6 roll_*, d_week_open, d_month_open, d_pw_high, d_pw_low, adr_regime, 8 VIX-family (prior
  close), 15 COT (features_v3_fix.f_cot_v3, ION dates), plus TWO slow inputs added on the user's input ideas (2026-12-01) before any target
  existed: rebal_gap_20d (ES 20-session % return minus ZN 20-session % return, prior close: the stock-vs-bond gap pension month-end
  rebalancing leans against) and vrp_20d (VXN for NQ / VIX for ES minus the root's realised 20-session vol, prior close).
- Grid: NQ 14,633 / ES 14,672 blocks over 2,642 sessions (median 6 a session; every ET hour populated, 153-901 per hour).
- Deviation to check: LightGBM cannot bag by trading day; rows are bagged (0.7) with weight 1 / (blocks that day).
- R5's "lowest third of the trailing 250 sessions" = rolling 1/3 quantile over the previous 1,438 blocks (250 x 5.75), current block excluded.
- s_lean uses the same fold model's predictions on the 60 sessions before the fold (warm frame, as v3) so the first test sessions have a lean.
- Shuffle: 20-trading-day chunks of sessions are permuted; block k of a day takes the target of block min(k, n-1) of its source day.
- Plants are added to SHUFFLED targets (as v3's DRY), then re-centred by the same causal rule.
- RANDOM-WALK CHECK (synthetic only, 20 seeds x drift 0 / +0.032 ADR20/day, 1,749 test days): ACCEPT. PRIMARY false-pass rates:
  always-long 0 / 0, 65 %-long noise 0 / 0, pure noise 0.10 / 0.10, R1 0 / 0, R2 0.10 / 0.05, R3 0.10 / 0.10, R4 0 / 0, R5 0 / 0
  (scratch/stat_model/htf_dir/rwcheck.json). Always-long earns ~0 on the centred target under drift, as designed.
- Order from here: Opus check of the merged draft -> NQ targets (tests = 0 look) -> NQ DRY -> ES look (EXPLORE) -> forward shadow.
