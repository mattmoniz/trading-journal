# Edge Factory 10-year retro test: pre-registration (row 245)

Status: FROZEN 2026-12-02 (after J179 critique, J180 build, J181 final review + fixes; nothing has been run on outcomes)
Date: 2026-12-02
Design: docs/EDGE_FACTORY_DESIGN_20261202.md (row 244), precedence 10 > 9 > 8 > 1-7. Build: J178 (merge 2d657722) + J180 (merge 64bcdd23) + J181 fixes (577607f3).
User intent (verbatim): "I don't want to invest 60 to 120 days if there's no proven effect ... if there is a proven effect, we can ride it
right into the current live market from its history". "a one-month edge ... as long as we know when to stop and we do a statistically".

## 1. Question
Does any pre-registered rule that switches the user's setup families ON / OFF (or vetoes a side) from causal market state ("what's paying",
the other markets, how today's setups are going) beat the incumbent day switch S2 on a 10-year simulated setup universe, first on a
2016-2022 screen and then on ONE 2023-2026 confirmation read?

## 2. Data (all causal: at time t only bars stamped <= floor(t) - 1 min, cv-118)
- Simulated setup universe: scripts/edge_factory/sim_universe.mjs runs backtest_unified.js's real detectors (hr-022) on stitched NQ 1-min
  bars, 2016-10-01..2026-11-30, at LIVE-like 1-min fills. RTH only. cv-068: simulated != live, so this tests the MECHANISM.
  - Primary universe EXCLUDES detectCoilSurge: its static 40-point coil range (hr-003 breach) gives 10 fires in 2016-2019 and 0 after,
    so it would act as a regime dummy. A sensitivity run with it included is reported, never used for PASS.
  - Not simulated (say so in every report): AMT_TELL, OVERNIGHT_ORDERFLOW, 500V tick setups, Globex level fades. A PASS here says nothing
    about those families.
- F2 inputs: stitched NQ / ES / ZN 1-min, VIX / VX daily, COT (already read in v1-v3 and row 238, so LEAD-only, section 9 C),
  plus RTY and DX (NEW: never screened; downloading 2026-12-02) and 6E (new, reserve).
  - RTY / DX are ingested with the repo's stitch + roll calendar (tick_store / features_bars conventions, cv-133 exact names).
  - Coverage gate, checked BEFORE freeze and with no outcomes: >= 90% of screen sessions and >= 90% of confirmation sessions have a valid
    RTY (resp. DX) value at each decision time. An input that fails the gate drops its arms, and the drop is written here before freeze.
- Decision times: RTH 09:25 ET, Globex 17:55 ET, plus 240-minute blocks (f2_state.py).

## 3. Arms (one BH family, m = 19)
Every arm is a mask over the same simulated fires (memory: all models judge the same candidate set). All masks are causal.

| # | Arm | Rule |
|---|---|---|
| 1 | F1_RIDE_L5 | Macro-unit (style FADE/CONT x direction x RTH) ON while its standardized CUSUM has not stopped; trailing 5 sessions; restart symmetric CUSUM |
| 2 | F1_RIDE_L10 | as 1, lookback 10 |
| 3 | F1_RIDE_L20 | as 1, lookback 20 |
| 4 | F1_RIDE_L10_CD | as 2, restart = cooldown + positive trailing shadow window (S2-style) |
| 5 | F1_FADE_L10 | Reversal: unit ON after its CUSUM stop (turn on losers), OFF after a run of wins |
| 6 | F2_COMPOSITE | Vote of htf_trend, es_nq_rel, zn_riskon, vx_contango, rebal_lean; BULL vetoes FADE_SHORT, BEAR vetoes FADE_LONG |
| 7 | F2_ES_NQ_REL | sign(ES - NQ 4h return) as the bias, same veto |
| 8 | F2_VX_SLOPE | VX contango = BULL, backwardation = BEAR |
| 9 | F2_HTF_TREND | sign(NQ 20-day return) |
| 10 | F2_RTY_REL (new data) | sign(RTY - NQ 1-day return): small caps leading = risk-on = BULL |
| 11 | F2_DX (new data) | sign(-DX 1-day return): falling dollar = risk-on = BULL |
| 12 | F2_COMPOSITE_X (new data) | Vote of arm 6's five plus RTY_REL and DX (7 votes, majority) |
| 13 | F3_TAPE_M2 | Today's tape: from fires already resolved (exit < now), >= 2 of them, the side with positive and larger P&L vetoes the other side (all styles) |
| 14 | COMB_F1_AND_F2 | 2 AND 6 |
| 15 | COMB_F1_F2_F3 | 2 AND 6 AND 13 |
| 16 | COMB_F2_SW_F1 | F1 on direction x session units (RIDE L10) AND 6 |
| 17 | COMB_F1_AND_F2X | 2 AND 12 |
| 18 | F2T_RTH | Direct market test, no setups: F2_COMPOSITE_X bias at 09:25 vs the session's directional expansion asymmetry sign (compute_f2_targets) |
| 19 | F2T_GLX | as 18 at 17:55 for the Globex session (hr-002, hr-039: judged on its own, no RTH numbers reused) |

