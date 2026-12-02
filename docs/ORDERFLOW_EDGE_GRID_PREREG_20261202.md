# Edge Factory grid on the user's ORDER-FLOW setups, 10 years: pre-registration (row 248)

Status: DRAFT (Hydrogen High critique pending; no outcome of any tell / vacuum / turn fire before 2023 has ever been read)
Date: 2026-12-02
Family: orderflow_edge_grid_20261202
User (2026-12-02): "rebuild the user's setups over years of history to test ride / stop rules on them" (J184 scoping), "a one-month regime
pocket IS edge if a causal rule detects it, rides it and stops statistically" (memory feedback_regime_riding_is_edge_20261202),
"Yes start drafting" (this file). Machinery and statistics: docs/EDGE_FACTORY_RETRO_PREREG_20261202.md (row 245, look 772: 0 of 19
survived on the SIMULATED level-fade universe; cross-market vetoes cut losses but failed the placebo). This file reuses that machinery on
a different universe: the user's own order-flow setups, rebuilt bar for bar with the live code.

## 1. Question
On the user's live order-flow setups (AMT tell, liquidity-pull expansion, turn signal), rebuilt over 2016-2022 with the live detectors,
does any causal rule that rides a setup family while it pays and stops it statistically when it stops paying (F1), or vetoes a side from
the market's own state (F2) or today's tape (F3), beat simply taking every fire, and the incumbent day switch S2?

## 2. Universe (built and live-parity checked before this file; outcome-blind so far)
- Bars: scratch/volbars500_10y, 500-contract split bars from the 10-year tick store (scripts/fire_sim/build_volbars_500.py
  --ticks-store stat_model; 2,360 sessions 2016-09..2026-12, sealed 2025-05-17..2026-06-14 NOT built). Sessions with
  manifest.live_comparable = False (47: a dropped roll evening, or the store's contract differs from live's Monday-of-expiry-week roll)
  are EXCLUDED from every arm and baseline (counted and reported).
- Fires (entry fields only so far):
  - TELL: scripts/amt_vbars/history_10y_fires.py (live core.replay; live parity 379 / 379 exact incl. stop distance). Book V1 only
    (the ordered book; V3 is a variant of the same signal, V1P is watch-only and never ordered): ~67 (2016) to ~1,000 a year.
  - VAC: scripts/vacuum_sim/history_10y_fires.py, expansion rows with taken = True (live parity 734 / 735, taken 100% equal), RTH and GBX
    tracks. Starts 2017 (the Globex track is too thin for the 60-bar warm-up before that; live needs both tracks).
  - TURN: same script, turn rows with taken = True (live parity 599 / 599, qualified / taken 100% equal), RTH and GBX.
  - Not in the universe (said in every report): GRIND_UP (its 2016-22 outcomes were read, look 776), OVERNIGHT_ORDERFLOW (0 fires
    2016-2019 with the static 65-point legs), STACK_VOL_BREAK / IB_LOW_PNR / MINOR_DEFENDED (need 10-year level_prices or are ~10 a year).
- Live gates NOT reproduced (disclosed; they can only remove fires): the tell's Book C flip context and dayStateGate; VACUUM_EXP Globex's
  open-Globex-level and gap requirements (vacuumLiveOrders.js gbxRequireOpenLevel / GAP_SQL); the cross-family busy lock
  (isBusyAcrossFamilies). Each family keeps its OWN one-position-at-a-time rule (it is inside the replayed code). Candidates are judged
  as candidates (memory: all models judge the same candidate set; gates decide orders).

## 3. Outcomes (each family's OWN research outcome function, hr-022; computed only inside the logged looks)
- TELL: trade.simulate's own trade (entry = next bar open + 1 tick slip, the V1 stop / tell-fade exit, 15:55 flatten), net of $2 / point
  and $2 round trip (trade.py constants). The exit is already inside the replay; only its net is newly READ.
- VAC and TURN: shadow.calc_outcome (30-bar hold from the next bar's open, the 2.5 x EMA10(TR) stop, hard flat 09:29:50 Globex / close
  - 300 s RTH), the net_stop25 column, the same function the live table fills.
