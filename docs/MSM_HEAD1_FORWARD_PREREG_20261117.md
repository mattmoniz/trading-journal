# Pre-registration: market-state model Head 1 (activity) — FORWARD reads (written 2026-11-17 ~08:55 ET, before any forward-era Head 1 score or label is computed)

Head 1 passed its sealed spend (docs/MSM_HEAD1_SEALED_RESULT_20261117.md, look 402). Plan docs/MARKET_STATE_MODEL_PLAN_20261116.md section 9 (G2 parity, G3 forward read). Guardrails from Hydrogen High's post-spend review are built in (frozen vs refit drift, feed parity, calibration by regime).

## Models (frozen at the freeze recorded in scratch/msm/forward/freeze.json, BEFORE any forward label)
- DEPLOY: CAND and FLEX-BASE (scripts/msm/cv.py fit_predict, class by inner CV) fitted on ALL explore + sealed events (2023-03-07..2026-06-14; the sealed year is spent and may now train), the model that would run live.
- FROZEN-EXPLORE: the sealed-spend models (explore only), reported for drift.
- Reported arms: ridge(B + sigma) and ridge(B), fitted on explore + sealed.

## R1 — replay read on the forward era 2026-06-15..2026-11-16 (DEVIATION from plan section 2, stated)
The plan reserved 2026-06-15..freeze for feature parity only, because unrelated studies had looked at that era. Those studies looked at SETUPS and other targets; no Head 1 model or activity label of this design has been scored there. It is used as a second out-of-sample read now (about 105 sessions); the decisive read remains R2 (after the freeze date only).
Population: CUSUM and random-clock events 09:35-15:00 ET, same exclusions as the sealed spend (validation, stitch / bad dates, roll days, thin sessions). Labels: scripts/msm/labels.py activity_label.
ONE counted test (look kind FORWARD): DEPLOY CAND vs DEPLOY FLEX-BASE on CUSUM y60. PASS = gain > 0 with the day-blocked 95% CI lower bound > 0 AND positive in both halves of the period. Reported, not gating: RANDOM y60, to60, y15, to15; ridge(B + sigma) vs ridge(B); FROZEN-EXPLORE vs DEPLOY (drift); the calibration of y60 (mean residual of DEPLOY CAND) by month and by sigma tercile; the FOMC windows (forward FOMC days 2026-07-29, 2026-09-16, 2026-10-28: 13:00-13:59, before 13:00, 14:00-14:59, as in the sealed check) and NFP 09:30-10:29; missing-input shares (ES, GARCH, 500V pace) vs the sealed year. The 2026-10-11/12 boundary (hr-061) concerns the live trading system, not market data; the split around it is reported anyway.

## R2 — live forward read (the decisive one)
Sessions from the first full RTH session AFTER the freeze date (no earlier date counts), until 40 sessions pass the same exclusions. Same models (DEPLOY frozen; no refit), same gate (one counted test, FORWARD look) as R1. Inputs are recomputed by the same code from the tick store (scripts/msm/tick_store.py extends it nightly) so batch and live use one implementation; when the live sidecar runs, its stored scores must match the batch recomputation on every scored minute (parity check, reported; a mismatch above 1e-6 in any input is a defect to fix before the read counts).
What follows a PASS: Head 1 becomes an INPUT (sizing / stop scale / skip) for step 3 (Head 3, own prereg; dollars against both ridge(B + sigma) and no-Head-1 baselines) and for docs/EVENT_WINDOW_PLAN_20261115.md. No live trading change follows from Head 1 alone. A FAIL: the forecast is not used as an input; the result is recorded with numbers.

## The learning loop (user 2026-11-17: "Will this system keep retraining and learning and improving?"; policy fixed here before any forward score)
Evidence that it should: on the sealed year the monthly-refit walk-forward (+5.7%) beat the frozen model (+3.1%), and the second half beat the first (drift).
1. Data: the tick store, minutes, events, inputs and labels are extended nightly by the same code (no second implementation).
2. Retraining: on the first trading day of each month a CHALLENGER (CAND and FLEX-BASE, same cv.fit_predict procedure, class chosen by inner CV) is fitted on all data through the end of the PREVIOUS month minus its last full month, which is held out.
3. Promotion (champion vs challenger, fixed now): the challenger replaces the live CHAMPION only if, on that held-out last month, its CAND beats the champion's CAND by > 0 with a day-blocked CI lower bound > -0.01 AND the challenger's CAND still beats its own FLEX-BASE; after promotion it is refit including the held-out month. Every attempt is a ledger look (FORWARD, family msm_head1_monthly_refit). No daily retrain-and-check (cv-006 optional stopping).
4. Monitoring: the Monitor page shows the champion's live forecast vs the realized range, its monthly calibration, and an ALARM if its rolling 20-session gain vs ridge(B + sigma) turns negative; an alarmed model is not used as an input until the next promotion.
5. R2 (the decisive forward read) scores the DEPLOY model frozen at the freeze, NOT the monthly champions, so the read stays honest; the champion track is reported alongside it.
6. Nothing in this loop changes live orders; Head 1 is only an input to separately pre-registered uses (step 3, the event-window plan).
