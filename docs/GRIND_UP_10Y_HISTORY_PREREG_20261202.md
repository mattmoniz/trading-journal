# Grind-up on the never-read 2016-2022 history: pre-registration (row 247)

Status: FROZEN 2026-12-02 (the commit that adds this line; scripts/grind_up/read.py at that commit). J186 amendments adopted; J187 build review READY TO FREEZE, its 3 non-blocking notes applied (S pass gated on the primary, VIX flags read before the look, dead variable). No 2016-2022 grind-up outcome read before the counted run.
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

## 3. Outcomes (the original prereg section 4 statistic, with the J186 baseline hygiene; read only after the ledger look)
M_day = (RTH close - close at T) / U_T, where the RTH close is the close of the session's own last 1-minute bar in [09:30, 16:00) ET
(the 15:59 bar on regular days; the 13:14 bar, i.e. 13:15 ET, on the 13 NYSE early-close days). BASELINE(t) = the mean of the same quantity
from clock minute t over the NYSE trading sessions of the window (1,573); the 38 non-NYSE holidays that carry CME RTH bars are excluded,
and no session contributes past its own last real RTH bar (the explore / sealed pivot forward-filled holiday and half-day afternoons with
zero moves; that legacy baseline is reported beside the primary). EXCESS = M_day - BASELINE(T's clock minute). USD per entry on the raw
move (1 MNQ, $2 / pt, $2 round trip). Outcome prices from scratch/stat_model/stitched_1m_NQ.parquet; sigma for U and the baselines from the
same minutes through history_10y.sigma_for (span from scratch/msm/events/params.json). Roll-safe: an entry whose session's contract differs
from its RTH close's contract is dropped (0 possible: the stitch has one contract per trade date; 25 entries fall on roll sessions, where
the walker and sigma reset at 18:00 ET). Counted-path check: the close at T read for the outcome must equal the builder's px_T (max abs diff
reported; J186 verified 0.0 outcome-blind).

