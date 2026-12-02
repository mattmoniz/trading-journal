# Edge Factory grid on the user's ORDER-FLOW setups, 10 years: pre-registration (row 248)

Status: FROZEN 2026-12-02 after J192 (Hydrogen High review-only of the build: FIX; all fixes applied, section 11). Amended after J188 (Hydrogen High
critique, READY TO BUILD after amendments; all adopted 2026-12-02, section 11). Choice A
decided by the user 2026-12-02: spend the sealed year for the confirmation. No outcome of any tell / vacuum / turn fire before 2023 has ever been read.
Date: 2026-12-02
Family: orderflow_edge_grid_20261202
User (2026-12-02): "rebuild the user's setups over years of history to test ride / stop rules on them" (J184 scoping), "a one-month regime
pocket IS edge if a causal rule detects it, rides it and stops statistically" (memory feedback_regime_riding_is_edge_20261202),
"Yes start drafting", "get working in the critique after its done". Machinery and statistics: docs/EDGE_FACTORY_RETRO_PREREG_20261202.md
(row 245, look 772: 0 of 19 survived on the SIMULATED level-fade universe; cross-market vetoes cut losses but failed the placebo). This file
reuses that machinery on a different universe: the user's own order-flow setups, rebuilt bar for bar with the live code.

## 1. Question
On the user's live order-flow setups (AMT tell, liquidity-pull expansion, turn signal), rebuilt over 2017-2022 with the live detectors,
does any causal rule that rides a setup family while it pays and stops it statistically when it stops paying (F1), or vetoes a side from
the market's own state (F2) or today's tape (F3), beat simply taking every fire (ALWAYS-ON), and the incumbent day switch S2?

## 2. Universe (built and live-parity checked before this file; outcome-blind so far)
- Bars: scratch/volbars500_10y, 500-contract split bars from the 10-year tick store (scripts/fire_sim/build_volbars_500.py
  --ticks-store stat_model; 2,360 sessions 2016-09..2026-12, sealed 2025-05-17..2026-06-14 NOT built). Sessions with
  manifest.live_comparable = False (47: a dropped roll evening, or the store's contract differs from live's Monday-of-expiry-week roll)
  are EXCLUDED from every arm and baseline (counted and reported). The 1,523 screen sessions include 39 CME sessions on NYSE holidays
  (Globex trades them; disclosed, kept).
- Fires (entry fields only so far):
  - TELL: scripts/amt_vbars/history_10y_fires.py (live core.replay; live parity 379 / 379 exact incl. stop distance). Book V1 only (the one
    ordered book; V3 is an unordered research variant, V1P is watch-only).
  - VAC: scripts/vacuum_sim/history_10y_fires.py, expansion rows with taken = True (live parity 734 / 735, taken 100% equal), RTH and GBX
    tracks. First usable fires 2017-07-05 (2017-01..05 Globex sessions average 45-63 500V bars, below features.py WARM = 60 over K_PRIOR
    = 20 sessions).
  - TURN: same script, kind = S2_IGNITION rows with taken = True (live parity 599 / 599, qualified / taken 100% equal), RTH and GBX (first
    taken fire 2017-07-12). Disclosed overlap: 82.5% of 2017-22 TURN taken fires fall on the same (date, track, bar) as a VAC event (J188:
    44.7% same bar AND direction as a VAC taken fire). Live allows same-direction stacking, so both stay in ALWAYS-ON; a VAC+TURN-deduplicated
    ALWAYS-ON (TURN dropped where a same-bar same-direction VAC taken fire exists) is a reported sensitivity.
  - Not in the universe (said in every report): GRIND_UP (its 2016-22 outcomes were read, look 776), OVERNIGHT_ORDERFLOW (0 fires
    2016-2019 with the static 65-point legs), STACK_VOL_BREAK / IB_LOW_PNR / MINOR_DEFENDED (need 10-year level_prices or are ~10 a year).
- Live gates NOT reproduced (disclosed; they can only remove or flip fires): the tell's Book C flip context and dayStateGate; VACUUM_EXP
  Globex's open-Globex-level requirement (gbxRequireOpenLevel: not reproducible causally without 10-year level_prices and Globex level-fade
  replays) and gap gate (gbxRequireGapWith: reported as a VAC|*|GBX gap sensitivity); the cross-family opposite-direction busy lock
  (isBusyAcrossFamilies: J188 counts 1,502 opposite TELL / VAC pairs within 10 minutes in 2016-22 RTH; ALWAYS-ON lets them hedge, so any
  arm that removes one side is also reported with a busy-lock sensitivity). Each family keeps its own intra-family lock (inside the code).
  Candidates are judged as candidates (memory: all models judge the same candidate set; gates decide orders).

