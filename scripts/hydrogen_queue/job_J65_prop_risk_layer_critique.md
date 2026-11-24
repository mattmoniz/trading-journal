JOB J65 (Hydrogen HIGH, DESIGN CRITIQUE ONLY, no new look, no outcome reads, no edits, no commits; Claude 2026-11-24).
User 2026-11-24: "Put them together": one set of risk rules for a possible January prop evaluation from what worked (daily loss cap sized to cushion, extra care on forecast-wild days, Model R halt loosened). They want it critiqued before anything runs.
Read: docs/PROP_RISK_LAYER_PLAN_DRAFT_20261124.md (all), docs/MODEL_R_FORECAST_SIZING_PREREG_20261123.md and its amendments, scripts/fire_sim/model_r_shadow.py (EvaluationAccount, size_fire, kill buffer), scripts/fire_sim/pass_race.py, scripts/lib/virtualEvalAccount.mjs, docs/POST_STOP_COOLDOWN_PREREG_20261123.md, docs/MM_SMART_GATE_PREREG_20261123.md, docs/MSM_STEP3_U1_SKIP_PREREG_20261117.md, docs/IMPROVEMENT_REGISTER_20261104.md rows 137-143, and the 11-02 pass-race / regime risk work (grep docs/OPEN_THREADS_ARCHIVE.md and docs/ for 'pass race', 'cushion', 'regime_risk_test'). The user's prop rules are in the draft; do not change them.
You may read code and run read-only COUNT / MIN / MAX queries for feasibility. Do NOT compute any P&L, pass rate, return or outcome on any window; do NOT log a look. FOREGROUND only, hard timeouts; never background a task. Blind A30 Sim1 streams (server/services/setupEligibility.js SIM_FORWARD_TEST) stay counts-only: never print their P&L.
Deliver scratch/hydrogen_queue_reports/J65.md:
1. A 30-second plain-English summary first (no jargon).
2. KEEP / CHANGE / DROP for L1-L4 with reasons and, for each kept piece, how its number is set from data (hr-003) and frozen.
3. The exact test design (arms, data windows, BACKFILL vs real fires, roster definition and drift, blind-stream handling, breach approximation, statistic, pass rule, MDE on P(pass) with arithmetic).
4. Prior repo work that already answers parts (cite looks / claims).
5. Risks the plan misses. Under 220 lines.
