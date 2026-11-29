# J160: regime + day forecast as MODEL INPUTS (plan, 2026-11-27; user go "we should do this" + "Yes track and fold")

Built by Claude (Hydrogen out of quota until ~2026-12-03). Starts after J159 is merged (shared functions).

Inputs (all causal at the fire, from the SHARED functions in `setup_capture_landing.py` / `setup_capture_arming.tag_fires_causal`, hr-022; no copies):
1. `va_ib_regime` (BALANCE / EXPANSION) and `exp_dir`
2. `against_expansion`, `with_expansion`, `is_fade_in_expansion` (lead L1)
3. `is_rth_continuation` (lead L2) and the setup_type's own running record (the switch already does this per unit)
4. `t0_pred` / `t0_tercile` (09:29: VIX1D/VIX + overnight relative volume), `t1_pred` / `t1_tercile` (10:00: + opening-range size + early relative volume), cut points from DISCOVERY days only

Where they go (shadow only, docs/MODEL_CHANGELOG.md line each):
- Shadow tournament: one new arm per input family (regime gate, fade-in-expansion gate, continuation gate, day-forecast gate), each on the SHARED candidate set (all real fires, ACTIVE + SHADOW), judged against B0 live-like on the verified engine (j146 `build_live_like_context` / `simulate_arm`, hr-073).
- Engine B-ML: the inputs as features in the GBM (walk-forward, causal), logged forward in ml_decisions.jsonl next to the current keys.
Adoption: only where an arm or feature wins on FORWARD days (from 2026-11-30) at the six-week read (2027-01-08); no Sim1 change without the user's go.
Next-step tree (co-022): win both forward halves -> propose to the user for Sim1 shadow-to-live; mixed -> keep logging to 12 weeks; loses -> park with the number (cv-034).

## Status 2026-11-29 (Claude)
J160 v1 run (look 629): prior-session regime as an Engine B-ML day-switch input HURT (GBM v3 -4,520.50 vs v2 on 60 OOS days, both halves, both market directions). Parked (claim j160_regime_ml_20261129). The regime is used where it is causal and tested: at the fire (live L1 Globex gate; ODTE-in-expansion sealed PASS, row 211; router forward, row 212). The tournament still scores with simulate_book; moving the nightly tournament onto the verified engine (E3 follow-up) comes before any new tournament arm.
