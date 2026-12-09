# One planned trade a day from the daily lean (register row 426) — FROZEN 2026-12-09 ~14:40 ET, before any look

Family `one_trade_a_day_20261209`. Claim `one_trade_a_day_20261209`.

Origin (the user 2026-12-09): 'took all the inputs ... designed the trade based on probabilities and only did one trade today';
then, on the daily lean being the one direction reading with a track record (rows 238 / 279) and the plan below: 'I'm fine with it
as long as there's accuracy and foreseen results'. Direction comes from the bigger-picture daily lean; the size forecasts set the
stop and say what to expect. It makes no new direction claim beyond the lean; it asks whether the lean pays as ONE Lucid-legal
intraday trade a day.

## The rule (NQ, 1 MNQ, 2 dollars a point, 4 dollars a round trip)
- Lean = s_lean of the LAST daily-lean block with decision_ts <= 16:00 ET of the PRIOR trading day (the live forward log lands one
  night late, so this is exactly what the morning card can know). History: `scratch/stat_model/htf_dir/preds_NQ.parquet`
  (walk-forward, each fold's rows out of sample), read via `scripts/fire_sim/daily_lean_skip.lean_series` (hr-022).
- Side = sign(lean). No trade if lean == 0 or missing.
- Entry = open of the 10:00 ET one-minute bar (after the open's noise; the size forecast is sharpest 10:00-11:59, row 267).
- Protective stop = 0.35 ADR20 from entry (ADR20 = `breadth_xray.session_levels(...).adr20`, prior days only); fills at the stop
  plus 1 tick, or at the bar's open if the bar opens beyond it (cv-030). No target: the lean is a drift, so the trade holds.
- Exit = close of the 15:55 ET bar (flat well before Lucid's 16:59).
- 'Foreseen result' shown each morning: side, lean strength (percentile of |s_lean| among the prior 250 blocks), today's expected
  range (ADR20 x the VIX1D / VIX bucket's median ratio, the phone's dayRanges logic), stop distance in points and dollars, and the
  history numbers of this rule (hit rate, average and median net, worst day) from the result below.

## History test (ONE look) — 2020-01-02..2025-05-16 cash days with a lean
- T1: net dollars a trade > 0, session one-sided p <= 0.05 (Newey-West, `scripts/quant/validate.py`).
- Reported (no test): accuracy = share of days whose 10:00 -> 15:55 move had the lean's sign; by year; by lean-strength halves; by
  VIX1D / VIX bucket; stop-outs; median; top-5-day share; and the same rule with side = a coin flip (200 seeds) as the placebo.
- Note: row 238 already read these years' daily direction skill (look 733, NQ described); this is a new trade form on the same
  forecasts, not fresh evidence of direction.

## Power and odds, stated before the look
The lean's history effect is about 0.02 ADR20 a day; the 10:00 -> 15:55 move has a day-to-day spread near 0.45 ADR20, so ~1,300 days
give a standard error near 0.012: a true 0.02 shows as t about 1.6, and a pass (t >= 1.65) comes about 4 times in 10 even if the lean
is real. Plain odds: about 1 in 3 for a pass. A miss here is NOT a verdict on the lean (underpowered); the forward log decides.

## Forward paper log (starts the next trading day after the history run, whatever it shows)
- Same rule each day, morning card on the phone (Models tab) with the plan and the foreseen numbers.
- The user asked for visible accuracy: unlike the blind streams, each day's result and the running hit rate ARE shown. Guard
  against tinkering: no rule change before the 60-day read.
- Reads at 60 / 120 / 250 trading days; verdict at 250: net > 0 with one-sided p <= 0.05, else NOT SHOWN (park).

## Result
**NOT SHOWN (look 1156, 2020-01..2025-05-16; Sonnet built and ran, Claude audit: side-correct net and accuracy re-derived, entry / exit prices match raw bars on spot days).** 1,351 days, net +4.06 dollars a trade (gross +8.06), median -89.50, t 0.60, one-sided p 0.27; accuracy 50.1% (coin flip); 663 stop-outs; by year 2020 -6.4, 2021 +11.0, 2022 +20.7, 2023 +8.3, 2024 +5.6, 2025 -46.5 (accuracy 45.6% / 41.9% in 2024 / 2025); stronger lean half -3.09 vs weaker +10.94; coin-flip placebo +0.70. AUTOPSY: the lean is scored on the next ~day from each 4-hour block (overnight included); this trade used a block up to a day old and only the 10:00-15:55 slice, so it tests the lean's carry-over into the cash afternoon, which is about nil. No Sim1 seat. The forward card is built (plan / log stages) but NOT started: the history gives no reason to log it.


## Follow-up (descriptive, look 1157, tests 0; the user: does most of the lean's move happen in Globex?)
`scripts/edge_plan/lean_globex_split.py`, 1,342 days 2020-01..2025-05, lean known before the 18:00 open, moves in ADR20 signed by the lean: Globex (18:00-09:29) -0.004 (t -0.3, right 49.9%), cash (09:30-15:59) +0.023 (t 1.22, right 50.0%), whole day +0.020 (t 0.86). Cash by Globex's move relative to the lean (thirds): Globex against +0.031 (t 0.93), flat +0.043 (t 1.29), with -0.005 (t -0.14). Any day, cash relative to Globex's own direction by Globex size: small +0.015, middle +0.004, big -0.036 (t -1.09). Reading: the lean's small move is NOT in Globex; what there is sits in the cash session and mostly on days Globex has not already gone its way; all t <= 1.3, nothing tradeable. The 18:00-entry shape is not worth a look (its Globex leg is about zero).

## Forward log DROPPED (the user 2026-12-09: 'Yes, let's drop it'). Deviation from the frozen 'starts whatever it shows': the history was a coin flip (accuracy 50.1%); the plan / log stages stay in the script unused.
