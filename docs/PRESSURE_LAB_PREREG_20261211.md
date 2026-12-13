# Pressure lab: aggregated, de-noised order-flow measures — which way does the move go at a heads-up moment? (row 451) — pre-registration

Family / claim: `pressure_lab_20261211`. Script: `scripts/tape_state/pressure_lab.py`. Frozen 2026-12-11 07:55 ET, before any outcome is read.

## The user's ask (2026-12-11 ~07:50 ET, after row 450)
"Aggregate ticks and get like accumulative sense and then figure out ways to quiet it and get the truth ... tick by tick or rolling ticks ... go rocket science on this thing."
Row 450: a single 5-second burst fires about 180 times a day and is noise. Row 449: volume tells WHEN a good move is likely, not which way.

## Decision moments
- NQ minute bars give VR15 / RR15 exactly as in row 449 (`volume_fight.slots`, prior-20-session same-minute medians).
- A sample every 15 minutes; the decision time T = the close of that minute.
- HEADS-UP = row 449's SPIKE cell: VR15 >= the LEARN p80 for its ET hour AND RR15 > the LEARN p50.
- The primary population is HEADS-UP moments. All samples are reported as a secondary.
- Days and the LEARN (first 2/3) / CHECK (last 1/3) split are the same as rows 446-450: 2023-04-05..2026-12-10.

## Measures (ticks in the 15 minutes before T only; signed + = up pressure)
1. **Volume clock.** The window's ticks are cut into bars of Q contracts, with Q = window volume / 60, so each window has about 60 bars at its own pace.
2. **IA, impact asymmetry** (per-side Kyle lambda). OLS over the window's volume bars: dP = lb x BUY - ls x SELL (no intercept).
   - IA = (lb - ls) x mean(BUY + SELL) / sd(dP): buyers moving price more per contract than sellers = no supply above.
3. **IA_chg:** IA over the last 20 bars minus IA over the first 40 (the hand changing).
4. **OI:** signed order imbalance (sum BUY - sum SELL) / volume over the window.
5. **HX, two-scale intensity** (Hawkes-style excitation proxy).
   - E_side = the side's volume rate over the last 30 s / its rate over the whole 15 min.
   - HX = log((E_buy + eps) / (E_sell + eps)).
6. **FA, fading asymmetry.** F_side = the side's rate over the last 30 s / its rate over the 90 s before that.
   - FA = log((F_buy + eps) / (F_sell + eps)). Sellers fading faster than buyers = +.
7. **Kalman.** A local-linear-trend Kalman filter (state = level, slope; fixed q/r = 0.01 on both states) run over the volume bars on:
   - cumulative delta (CVD),
   - and on price.
   - K_cvd = the CVD slope at T / sd of CVD steps; K_px = the price slope at T / sd(dP).
   - K_div = K_px - K_cvd (price outrunning the flow, e.g. absorbed selling).
- **VPIN** (mean of abs(BUY - SELL) / Q over the window's bars) is unsigned. It is reported only as a context split (top vs bottom tercile), not chosen as a direction measure.

## Outcome
- fwd30 = (the last NQ trade at T + 30 min - the last trade at T) / ADR20, within the session cut of rows 446-450. Also fwd15.

## Choice on LEARN, one check on CHECK
- Candidates: IA, IA_chg, OI, HX, FA, K_cvd, K_px, K_div (8).
- On LEARN HEADS-UP moments, for each candidate take the mean of daily Spearman correlations with fwd30 (days with at least 4 moments),
  per session (RTH, Globex).
- Choose, per session, the candidate with the largest absolute mean daily IC whose sign agrees in both LEARN halves. Freeze it and its sign.
- **CHECK** (HEADS-UP moments): the mean daily IC with day-blocked t (one-day blocks).
- **Trade:**
  - side = sign(signed measure) at each moment, enter at the first trade >= T + 250 ms (+1 tick);
  - exit at T + 30 min or the session cut, no stop; MNQ $2/pt, $2 round trip;
  - placebo = the opposite side.
- **PASS (WATCH bar):** the CHECK IC has the LEARN sign with day-blocked t >= 2, both CHECK halves have the same sign, and the trade's CHECK $ mean > 0.

## Known limits
- Fixed choices: Q per window, q/r of the Kalman, and the 30 s / 90 s / 15 min scales; not swept.
- The Hawkes measure is a two-scale intensity proxy, not a fitted Hawkes model.
- Prior: OFI 30 s did not predict 60-300 s mid moves (Head 2 stage 1a).
