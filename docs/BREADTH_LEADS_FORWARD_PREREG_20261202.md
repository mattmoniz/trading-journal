# NASDAQ breadth leads, judged forward: pre-registration (row 252)

Status: FROZEN 2026-12-02 21:56 ET (after J205 review + Claude fixes; no forward session scored; first scoring = 2026-12-03 at the 2026-12-04 17:05 run).
Was: DRAFT 2026-12-02 ~21:12 ET (amended ~21:18 ET: T3 added, m = 3; ~21:37 ET: feed names corrected per Sierra docs) (no forward outcome exists; forward window starts 2026-12-03). Freeze after the build + a
review-only pass, before the first forward session is scored.
Family: `breadth_leads_forward_20261202`. Claim: `breadth_leads_forward_20261202`.
User (2026-12-02 ~21:10 ET): "Sure, test them" (after asking whether the breadth feeds should be in a model or used somewhere).

## 1. Why
The 11-19 multi-feed study (`docs/MULTI_FEED_INCREMENTAL_PREREG_20261119.md`, `reports/multi_feed_ablation_2026-11-19.md`, script
`scripts/backtest_multi_feed_ablation_20261119.mjs`, window 2026-06-29..2026-11-18) dropped NASDAQ TICK and up/down volume as filters
(both hurt). It left two EXPLORE-grade leads outside its counted tests, with the same sign in both halves; they were never followed up:
- **ABV (ABVDIFF-NQ = NASDAQ-100 aggressive volume: at-ask minus at-bid volume; NOT advance-decline):** OR5 fades did better when it was CALM (same-day 15-minute |change| <= rolling P33): +$11.51 vs -$2.87 per trade
  when EXTREME (>= P67); diff +$14.39 [+1.32, +29.45], raw p 0.034, about 68 days.
- **NISS (NISS-NQ = the advance-decline: advancing minus declining NASDAQ-100 stocks):** the liquidity-pull bar rule on VIX-spread-stress days did better when |NISS| was EXTREME (>= P67): +$27.82 vs -$21.02 per trade
  when BALANCED (<= P33); diff +$48.84 [+15.90, +82.67], raw p 0.004, about 53 days.
Fits the user's balance-vs-trend read: calm breadth = balance (fades work), extreme breadth = trend (moves run). Breadth history starts
2026-05-18 and is RTH only, so the 10-year set cannot test this; forward days are the only fresh evidence.

## 2. Data (forward only)
NAMING CORRECTION 12-02 ~21:37 (Sierra docs, user asked): ABVDIFF-NQ is NOT advance-decline; it is volume traded at the ask or higher minus volume at the bid or lower, summed over NASDAQ-100 stocks since midnight ('aggressive volume'). NISS-NQ is the advance-decline (advancing minus declining stocks). Tests and numbers unchanged; only the names were wrong.

- Breadth: Sierra `ABVDIFF-NQ.scid` and `NISS-NQ.scid` (live, real-time causal), from 2026-12-03. TICK-NQ / UDVR-NQ stopped 11-20 (not used).
- Populations, features and P&L EXACTLY as the 11-19 script (hr-022: reuse its code, window moved to forward dates, no re-implementation):
  OR5_FADE rows as that script builds them; the LIQ_RTH bar rule (ROC10 >= rolling p95, 2.5 x ATR15 stop, 30-bar / 15:55 exit, $2 round
  trip) on its `spStress` subset; `abvCalm` / `abvExtreme` / `nissBalanced` / `nissExtreme` from its rolling 3000-minute windows (>= 100
  values, 09:35-15:59 ET, ABV 15-minute change same-day only). Rolling breadth windows may warm up on pre-12-03 breadth values (no outcomes).
- Sessions: RTH only (hr-002: these series do not exist in Globex, recorded as "does not apply overnight").

## 3. Tests (m = 3, Holm at 0.10, one-sided, day-blocked bootstrap 3,000 resamples, sum(pnl)/N per group, hr-062)
- **T1 (ABV):** OR5_FADE mean $/trade, abvCalm minus abvExtreme > 0.
- **T2 (NISS):** LIQ_RTH stress mean $/trade, nissExtreme minus nissBalanced > 0.
- **T3 (ABVDIFF aggressive-volume speed -> 2-hour move size), added 2026-12-02 ~21:18 ET while DRAFT, before any forward session was scored:** RTH T5A points
  (forward log, the model's own forecast), residual = log realised 2-hour move - log forecast; ABV = |ABVDIFF-NQ (aggressive volume) change over the
  prior 15 minutes, same day| at the decision time (last print strictly before), ranked against the prior 20 sessions' decision-time
  values. Test: mean residual, top tercile minus bottom tercile > 0 (5-day block bootstrap). Code:
  `scripts/stat_model/next_tests/breadth_t5a_residual.py` definitions, forward window.
  Why added: EXPLORE looks 792 / 793 (2026-06-15..11-30, 116 RTH sessions, outside the sealed year): top minus bottom +0.108 log
  (~11% bigger moves than forecast) [0.054, 0.166], p 0.0003; survives NQ's own 15-minute move (rank corr 0.10; the move adds 0,
  ABV coefficient CI [0.07, 0.25]), holds in every NQ-move tercile (+0.13 / +0.10 / +0.09), both halves (+0.07 / +0.13) and within
  hour (weighted +0.09). NISS on the same check: 0.000 (p 0.99), so NISS gets no move-size test.
  Caveat (explore look 795): ABVDIFF speed correlates 0.42 with NQ's own 15-minute volume; with NQ volume and NQ's own |ask - bid| flow
  in the same regression its coefficient falls 0.157 -> 0.117 [0.017, 0.217] (NQ volume +0.094 [-0.005, 0.187], NQ flow +0.017). So part
  of it is 'busy market'; T3 is still the right forward test (the residual is after the model, which already has rvol_15 /
  trades_15_rel / delta_15), but the expected forward effect is smaller than the first explore number.
