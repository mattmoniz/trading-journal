# NASDAQ breadth leads, judged forward: pre-registration (row 252)

Status: DRAFT 2026-12-02 ~22:15 ET (amended ~22:50 ET: T3 added, m = 3) (no forward outcome exists; forward window starts 2026-12-03). Freeze after the build + a
review-only pass, before the first forward session is scored.
Family: `breadth_leads_forward_20261202`. Claim: `breadth_leads_forward_20261202`.
User (2026-12-02 ~22:10 ET): "Sure, test them" (after asking whether the breadth feeds should be in a model or used somewhere).

## 1. Why
The 11-19 multi-feed study (`docs/MULTI_FEED_INCREMENTAL_PREREG_20261119.md`, `reports/multi_feed_ablation_2026-11-19.md`, script
`scripts/backtest_multi_feed_ablation_20261119.mjs`, window 2026-06-29..2026-11-18) dropped NASDAQ TICK and up/down volume as filters
(both hurt). It left two EXPLORE-grade leads outside its counted tests, with the same sign in both halves; they were never followed up:
- **ABV:** OR5 fades did better when advance-decline was CALM (same-day 15-minute |change| <= rolling P33): +$11.51 vs -$2.87 per trade
  when EXTREME (>= P67); diff +$14.39 [+1.32, +29.45], raw p 0.034, about 68 days.
- **NISS:** the liquidity-pull bar rule on VIX-spread-stress days did better when |NISS| was EXTREME (>= P67): +$27.82 vs -$21.02 per trade
  when BALANCED (<= P33); diff +$48.84 [+15.90, +82.67], raw p 0.004, about 53 days.
Fits the user's balance-vs-trend read: calm breadth = balance (fades work), extreme breadth = trend (moves run). Breadth history starts
2026-05-18 and is RTH only, so the 10-year set cannot test this; forward days are the only fresh evidence.

## 2. Data (forward only)
- Breadth: Sierra `ABVDIFF-NQ.scid` and `NISS-NQ.scid` (live, real-time causal), from 2026-12-03. TICK-NQ / UDVR-NQ stopped 11-20 (not used).
- Populations, features and P&L EXACTLY as the 11-19 script (hr-022: reuse its code, window moved to forward dates, no re-implementation):
  OR5_FADE rows as that script builds them; the LIQ_RTH bar rule (ROC10 >= rolling p95, 2.5 x ATR15 stop, 30-bar / 15:55 exit, $2 round
  trip) on its `spStress` subset; `abvCalm` / `abvExtreme` / `nissBalanced` / `nissExtreme` from its rolling 3000-minute windows (>= 100
  values, 09:35-15:59 ET, ABV 15-minute change same-day only). Rolling breadth windows may warm up on pre-12-03 breadth values (no outcomes).
- Sessions: RTH only (hr-002: these series do not exist in Globex, recorded as "does not apply overnight").

## 3. Tests (m = 3, Holm at 0.10, one-sided, day-blocked bootstrap 3,000 resamples, sum(pnl)/N per group, hr-062)
- **T1 (ABV):** OR5_FADE mean $/trade, abvCalm minus abvExtreme > 0.
- **T2 (NISS):** LIQ_RTH stress mean $/trade, nissExtreme minus nissBalanced > 0.
- **T3 (ABV -> 2-hour move size), added 2026-12-02 ~22:50 ET while DRAFT, before any forward session was scored:** RTH T5A points
  (forward log, the model's own forecast), residual = log realised 2-hour move - log forecast; ABV = |advance-decline change over the
  prior 15 minutes, same day| at the decision time (last print strictly before), ranked against the prior 20 sessions' decision-time
  values. Test: mean residual, top tercile minus bottom tercile > 0 (5-day block bootstrap). Code:
  `scripts/stat_model/next_tests/breadth_t5a_residual.py` definitions, forward window.
  Why added: EXPLORE looks 792 / 793 (2026-06-15..11-30, 116 RTH sessions, outside the sealed year): top minus bottom +0.108 log
  (~11% bigger moves than forecast) [0.054, 0.166], p 0.0003; survives NQ's own 15-minute move (rank corr 0.10; the move adds 0,
  ABV coefficient CI [0.07, 0.25]), holds in every NQ-move tercile (+0.13 / +0.10 / +0.09), both halves (+0.07 / +0.13) and within
  hour (weighted +0.09). NISS on the same check: 0.000 (p 0.99), so NISS gets no move-size test.
- Descriptive only (0 tests): the same splits for each group's own mean.

## 4. Read (ONE)
At 2027-06-03, or later until each group in each test has >= 60 trades (whichever is later). Counts only before the read (no P&L shown).
- PASS (Holm): a candidate input, NOT a live gate: T1 -> a fade-context input for the trade-prevention family (hr-073 combined B0 replay
  first); T2 -> context for the liquidity-pull study (that setup is off Sim1, so information only unless it is revived); T3 -> a
  breadth adjustment to the RTH 2h move chip / break chip (display; a T5A input only once breadth history is long enough to train on).
  Then hr-031.
- FAIL: recorded NOT SHOWN with the MDE; feeds stay on (they cost nothing) unless the user stops them.
- Power note (to be filled from an outcome-blind simulation at build): with ~100-130 trades per group, the 11-19 effect sizes ($14 and $49)
  are roughly at / well above the detection edge respectively.

## 5. Build (next)
T3 (Claude builds): read the T5A forward log (scratch/stat_model/v3/forward/) + ABVDIFF-NQ.scid with the explore script's definitions;
counts only before the read.
Hydrogen Medium: a forward runner reusing the 11-19 script's code with a forward window (the VX spread input for `spStress` must be fresh
forward; if it is not, say so and stop), nightly counts only, a `--read` that refuses before the read date and logs a FORWARD look;
outcome-blind power simulation; then a review-only pass and FREEZE.
