# ES vs the VIX complex as a tide-shift signal for NQ / ES: pre-registration (row 246)

Status: FROZEN 2026-12-02 (re-frozen at the commit that adds this note: the first frozen commit 67ec5e4f could not run, its pre-look ledger check compared countLooks()'s dict with != 0 and refused before any look; that one-line guard fix is the only change; scripts/vix_tide/ at this commit). Amendments A (J182) and B (J183) binding; J189 build audited; J191 review FIX items applied (section 11); no outcomes read before Look 1.
Date: 2026-12-02
Family: vix_tide_shift_20261202
User (verbatim, 2026-12-02): "can we check es divergence relative to vix and see if that signals a tideshift through some behavior for es
and nq?" ... "it might be a comparison of es...vs front month vix vs backmonth vix and some amalgamation there of over time. 0dte logic or
shorter term options might play a part in more short term analysis" ... "ok do the vix test".

## 1. Question
When ES makes a new swing high (low), does the VIX complex failing to confirm it (front-month VX not falling (rising), the front rising
against the second month, the curve inverting, same-day 0DTE fear jumping) signal that the NQ / ES move is about to stall or reverse,
short term (this leg) or longer term (the trend)? This is MARKET behaviour (hr-057): no setups, no trade rule yet.

## 2. What is already known (so a result is read honestly)
- VX does not lead NQ minute to minute (claim vx_nq_leadlag_descriptive_20261124: VX moves the same minute or ~1 minute after).
- VIX stretched vs its 20 closes does not predict NQ 1-5 sessions (vix_stretch_daily_nq_20261124); VXN / VIX and VVIX / VIX add nothing
  (vxn_vix_nq_20261124).
- The plain daily VX slope sign as a veto failed the placebo (look 772, F2_VX_SLOPE).
- VIX1D / VIX predicts a BIGGER day, not its direction (iv_0dte_vix1d_nq_20261124, CONFIRMED).
- New here: non-confirmation AT swing points, and the CHANGE in the curve's shape, neither tested before.
- Data partly read: VX 1-minute 2026-06..11 (lead-lag), daily VIX family (several looks). A PASS on 2016-2022 / 2023-2026 is labelled
  "historically shown on partly read data".

## 3. Data (causal; at time t only bars stamped <= floor(t) - 1 min, cv-118)
- ES and NQ stitched 1-minute (scratch/stat_model, roll-adjusted, thin_front masked), ADR20 by session (prior sessions only).
- VX front and second month per minute: features_bars.vx_term_structure() (reused, hr-022): vx_front, vx_second, vx_slope =
  (second - front) / front; front switches to the next expiry by the public schedule. 128 contract files 2016-01..2026-12.
- Daily closes: VIX (1990+), VIX9D (2011+), VIX1D (2022-05-13+), scratch/iv/iv_daily_*.csv; a day's value is used from the next session.

## 4. Events (all thresholds rolling, hr-003; lookbacks fixed here)
Swing points, ES:
- SHORT scale: ES 1-min close > max of the prior 60 minutes' closes (new 60-min high); lows mirrored. One event per side per 60 minutes
  (the first; later ones in the same hour dropped). RTH and Globex separately (hr-002); Globex excludes 17:00-18:30 ET.
- LONG scale: ES daily RTH close > max of the prior 20 RTH closes (new 20-day closing high); lows mirrored.

Tells (each compares NON-CONFIRMED swing events with CONFIRMED ones at the same scale, session and side; the control is built in):
- T1 front-month non-confirmation (short): at a new 60-min ES high, vx_front's 60-min change >= 0 (fear not falling while price rises);
  CONFIRMED = change < 0. Lows mirrored (VX not rising at a new low).
- T2 curve stress (short): at a new 60-min ES high, the 60-min change of vx_slope is in the bottom 20% of its own trailing 20-session
  distribution of 60-min changes at the same hour bucket (front rising against the second month); CONFIRMED = otherwise. Lows mirrored
  with the top 20% (curve steepening = fear draining at a low).
- T3 daily non-confirmation (long): at a new 20-day ES closing high, VIX's close >= its close 5 sessions earlier; CONFIRMED = lower. Lows
  mirrored.
- T4 curve inversion (long): the first session whose 15:59 ET vx_slope < 0 after >= 20 sessions >= 0 (backwardation starts), and the first
  >= 0 after >= 5 sessions < 0 (it ends). Compared with all other sessions. Rare (expected ~10-30 of each in 10 years): stated low power.
- T5 0DTE layer (short / next day, own window, see 6): sessions where ES closed within 0.25 ADR20 of its 20-day high (low) and VIX1D / VIX
  jumped into its top tercile of the prior 60 sessions that day; CONFIRMED = other near-high (low) sessions.

## 5. Outcomes
- Signed reversal return R = -(side) x (forward NQ return) / ADR20, side +1 at highs, -1 at lows. R > 0 = the move stalls or reverses.
- SHORT tells (T1, T2): forward 60 and 240 minutes from the next minute's open (no lookahead), within the session (truncated at session
  end, horizon flagged).
