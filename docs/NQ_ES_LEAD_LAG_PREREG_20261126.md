# Pre-registration: does ES lead NQ second by second? (2026-11-26, user-directed search)

User 2026-11-26: "Looking in spaces where people don't think to look. Finding small or large patterns" ... "You can run some of it."
User-directed, so the user path of docs/CANDIDATE_QUEUE_PROTOCOL_20261108.md applies (pre-registered, ledger-charged, not counted against the full Q4 unsolicited queue); any forward read joins the BH portfolio (docs/FORWARD_TEST_PORTFOLIO_POLICY_20261126.md). Explore only; no orders.

## Question
When ES has just moved and NQ has not caught up, does NQ move in the same direction over the next seconds, by more than costs?

## Data and windows
Ticks from scripts/msm/store.load_session (ES and NQ, front contract per session), RTH 09:30-16:00 ET only, 1-second last-trade price (forward-filled within the session). DISCOVERY: 80 random explore days (seed 1126) in 2023-03-07..2025-05-16. CONFIRM: 80 different random explore days (seed 2611) from the same window. Sealed 2025-05-17..2026-06-14 never read. Days with a roll mismatch or missing evening are fine (RTH only); days missing either symbol are skipped and counted.

## Measures (horizon h in {1, 5, 15, 60} seconds, sampled every h seconds, non-overlapping)
1. Lead correlation: corr(ES return over [t-h, t], NQ return over [t, t+h]) vs the reverse (NQ leads ES) and NQ's own autocorrelation.
2. Partial lead: OLS of NQ future h-return on ES past h-return and NQ past h-return (both in ticks of 0.25); the ES coefficient = lead beyond NQ's own momentum / reversal.
3. Catch-up signal: gap(t) = ES past h-return x beta - NQ past h-return (beta = trailing-session ratio of NQ to ES move sizes, from that session's earlier data only); when |gap| is in its top 1% of the PRIOR 20 discovery days' distribution, NQ's next-h move in the gap's direction, in points, vs the 1-point round-trip cost ($2 RT at $2/pt).
Day-block bootstrap (2,000) for every number.

## Verdicts (per horizon, discovery then confirm)
- LEAD EXISTS: partial ES coefficient > 0 with day-block CI80 above 0 in BOTH discovery and confirm.
- TRADEABLE ALONE: catch-up mean > 1.0 point net of nothing (i.e. beats cost) with CI80 above 1.0 in both sets. (Expected unlikely at these horizons; reported anyway.)
- USEFUL AS TIMING: lead exists but catch-up < cost -> a candidate entry-timing input (e.g. delay or skip an NQ entry against a fresh ES move), to be tested on setups later.
- NOT SHOWN: otherwise, with the effect sizes and what N could have detected.

## RESULT (2026-11-26 ~20:05 ET, Claude; look 568; script scripts/research/nq_es_lead_lag_20261126.py)
- LEAD EXISTS at 1 s, 5 s and 15 s in BOTH discovery (69 days) and confirm (66 days): partial ES coefficient (NQ ticks per ES tick, beyond NQ's own move) 1 s +0.280 [0.245, 0.316] / +0.300 [0.268, 0.334]; 5 s +0.244 [0.193, 0.298] / +0.200 [0.155, 0.246]; 15 s +0.125 [0.079, 0.172] / +0.147 [0.081, 0.214]; 60 s not shown (-0.13 / -0.05, CIs straddle 0).
- TRADEABLE ALONE: NO. Catch-up after a top-1% gap (causal threshold): 1 s +0.367 / +0.223 pt; 5 s +0.235 (CI includes 0) / +0.376 pt; all far below the 1.0-pt round-trip cost; 15-60 s not replicated.
- USEFUL AS TIMING: candidate (entries against a fresh ES move may fill a fraction of a point worse; relevant to J122 missed fills).
- Side finding: NQ's 1 s move predicts ES's next 1 s more strongly than the reverse (corr 0.074 vs 0.016, both sets).
