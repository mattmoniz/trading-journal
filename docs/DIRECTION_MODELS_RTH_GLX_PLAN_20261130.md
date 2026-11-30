# Setup-free direction models, RTH (D-RTH) and Globex (D-GLX): design (2026-11-30, draft v1)

User 2026-11-29 ~22:00 ET: "Why don't you build an overnight version and an RTH one? How will it determine what to trade
from? Does it see peaks and valleys or VIX or price movement?" then "Start it now". Goal (project objective 11-03,
market-first): a model that reads market data and decides long / short / nothing with NO named setup.
Status: DESIGN, no outcome read. Next: Opus xhigh design critique -> prereg (gates frozen) -> outcome-blind build.

## 1. What already exists (reuse, hr-022)

| Piece | File | State |
|---|---|---|
| Tick store, full sessions 18:00-17:00, NQ 2023-03-07..2026-11-27 | scripts/msm/store.py, scratch/msm/ticks/NQ | built |
| EWMA sigma (span 30) + symmetric CUSUM sampler + RANDOM-clock control | scripts/msm/events.py (RTH window 09:35-15:00) | RTH only |
| Triple-barrier trade labels on ticks, both sides, REALISTIC / STRESS fills | scripts/msm/labels.py trade_label(..., rth), labels_h2.py | RTH built; rth=False path exists |
| RTH features C1-C6 (price, vol, flow, structure/levels, clock, ES) + scale-free kyle | scripts/msm/features2.py | built |
| Globex features (FFD, GARCH, EWMA sigma pct, segments, prior VA) | scripts/msm/features_2g.py | built (Model G, outcome-blind) |
| Walk-forward evaluator, model classes (ridge / LightGBM / hybrid, inner-CV pick), S1-S5 stats | scripts/msm/eval_head2.py, cv.py | built (RTH) |
| Causal balance / expansion state | scripts/fire_sim/va_ib_regime.py compute_causal_va_ib (also live) | built |
| Daily VIX / VIX1D | table iv_daily_history (1990..2026-11-26) | data |

## 2. How each model decides (same for both)

- Decision points: CUSUM events (price moved m x sigma since the last event) plus a RANDOM-clock control set.
- At each event the model predicts, per side, the dollar outcome of a trade with stop 1u and target k u, u = sigma60 x
  price, vertical barrier 60 minutes, entry by the shared fill model (REALISTIC band, $2/pt, $2 round trip + slippage).
- Trade the side with the higher predicted dollars if it is > 0; otherwise no trade. Stop / target = the barriers.
- Cells: H60_k2 (primary) and H60_k3, Holm over the two per model. 15-minute horizon excluded (H15_k2 RTH is a powered
  null, look 412; costs dominate).

## 3. Inputs

Existing (RTH features2 groups; Globex features_2g + the same groups rebuilt session-aware):
- C1 price: returns 5 / 30 / 120 min, position in 1 / 5 / 20-day range, efficiency (trend vs chop) 30 / 120.
- C2 volatility: fast / slow sigma ratio, GARCH, pace.
- C3 flow: buy-sell imbalance 1 / 5 / 30, VPIN, kyle impact (scale-free), absorption, Hawkes bursts 10 / 60.
- C4 levels ("peaks and valleys" of the session): prior day H / L / C, prior VAH / VAL / POC, overnight H / L, OR5,
  IB, VWAP, prior week H / L, touched flags, open vs prior value.
- C5 clock: time to / since scheduled news, FOMC day. C6 ES: ES returns, NQ-ES divergence, ES imbalance.

NEW (the reason this is not a rerun):
- C8 VIX (daily, known before the session): prior VIX close, VIX1D / VIX ratio, 5-day VIX change, VIX1D z-score vs
  its prior 60 days. Only signal family with a sealed PASS at day level (look 525). VIX1D starts 2023-04-24: earlier
  rows NaN (LightGBM native; ridge imputes the in-fold median + a missing flag).