Arms 10-12 and 17 exist only if their input passes the coverage gate. F1 thresholds: f1_cusum.py as merged (REF_WINDOW 60, BOOT_HORIZON_W
20, alpha_stop 0.05, all h_stop from the rolling stationary bootstrap, hr-003). Nothing is tuned after this file freezes.

## 4. Statistics
- Arms 1-17 score the paired daily difference d_t = P&L_arm(t) - P&L_S2(t) over session dates (a day with no fires is 0). S2 is the repo's
  real adaptive_switch.run_s2_day_switch(k_scale 0.75, cap_at_s1), run in the same pass (hr-041). Always-on is reported beside it.
- Arms 18-19 score a hit indicator on non-NEUTRAL decisions (1 if the bias sign equals the asymmetry sign, else 0), minus 0.5, per day.
- Inference: the delete-a-block jackknife t(G-1), G = SEQ_JK_G = 8 contiguous blocks (seq_scorer.py; J178 Q1: G = 20 over-rejected
  AR(1) phi 0.7 nulls). One-sided p (arm better).
  - Calibration gate before the run (cv-120): the synthetic AR(1) + t(4) + sparse-zero nulls re-run at N = 1,550 (screen) and N = 970
    (confirmation) sessions, 1,000 seeds per cell, <= 66 / 1,000 rejections two-sided at 0.05 in every cell. A failing cell blocks the run.
- Placebo (section 8): each arm's driving state is circularly shifted by a whole number of sessions (shift drawn from [60, N-60], 200
  shifts, fixed seed 245001) and rescored. The arm's real t must exceed the placebo 95th percentile. This breaks the timing link while
  keeping the state's own persistence.
- SCREEN (2016-10-01..2022-12-31), look 1: BH q = 0.10 over all arms present (m <= 19). Screen PASS = BH q <= 0.10 AND total delta > 0
  AND both halves of the screen positive AND real t above the placebo 95th percentile.
- CONFIRMATION (2023-01-01..2026-11-30), look 2, ONE read, computed ONLY for the screen survivors (non-survivors are never scored on
  2023-2026; the file of survivors is committed before look 2). Confirm PASS = Holm step-down, one-sided, family alpha 0.10 across the
  survivors AND total delta > 0 AND jackknife_delta > 0 (remove the best day, still > 0) AND passes_both_directions (beta_split.py: positive
  on NQ up days and on NQ down days) AND max drawdown of the arm's daily P&L <= S2's.
- Label: a PASS is "historically proven on read data" (section 10 D), never "confirmed". Arms 10-12, 17 rest on fresh inputs and say so.

## 5. Episode tables (descriptive, section 10 B; never part of PASS)
For every arm, on both windows: episodes ridden, hit rate of entries, median entry and exit lag versus the ex-post episode start and end
(non-causal, labelled), P&L per episode, share of episodes stopped before giving back more than half their gain (episodes.py).

## 6. What each outcome means
- An arm passes both looks: it starts as a paper arm at its history-computed state (no warm-up), then the 20-30 session MECHANICS check
  (live decisions match the replay, J174-style parity, no significance test), then a Sim1 proposal through hr-031 / hr-073 with the user's
  go, with a CUSUM kill switch on its own live P&L (threshold from its historical episode distribution).
