# Grind-up on the never-read 2016-2022 history: pre-registration (row 247)

Status: DRAFT (Hydrogen High critique pending; no 2016-2022 grind-up outcome has ever been read)
Date: 2026-12-02
Family: grind_up_history_20261202
User (2026-12-02): "step 1 it is" (Claude's proposal: run the frozen grind-up rule on the fresh 2016-2022 rebuild for a definite verdict,
then the ride-and-stop question on the same years). Background: docs/GRIND_UP_PREREG_20261130.md (explore look 651, +0.226 U),
docs/GRIND_UP_SEALED_SPEND_20261130.md (sealed look 656, +0.201 U, p 0.107: size replicated, CI included 0), grind_up_vix_state look 657.

## 1. Question
Does the grind-up (long at the 2nd-or-later strict higher low in a quiet tape, 10:00-15:00 ET, held to the RTH close) beat the same-clock
long baseline on 2016-10..2022-12, data no grind-up study has read? With about 8x the sealed year's entries this is the decisive test of the
best lead.

## 2. Data and events (built and committed before any outcome; counts only so far)
- Events: scripts/grind_up/history_10y.py at commit e4684e66 (J185 cross-checked): the LIVE rule's own code (build_events.GrindWalker,
  quiet_table) on the 10-year stitched NQ minutes (scratch/stat_model/stitched_1m_NQ.parquet), msm EWMA sigma with the fitted span 30,
  every session feeding sigma / quiet like live, events kept on NYSE trading days. Parity: current live replay matched exactly on 11-27,
  11-30, 12-01; 97.7% of swing confirmations match the 2023-26 msm build.
- Rule version: the CURRENT live rule, i.e. quiet with min_periods 10 of 20 (amendment of 2026-12-01). The explore / sealed looks used
  20 of 20; this is a stated deviation, the rule the live detector runs now.
- GRIND ENTRY: k >= 2 AND quiet AND side = long AND T in 10:00-15:00 ET. Window 2016-10-03..2022-12-30 (sigma / quiet warm-up from
  2016-09-09). Counts (no outcomes): 1,563 entries on 804 sessions.
- Ledger audit (J184): 0 prior looks for grind-up on 2016-2022.

## 3. Outcomes (identical to the original prereg section 4; read only after the ledger look)
M_day = (RTH close - close at T) / U_T; BASELINE(t) = the mean of the same quantity from clock minute t over ALL RTH sessions of the window;
EXCESS = M_day - BASELINE(T's clock minute). USD per entry on the raw move (1 MNQ, $2 / pt, $2 round trip). Outcome prices from the same
stitched minutes, roll-safe: an entry whose session's contract differs from the RTH close's contract is dropped (counted, reported).
Counted-path check: the close at T read for the outcome must equal the builder's px_T (max abs diff reported).

## 4. Tests (one EXPLORE look on the window)
PRIMARY (tests 1, the original rule): mean EXCESS > 0 with the 1-day block bootstrap 95% CI (5,000 draws, seed 642) above 0.
PASS iff that holds AND mean EXCESS > 0 in both chronological halves AND USD per entry > 0.
SECONDARY family S (Holm 0.10, m = 3, one-sided, run only if the primary PASSES; reported either way):
- S1 VIX trend (look 657's lead): EXCESS on entries with VIX's prior close below its 5-day mean minus EXCESS on the rest > 0.
- S2 short-end fear: EXCESS when VIX9D / VIX at the prior close is in its bottom two thirds (calm) minus the top third > 0
  (VIX1D starts 2022-05, so VIX9D / VIX is the pre-registered size-regime stand-in; trailing 252-session terciles, causal).
- S3 ride-and-stop: grind entries taken only while the grind's own CUSUM is not stopped (scripts/edge_factory/f1_cusum.py RIDE, lookback
  10, cusum_sym restart, h_stop from the rolling stationary bootstrap, hr-003; the unit's daily value = the day's summed EXCESS of its grind
  entries) vs all entries, paired by day; plus the row-245 circular-shift placebo (200 shifts, seed 247001) on that difference.
Reported, not gating: per-year EXCESS and USD; M60; k = 1 vs k >= 2; quiet vs not; HTF yes / no; shallow vs deep; mirror grind-down shorts;
entries per session; top-5-day share; the 2016-2019 low-volume years separately.

## 5. Power (stated before the read)
The explore DRY gave a bootstrap SE of 0.093 U on 377 entries; scaled to 1,563 entries the SE is about 0.046 U, so the 80%-power MDE is
about 0.13 U, below the 0.20-0.23 U seen twice. A DRY run (random-walk outcomes at each entry's own remaining-time scale) on the actual
entries confirms this before the read.

## 6. What each outcome means
- PRIMARY PASS: with explore and sealed, the grind-up is CONFIRMED on three independent windows. Next: it already runs live as SHADOW;
  a Sim1 proposal through hr-031 / hr-073 (judged inside B0 with every gate, the user's go), with a CUSUM kill switch on its live P&L.
  S1-S3 decide whether it goes in always-on or regime-switched.
- PRIMARY FAILS with the CI excluding the explore size (upper bound < 0.20 U): the effect was a 2023-26 phenomenon; claim downgraded,
  shadow detector kept as context only.
- PRIMARY FAILS but the CI includes 0.20 U: inconclusive at this power; stays a lead, forward record decides.

## 7. Build and run
read.py gains --window history (2016-10-03..2022-12-30) reading scratch/grind_up/events_10y.parquet and the stitched minutes, the same
attach_outcomes statistic, a fresh family + ref, logged FIRST (hr-023), run once from a clean worktree of the FROZEN commit; --dry first.
Final gate: Claude's audit plus a Hydrogen High review-only pass (Opus extra on hold, user 2026-12-02).
