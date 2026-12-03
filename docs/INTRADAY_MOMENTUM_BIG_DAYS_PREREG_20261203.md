# Intraday momentum on big days: does the day's direction carry into the last half-hour? Pre-registration (row 259)

Status: FROZEN 2026-12-03 ~08:20 ET, before any outcome of this question was read. User go 2026-12-03 ~08:00 ET ("I'm a go on step 2 3 and 5",
decision `edge_plan_20261203`, step 2). Family / claim: `intraday_momentum_20261203`. Script: `scripts/edge_plan/intraday_momentum.py`.
Design critique: Claude (Gemini paused by the user 12-03 02:15), section 8.

## 1. Why, in plain words
The app's proven edge is SIZE (how big the next 2 hours / the day will be); no DIRECTION signal clears MNQ costs. Profit per trade is
roughly direction skill x move size - cost, so the best place to look for direction is where size and direction are already known to
meet. Two published studies say they meet at the close:
- Gao, Han, Li, Zhou (2018, J. Financial Economics 129(2)): the market's first half-hour return, measured from the previous day's close,
  predicts the last half-hour return (S&P 500 ETF, 1993-2013); the predictability "is stronger on more volatile days, on higher volume
  days" (abstract).
- Baltussen, Da, Lammers, Martens (2021, JFE 142(1)): the return from the previous close to the last 30 minutes predicts the last 30
  minutes, in 60+ futures 1974-2020; the mechanism is hedging by short-gamma option dealers and leveraged ETFs (NQ has large leveraged
  ETFs: rebalancing flow goes with the day's move, near the close).
Never asked of this app's history (register / research index searched 12-03). Neither paper's full text was read: the clock times
below are the US cash-session reading of 'first half-hour' and 'last 30 minutes' (09:30-10:00, 15:30-16:00 ET), not copied from the papers.

## 2. Data and sessions
- Stitched front-month 1-minute bars (`scratch/stat_model/stitched_1m_<ROOT>.parquet`, scripts/stat_model/roll.py: causal latched front
  month, raw prices, bars stamped at their START, cv-118). NQ primary, ES cross-check.
- Eligible trade date D: bars exist in every one of the windows used below; D is not a contract-roll session (roll flag) and D-1 used the
  same contract; D is a full RTH day (a 15:59 bar exists; half days have none).
- Price at time T = close of the last bar stamped in [T-5 min, T-1 min] (the bar ending just before T).

## 3. The rule (frozen)
- G (Gao): sign of log P(10:00, D) - log P(16:00, D-1).
- B (Baltussen): sign of log P(15:30, D) - log P(16:00, D-1).
- Trade the sign at 15:30 ET, exit at 16:00 ET, 1 MNQ. Sign 0 = no trade.
- Fills, REALISTIC: entry at the open of the first bar stamped in [15:30, 15:32]; exit at the open of the first bar stamped in
  [16:00, 16:02]; 1 tick slippage each side (0.25 pt); $2 round-trip commission (MNQ $2/pt, hr-005). Net $ = (exit - entry) x side x 2
  - 0.25 x 2 x 2 - 2.
- STRESS: entry bar from 15:31, exit bar from 16:01 (>= 60 s delay), 3 ticks each side, same commission.
- ES: same rule in points; net = gross - 2 ticks (0.5 pt) - 0.4 pt (MES $2 round trip at $5/pt). Reported as points and ADR20 units.

## 4. 'Big day' (frozen, causal at 15:30)
- activity(D) = sqrt(sum of squared 1-minute log returns of the bars stamped 09:30..15:29 ET on D).
- rank(D) = share of the prior 60 eligible sessions' activity strictly below activity(D) (at least 40 prior sessions, else not ranked).
- BIG iff rank >= 2/3. This is what 'more volatile day' means, known at the decision time; the T5A forecast itself runs mostly on it.
- Secondary (2020-02 on, where walk-forward T5A forecasts exist): BIG_T5A iff the latest T5A forecast on D with decision <= 15:29 has a
  same-hour rank (c5_skip_forward.add_pct_hour, row 241's definition) >= 2/3. Reported only.

## 5. Looks and gates
LOOK 1, SCREEN: 2016-09-09 .. 2022-12-30 (whatever eligible dates the stitched series has).
- Primary arms: A1 = G on BIG days, A2 = B on BIG days. NQ net REALISTIC $ / trade.
- p = one-sided moving-block bootstrap (blocks of 20 consecutive trades in date order, 10,000 resamples, seed 259) of mean net > 0.
- SURVIVOR iff ALL of: Holm (m = 2) adjusted p < 0.10; gross mean above the 95th percentile of a random-direction placebo (same days,
  random sides, 2,000 draws, seed 2590); ES gross mean on the same arm > 0.
LOOK 2, CONFIRM: 2023-01-03 .. 2025-05-16, only for screen survivors, the rule unchanged, run as a SEPARATE command after the screen JSON
  exists (the script refuses otherwise). PASS iff Holm over survivors one-sided p < 0.05 on NQ net REALISTIC AND ES gross > 0.
Sealed year 2025-05-17 .. 2026-06-14: NOT read (only with the user's explicit go). Recent 2026-06-15 .. 2026-11-30: described after LOOK 2.

## 6. Reported, never gating
All days; NOT-BIG days; BIG minus NOT-BIG difference (block bootstrap CI); STRESS; by year; long vs short (Gao: stronger after a
positive start); ES in points and ADR20 units; BIG_T5A version; trade counts; MDE at 80% power for each arm.

## 7. Next-step tree (co-022)
- CONFIRM PASS: a small proven piece for the stack (plan step 3). Next: the sealed year as a third look (user's go), then a forward
  SHADOW logger (counts only), then Sim1 only through hr-031 + the combined B0 replay (hr-073) + the user's go. Report $/day honestly
  (BIG days are about one in three).
- SCREEN survivor, CONFIRM fail: PARKED ('did not replicate on 2023-25'), MDE stated.
- No screen survivor: NOT SHOWN with MDE; if the MDE <= 0.015 ADR20 it is powered null #1 for this idea (co-025).
- Kill: none needed (history test, no live wiring).

## 8. Design critique (Claude, before any outcome)
1. Publication decay: the effect was published in 2018 / 2021; 2016-2025 is mostly after the first working papers. That is the honest
   test of whether it still pays; a null here is informative, not a design flaw.
2. Fill realism at the close: 15:30-16:00 is liquid in NQ / ES futures; the 15:50 MOC imbalance release is part of the mechanism, not
   noise. Exit at 16:00 cash close (futures trade on to 17:00; the papers' 'close' is the cash close).
3. Lookahead: the signal uses bars stamped <= 15:29 (closed by 15:29:59); entry is the 15:30 bar's open (cv-118). BIG uses bars <= 15:29
   and only prior sessions for its reference. The T5A secondary uses decision_ts <= 15:29.
4. Two predictors that overlap (B contains G's window): Holm is conservative for correlated tests; accepted.
5. Day clustering: one trade per day; the 20-trade block bootstrap covers volatility clustering.
6. Rolls and half days excluded (about 4 rolls and 3 half days a year); FOMC and CPI days kept (part of 'more volatile days').
7. Units: the screen window has NQ from ~4,500 to ~16,000, so $ / trade grows with price; ADR20-normalized units are reported beside $.
8. Size of the prize: even if real, BIG days are a third of sessions; at a few $ per trade this adds a few $ per day. That is the
   'stack small proven edges' plan, not a single answer.

## 9. RESULT, LOOK 1 SCREEN (look 811, 2026-12-03 ~08:40 ET): NO SURVIVOR -> NOT SHOWN
Output `scratch/edge_plan/intraday_momentum_screen.json`; claim `intraday_momentum_20261203`. 1,508 eligible NQ days, 515 BIG.
| Arm (NQ, 1 MNQ, net REALISTIC) | BIG days | p one-sided / Holm | Not big | All days | ES gross BIG |
|---|---|---|---|---|---|
| G: prior close -> 10:00 | -$5.62 (CI90 -15.6..+2.9) | 0.79 / 0.79 | -$4.17 | -$4.68 (CI90 -8.4..-0.8) | -0.92 pt |
| B: prior close -> 15:30 | +$6.60 (CI90 -1.7..+14.3) | 0.080 / 0.160 | -$1.01 | +$1.67 | +0.85 pt (net ~0) |
- G: the morning's direction does not carry; if anything it slightly reverses into the close (NQ and ES).
- B: right sign, above the random-direction placebo (gross +$9.60 vs p95 $8.05), ES gross positive, but Holm 0.16 > 0.10: no survivor.
  STRESS +$0.81. By year: 2018 +8.7, 2020 +24.0, 2022 +14.9; 2017 -3.7, 2019 -1.1, 2021 -9.1 (it pays in sell-off years).
- Reported slice (post-hoc, never gating): B on BIG days, SHORT side +$9.70 (p 0.014, n 305) vs LONG +$2.09 (n 210).
- T5A secondary: BIG_T5A n 100, -$2.67: the 2h forecast does not pick these days better than the day's own activity.
- MDE80 $15 / trade (0.042 ADR20): not a powered null (co-025). LOOK 2 not run (no survivor; the rule is the rule).
Next: the B-short lead needs ~600+ fresh trades at its observed size; only the 2010-2016 history (plan step 4) or a stacked
combination (plan step 3) can carry it. Register row 259.
