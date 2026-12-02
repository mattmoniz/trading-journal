# ES vs the VIX complex as a tide-shift signal for NQ / ES: pre-registration (row 246)

Status: DRAFT (Hydrogen High critique pending; no outcomes read)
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