- Screen survivors that fail the confirmation: parked with the numbers; no forward slot.
- No screen survivors: the family is parked (section 8 rule). The report states the MDE so a null is not oversold (co-025: a retirement
  needs two powered nulls).
- Power note, computed with no outcomes before freeze: the MDE in $/day at 80% power for the jackknife on the dry-run day counts goes here.

## 7. Ledger and code obligations before the run (hr-023, cv-111)
1. retro.py gains the split into --run-screen (look 1) and --run-confirm --survivors <file> (look 2); each logs its own research_looks
   row FIRST via the ledger helper and refuses without --i-am-claude and this file's FROZEN status line.
2. Placebo shifts, the coil-surge exclusion flag, the RTY / DX loaders, arms 10-12 and 17-19, the confirmation Holm, jackknife_delta,
   passes_both_directions and the drawdown check are added and unit-tested on synthetic data.
3. The calibration gate (section 4) passes as a separate command before look 1.
4. Final check before look 1: Claude audit plus a Hydrogen High review-only pass of the build and this file (user 2026-12-02: Opus extra on hold).
5. Register row 245, claim and register next-test lines at registration (co-023).

## 8. Amendment A (2026-12-02, before freeze; the user: "you're comparing it to my setups that aren't doing well and not against the overall market direction?")
Beating S2 alone is too low a bar: S2 runs on setups that are losing, so a rule could "beat" it just by trading less of a losing thing,
and NQ rose in most of 2016-2026, so a rule could look smart just by leaning long. Binding additions (supersede section 4 where they conflict):
- A1. Absolute P&L: a PASS (screen and confirmation) also needs the arm's OWN total P&L > 0 after costs, with its own one-sided jackknife
  p < 0.05. Cutting losses relative to S2 without making money is reported as "loss reducer", never as edge.
- A2. Market-direction benchmarks, scored in the same pass (hr-041). Arms 1-17 must also beat each of these (paired daily difference,
  same jackknife, one-sided p < 0.05 at the confirmation; reported at the screen):
  - B_TREND: take only the fires on the side of NQ's prior-day direction (yesterday up = longs only).
  - B_HTF: take only the fires on the side of NQ's 20-day trend.
  - B_LONG_ONLY: take only long fires (the "NQ mostly went up" benchmark).
  - B_NQ: hold 1 MNQ in the direction of the rule's net bias for the session, no setups (pure market beta). For veto arms with no bias,
    B_NQ = long 1 MNQ for the session.
