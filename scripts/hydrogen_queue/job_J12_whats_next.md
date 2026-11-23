JOB J12 (Hydrogen HIGH, DECISION LEAD, Claude 2026-11-22; user: "Im onboard with whatever hydrogen recommends unless [Claude is] vehemently opposed"). Opinion only; no edits except your report; no outcome queries.
Read: docs/OPEN_THREADS.md 2026-11-22 entries (all), scratch/model_v3/trade_lead_J10.md, scratch/model_v3/trade_lead_J10_validation.md, scratch/model_v3/decision_J11.md, scripts/hydrogen_queue/job_B_promotion_ladder.md, job_A_level_variants.md, job_C_amber_banner.md, docs/MODEL_SPEC_V3_GLOBEX_TRADE_MGMT_RISK_20261122.md sections 8-13, CLAUDE.md cv-049 / cv-102 / hr-071 / co-021.
The open items (decide YES / NO / LATER for each, with a one-line reason, and an ORDER):
 1. Restart the server (broker flat) to deploy the December-roll contract-symbol fix (must be before 2026-12-10). When: tonight while flat, or Monday before 09:30 ET?
 2. Build server/services/vxTermStructure.js: outcome-blind tagging of every new fire with the 15-min-delayed VX1 / VX2 state (needs a restart; could share item 1's restart).
 3. AI_DAILY_REVIEW job: failing 10x (Anthropic API credit too low). Top up (user cost) or switch the job off?
 4. quick-check.html Models explorer opens with the gate filter 'Accepted' (hides rejected fires); cv-049 says 'all'. Change it?
 5. Old Hydrogen queue jobs: B (promotion-ladder prereg), A (level-conviction skip variants tracked forward), C (amber roster banner).
 6. Register frozen later-entry shadow variants (tell +90 s, liquidity pull +60 s), forward only.
 7. Pre-register the trade-management T-run test (runner vs designed exit vs floor-preserving snap).
 8. Model R card on the Monitor & Learning page (cv-110, co-022).
 9. Make the LIVE delay band the board's headline for market-entry setups (needs fire_sim_outcomes _LIVE columns = DB migration) + J9's two small lag-table fixes.
Constraints: Claude has limited usage (Hydrogen builds, Claude audits); nothing promotes itself to real money; the user prefers fewer restarts and market-mechanics focus.
Write scratch/model_v3/whats_next_J12.md, under 50 lines: first line the ordered list of what to do now (e.g. "NOW: 1+2 tonight, 5B, 6, 8; LATER: 9; NO: ..."), then one line per item with decision + reason.