## 4. Tests (one EXPLORE look on the window, ledger tests = 3)
PRIMARY (tests 1, the CURRENT live rule, quiet with min_periods 10 of 20): mean EXCESS > 0 with the 1-day block bootstrap 95% CI (5,000
draws, seed 642) above 0. PASS iff that holds AND mean EXCESS > 0 in both chronological halves (split at the median grind day) AND USD per
entry > 0.
SECONDARY family S (Holm 0.10, m = 2, one-sided, a pass counts only if the primary PASSES; reported either way). Inference for both: the
1-day block bootstrap difference (vix_exit_read._block_diff, 5,000 draws, seed 642), one-sided p = share of draws <= 0.
- S1 VIX trend (look 657's lead, its own V1 code): EXCESS on entries whose prior CBOE VIX close (< d) is below the mean of its last 5 CBOE
  closes (iv_daily_history, symbol 'VIX') minus EXCESS on the rest > 0.
- S2 short-end calm: EXCESS when the prior CBOE close (< d) of VIX9D / VIX is in the bottom two thirds (<= P66.7 of its trailing 252 CBOE
  closes before that one) minus the top third > 0. VIX1D starts 2022-05, so VIX9D / VIX is a causal 9-day / 30-day short-end proxy, not a
  1:1 stand-in for VIX1D / VIX (J186: r 0.59, 72% tercile agreement on 2023-26).
Reported, not gating:
- the legacy-baseline PRIMARY (explore / sealed pivot); the min_periods 20 of 20 subset (the explore / sealed rule; J186: 1,237 entries);
  the half-day entries excluded (10);
- causal quiet-matched EXCESS (M_day minus BASELINE_quiet(T): the mean M_day at clock minute t over the NYSE sessions that were quiet at t;
  removes the 1/U_T amplification and low-volatility drift, J186: quiet minutes carry 1.28x the mean 1/U) and year-matched EXCESS
  (BASELINE within each calendar year);
- the 2016-2019 low-U era (n 799, median U_T 6.0-13.7 pt, the $2 round trip = 0.08-0.17 U) vs 2020-2022 (n 764, U_T 23.9-44.4 pt,
  0.02-0.04 U), each with EXCESS + CI, raw USD and baseline-adjusted EXCESS USD (EXCESS x U_T x $2 - $2); per-year EXCESS and USD;
- M60; k = 1 vs k >= 2; quiet vs not; HTF yes / no; shallow vs deep; mirror grind-down shorts; entries per session; top-5-day share;
- S3 ride-and-stop, DESCRIPTIVE (moved out of the Holm family after J186: on the DRY it stops 1-2 times in 804 active days, ON 94%, so it
  has no power to judge a ride / stop rule here): scripts/edge_factory/f1_cusum.py run_unit_cusum_rule (RIDE, lookback 10, cusum_sym, alpha
  0.05) on the dense active-day series (daily value = the day's summed EXCESS over its grind entries; no padding for the 769 days without an
  entry); report ON share, stop count, mean day ON / OFF, and mean(I_on x daily - daily). The ride / stop question on this rule waits for
  the order-flow universe grid (row 245), where many units give it power.

## 5. Power (stated before the read; J186 amendment 6)
Independent random-walk DRY on the actual 1,563 entries: bootstrap SE 0.046 U, 80%-power MDE 0.13 U (J186 100 seeds 0.0455; Claude
seed 1 0.0465). That assumes independent entries, but 457 of the 804 grind days have 2-6 entries sharing one path to the close. The
day-correlated DRY (one random walk per session, read.py --dry --daycorr) gives SE 0.068-0.070 U (J186 100 seeds 0.0675, Claude seed 1
0.0695), so the realistic MDE is about 0.19-0.20 U: just below the 0.201-0.226 U seen twice (about 80-90% power at those sizes). A null
here is therefore informative only against effects of about 0.2 U or more. S1 / S2 realistic MDE about 0.38-0.42 U.

## 6. What each outcome means
- PRIMARY PASS: the grind-up rule is CONFIRMED on the never-read 6.25-year history, consistent with the +0.226 U explore and +0.201 U
  sealed leads (those two were leaning / not passed alone, p 0.066 and 0.107, under the 20-of-20 rule). Before any Sim1 proposal the
  quiet-matched EXCESS must also be > 0 (not low-volatility drift alone); then a Sim1 proposal through hr-031 / hr-073 (judged inside B0
  with every gate, the user's go), with a CUSUM kill switch on its live P&L. S1 / S2 decide always-on vs a VIX-state switch.
- PRIMARY FAILS with the CI upper bound < 0.20 U: the effect was a 2023-26 phenomenon; claim downgraded, shadow detector kept as context.
- PRIMARY FAILS but the CI includes 0.20 U: inconclusive at this power; stays a lead, the forward record decides.

## 7. Build and run
scripts/grind_up/read.py --window history: events scratch/grind_up/events_10y.parquet (history_10y.py at e4684e66), minutes and sigma from
the stitch via history_10y.minutes_from_stitch / sigma_for, attach_outcomes(clean=True) for the primary and attach_outcomes (legacy) for the
reported legacy baseline, history_diagnostics() for section 4's reported items and the S family. Family grind_up_history_20261202, one
EXPLORE look (tests 3) logged FIRST (hr-023), after the outcome-blind inputs load. Run ONCE from a clean worktree of the FROZEN commit.
Checks done before freezing (2026-12-02): --dry and --dry --daycorr (section 5); --pipeline-check (the whole history code path on the
already-read explore window, 0-test look 773, cv-111: ran clean, price check 0.0, every reported item filled); --repro of explore (look 774)
reproduces look 651 exactly (+0.22630339), so the shared attach_outcomes default path is unchanged. After the J187 notes were applied the
pipeline check was re-run (look 775): every field identical to look 773 except the added pass fields.
Final gate: Claude's audit plus a Hydrogen High review-only pass on the build (Opus extra on hold, user 2026-12-02).

## 8. Amendment log
- 2026-12-02 J186 (Hydrogen High, AMEND): adopted all six: (1) primary named as the current live 10-of-20 rule, 20-of-20 subset reported,
  sigma_df wired to the stitch; (2) NYSE-only, no-forward-fill baseline, half-day close at 13:15; (3) era split with USD and EXCESS USD;
  (4) quiet-matched and year-matched baselines reported, quiet-matched > 0 required before Sim1; (5) S1 / S2 sources and bootstrap stated;
  (6) day-correlated MDE. J186 open questions decided by Claude: Q1 the cleaned baseline is the history PRIMARY, the legacy one reported
  beside it (on explore they differ by 0.0006 U); Q2 S3 descriptive, Holm m = 2.
- 2026-12-02 J187 (Hydrogen High review-only of the build, READY TO FREEZE): notes applied: S1 / S2 'pass' requires the primary pass
  ('pass_if_primary' keeps the unconditional reading), the VIX / VIX9D flags load before the ledger look, an unused variable removed.

## 9. Result (look 776, 2026-12-02, run once from a clean worktree of 6335f586; scratch/grind_up/read_COUNTED_history.json)
PRIMARY FAILS: +0.049 U (95% CI -0.118..+0.213, p 0.28), halves -0.084 / +0.172, +4.07 USD per entry; 1,563 entries / 804 sessions,
price check 0.0. Section 6 outcome: the CI still includes 0.20 U (upper +0.213), so inconclusive at this power; stays a lead, the forward
record decides; no Sim1 proposal. Reported: legacy baseline +0.050; quiet-matched +0.005; year-matched +0.042; 20-of-20 subset -0.011;
half days excluded +0.046; 2016-2019 -0.064 vs 2020-2022 +0.167 (p 0.09); k = 1 quiet +0.078; S1 diff +0.08, S2 diff +0.09 (Holm 0.64
each, no pass); S3 descriptive 1 stop in 804 active days. Claim grind_up_history_2016_2022_20261202.