- LONG tells (T3, T4): next 5 and 20 sessions, RTH open of the next session to the RTH close.
- T5: next session's RTH open-to-close and the next Globex session.
- ES's own R reported beside NQ (secondary). For T4 "start" the sign is: R = forward NQ return (positive = a fear bottom resolving up).
- Statistic: mean R(non-confirmed) - mean R(confirmed), events collapsed to one value per session per tell (day clustering), session-blocked
  jackknife t(19), G = 20 (calibrated for retro N, row 245 / J180), one-sided (non-confirmed reverses more).

## 6. Tests, windows, multiplicity
- Primary family P (m = 12): T1 x {60, 240} x {RTH, GLX} = 4; T2 x {60, 240} x {RTH, GLX} = 4; T3 x {5, 20} = 2; T4 start x {5, 20} = 2.
  T4 "end" is reported, not tested.
- Screen (Look 1): 2016-02-01..2022-12-31. BH q 0.10 over P. PASS = q <= 0.10 AND both halves same sign AND real statistic above the
  placebo 95th percentile AND highs and lows each the same sign (passes_both_directions analogue).
- Placebo: shift the VX / VIX series against ES by a whole number of sessions k in [20, N-20] (200 shifts, seed 246001), keeping ES's swing
  events fixed; recompute the contrast; this breaks the timing link and keeps both series' own persistence.
- Confirmation (Look 2): 2023-01-01..2026-11-30, ONE read, survivors only, Holm 0.10, same conditions plus jackknife_delta > 0.
- T5 (0DTE) is its own family (m = 2: next RTH, next Globex), VIX1D starts 2022-05: screen 2022-06-01..2024-06-30, confirmation
  2024-07-01..2026-11-30, same rules. Stated power is low.
