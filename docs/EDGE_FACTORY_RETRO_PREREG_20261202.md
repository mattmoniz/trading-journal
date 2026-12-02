# Edge Factory 10-year retro test: pre-registration (row 245)

Status: DRAFT (Hydrogen High critique pending; nothing has been run on outcomes)
Date: 2026-12-02
Design: docs/EDGE_FACTORY_DESIGN_20261202.md (row 244), precedence 10 > 9 > 8 > 1-7. Build: J178 (merge 2d657722).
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