- A3. Arms 18-19 (direct direction calls): the day score is (hit - base rate), where the base rate is the trailing 250-session share of
  asymmetry signs matching the naive call (yesterday's sign persists), computed causally. A PASS must beat naive persistence and the
  up-day base rate, not 50%.
- A4. Every report shows, side by side: the arm, S2, always-on, B_TREND, B_HTF, B_LONG_ONLY, B_NQ, so the reader sees whether the rule
  adds anything beyond following the market.

## 9. Amendment B: J179 Hydrogen High critique (2026-12-02, before freeze; report scratch/hydrogen_queue_reports/J179.md, verdict AMEND)
Precedence: 9 > 8 > 1-7. Claude re-checked the code claims directly (hr-034) before adopting: the F2/F3 masks are Always-On & veto but
scored against S2 (retro.py 330-338, 487); the confirmation uses a raw p < 0.05 for all arms (529); episodes are fed the post-mask series
(493); _asof_join_bars tol 120 min; the GLX target slice spans RTH (f2_state 274-276); 1-day returns are a 1,380-bar shift (110-111);
nl30 uses today's end-of-day score (sim_universe 295/410). All confirmed. Adopted (exact text in J179.md, sections cited):
- B1 (J179 s1). Three BH families at the screen: A = LEAD setup-book arms 1-9, 13-16 (m 13; also report incremental value conditional on
  s_lean, vix1d_high, va_ib); B = fresh-input arms 10-12, 17 (m <= 4); C = direct direction arms 18-19 (m 2). Confirmation: one Holm 0.10
  over A + B survivors, a separate Holm 0.10 over C survivors.
- B2 (s2). Baselines: F1 and combined arms replace S2 and are paired against S2, AND must beat Always-On; combined arms must also beat
  F1_RIDE_L10 alone. F2 / F3 arms are vetoes ON TOP OF S2 (S2 & veto vs S2), AND (Always-On & veto) must beat Always-On. Together with
  Amendment A (own P&L > 0; beat B_TREND, B_HTF, B_LONG_ONLY, B_NQ), these are the PASS conditions.
- B3 (s3). Retro inference uses G = 20 (N >= 300); SEQ_JK_G = 8 stays for forward cohorts. The calibration gate adds Markov-clustered-zero
  cells (mean run 15, p0 0.50 / 0.75) and ar_weight 0.35, at N 1,550 and 970, and checks one-sided 0.05 as well as two-sided.
- B4 (s4). Placebo statistic = mean_d, not t. F1 states forward-filled on the full session calendar before shifting; F3 on a 1-minute
  (session, tod) grid; combined arms shift all components by the same k.
- B5 (s5). --exclude-coil-surge implemented; the static point brackets of the other detectors disclosed (cv-068); nl30 computed from the
  prior 30 sessions only and the vwapStd fallback made causal, before any run.
- B6 (s6 + Amendment A3). GLX target slice fixed to 18:00-09:29 ET. Arms 18-19 score y_t = bias_sign x (fade_runover_asym - its causal
  trailing 250-session mean), 0 on NEUTRAL / asym 0 / NaN, over all sessions; a PASS must also beat naive persistence (A3).
- B7 (s7). RTY / DX / 6E ingested with exact pre-2020 names (cv-133), PLAUSIBLE ranges, roll_offsets, thin_front masked, and 4h / 1d
  returns by timestamp (ts - 4h / ts - 24h, tol 120 min), not bar counts. CME RTY starts mid-2017 (the download begins RTYU17), so RTY-based
  arms (10, 12, 17) use a screen window of 2017-09-01..2022-12-31 and the coverage gate is measured on that window; this is fixed now,
  before any outcome. 6E only substitutes for DX if DX fails its gate. Arm 12 pins: BULL if vote_sum >= 2, BEAR if <= -2 (Arm 6's rule).
  The RTY sign prior is ambiguous (small-cap rotation can mean NQ weakness); it stays locked as written and its two-sided p is reported.
- B8 (s8). OPEN_1755 / OPEN_0925 joins use tol 4,320 min (Monday and post-holiday decisions were all NaN); fire / exit timestamps in UTC.
- B9 (s9). One-shot looks: --run-screen and --run-confirm each refuse if a look already exists for their (family, window), log the look
  FIRST with fixed refs (edge_factory_retro_20261202_screen / _confirm), record git head + prereg sha256, need a clean tree; the survivor
  manifest is committed between looks; --run-confirm refuses on 0 survivors and never scores non-survivors on 2023-2026. A synthetic
  end-to-end pass of both (cv-111) and the MDE (sigma_d units plus an outcome-free $/day proxy) are done before freeze. recordClaim at
  registration and after each look.
- B10 (s10). Episodes are computed per macro-unit on the UNMASKED unit P&L with the arm's on-mask; giveback counts only runs that actually
  stopped. Arm 16 switches whole directions (veto_style_only = False: the user's "F2 as a direction switch"). Live handoff and the kill
  switch are as written in J179 s10 (RTH non-exempt families only; AMT_TELL stays exempt; F1 bridged to live B0 fires from 2026-07-09;
  kill: CUSUM on d_t / sigma_hist, h_kill = the stationary-bootstrap 95th percentile at W 20, no auto-restart).
- NOT adopted: J179 s9 item 5 (an Opus xhigh check); the user put Opus extra on hold 2026-12-02. The final gate is Claude's audit plus a
  Hydrogen High review-only pass of the build (section 7 item 4).

## 10. Amendment C: the dollar input (2026-12-02 ~09:40 EST, before freeze, no outcomes seen)
- DX futures (ICE) are not available on the user's Sierra feed (Sierra no longer carries ICE real-time / intraday data; no DX files on
  disk). DX therefore FAILS its coverage gate, and per B7 the reserve 6E substitutes: Arm 11 becomes F2_6E = sign(+6E 1-day return),
  rising euro = falling dollar = BULL; Arm 12's vote uses F2_6E in DX's place; Arm 17 unchanged otherwise.
- The USDX spot index exists in Sierra (FX Indexes) but its intraday history depth is unknown; the user chose not to download it, and
  6E's daily returns move close to the inverse of the dollar index (EUR is ~58% of its weight), so USDX would add little. Not used.

## 11. Amendment D: pre-freeze numbers and the last open choices (2026-12-02 ~10:10 EST, J180 merged; no outcomes seen)
- Coverage gate (J180, counts only; >= 90% needed): RTY screen 2017-09-01..2022-12-31: OPEN_0925 100.00%, OPEN_1755 96.50%, RTH fires
  99.98%; RTY confirmation 100.00% / 96.43% / 99.98%. 6E screen 99.68% / 95.29% / 99.24%; 6E confirmation 100.00% / 97.25% / 99.29%.
  DX: 0 of 42 files (not on the feed). RTY and 6E PASS; DX FAILS, 6E substitutes (Amendment C).
- Family C (arms 18-19) screen window = 2017-09-01..2022-12-31, the same as the RTY arms, so F2_COMPOSITE_X always has all 7 votes
  (J180 Q2). Family A keeps 2016-10-01..2022-12-31.
- Simulated universe after the J180 lookahead fixes: 76,470 fires (coil-surge 10 -> 0 excluded; bracket breakout 249 -> 238 with nl30 from
  the prior 30 sessions; VWAP magnet 1,075 -> 1,086 with the causal vwapStd fallback).
- Calibration gate (G = 20; 30 cells x 1,000 seeds at N 1,550 and 970, incl. Markov-clustered zeros and ar 0.35): max 63 / 1,000
  two-sided and 61 / 1,000 one-sided; correlated-null BH FDR 0.072. PASS.
- MDE (80% power, family alpha 0.10, df 19), in sigma_d units / outcome-free $/day proxy ($100 nominal trade SD x sqrt(30 fires x 0.15
  disagreement) = $212/day SD; a PROXY, not a measured SD): Family A screen 0.089 sigma_d (~$19/day); Family B screen 0.081 (~$17/day);
  Family C screen 0.065 sigma_d of the centered asymmetry score. Confirmation with 1 survivor 0.070 (~$15/day), with all m 0.094 (~$20/day).
  A screen null therefore rules out effects of roughly $20/day or more on this simulated universe, not smaller ones.
- Run location: the ledgered looks need a clean git tree; main's working tree always carries nightly outputs, so both looks run from a
  fresh worktree of the FROZEN commit, with read-only data inputs symlinked (no edits to main's files).

## 12. Amendment E: J181 final review fixes (2026-12-02 ~10:30 EST; FREEZE point; no outcomes seen)
J181 (Hydrogen High, read-only, standing in for the Opus check while it is on hold) returned FIX FIRST; all items fixed by Claude (577607f3),
15 unit tests and --synthetic-check PASS after the edit:
- F2T centring (B6): mu_asym_250 is taken over non-zero-asym sessions only, the same population y_t scores, so p0 x (p+ - p-) of NQ's
  drift is no longer left uncentred.
- F2T_GLX's both-directions check splits on Globex-session NQ moves (18:00-09:29 ET), never RTH moves (hr-002 / hr-039).
- The s_lean conditional tag uses only htf_dir blocks decided at or before 09:30 ET that session (it took the 14:00 ET block; cv-118).
  Descriptive only, never PASS.
- fx_mode is passed explicitly (6E per Amendment C) to every F2 build; --include-coil-surge refuses to spend Look 1 or Look 2; the screen's
  outcome calls see NQ bars <= 2022-12-31 only; the survivor manifest is written to reports/edge_factory_retro_survivors_20261202.json and
  committed before Look 2.
- Family C screen MDE uses N = 1,343 (2017-09-01 start): 0.071 sigma_d (Amendment D said 0.065 on N 1,570).
- Noted, not changed: F2_ES_NQ_REL compares ES's time-based 4h return with NQ's 240-bar 4h return (NQ trades nearly every minute, so the
  two agree closely); the Globex asymmetry threshold stays 0.50 x 23-hour ADR20 as built (fewer scored nights, lower power, stated).
- Run: both looks run from a fresh worktree of this frozen commit (real scratch/ dir, read-only inputs and .env / node_modules symlinked).
