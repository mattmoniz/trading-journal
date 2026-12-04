# Seeing the break coming from the trades, and which way the flow leans

Family / claim `break_flow_20261204`, register row 289. Runner `scripts/edge_plan/break_flow.py`. Drafted 2026-12-04 17:31 ET; FROZEN at
the commit that adds this file, before any outcome of this family is read.

The user (2026-12-04): "We didn't test those old ideas on tick level data, apparently. Should we? How is the rocket scientist test
going?"; earlier the same day: "I don't think the noise is in one minute bars. I think the noise is at the tick level", and on the
12-03 drop, "I don't understand how huge breaks like that just sort of come out of nowhere."

## 1. Why this one

- Row 285 part C (the "rocket scientist" test) asked whether a break can be seen 15-45 minutes ahead. It did not pass, but all eight
  warning signs came from MINUTE bars. That is the one old question that never saw the trades.
- Direction over the next few seconds has been asked at trade / book level four times (rows 130, 196, 202, 288): real but a fraction of a
  point, below costs. A break is a larger and slower thing, so it is where trade-level information could be worth costs.
- 12-03 evening (one night, illustration): sellers arrived in size at 21:10-21:30 (about 1,070 net sold at 2-2.4x volume), the fall
  accelerated at 21:30. Minute bars show "volume a bit higher"; the trades show who.
- Rows 286 and 288 (run today): absorbed pushes do not reverse; if anything the aggressor side continues slightly. So the direction
  hypothesis here is RIDE the flow, not fade it.

## 2. Data

- Row 284's minute frame (NQ primary, ES replication) joined with row 286's per-minute trade aggregates from the 10-year tick store (net
  aggressor contracts, volume, trade count, the 10-second pieces of Kyle's lambda): `failed_push.flow_frame`, unchanged. 99.5 percent of
  minutes have them; a minute whose tick file is another contract has none; a window across a contract change gets no reading.
- **Explore only: 2016-09-09..2025-05-16**; out-of-sample test years 2018..2025 (walk-forward). Sealed year not read. No tick vault.

## 3. Decision points, label, baseline: row 285 C, unchanged (hr-022)

- Points every 5 minutes; label y = 1 if a row 284 wake-up trigger fires in the same part at a bar in [t + 15, t + 45 min] (a break that
  has not started); labelled points and the baseline (30-minute clock buckets + lq, ltrend, lrvol, vr15, vr60) from
  `wakeup_science.label_and_keep` / `features`; logistic model, expanding walk-forward by year, `wakeup_science.fit_predict`.
- Both models are fit and scored on the same labelled points (those where the baseline and all trade signs exist; hr-041).

## 4. Trade-level warning signs (bars <= t only; selftest S1)

From the per-minute trade aggregates, within the same part and contract:
- `os15`, `os60`: |net aggressor contracts| / volume over 15 and 60 minutes (how one-sided the trading is);
- `flow_rel`: log((|net over 15 min| + 1) / its same-clock median over the prior 20 sessions) (one-sided flow arriving in size);
- `lam_rel`: arcsinh(Kyle's lambda over 30 minutes / its same-clock median) (price impact per contract: thin vs absorbing);
- `tsize`: log(average trade size over 15 minutes / its same-clock median) (larger traders arriving);
- `trate_accel`: log((trades in 15 min / trades in 60 min) / its same-clock median) (the tape picking up);
- `flow_ac1`: lag-1 autocorrelation of minute net flow over 60 minutes (persistent one-way flow, a large order being worked);
- `flow_prog`: side of the 60-minute net flow x 60-minute price change / (noise x sqrt 60) (progress the flow got; negative = absorbed).

## 5. Tests (ONE explore look, tests = 4, Holm 0.10)

**C_RTH, C_GLX: do the trades see the break coming?** Baseline vs baseline + the 8 trade signs. Statistic and p exactly as row 285 C:
per-day mean log-loss gain d, one-sided p = the larger of Newey-West and the stationary bootstrap.
PASS = Holm p < 0.10 AND pooled out-of-sample AUC gain >= 0.010 AND d > 0 in each of 2018-19, 2020-22, 2023-25 AND ES d > 0 (same part).
Reported: AUC gain with a day-block 90 percent interval (an upper bound below 0.010 makes a miss a powered one), each sign alone on the
baseline, last-fold coefficients.

**R_RTH, R_GLX: does the flow give the direction?** On EVERY causal point of the test years (5-minute points with no trigger in the prior
60 minutes; the label's two look-ahead filters are not used here), with the full model's out-of-sample forecast:
- event = forecast at or above the 90th percentile of the prior 20 sessions' forecasts in the same part AND `os60` at or above the
  66.7th percentile of the prior 20 sessions (one-sided flow); 60-minute refractory per (trade date, part);
- trade = RIDE the side of the 60-minute net flow at the next bar's open, row 284's ride (+-0.25 ADR20 first passage, 120 minutes,
  1 tick each side + Lucid fee; `quiet_wakeup.ride`); effect = mean ride (+1 target first, -1 stop first);
- one-sided p from the day-block bootstrap (10,000); month-block p reported.
LEAD = Holm p < 0.10 AND effect >= 0.05 AND effect > 0 in each of 2018-19, 2020-22, 2023-25 AND ES > 0 AND $/trade > 0 after costs.
Reported (no p): the control (same forecast rule, `os60` at or below the 33.3rd percentile, same ride) and flow minus control with a
90 percent interval; by side (buyers / sellers lean); by whether price had already moved the flow's way over the 60 minutes (momentum)
or not (absorbed); and, on all explore triggers, how often the 60-minute flow lean read 15 minutes before a trigger matched the break's
direction.
Globex is tested from scratch (hr-039).

## 6. Next-step tree (co-022)

- **C PASS**: the full model becomes a live "break likely" reading in the quiet wake-up logger (SHADOW, forward Brier vs the baseline,
  like row 249); with the user's go, one sealed-year confirmation (ticks exist for it).
- **R LEAD**: live SHADOW logger for the lean ride from the tick feed the server already tails, its own tournament slot, forward only.
- **C NOT PASSED with the AUC-gain interval below 0.010**: with row 285 C, "a break 15-45 minutes ahead" is not visible in price or
  trades beyond activity + clock; parked as powered. What is left is the order book (about 100 sessions) and slower build-up (hours /
  days: positioning, the daily lean of row 279).
- **R NOT SHOWN**: parked with its MDE; the flow lean joins rows 286 / 288 as "continues slightly, below costs".
- Retire rule (co-025): none on this look alone; a second pre-registered null of the same power on the trade-sign forecast retires it.

## 7. Selftests (synthetic only, before any real read)

S1 no trade sign at t moves when later bars change. S2 causal points = every 5-minute point except the hour after a trigger, and row
285's labelled points are a subset. S3 eight random-flow GARCH histories: 0 false C passes (bound 2 of 8 at alpha 0.05), ride of the lean
+0.008 (N 647), lean matched the break 51.2 percent (N 812). S4 planted (an hour of one-sided flow that does not move price, then a burst
the same way): C found (p 0.002, AUC 0.695 -> 0.862), ride of the lean +0.611 (N 90, p 0.0001), lean matched the break 86.5 percent. 4/4.