- Descriptive only (0 tests): the same splits for each group's own mean.

## 4. Read (ONE)
At 2027-06-03, or later until each group in each test has >= 60 trades (whichever is later). Counts only before the read (no P&L shown).
- PASS (Holm): a candidate input, NOT a live gate: T1 -> a fade-context input for the trade-prevention family (hr-073 combined B0 replay
  first); T2 -> context for the liquidity-pull study (that setup is off Sim1, so information only unless it is revived); T3 -> a
  breadth adjustment to the RTH 2h move chip / break chip (display; a T5A input only once breadth history is long enough to train on).
  Then hr-031.
- FAIL: recorded NOT SHOWN with the MDE; feeds stay on (they cost nothing) unless the user stops them.
- Power (J203 outcome-blind simulation, 120 RTH sessions, 11-19 fire rates and per-trade SDs, one-sided, Holm at 0.10): T1 MDE ~$20 /
  trade at 80% power (power ~58% at the 11-19 +$14.39); T2 MDE ~$48 (power ~85% at the 11-19 +$48.84). T3: the explore effect (+0.108
  log, 116 sessions, p 0.0003) is well above its detection edge at ~120 sessions. A T1 null is therefore weak evidence (state the MDE).

## 5. Built (J203, merged 01253f5b; Claude audited and fixed, c68d7ec7; J205 review fixes applied)
- `scripts/backtest_multi_feed_ablation_20261119.mjs` minimally refactored to importable functions; the 11-19 window reproduces both lead
  tables EXACTLY (NISS -48.84 / ABV +14.39, all counts, CIs, halves). `scripts/breadth_forward/breadth_forward.mjs` (forward window,
  complete RTH sessions only, append-only counts-only fires.jsonl / summary.json, `--read` guards: date, >= 60 per group, FROZEN) +
  6 unit tests.
- Breadth read straight from Sierra (`scid_loaders.mjs`): flags identical to the 11-19 files on every overlapping minute (34,560 / 34,560).
- VX (for `spStress`): Hydrogen's scid re-implementation DISAGREED with the 11-19 data (spread differed almost every minute; flag
  agreement 12-97% by week), so it was removed. The source is `scripts/breadth_forward/build_vx_1m_forward.py`: the 11-19 builder with only
  the contract list and expiry backstop generalised (computed rule reproduces the hand list); byte-identical to the 11-19 file over
  2026-06-15..11-18 (107,537 bars, same rolls). The runner fails closed on a stale cache (no fallback).
- T3: `scripts/stat_model/next_tests/breadth_t3_forward.py` (explore definitions + the model's own target code `t5_size`; nightly
  counts only, `--read` only under the family's FORWARD look).
- `--read` order: ONE FORWARD look (tests 3) logged first, then T3 under that look id, then T1 / T2, Holm m = 3 at 0.10.
- Nightly: `forward_nightly.sh` step 9c (stat-forward.timer 17:05 ET; each session is scored the evening after it completes).
- J205 (Hydrogen High review-only) = FIX; all applied by Claude and re-verified:
  1. `--read` refuses unless T3 also has >= 60 per group (t3_summary.json) BEFORE the one-shot look; the look id is checked; T3's own
     `--read` also enforces the date, FROZEN and >= 60 when run alone.
  2. VX minute grid frozen: before 2026-11-19 exactly the 11-19 grid (still byte-identical), after it only minutes where the ACTIVE pair
     traded, so a new contract / roll can never rewrite past rows (verified: a build to today equals a build to 11-28 on every shared row).
  3. T3 joins the T5A forward log to events on the decision TIME, not on eid (a row position in a nightly-rebuilt file).
  4. A session is scored only when NQ, both breadth series (to >= 15:55 ET) and VX (to >= 15:45 ET) are complete; otherwise it is deferred
     and retried the next night (never locked in with missing flags).
  Verified by J205 independently: T1 / T2 11-19 numbers exact; scid breadth 105,509 / 105,509 values and 42,350 / 42,350 flags identical;
  T3 target with the bounded build equals the full build (528 / 528, diff 0); nothing nightly prints P&L or residuals.