- Fill realism (cv-121): the research outcome assumes the next-bar open. PRIMARY = that research fill (the live parity is on decisions,
  not fills). STRESS sensitivity, reported for every arm and baseline: entry delayed to the first tick >= the family's live p50 submit
  lag after the signal bar (live_lag.json: tell 11.97 s, vacuum 11.64 s), plus 1 extra tick of slip. A PASS must stay positive vs the
  baseline under STRESS.
- Per-fire columns for retro.py: date, eff_session_date (session date), tod, exit_tod, direction LONG / SHORT, sess RTH / GBX,
  style_group TELL / VAC / TURN, unit_dir = style|direction|sess, pnl (USD, 1 MNQ), detector.

## 4. Units (F1 macro-units, hr-072: floors scale to each unit's own fire rate)
TELL|LONG|RTH, TELL|SHORT|RTH, VAC|LONG|RTH, VAC|SHORT|RTH, VAC|LONG|GBX, VAC|SHORT|GBX, TURN|LONG|RTH, TURN|SHORT|RTH, TURN|ALL|GBX
(Globex turn pooled over direction: ~10-40 taken a year). A unit with fewer than 20 active sessions in the screen is reported, not scored.

## 5. Arms (one BH family; m fixed at freeze, at most 12)
Every arm is a causal mask over the same fires. Thresholds from f1_cusum.py as merged (REF_WINDOW 60, BOOT_HORIZON_W 20, alpha_stop 0.05,
h_stop from the rolling stationary bootstrap, hr-003). Nothing is tuned after freeze.

| # | Arm | Rule |
|---|---|---|
| 1 | F1_RIDE_L5 | each unit ON while its CUSUM has not stopped; trailing 5 active sessions; restart = symmetric CUSUM |
| 2 | F1_RIDE_L10 | as 1, lookback 10 |
| 3 | F1_RIDE_L20 | as 1, lookback 20 |
| 4 | F1_RIDE_L10_CD | as 2, restart = cooldown + positive trailing shadow window |
| 5 | F1_FADE_L10 | reversal: a unit ON after its CUSUM stop, OFF after a run of wins (the "turn on losers" control) |
| 6 | F1_RIDE_L10_DIR | as 2 on direction x session units pooled over families (LONG|RTH, SHORT|RTH, LONG|GBX, SHORT|GBX) |
| 7 | F2_HTF_TREND | sign(NQ 20-day return): BULL vetoes SHORT fires, BEAR vetoes LONG fires (all families) |
| 8 | F2_COMPOSITE | row-245 arm 6 vote (htf_trend, es_nq_rel, zn_riskon, vx_contango, rebal_lean), same direction veto |
| 9 | F2_COMPOSITE_X | row-245 arm 12 vote (8 + RTY_REL + the 6E input of Amendment C) if the coverage gate passes on this universe |
| 10 | F3_TAPE_M2 | today's resolved fires (exit < now), >= 2 of them: the side with positive and larger P&L vetoes the other side |
| 11 | COMB_F1_AND_F2 | 2 AND 8 |
| 12 | COMB_F1_F3 | 2 AND 10 |

Why these: F1 (ride / stop) is the user's question and was never tested on these families; F2 / F3 failed the placebo on the SIMULATED
level fades (look 772), and a different universe is a fresh question, but they are kept to 4 arms. The row-245 direct-market arms (18-19)
are not repeated (they do not depend on the universe).

## 6. Baselines and statistics (row 245 section 4 unless stated)
- Baselines, computed in the same pass (hr-041): ALWAYS-ON (every fire of the universe) = PRIMARY comparator; S2
  (adaptive_switch.run_s2_day_switch(k_scale 0.75, cap_at_s1) on these units) = secondary; the Amendment A market benchmarks (B_TREND,
  B_HTF, B_LONG_ONLY, B_NQ); own P&L > 0. [Open for critique: also replay the live SIM1_STEPDOWN rule as the incumbent, if a causal
  replay of it exists.]
