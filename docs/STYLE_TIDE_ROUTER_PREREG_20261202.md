# Style tide, step 2: a weekly fade router, confirmed on data never used for this question. Pre-registration (row 257, mining C4)

Status: WITHDRAWN 2026-12-02 before any run (no 2023+ style return computed): J210 design critique = REDESIGN; the router loses in its own discovery data and row 256's persistence is mostly volatility (row 256 section 9). Not run.
Family: `style_tide_router_20261202`. Registry: `c4_style_tide_premise` (stage SCREEN); this prereg is its step 2.

## 1. Why, and what is already read
Row 256 (look 799, 2016-22) showed week-to-week persistence of RTH style returns (P2 +0.061, Holm 0.084), carried by VWAP reversion
(S4 +0.175) and the fade styles together (S1 / S4 / S5 +0.103); follow styles ~0; day-to-day none. S4 and the fade group were singled out
AFTER that look, so 2016-22 cannot confirm them. Confirmation data = 2023-01-03..2025-05-16 (RTH, NQ / ES / RTY 1-minute stitched bars):
never asked this question (other questions were asked of the DB era; stated), and before the sealed year (2025-05-17..2026-06-14, untouched).

## 2. Styles and costs (exactly the row 256 code: scripts/style_tide/styles.py, frozen at the row 256 merge)
- S4 VWAP reversion and the FADE group (S1 extension fade, S4, S5 gap fade), RTH only (Globex showed nothing).
- Net P&L per trade in $ for 1 MNQ: gross ADR20 units x ADR20 x $2 / point, minus $2.00 round-trip commission and 1 tick slippage per side
  ($1.00), i.e. -$3.00 per trade (hr-005). Gate Zero (minute-bar class) is reported: mean gross >= $15 / trade needed to call it
  tradeable; a router that only reduces losses is information, not an edge.

## 3. The router (causal, weekly)
For each root and unit u in {S4, FADE}: at each Monday open, take the PRIOR calendar week's residual sum e_w(u) (row 256 section 3
control, prior-250-day OLS). ON for this week if e_w(u) > 0, else OFF (zero is the economic reference; no fitted threshold).
Always-on = trade u every week.

## 4. Tests (m = 3, Holm at 0.10, one-sided; 20-session date-block bootstrap over weeks x roots jointly, 3,000)
- **R1 replication:** P2 (week-to-week residual autocorrelation, row 256 code) for S4 on 2023-25, > 0.
- **R2 router value (S4):** weekly NET P&L, ON weeks minus ALL weeks' mean (i.e. the router's mean weekly net P&L minus always-on's,
  paired by week and root), > 0.
- **R3 router value (FADE group):** the same for the fade group.
- Placebo (reported for R2 / R3): ON / OFF assigned by the residual of a RANDOM prior week (circular week shift, 200 shifts); the real
  router must also beat the placebo p95 to count as more than chance.
- Descriptive: always-on net P&L per unit per year; per root; Gate Zero gross; ON-share of weeks.

## 5. Decision
- R1 and (R2 or R3) pass and beat placebo -> a FORWARD paper arm (weekly fade router, the free slot), judged by the mining evidence engine
  (left-skew score if the stop / target geometry says so) against always-on; still not live without hr-031 + hr-073 + the user's go.
- R1 fails -> the 2016-22 weekly persistence did not replicate; C4 parked.
- R1 passes but R2 / R3 fail -> persistence is real but not tradeable after costs (information only; could feed the 2h / regime cards).