- Both looks are one-shot and ledgered first (retro.py's guard pattern reused), from a clean worktree of the FROZEN commit.

## 7. What each outcome means
- A tell passes both looks: it is a market-behaviour finding. Next is a pre-registered TRADE test (it becomes an input to the stat model /
  a veto on fades at highs / a Globex direction lean), never a live change without the user's go.
- Passes the screen only: parked with numbers.
- Nothing passes: the "VIX tells NQ direction" category is parked (with this, the earlier VIX nulls and look 772), MDE stated.
- MDE: computed before freeze from event counts (outcome-free), in ADR20 units.

## 8. Build (Hydrogen, after critique)
scripts/vix_tide/: events.py (swing events, tells, counts-only --dry with event counts per tell x session x year), outcomes.py,
run.py (--dry / --synthetic-check / --run-screen / --run-confirm with the row-245 one-shot guards), tests. Reuse features_bars,
seq_scorer jackknife (G = 20), the row-245 placebo pattern and look guard.

## 9. Amendment A: J182 Hydrogen High critique (2026-12-02 ~10:55 EST; BINDING, supersedes sections 3-6 where they conflict)
Report scratch/hydrogen_queue_reports/J182.md (verdict AMEND; counts-only checks, zero outcomes). Its "Exact Amendments" 1-4 are adopted
verbatim by reference, with these decisions on its open questions:
- A1 (its Amendment 1, data hygiene): ES / NQ causally roll-adjusted (features_htf.roll_offsets + adjusted), thin_front masked; VX term
  structure patched for actual holiday settlements (VXH19, VXH22, VXM24, VXH25, VXK26), real-minute staleness caps (<= 5 min RTH, <= 10 min
  Globex) instead of the irregular-grid ffill(limit 30), vx_front independent of vx_second; daily VIX family used from the next RTH only.
- A2 (its Amendment 2, events): the short swing needs a 60-min range >= the trailing-20-session median for its session x hour bucket
  (drops 1-tick pokes); T1 drops exact zero VX changes (strict > 0 / < 0; the >= 0 version is a sensitivity only); T3_5D and T5_VIX9D added
  as the intermediate scale; T4 is DESCRIPTIVE only (16 screen / 10 confirmation events); T5 near-high / near-low within 0.25 ADR20 and
  high-side stress kept apart from low-side capitulation.
- A3 (its Amendment 3, statistic): stratum-matched contrast within side x trailing-252-day VIX / VX tercile (x 2-hour block for T1 / T2),
  weighted by NC counts; session-blocked jackknife via scripts/lib/jackknife.jackknife_from_loo, G 20 (G 10 for T5). RTH short outcomes
  60 min and rest-of-RTH (not 240 min, which truncated 70% of events).
- A4 (its Amendment 4, windows / PASS): screen 2016-10-07..2022-12-31; primary family P m = 14; placebo shifts the VIX-complex grid against
  ES by k in [60, N-60]; PASS needs BH q <= 0.10, both halves > 0, above placebo p95 and (where both sides have >= 100 NC events) highs and
  lows each > 0; confirmation Holm 0.10 plus leave-worst-session-out > 0.
- Its Q2: T5 tests the next RTH session only (the daily VIX family is not reliably known by 18:00 ET Globex).
- Its Q3: the intermediate scale is T3_5D + T5_VIX9D as drafted (m = 14), not a 240-min swing.
- Its Q4: the confirmation window 2023-01-01..2026-11-30 overlaps the sealed 2025-05-17..2026-06-14 window; if any tell survives the
  screen, Look 2 needs the user's explicit go and spendSealedLook() (hr-023). Nothing is spent without it.
- Its Q1 (VX 2026 contracts VXF26..VXM26 start only ~50 days before expiry, 2026 VX coverage 87%): asked of the user (a re-download
  would restore it); until then the 2026 gap is disclosed and vx_front is decoupled so T1 survives it.

## 10. Amendment B: J183 Hydrogen High NOISE review (2026-12-02 ~12:25 EST; BINDING over sections 4-6 and Amendment A where they conflict; no outcomes seen)
Report scratch/hydrogen_queue_reports/J183.md, verdict FREEZE-READY WITH THESE FILTERS. The user's concern ("the amount of noise it'll
create and our ability to filter the noise") was quantified on outcome-free bars: with Amendment A's swings, 29-35% of events are same-side
repeats inside ordinary grinds (~3.5 RTH + ~8.4 Globex per session) and 25% of RTH T1 non-confirmations rest on VX moves <= 0.04 points.
Adopted (all decided before any look):
1. SWING = S4_pb_med: a new swing on a side needs a pullback since that side's last swing of at least the trailing-20-session median 60-min
   range (causal, hr-003), on top of Amendment A's range filter and the one-per-side-per-hour cooldown. J183 counts (Screen): RTH 4,333
   swings, 11.4% repeats, T1 NC 684; Globex 9,998, 14.3% repeats, T1 NC 1,280.
2. VX dead zone: a T1 event counts only when |z_dvx60| > 0.25 (z of the 60-min front-month VX change against its own rolling distribution;
   removes 39% of RTH / 24% of Globex T1 NC noise ticks). |z| > 0 is a reported sensitivity.
3. News: events within [-5, +60] minutes of a scheduled CPI, NFP or FOMC decision are excluded (calendar: the stat model's
   features_bars.load_calendar; unscheduled FOMC kept, flagged).
4. Family P: T5_VIX9D_lo (NC 7 screen / 2 confirmation) and T5_0DTE_lo (NC 8 / 0) demoted to descriptive; P runs m = 13 arms, T5_0DTE
   tests the high side only (m = 1). T1 AND T2 together stays a secondary sensitivity.
Error control (J183 end-to-end pure-null synthetic, real counts and clustering): family false-pass 0.100 at the screen, 0.010 through both
looks (M = 400; within the designed alpha, cv-120).
What a real tell would look like (J183 section 5), stated so a pass is not oversold and a null not overread: a +4 to +8 percentage-point
reversal tilt, about +6 to +15 NQ points per 60-minute event at 2026 volatility, firing ~1-4 times a week; a feature / veto input, never a
standalone trigger. A clean null rules out RTH 60-min shifts above ~0.04-0.05 ADR20 (~13-24 points) and Globex above ~0.015-0.020 ADR20.
Audit obligation (hr-034, cv-020): J183's counts came from its own scratch scripts. The build's Claude audit recomputes the swing / NC
counts of items 1-4 with the build's code and must reproduce J183's Screen counts within 2% (else the difference is explained in writing
before freeze), and re-runs the pure-null pipeline on the built code.

## 11. Build review (J191) and the user's sealed-year decision (2026-12-02, before freeze; no outcomes seen)
J191 (Hydrogen High review-only, verdict FIX) found four post-look failure modes; all fixed by Claude (commit 115d27b8) with 2 regression
tests (7 / 7 pass; pure-null screen 0.0775, both looks 0.0075): the T5 screen now reads NQ to 2024-06-30 (it was cut at 2022-12-31); a
missing NQ outcome (thin-front days, Globex entry gaps; 1-16 per arm) drops that event and re-weights the arm instead of turning every sum
into NaN (the drop count is reported); a daily window refuses to stretch when NQ lacks a session ES has; every pre-condition (paths, both
families' ledger pre-checks, survivor validation) runs before the first look, and sealed-window prices are read only after the sealed look;
an active VX contract at the data's last date keeps its scheduled expiry; a missing vix_chg5 is no event.
Sealed year: the user, 2026-12-02 ("Yea spend it"), approved spending 2025-05-17..2026-06-14 for THIS row's ONE confirmation look (Look 2,
only if Look 1 has survivors; run.py --run-confirm --sealed-approved). Secondary / descriptive outputs (ES outcome, |z| > 0, T1 AND T2, T4,
the demoted low-side arms) are computed later under separate 0-test looks, never gating.

## 12. Result (looks 778 / 779, 2026-12-02, run once from a clean worktree of d4ca340c; scratch/vix_tide/vix_tide_screen.json)
NOT SHOWN: 0 of 13 P arms and 0 of 1 T5 arm survive the screen; Look 2 is NOT spent (the sealed year stays unread for this row). Best:
T1_RTH_60m +0.0098 ADR20 (p 0.16, BH q 0.83, halves positive, placebo p95 not beaten; MDE 0.029). Globex T1 60m -0.004 (MDE 0.012), T2
arms <= +0.008 failing halves, daily T3 / T5 p 0.35-0.71 (MDE 0.19-1.7, underpowered), T5_0DTE_hi n 14 p 0.53. Missing-outcome drops 1-24
per arm. Claim vix_tide_shift_screen_2016_2022_20261202.