- Statistic: paired daily difference d_t = P&L_arm(t) - P&L_ALWAYS_ON(t) over the screen's session dates (no fire = 0). Delete-a-block
  jackknife t(G-1), G = 8 (seq_scorer.py), one-sided. Calibration gate before look 1 (cv-120): synthetic AR(1) + t(4) + sparse-zero nulls
  at THIS universe's session count and zero share, 1,000 seeds per cell, <= 66 / 1,000 two-sided rejections at 0.05.
- Placebo: each arm's driving state circularly shifted by whole sessions in [60, N-60], 200 shifts, seed 248001; real t > placebo p95.
- SCREEN (2016-10-01..2022-12-31; TELL from its first usable baseline, VAC / TURN from 2017), look 1: PASS = BH q <= 0.10 AND total delta
  > 0 vs ALWAYS-ON AND >= 0 vs S2 AND both screen halves positive AND real t > placebo p95 AND positive vs ALWAYS-ON under STRESS fills.
- CONFIRMATION, look 2, ONE read, survivors only (the survivor file is committed first): OPEN CHOICE FOR THE USER (section 9).
  Confirm PASS = Holm one-sided alpha 0.10 across survivors AND total delta > 0 AND jackknife_delta > 0 AND passes_both_directions
  (beta_split.py) AND max drawdown <= ALWAYS-ON's AND positive under STRESS.
- Descriptive, never PASS: the episodes table (episodes.py), per-family and per-year deltas, the own P&L of ALWAYS-ON per unit by year.

## 7. Power (filled in before freeze from a DRY on the real fire calendar, no outcomes)
The MDE in $/day at 80% power for the G = 8 jackknife on the screen's day count and fire density goes here, for ALWAYS-ON's day-level
variance from the random-walk DRY of section 8 item 3.

## 8. Build and ledger obligations before look 1 (hr-023, cv-111)
1. scripts/edge_factory/orderflow_universe.py: joins the three fire files, drops non-live_comparable sessions, and (inside a look only)
   attaches the section-3 outcomes by calling trade.simulate / shadow.calc_outcome on the cached bars; --dry draws random-walk outcomes at
   each fire's own hold length and stop scale (no price after entry). Output in retro.py's fires schema.
2. retro.py gains --universe orderflow (default simulated level fades unchanged, byte-identical: re-run its synthetic check).
3. The calibration gate as a separate passing command; the placebo and every arm unit-tested on synthetic fires.
4. A pipeline check of the full counted path on the ALREADY-READ 2023-03..2025-05-16 explore window (0-test look) before look 1.
5. Each look logs its research_looks row FIRST (family orderflow_edge_grid_20261202), refuses without this file's FROZEN status line,
   --i-am-claude and a clean worktree of the frozen commit.
6. Claude audit + Hydrogen High review-only of the build and this file before freeze (Opus extra on hold, user 2026-12-02).

## 9. Open choices (decided before freeze)
A. Confirmation window. (a) STRICT: the sealed 2025-05-17..2026-06-14, unspent for tell / vacuum / turn: needs the user's go and
   spendSealedLook(); bars for it must be built first (inside the spend). (b) READ-DATA: 2023-01..2026-11 minus the sealed year, labelled
   "historically proven on read data" (tell and vacuum were mined there: J184 lists the looks). Claude's recommendation: (a), with (b)
   reported descriptively beside it.
B. Whether the 2016 tell sessions (thin: ~67 V1 fires) start the screen or the screen starts 2017-01 for every family alike.
C. Whether VAC|*|GBX enters without its live open-level gate (more fires than live would take) or is held out of PASS.

## 10. What each outcome means
- Passes both looks: a paper arm at its history-computed state, the 20-30 session MECHANICS check (live decisions == replay, J174-style),
  then a Sim1 proposal through hr-031 / hr-073 with the user's go, with a CUSUM kill switch on its own live P&L.
- Screen survivor, confirmation fails: parked with numbers. No survivor: parked with the MDE stated (co-025: retiring needs two powered
  nulls).