## 3. Outcomes (each family's OWN research outcome function, hr-022; computed only inside the logged looks)
- TELL: trade.simulate's own trade (entry = next bar open + 1 tick slip, the V1 stop / tell-fade exit, 15:55 flatten), $2 / point and $2
  round trip (trade.py constants; ~$3 total friction). VAC and TURN: shadow.calc_outcome (30-bar hold from the next bar's open, the 2.5 x
  EMA10(TR) stop, hard flat 09:29:50 Globex / close - 300 s RTH), net_stop25 (cost 2.0 points = $4 per trade + 1 tick stop slip). Per-trade
  costs differ by family and are stated in every report.
- Fill realism (cv-121): PRIMARY = the research fill (next bar open). STRESS, reported for every arm and baseline: entry delayed to the
  first tick in scratch/stat_model/ticks/NQ/<date>.parquet with sec >= sig_end_sec + lag_s (live_lag.json p50: TELL 11.97 s, VAC / TURN
  11.64 s; no entry after the family's flat cutoff), priced at tick price + dir x 0.50 (2 ticks total slip), the bar walk continuing from
  the bar holding that tick. 500V bars alone cannot resolve the lag (J188: 64%-100% of entry bars last longer than lag_s). A PASS must stay
  positive vs ALWAYS-ON under STRESS.
- Per-fire columns for retro.py: date, eff_session_date, tod (0..1439 ET), exit_tod, fire_utc, exit_utc, direction LONG / SHORT, sess RTH /
  GBX, style_group TELL / VAC / TURN, unit_dir, sess_dir (direction|sess), pnl (USD, 1 MNQ), scale_pts, detector. Chronological sorting uses
  fire_utc, never (date, tod) (that misorders 00:00-09:29 before 18:00-23:59).

## 4. Units (F1 macro-units, hr-072)
TELL|LONG|RTH, TELL|SHORT|RTH, VAC|LONG|RTH, VAC|SHORT|RTH, VAC|LONG|GBX, VAC|SHORT|GBX, TURN|ALL|RTH, TURN|ALL|GBX. TURN is pooled by
session (TURN|SHORT|RTH has 91 active sessions and TURN|*|GBX 47 L / 45 S in 2016-22, leaving <= 51 after f1_cusum.py's 40-session
warm-up); direction-level TURN steering is covered by arm 6. A unit with fewer than 20 active sessions in a window stays ON in F1 and is
reported descriptively.

## 5. Arms (one BH family; m = 12 fixed at freeze)
Every arm is a causal mask over ALWAYS-ON (all fires of the universe). Thresholds from f1_cusum.py as merged (REF_WINDOW 60,
MIN_REF_SESSIONS 20, BOOT_HORIZON_W 20, alpha_stop 0.05, h_stop from the rolling stationary bootstrap, hr-003). Unlike row 245, F2 / F3
vetoes apply to ALL families (veto_style_only = False) directly on ALWAYS-ON (not on top of S2); F2 uses fx_mode = '6E' (Amendment C of
row 245). Nothing is tuned after freeze.

| # | Arm | Rule |
|---|---|---|
| 1 | F1_RIDE_L5 | each unit ON while its CUSUM has not stopped; trailing 5 active sessions; restart = symmetric CUSUM |
| 2 | F1_RIDE_L10 | as 1, lookback 10 |
| 3 | F1_RIDE_L20 | as 1, lookback 20 |
| 4 | F1_RIDE_L10_CD | as 2, restart = cooldown + positive trailing shadow window |
| 5 | F1_FADE_L10 | reversal control: unit ON after its CUSUM stop, OFF after recovery (starts OFF; ~15% ON on random walks, so A1 own P&L and the placebo guard it) |
| 6 | F1_RIDE_L10_DIR | as 2 on direction x session units pooled over families (LONG|RTH, SHORT|RTH, LONG|GBX, SHORT|GBX) |
| 7 | F2_HTF_TREND | sign(NQ 20-day return): BULL vetoes SHORT fires, BEAR vetoes LONG fires (all families) |
| 8 | F2_COMPOSITE | row-245 arm 6 vote (htf_trend, es_nq_rel, zn_riskon, vx_contango, rebal_lean), all-family direction veto |
| 9 | F2_COMPOSITE_X | row-245 arm 12 vote (8 + RTY_REL + 6E); screened from 2017-09-01 (RTY coverage gate) |
| 10 | F3_TAPE_M2 | today's resolved fires in the same CME session (exit_utc < fire_utc), >= 2 resolved: the positive, larger side vetoes the other |
| 11 | COMB_F1_AND_F2 | 2 AND 8 |
| 12 | COMB_F2_SW_F1 | arm 6 AND arm 8: the regime-conditional directional ride / stop (retro.py's existing arm 16 logic) |

Why these: F1 (ride / stop) is the user's question and was never tested on these families; F2 / F3 failed the placebo on the SIMULATED
level fades (look 772), and a different universe is a fresh question, but they are limited to 4 arms. Arm 12 is the explicit "ride the
regime and know when to stop" arm (J188 section 4.3). The row-245 direct-market arms (18-19) are not repeated.

## 6. Baselines and statistics
- Baselines, computed in the same pass (hr-041): ALWAYS-ON = PRIMARY comparator; S2 (adaptive_switch.run_s2_day_switch(k_scale 0.75,
  cap_at_s1) on these units, using UTC fire / exit times) = secondary; the row-245 Amendment A market benchmarks (B_TREND, B_HTF,
  B_LONG_ONLY, B_NQ); own P&L > 0 (one-sided p < 0.05). The live SIM1_STEPDOWN rule is NOT a baseline: it demotes permanently, and on
  zero-mean random walks it kills 95-99% of fires within year 1 (J188 section 5).
- Statistic: paired daily difference d_t = P&L_arm(t) - P&L_ALWAYS_ON(t) over the window's live_comparable session dates (no fire = 0).
  Delete-a-block jackknife t(G-1) with G = 8 for EVERY N (retro.py's forced G = 20 at N >= 300 failed calibration here: 69 / 1,000 at
  N 1,587, zero share 0.55, AR phi 0.7), one-sided.
- Calibration gate before look 1 (cv-120): synthetic AR(1) + t(4) + Markov-clustered zero days at N in {1,523, 710, 265} and zero share up
  to 0.85, 1,000 seeds per cell, <= 66 / 1,000 rejections (two-sided and one-sided at 0.05) in every cell. A failing cell blocks the run.
- Placebo: each arm's driving state circularly shifted by whole sessions in [60, N-60], 200 shifts, seed 248001, on full CME session grids
  (18:00-17:00 ET, not the RTH 390 minutes) against ALWAYS-ON; real mean_d > placebo p95 mean_d.
- SCREEN 2017-01-01..2022-12-31 (N = 1,523 live_comparable sessions; the 2016-10..12 tell sessions are F1 / S2 warm-up only, never scored;
  VAC / TURN enter 2017-07-05; arm 9 scored on 2017-09-01..2022-12-31, N = 1,353), look 1. PASS = BH q <= 0.10 AND total delta > 0 vs
  ALWAYS-ON AND >= 0 vs S2 AND both screen halves positive AND real mean_d > placebo p95 AND own P&L > 0 (p < 0.05) AND positive vs ALWAYS-ON
  under STRESS fills.
- CONFIRMATION, look 2, ONE read, survivors only (the survivor file is committed first; non-survivors are never scored on any later data).
  F1 state is carried forward causally from the pre-confirmation sessions without scoring them (retro.py run_confirm pattern). Confirm PASS =
  Holm one-sided alpha 0.10 across survivors AND total delta > 0 AND jackknife_delta > 0 AND passes_both_directions (beta_split.py) AND max
  drawdown <= ALWAYS-ON's AND positive under STRESS AND the arm's own total P&L > 0 (J192 amendment: beating a losing ALWAYS-ON is not
  enough). Window: section 9 A.
- Descriptive, never PASS: the episodes table (episodes.py), per-family / per-unit / per-year deltas, ALWAYS-ON's own P&L by unit and year,
  the VAC+TURN-deduplicated, busy-lock and VAC GBX gap sensitivities.

## 7. Power (J188 random-walk DRY on the real fire calendar, 10 seeds; no outcomes)
ALWAYS-ON daily SD ~$196; F1_RIDE_L10 difference SD ~$68 (12.0% fire disagreement, 61.4% zero-difference days). 80%-power MDE (G = 8,
df 7, family alpha 0.10): screen N 1,523, m 12: 0.103 sigma_d = ~$7 / day (F1 SD) to ~$20 / day (full-book SD); arm 9 (N 1,353): ~$7.5 /
~$21; strict sealed confirmation (N ~265, 1-4 survivors): 0.142-0.200 sigma_d = ~$10-14 / day to ~$28-39 / day; read-data confirmation
(N 710): ~$6-8 / day to ~$17-24 / day. A null therefore rules out ride / stop gains above roughly $7-20 per day on the screen.

## 8. Build and ledger obligations before look 1 (hr-023, cv-111)
1. scripts/edge_factory/orderflow_universe.py: joins the three fire files (V1 tell; VAC taken; TURN S2_IGNITION taken), drops
   non-live_comparable sessions, and (inside a look only) attaches the section-3 outcomes by calling trade.simulate / shadow.calc_outcome on
   the cached bars, plus the STRESS fill from the tick store; --dry draws random-walk outcomes at each fire's own hold and stop scale (no
   price after entry). Output in the section-3 schema.
2. retro.py gains --universe orderflow: G = 8 for every N, veto_style_only = False for every F2 / F3 arm, F2 / F3 masks on ALWAYS-ON, d_t vs
   ALWAYS-ON, full-session (1,320-minute) F2 / F3 / placebo grids, the S2 baseline fed UTC times (the Globex -1 day session shift), fire_utc
   sorting. The default simulated level-fade path stays byte-identical (re-run its synthetic check and compare its saved outputs).
3. The calibration gate as a separate passing command; the placebo and every arm unit-tested on synthetic fires, including Globex fires
   after 18:00 and before 09:30.
4. A pipeline check of the full counted path on the ALREADY-READ 2023-03..2025-05-16 window (0-test look) before look 1.
5. Each look logs its research_looks row FIRST (family orderflow_edge_grid_20261202), after every outcome-blind input and mask spec is built,
   and refuses without this file's FROZEN status line, --i-am-claude and a clean worktree of the frozen commit.
6. Claude audit + Hydrogen High review-only of the build and this file before freeze (Opus extra on hold, user 2026-12-02).

## 9. Choices (all decided)
A. DECIDED BY THE USER 2026-12-02 ("Yes spend it"): STRICT, the sealed 2025-05-17..2026-06-14, never read for tell / vacuum / turn:
   spendSealedLook() with the user's go, its bars built inside the spend and only if look 1 has survivors; the unsealed 2023-01..2025-05-16
   + 2026-06-15..2026-11-30 (N 710) reported descriptively beside it, labelled "historically proven on read data". The go covers this
   row's ONE confirmation look only (spent only if look 1 has survivors); it does not cover any other study's use of the sealed year.
B. DECIDED: the screen starts 2017-01-01 for every family (the 67 V1 tell fires of 2016 are warm-up; F1 cannot stop anything before its
   40-session warm-up, so 2016 would only add zero-difference days).
C. DECIDED: VAC|*|GBX stays IN the primary universe as the raw taken candidates (20% of the screen universe and the only frequent Globex
   order-flow unit), with the gap sensitivity and the open-level gate disclosed.

## 10. What each outcome means
- Passes both looks: a paper arm at its history-computed state, the 20-30 session MECHANICS check (live decisions == replay, J174-style),
  then a Sim1 proposal through hr-031 / hr-073 with the user's go, with a CUSUM kill switch on its own live P&L.
- Screen survivor, confirmation fails: parked with numbers. No survivor: parked with the MDE stated (co-025: retiring needs two powered
  nulls).

## 11. Amendment log
- 2026-12-02 J188 (Hydrogen High, READY TO BUILD after amendments; scratch/hydrogen_queue_reports/J188.md): adopted all: retro.py fixes
  (veto_style_only, ALWAYS-ON comparator, full-session grids, S2 Globex shift, G = 8 calibration), the tick-resolved STRESS fill, TURN pooled
  by session, COMB_F2_SW_F1 in place of COMB_F1_F3, power filled in, choices B and C, the SIM1_STEPDOWN exclusion. Claude audit (hr-034):
  confirmed veto_style_only defaults to FADE-only (retro.py:522-531), G = 20 forced at N >= 300 (retro.py:833-838), 1,523 live_comparable
  sessions 2017-2022, TURN taken fires on a VAC bar 82.5% in 2017-22 (J188's 78.5% is all years). Claude added: the VAC+TURN-deduplicated
  and busy-lock sensitivities, the 39 holiday sessions disclosure.
- 2026-12-02 J192 (Hydrogen High review-only of the build vs this file, FIX; scratch/hydrogen_queue_reports/J192.md). Claude audit
  confirmed each and applied all: (1) orderflow_universe.py TELL STRESS walk shared one forward-only trade.Prof across a session's trades
  (a later trade could see an earlier walk's future volume): a fresh Prof per trade; (2) retro.py computed unused F2 NQ outcome targets
  before the look (orderflow has no F2T arms): f2_tgt = None in pipeline-check / screen / confirm, and --run-confirm clips NQ bars to the
  sealed end; (3) abspath output dirs + default=float on the look outputs, stable mergesort for equal-microsecond ticks; (4) Q1 adopted:
  Confirm PASS also needs the arm's own total P&L > 0. Q2 (VAC / TURN STRESS keeps cost 2.0 pts on top of the 0.50 slip): kept, conservative.
  15 unit tests pass; the pipeline check re-run on the read 2023-03..2025-05-16 window after these edits (cv-111) before look 1.
- 2026-12-02 ~15:30 ET, LOOK 784 ABORTED BEFORE ANY OUTCOME (user-approved "Mark aborted, rerun"): look 1 was logged from the clean
  worktree of e46f86be, then the run crashed at module import inside attach_real_outcomes (extract_cells_20261020.py opens
  scratch/contract_by_date_20261020.json, absent in a fresh worktree) before any outcome existed; nothing was produced or seen. Row 784 is
  kept, annotated outcome ABORTED_BEFORE_OUTCOME, tests 0. Code only (no hypothesis, arm, window or rule changed): countLooks gains
  excludeAborted and the one-shot guard skips aborted rows and gives the rerun its own ref (*_rerun1). The worktree gets the shared scratch
  inputs, and the pipeline check is re-run FROM THAT WORKTREE before the rerun (the first check ran in the main checkout, which hid the gap).

## 12. Result: LOOK 1 SCREEN, 2026-12-02 (look 786, ref *_screen_rerun1, clean worktree of bcdc8215; look 784 aborted before any outcome)
NO SURVIVOR (0 of 12). The sealed year is NOT spent (the confirmation runs only with survivors).
- ALWAYS-ON (take every fire): -$105,024 over 1,523 sessions / 24,099 fires (-$4.36 per fire, max drawdown $105,289); S2 -$9,920.
- Every arm beat ALWAYS-ON (BH q <= 0.07, both halves positive, STRESS positive; F1_RIDE_L5 beat the placebo), but every arm's own
  P&L is negative, so all fail the screen's own-P&L condition. They are LOSS REDUCERS, not edges. Best: F1_FADE_L10 -$33,182;
  F2_HTF_TREND -$52,722; F3_TAPE_M2 -$54,571.
- Descriptive (section 6; scratch/edge_factory/orderflow_screen_breakdown.json, same window and outcomes, no new test): every unit loses
  in every year 2017-2022.
  | Unit | Fires | P&L | Per fire |
  |---|---|---|---|
  | VAC RTH | 15,059 | -$70,909 | -$4.71 |
  | VAC GBX | 4,725 | -$16,542 | -$3.50 |
  | TELL RTH | 3,936 | -$14,098 | -$3.58 |
  | TURN RTH | 284 | -$2,196 | -$7.73 |
  | TURN GBX | 95 | -$1,279 | -$13.47 |
  Per year: -$3.76 to -$4.82 per fire. The loss is about the round-trip friction, i.e. near zero before costs.
- Meaning (section 10): no survivor = parked with the MDE stated. The null rules out ride / stop gains above about $7-20 per day. co-025
  powered null #1 for "ride / stop timing of the order-flow setups". The larger finding is the universe itself: rebuilt with the live
  code, the user's order-flow setups have not paid over 2017-2022 at 1 MNQ and realistic costs.
