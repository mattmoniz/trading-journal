# Stop-loss cascades and order-flow persistence: DRAFT plans for Hydrogen High critique (2026-11-24)

Status: **DRAFT, nothing frozen, no look logged, no outcome read.** User 2026-11-24: "I'm intrigued by these ... Stop loss cascades are interesting, order flow persistence. Should we proceed?" Process: Hydrogen High critique (J63) -> Claude audit -> frozen prereg -> run. Plan B waits for the delta-effort result (look 497, docs/DELTA_EFFORT_LIQUIDITY_PULL_PREREG_20261124.md) because it overlaps.

## Plan A: stop-loss cascades (Osler 2003 "Currency orders and exchange-rate dynamics: an explanation for the predictive success of technical analysis", J. Finance; Osler 2005 "Stop-loss orders and price cascades in currency markets", J. Int. Money & Finance)

Mechanism: take-profit orders cluster AT round numbers (price tends to stop / reverse there); stop-loss orders cluster just BEYOND round numbers and beyond obvious highs / lows (once crossed, stops fire as market orders and the move accelerates). Prediction: crossing a stop zone produces a FASTER, larger move than crossing an equivalent non-zone price.

Already done (Hydrogen: confirm and add any other): docs/DEALER_WALL_GRID_PREREG_20261116.md (looks 354 / 355): at the 100-point grid vs shifted placebo grids, RTH mean outcome null; breach continuation (T3) +0.07 S, NOT SHOWN; absorption at a 100-point line followed by MORE continuation through it (T2, opposite to the dealer-wall claim, consistent with stop runs). Also: STOP_SWEEP / sweep-reversal setups (fades after a run), docs/UNIFIED_SWEEP_ROOM_AND_SEQUENCE_PREREG_20261021.md, docs/STOP_RUN_DEPTH_PREREG_20261021.md (book at sweeps), level-fade research.

Candidate new angles (critique: keep / change / drop, and pick at most two):
- A1 SPEED, not distance: in the N seconds / 500V bars after first crossing a stop zone, is the move faster (bars per minute, points per bar, aggressor share) than after crossing a placebo line matched for distance from the open, volatility and time of day? Osler's cascade is a burst; the grid test measured 15-bar return only.
- A2 CROWDED LEVELS: stops pile up the longer a level holds. At obvious levels (prior-day high/low, overnight high/low, IB high/low, prior swing highs/lows), does breakout continuation grow with the number of prior touches and the time the level held (causal counts), vs the same counts at placebo levels? Would this tell us when NOT to fade (the sweep-reversal and level-fade setups)?
- A3 ASYMMETRY: Osler finds buy-stops sit just ABOVE round numbers and sell-stops just BELOW; take-profits sit exactly AT them. Test: first touch that stops within 1-2 ticks of a round line (take-profit) reverses more than a touch that penetrates 3-8 ticks (stop zone), with shifted grids as placebo.
- Data: 500V tick bars 2023-03..2025-05 explore (with aggressor volume), 1-minute bars, level_prices; sealed 2025-05-17..2026-06-14 untouched; forward 2026-06-15..11-13.

## Plan B: order-flow persistence (Lillo & Farmer 2004 "The long memory of the efficient market", Stud. Nonlinear Dyn. Econom.; Bouchaud, Gefen, Potters, Wyart 2004; Bouchaud, Farmer, Lillo 2009 "How markets slowly digest changes in supply and demand"; Chordia & Subrahmanyam 2004; Toth et al. on metaorders)

Mechanism: large players slice orders over hours (metaorders), so the SIGN of aggressor flow is strongly persistent. But the literature also finds the 'efficiency paradox': liquidity providers anticipate it, so persistent flow need not give a tradeable price drift.

Candidate tests (critique: keep / change / drop):
- B1 Flow persists (descriptive first): autocorrelation of 500V-bar delta sign / hourly net delta, NQ. Expected yes; it only says the mechanism exists here.
- B2 Price follows persistent flow: when net aggressor delta over the last 60 minutes is one-sided (causal, vs the same-time-of-day distribution), does price drift the same way over the next 30 / 60 minutes, net of costs, vs a placebo? Separate RTH / Globex.
- B3 Stealth metaorder: sustained one-sided delta with LOW price movement (absorbed for an hour: someone big is working an order against passive liquidity) -> does price eventually move with the flow? Distinguish from look 490 (absorption at levels, short horizon, FAILED) and from the tell's flip component.
- B4 Use, not entry: as context for existing setups (skip fades against an hour of one-sided flow). Overlap check with the 'with the day's aggression' descriptive in look 497 and with docs/TELL_AS_DIRECTION_CONTEXT_PREREG_20261104.md.

## Questions for the critique
1. For each plan, what has already been tested in this repo (grep docs/, register docs/IMPROVEMENT_REGISTER_20261104.md, research index docs/RESEARCH_INDEX.md) and on which windows; what is genuinely new.
2. The single best first test per plan, with a frozen construction (events, levels / grids, placebo, horizons, outcome in $ at 1 MNQ with $2 round trip, Holm family, halves, MDE vs co-025's ~$14 / trade).
3. Which data windows are still clean for each (explore 2023-03..2025-05-16 bar-only questions; 2026 forward already used by many reads; hr-061 boundary 2026-10-11).
4. Are the citations accurate? Any closer paper on stop clustering in index futures, or on metaorder detection from public aggressor data?
5. Honest odds per plan, and whether either is better used as context for existing setups than as a new entry.

## Addendum (2026-11-24 ~11:25 ET, after J63 started; user idea): BAR COMPLETION RATE as the split for Plan B
User: use the 500V bar completion rate to validate the 'big player' reading. Literature: Dufour & Engle 2000, "Time and the price impact of a trade" (J. Finance): short times between trades -> larger price impact per trade and stronger trade-sign persistence (informed / urgent traders); Easley & O'Hara 1992, "Time and the process of security price adjustment" (J. Finance). Proposal: Plan B's one-sided-flow events split by bar completion rate vs the same-time-of-day norm: FAST + one-sided (urgent / informed: predict price follows the flow), NORMAL / SLOW + one-sided (patient slicing: lag or nothing), FAST + two-sided (fight: no direction). Pace alone is known not to give direction (J51 F4, tell 'fast' component). Caution: look 497 already used explore 2023-04..2025-05-16 and showed 'heavy effort leans better' (not significant); a Plan B test on that window must treat that lean as known, not as new evidence. If J63 does not cover this addendum, a short Hydrogen follow-up on it before freezing.