- C9 market state: compute_causal_va_ib at the decision minute (BALANCE / EXPANSION_UP / EXPANSION_DN, consecutive
  closes above / below value, IB-break flag). The live L1 / ODTE input.
- C10 swings (true peaks and valleys): causal zigzag on 1-minute closes at two fixed reversal sizes, 1.5u and 3u (u
  = sigma60 x price at the bar); a swing is confirmed only when price has reversed by the size, so the feature lags
  by construction. Features: distance from the last confirmed swing high / low (u), its age (minutes), the last leg's
  size (u) and direction, count of swings in the last 120 min, higher-high / lower-low flags. Fixed now; no sweep.

## 4. D-RTH specifics

- Window: decisions 09:35-15:00 ET (existing sampler, m 3.4469 fixed on explore half 1).
- History: explore 2023-03-07..2025-05-16 ALREADY used twice for RTH direction (looks 412, 414; DSR 69 trials). So
  explore here is DEVELOPMENT: one counted look, and the explore gate is INCREMENTAL: the new model must beat the
  frozen H60_k3_sf model (look 416 freeze) in both halves (S4 > 0 both halves), not only a coin flip.
- Decisive test: the sealed year 2025-05-17..2026-06-14, one spend (family direction_rth_sealed_20261130), model frozen
  on all explore. RTH direction has never been spent there.

## 5. D-GLX specifics (built from scratch, hr-039)

- Window: decisions 18:30-08:20 ET (skip the 18:00-18:29 reopen, cv-056; H60 ends before 09:30). Segments: Asia
  18:30-01:59, London 02:00-08:20 (feature + split report).
- CUSUM: own m, fitted outcome-blind on explore half 1 Globex minutes for ~20 events / night; RANDOM 10 / night.
- Labels: labels.trade_label(..., rth=False) (Globex slippage band); sessions with the evening missing or another
  contract are dropped (store attrs); roll nights dropped.
- Momentum may REVERSE overnight; no sign constraints, no RTH weights reused.
- History: Globex direction never tested: explore walk-forward is a real gate, then one sealed spend
  (family direction_glx_sealed_20261130).

## 6. Gates (to be frozen in the prereg, per model)

Gate A (explore walk-forward, monthly expanding refit, 1-day block CIs as Head 2):
1. S1 (USD per trade vs random direction) > 0, one-sided p < 0.05 after Holm (2 cells).
2. S1 > 0 in both chronological halves.
3. Top-5-day share of S1 < 0.50.
4. S1 > 0 on NQ up days AND on down days (E1 rule).
5. S1 > M_mom (momentum + clock only) point estimate; RANDOM-event S1 same sign as CUSUM.
6. S3 REALISTIC > 0 (STRESS reported).
7. Above the 95th percentile of a day-block LABEL permutation placebo (cv-007), 200 permutations.
8. D-RTH only: S4 vs frozen H60_k3_sf > 0 in both halves.
Gate S (sealed, frozen model): S1 > 0 with one-sided p < 0.05; both halves > 0; up and down days > 0.
Then a watch-only forward log from the freeze date (blind counts, P&L sealed to checkpoints 60 / 120 / 250 sessions);
Sim1 only after the hr-031 three phases and the user's go.

## 7. Power and honesty

H60 S1 SE was about $4.7 / trade on explore (MDE ~$12 at 80 percent); a true $5 edge would usually be missed. Prior
odds that market data alone calls 60-minute direction net of costs: low (~1 in 5 per model, told to the user).
A null here is reported as "not shown at this power", parked (co-025), not retired.

## 8. Build order

1. Opus xhigh design critique of this doc (Hydrogen out of quota). 2. Prereg with frozen gates + ledger family +
register row + index (co-023). 3. Outcome-blind build: C8 / C9 / C10 for RTH events; Globex events + features + labels
(labels built, not read), unit tests (causality: every feature at t uses bars closed before t; planted-signal and
noise harness). 4. Opus xhigh code review (review-only). 5. Gate A counted run per model. 6. If PASS: freeze, Gate S.
