#!/bin/bash
# Daily calibration: runs after market close (8:20 PM ET Mon-Fri per `crontab -l` —
# this comment previously said ~4:20 PM ET, stale/wrong; corrected 2026-07-19 after
# noticing the mismatch while building the target-calibration-coverage endpoint).
# Fills today's MAE/MFE data, recomputes optimal stops, re-evaluates setup status.
# Fast pass — typically completes in under 2 minutes.
# Full backtests (backtest_unified.js, etc.) still run weekly on Sundays.
cd /home/mmoniz/trading-journal
source scripts/lib/job_timing.sh   # timed_step: records each step's duration and compares it with its own history
echo "=== Daily calibration: $(date) ==="

# Refresh the materialized historical bar store (2026-07-27, price_bars_primary_materialize_historical_bars)
# first, so today's now-closed session becomes part of the fast indexed path before the
# calibration scripts below query it. ~8s, non-blocking (CONCURRENTLY). Also reconciles
# price_bars_contract_calendar over a 45-day window right before the freeze (Tier 2 of the
# 2026-09-15 contract-calendar fix, OPEN_DECISION contract_calendar_roll_race_stale_price_20260915).

timed_step daily /usr/bin/node scripts/refresh_price_bars_dedup_hist.mjs
# Completed-session high/low/range table (2026-10-19, docs/PRICE_BARS_AND_STARTUP_SPEED_SPEC.md Part B1): refresh right after the bar store so tomorrow's ATR / gap lookups read 20 indexed rows.
timed_step daily /usr/bin/node scripts/build_daily_rth_stats.mjs

# ES (E-mini S&P) 1-minute bar refresh (2026-10-26, user request): keeps price_bars_es / es_front_calendar current from the live Sierra DTC-folder ES tick files so the frozen
# ES-confirmation lead (OPEN_DECISION es_confirming_fade_lead_needs_forward_test_20261026) can be scored on new days. Idempotent, research data only (nothing live reads it);
# fails loudly in this log if no ES file was written in 3 days (Sierra not running / no ES feed).
timed_step daily /bin/bash scripts/refresh_es_bars.sh
timed_step daily /bin/bash -c 'ulimit -v 5500000; ./venv/bin/python3 scripts/vacuum_live/forward_labels.py run'
timed_step daily ./venv/bin/python3 scripts/day_regime_log.py run
timed_step daily /usr/bin/node scripts/day_regime_onva.mjs   # A39F (2026-11-12): overnight value area + the open's side, same log   # prereg A34 (2026-11-12): opening gap + level-map density per day, read once at 60 forward days   # prereg A26 (2026-11-12): nightly ES / ETR-day-state labels of liquidity pull rows; needs the ES bars just refreshed

# Tick volume-at-price refresh (2026-10-26, user: build daily/RTH/Globex profiles off ticks): real volume per 0.25 price per trade date from the Sierra tick files, reconciled to the
# database volume, for server/services/tickVolumeProfile.js. Idempotent, research data only (nothing live reads it yet; OPEN_DECISION faithful_redo_of_narrowed_user_idea_studies_20261026).
timed_step daily /bin/bash scripts/refresh_vap_daily.sh

# Overnight tripwire baseline (2026-10-26): per-night cumulative volume and 65-point swing counts at every 30-minute checkpoint, so tonight can be ranked against the prior 60 nights
# (server/services/overnightTripwire.js). Incremental, ~seconds.
timed_step daily /usr/bin/node scripts/build_overnight_checkpoint_stats.mjs --days 10

# NQ contract-roll health check (2026-09-15, T3-c per OPUS_AUDIT_PROMPT_13's strategic review
# of the contract-calendar fix, scratch/opus_audit_13_results.md) -- runs right after the
# reconcile above so it's checking the calendar's post-reconcile state. Daily, not weekly
# (unlike data_sanity_audit.mjs, which has this same check but only runs weekly) -- a real
# roll's overlap window can span 12+ days, so a weekly-only cadence could let several days of
# wrong-calendar corruption accumulate before being caught. Non-gating here, same convention
# as test_invariants.mjs/data_sanity_audit.mjs below -- read the output, don't treat exit
# code as build-breaking in this cron.
timed_step daily /usr/bin/node scripts/check_contract_roll_health.mjs

# Derived-table guard (2026-10-27): developing_value_log, level_prices PD/PW/PM and acd_daily_log opening ranges must agree with price_bars_primary for the last 25 trade dates (read-only; logs to
# scratch/server_errors.jsonl on a mismatch). Added after the audit found stale rows from quarterly rolls and later bar repairs (docs/DB_BACKUP_CATALOG.md, 2026-10-27 entries).
timed_step daily /usr/bin/node scripts/check_derived_tables_vs_bars.mjs

timed_step daily /usr/bin/node scripts/backfill_mae_mfe.mjs

# ML meta-labeling data foundation (2026-09-21, DeepSeek ML thread, docs/OPEN_THREADS.md) --
# idempotent (only ever touches rows where ml_extended_label IS NULL), so safe to run daily.
# Observation-only research data, never read by any live decision -- see
# mlExtendedLabelWalker.js's own header for the full "why this exists, not
# active_setups.mfe_points" account.
timed_step daily /usr/bin/node scripts/backfill_ml_extended_label.mjs --apply
timed_step daily /usr/bin/node scripts/backfill_ml_pd_features.mjs --apply
timed_step daily /usr/bin/node scripts/backfill_ml_intraday_features.mjs --apply

# ML meta-labeling silo: retrain + rescore + walk-forward recalibration. MOVED here from
# run_weekly_backtests.sh 2026-09-21 (user request, same reasoning already established for
# backtest_calibrated_wider_target.mjs/the cross-direction fast-flip calibration above --
# waiting up to 6 days for a weekly recheck wastes real newly-resolved-trade data that the
# 3 daily backfills right above THIS ALREADY produce every night). train.py retrains fresh
# on all real touches through today (a genuinely NEW model_version daily, not a static
# one-shot) -- this stays true, but as of 2026-09-29 a daily model_version no longer means
# a daily-changing LIVE VERDICT: run_silo_scoring.py, score_one.py, and the dashboard
# (mlSiloService.js) all now read ml_models.is_checkpoint, not trained_at DESC, because
# scoring against whichever model happened to be newest was making 26.2% of real trades'
# TAKE/VETO flip purely on which day they fired (RESEARCH_CLAIM
# ml_verdict_instability_from_daily_retrain_20260929) -- the flip carried no real signal
# (mean PnL of the flipping population was WORSE than either stable group). The daily
# retrain's own trained_at/test_auc history is now the drift-tracking signal;
# scripts/ml_meta_labeling/promote_weekly_checkpoint.py (run_weekly_backtests.sh, Sunday)
# is the only thing that ever moves which model_version is the checkpoint, and it reports
# a real before/after EV comparison each time it does. run_silo_scoring.py below now
# rescores the whole roster against the CHECKPOINT, not the newly-trained model, so its
# own real "learning mechanism" is that it re-runs (and produces new-but-stable verdicts)
# once a week, not once a night. recalibrate_ml_walkforward.mjs then re-runs
# 2026-11-02 ML cleanup: removed the daily rechecks of answered ML side-questions (step-trail coupling, probability sizing, Globex split, ranking test, frozen binary tick-trend model, ordinal reach_R); see docs/OPEN_THREADS.md.
# the expanding-window walk-forward and updates the RESEARCH_CLAIM's day-blocked bootstrap CI
# with that day's real fold count -- status flips PROVISIONAL->CONFIRMED automatically once
# the CI excludes zero. See RESEARCH_CLAIM
# ml_metalabel_walkforward_directionally_positive_unstable for current numbers -- nothing
# here is wired to live sizing/gating yet.
timed_step daily ./venv/bin/python3 scripts/ml_meta_labeling/train.py
timed_step daily ./venv/bin/python3 scripts/ml_meta_labeling/run_silo_scoring.py
timed_step daily /usr/bin/node scripts/recalibrate_ml_walkforward.mjs

# OVERNIGHT_ORDERFLOW_LONG/SHORT entry calibration (2026-09-21, RESEARCH_CLAIM
# overnight_9pm_orderflow_predicts_rth_direction_20260921) -- re-derives the stop distance x
# exit clock-time grid on a fresh chronological 70/30 split every run, feeding
# server/services/overnightOrderflowEntryDetector.js's live (SHADOW-only, real N=0) fires.
# Must stay scheduled -- user's explicit "gather more data before proceeding" instruction is
# what this is for; waiting on a manual re-run would let the live detector's stop/exit choice
# go stale the moment new real trading days accumulate.
timed_step daily /usr/bin/node scripts/calibrate_overnight_orderflow_entry.mjs

# GARCH(1,1) daily volatility-regime reading (2026-09-08) -- standalone monitoring only, per
# explicit user direction ("I don't think its meant to tailor to our setups"): the dual-barrier
# stop/target-scaling hypothesis this was originally built to feed was tested and rejected the
# same day (RESEARCH_CLAIM garch_dual_barrier_subgroup_symmetry_negative_20260908) -- this reads
# NOTHING into any live setup's stop/target/sizing, it's purely a "how hot/cold is volatility
# running right now" display (quick-check.html, GET /api/setups/vol-regime). Re-runs the FULL
# walk-forward every night (~7s measured, 454 trading days as of 2026-09-08) rather than a
# true incremental refit -- `arch` has no online/warm-start fit path (confirmed via DeepSeek
# design review), so "incremental" only ever meant "1 new output row," not a cheaper per-fit
# cost; at 7s/run a full nightly re-fit is simpler and safer than a separate, error-prone
# incremental variant for a monitoring-only feature. Idempotent: the ON CONFLICT key is
# run_date=trade_date (fixed same day -- previously keyed on script-run-date, which would have
# inserted duplicates on every re-run). Uses ./venv (the stable project venv), NOT
# scratch/.venv (where `arch` was first found installed) -- a permanent nightly cron has no
# business depending on a directory this codebase treats as ephemeral scratch work.
# User caught a real timing gap same day ("shouldn't the cron be in the morning?"): the
# walk-forward's own historical rows are backward-looking ("forecast FOR day d, using data
# BEFORE d"), so its last row as of an 8:20 PM run is already stale by the time anyone checks
# it the next morning -- today already happened. Fixed by having the script also fit one more
# model on the FULL series (today's return included) and store it under signal_name='LATEST'
# (not a specific date, sidesteps needing market-calendar next-trading-day logic) -- the
# monitor reads that row, which represents a genuine forward-looking reading for the next
# session, computed with everything available as of tonight's close.
timed_step daily ./venv/bin/python3 scripts/backfill_garch_vol_scale_history.py

# Rolling stop/target width recalibration for the momentum-chase live setup (2026-09-09) --
# depends on the GARCH_VOL_SCALE series just refreshed above, must run after it. See the
# script's own header for the full backing research (RESEARCH_CLAIM
# setup6_momentum_chase_medium_regime_positive_20260909) and why this needs to self-recalibrate
# nightly rather than use the one-off backtest's fixed width.
timed_step daily /usr/bin/node scripts/calibrate_momentum_chase_width.mjs

# Live SHADOW-record recheck for MOMENTUM_CHASE (2026-10-19): refreshes RESEARCH_CLAIM momentum_chase_live_shadow_record_20261019
# and flags an OPEN_DECISION once the record reaches N>=20 (it is hardwired SHADOW, so nothing else would ever prompt a look).
timed_step daily /usr/bin/node scripts/analyze_momentum_chase_shadow_record_20261019.mjs

timed_step daily /usr/bin/node scripts/update_optimal_stops.mjs
timed_step daily /usr/bin/node scripts/backtest_setup_status.mjs
# LIVE_ROSTER (2026-10-21): the set of setup_types allowed to go live; setupEligibility.js fails CLOSED if this row is missing/stale (>10d), so this step must keep running.
timed_step daily /usr/bin/node scripts/calibrate_live_roster.mjs
# Sim1 automatic step-down (2026-11-22, docs/PROMOTION_LADDER_PREREG_20261122.md Tier 4, JOB J16): evaluates MARKET_MECHANICS_SIM1 types (12 A30* streams excluded) on trailing 20 post-freeze Sim1 fills (90% CI upper < $0 -> DEMOTED in SIM1_STEPDOWN); non-fatal.
timed_step daily /usr/bin/node scripts/sim1_stepdown.mjs || echo "sim1_stepdown FAILED (non-fatal)"
# Roster scoreboard (2026-10-25): live roster gate vs trading everything, pre-registered (docs/ROSTER_SCOREBOARD_PREREG_20261025.md). Must run AFTER calibrate_live_roster.mjs (it reads the roster history).
timed_step daily /usr/bin/node scripts/roster_scoreboard.mjs
# Learning Monitor data (2026-11-03): read-only series for src/views/LearningMonitorView.jsx -> public/learning_monitor.json (arms, fired vs skipped, ML verdicts, delay, pass race)
# Next-hour RANGE shadow model (docs/STRUCTURE_SHADOW_MODEL_DESIGN_20261105.md, user 2026-11-05 'get this model built'): predicts today's four rows with the model frozen BEFORE the session, labels finished rows, refits and freezes tomorrow's model, rebuilds public/structure_model.json.
# Shadow only; counts only; a failed day is logged and retried next night; never fails this job. Runs BEFORE the learning monitor build so that build merges the fresh payload.
timed_step daily ./venv/bin/python3 scripts/structure_model/run_nightly.py
# Capitulation-exit overlay forward shadow logger (register row 30, docs/CAPITULATION_EXIT_SHADOW_PREREG_20261109.md): shadow only, writes capitulation_exit_shadow, never places an order or touches a setup.
timed_step daily /usr/bin/node scripts/capitulation_exit_shadow.mjs
# Level-confluence tag logger (register row 33, docs/LEVEL_CONFLUENCE_TAGS_PREREG_20261109.md): append-only tags on every tell / vacuum / turn-signal fire; writes level_confluence_tags only, no order, no setup change.
timed_step daily /usr/bin/node scripts/level_confluence_tags.mjs
# Defended-break context tag (register row 150, docs/DEFENDED_BREAK_CONTEXT_TAG_PREREG_20261124.md): append-only tag on every Globex setup fire; writes defended_break_tags only, no order, no gate.
timed_step daily /usr/bin/node scripts/defended_break_tags.mjs
# Forward shadow logs from the Gemini Hydrogen work (docs/GEMINI_FORWARD_SHADOWS_PREREG_20261115.md, user 2026-11-15 '3. Yes'): blind counts only, written to
# public/forward_shadow_counts.json for the research board (which raises the read-due decision). Each read is run ONCE by hand at its count (`... read`).
timed_step daily /usr/bin/node --max-old-space-size=4096 scripts/forward/core_fade_target_forward.mjs count
timed_step daily /bin/bash -c 'ulimit -v 6000000; ./venv/bin/python3 scripts/forward/gbx_2000v_forward.py count'
timed_step daily ./venv/bin/python3 scripts/forward/early_direction_forward.py count
# Swing10 silent tag + forward read (register row 119, prereg A7): tags new resolved RTH fade fires (swing10_fade_tags only, no order, no gate), then counts / reads at its checkpoints; before the monitor build so the board shows the count
timed_step daily /usr/bin/node --max-old-space-size=4096 scripts/swing10_fade_tags.mjs   # 2026-11-23: was 'ulimit -v 6000000' -> Node 18's undici wasm reservation failed (exit 1 every night since 11-15); heap cap instead
timed_step daily /usr/bin/node --max-old-space-size=4096 scripts/swing10_forward_read.mjs   # 2026-11-23: was 'ulimit -v 6000000' -> Node 18's undici wasm reservation failed (exit 1 every night since 11-15); heap cap instead
timed_step daily /usr/bin/node scripts/learning_monitor_build.mjs
# Research board read-due check (2026-11-12, user 'How do I not lose sight of this?'): raises one OPEN_DECISION per board item whose read or first step is due; writes only OPEN_DECISION rows.
timed_step daily /usr/bin/node scripts/research_board_due.mjs
# Research Lab catalog (docs/RESEARCH_LAB_DESIGN_20261204.md P1): register rows + claims + looks + blind registry -> public/lab_catalog.json,
# public/lab_blind_registry.json; copies text and claim fields, reads no outcome labels.
timed_step daily /usr/bin/node scripts/lab/build_catalog.mjs
# Other markets (RTY, 6E, ZN, GC, CL) contract bars -> rolls -> stitched stores + day cards (2026-12-15: this by-hand loader was never nightly, so the RTY / ZN / 6E
# stores went stale from 12-02/03 and the report-day paper logs + payrolls seat reader (RTY ADR20) would have read stale bars). Non-fatal; snapshots first, never edits Sierra files.
timed_step daily bash scripts/edge_plan/load_other_markets.sh || echo "load_other_markets FAILED (non-fatal)"
# Research Lab price refresh (P3): full-history roll -> panel -> 4-hour value area, one step at a time under a memory guard; a failure
# stops that chain only and the store below is built from yesterday's panel.
timed_step daily bash scripts/lab/refresh_prices.sh
# Opening half hour FORWARD paper log (register row 297, FROZEN prereg docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md, user 2026-12-05 'turn on the nightly paper log'):
# needs the stitched minutes refresh_prices.sh just rebuilt; each completed session from 2026-12-07 -> open_half_hour_forward (frozen at first insert),
# BLIND counts -> public/forward_shadow_counts.json key openHalfHour. No order, no setup row. Non-fatal; the next night picks up any missed session.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_forward.py log || echo "opening_half_hour_forward log FAILED (non-fatal)"
# Break and run FORWARD paper log (register row 328, design docs/BREAK_RUN_SIM1_DESIGN_20261205.md, user 2026-12-06 'Yes on 1' = this nightly line): same stitched
# minutes; each completed session from 2026-12-07 -> break_run_forward, BLIND counts -> public/forward_shadow_counts.json key breakRun. No order, no setup row. The ONE
# read (60 paper trades or 2027-01-18) is a separate command and is never run from here. Non-fatal; the next night picks up any missed session.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_run_forward.py log || echo "break_run_forward log FAILED (non-fatal)"
# Noise-band whole-day trend rule FORWARD paper log (register rows 500 / 501, prereg docs/NOISE_BAND_MOMENTUM_PREREG_20261213.md section 8; user 2026-12-13 'If you find
# positive setups, save them regardless'): row 500's frozen functions on each new completed NQ / ES session from 2026-12-14 -> scratch/edge_plan/noise_band_forward/log.parquet,
# BLIND counts -> public/forward_shadow_counts.json key noiseBandPaper. No order, no setup row. The one read is a separate command, never run from here. Non-fatal.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/noise_band_forward.py log || echo "noise_band_forward log FAILED (non-fatal)"
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/ingest_cboe_iv.py --db || echo "ingest_cboe_iv FAILED (non-fatal)"
# Noise-band VIX9D/VIX calm-day half-size FORWARD paper log (docs/NOISE_BAND_VIX9D_FORWARD_PREREG_20261214.md):
# frozen 0.25-ADR stop + cap-2 seat rule tilted 1.0x (prior VIX9D/VIX > 252d median) / 0.5x (calm days) from 2026-12-14 ->
# scratch/edge_plan/noise_band_vix9d_forward/sessions.parquet, BLIND counts -> public/forward_shadow_counts.json key noiseBandVix9dPaper. Non-fatal.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/noise_band_vix9d_forward.py log || echo "noise_band_vix9d_forward log FAILED (non-fatal)"
# Volatility-filtered SHADOW forward paper log (docs/VOL_FILTERED_SHADOW_PREREG_20261214.md):
# GLOBEX_FLUSH calm nights (prior VIX9D/VIX <= 252d median) + GRIND_UP_LONG (prior VIX < 20d MA) from 2026-12-14 ->
# scratch/edge_plan/vol_filtered_shadow_forward/trades.parquet, BLIND counts -> public/forward_shadow_counts.json key volFilteredShadowPaper. Non-fatal.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vol_filtered_shadow_forward.py log || echo "vol_filtered_shadow_forward log FAILED (non-fatal)"
# Rows 503 / 504 (2026-12-13): the same save rule for the two other published rules that passed (5-minute opening-range break, ATR-band breakout): PAPER log, blind counts
# -> public/forward_shadow_counts.json keys orb5Paper / atrBandPaper. No order, no setup row. Each rule's one read is a separate command, never run from here. Non-fatal.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/authors_rules_forward.py log || echo "authors_rules_forward log FAILED (non-fatal)"
# Row 520 (2026-12-14): forward paper log of the overnight-gap reversal (row 519), blind counts key gapReversalPaper. No order. Non-fatal.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/authors_gap_forward.py log || echo "authors_gap_forward log FAILED (non-fatal)"
# Three FORWARD paper logs of lead rules (register row 507; family names *_forward_20261213): weekly reset of a bank vol-target index (NQ), month-end euro P2 (6E), month-end ZN long. Same stitched minutes / daily panel
# refresh_prices.sh just rebuilt; each completed event from 2026-12-14 -> its store, BLIND counts -> public/forward_shadow_counts.json keys weeklyVolResetPaper / monthEndEuroPaper / monthEndZnPaper. No order, no setup row.
# The weekly log is unarmed until about 2027-06; the euro and ZN logs wait while Sierra writes no 6E / ZN bars (stale since 12-03). Each one read is a separate command, never run from here. Non-fatal.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/weekly_vol_reset_forward.py log || echo "weekly_vol_reset_forward log FAILED (non-fatal)"
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/month_end_fx_fix_forward.py log || echo "month_end_fx_fix_forward log FAILED (non-fatal)"
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/month_end_zn_forward.py log || echo "month_end_zn_forward log FAILED (non-fatal)"
# Vol-control close rule FORWARD paper log (register row 400): the judged record of the VOL_CONTROL_CLOSE_* Sim1 trial, read at 60 NQ trades. Found 2026-12-16 never scheduled (log last written 12-08); `log` rebuilds from 2026-12-09 and prints BLIND counts only. Non-fatal.
timed_step daily scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vol_control_forward.py log || echo "vol_control_forward log FAILED (non-fatal)"
timed_step daily scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/wall_retest_forward.py status || echo "wall_retest_forward status FAILED (non-fatal)"   # row 621: builds new CL / GC depth days, counts only (judge ~2027-01-20)
timed_step daily scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/wall_any_tf.py --count || echo "wall_any_tf count FAILED (non-fatal)"   # row 622: forward grid days (judge: wall_any_tf.py --forward at >= 20 market-days)
timed_step daily scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/vix_wall_proxy.py --es-count || echo "vix_wall_proxy es-count FAILED (non-fatal)"   # row 623 rule E: builds new ES depth days, counts only (judge: --es-forward at >= 20 market-days)
timed_step daily scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/tape_state/es_wall250_forward.py count || echo "es_wall250_forward count FAILED (non-fatal)"   # row 625: ES 250V brightest wall, cash hours, approach 2-4; counts only (judge: es_wall250_forward.py judge at 200 trades)
# Overnight floor-pivot shorts FORWARD paper log (register row 590; docs/OVN_FLOOR_PIVOT_SHORT_FORWARD_PREREG_20261215.md, frozen 2026-12-15): counts the SHADOW fires of 3 setup types the
# system already writes, as priced by the tick replay (scratch/fire_sim/fire_sim_outcomes.parquet), from 2026-12-16. BLIND counts -> public/forward_shadow_counts.json key ovnFloorPivotShortPaper.
# No order, no setup row. Its one read (100 trades or 2027-03-12) is a separate command, never run from here. Non-fatal.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/ovn_floor_pivot_short_forward.py log || echo "ovn_floor_pivot_short_forward log FAILED (non-fatal)"
# Four with-the-move SHADOW setups after a down week, FORWARD paper log (register row 663; docs/WITH_MOVE_SHADOW_DOWN_WEEK_FORWARD_PREREG_20261217.md, frozen 2026-12-17):
# labels each weekday with the LIVE priorWeekDownFor (bars only), then counts the tick-replay-priced RTH fires of BRACKET_BREAKOUT / OPEN_DRIVE / STACK_VOL_BREAK_LIVE /
# MAJOR_PIVOT_DEFENDED_BREAK from 2026-12-18. BLIND counts -> public/forward_shadow_counts.json key withMoveDownWeekPaper. Its one read (2027-12-17) is a separate command. Non-fatal.
timed_step daily node scripts/edge_plan/with_move_down_week_flags.mjs || echo "with_move_down_week_flags FAILED (non-fatal)"
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/with_move_down_week_forward.py log || echo "with_move_down_week_forward log FAILED (non-fatal)"
# Row 669 forward PAPER log (docs/ON_POKE_FAIL_JOINED_FORWARD_PREREG_20261217.md): overnight high/low poke-and-fail joined by ES, primary = deep pokes (>= 0.0965 ADR20).
# Blind counts -> public/forward_shadow_counts.json key onPokeFailJoinedPaper; the one read at 40 primary trades or 2027-12-17. Non-fatal.
timed_step daily scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/on_poke_fail_joined_forward.py log || echo "on_poke_fail_joined_forward log FAILED (non-fatal)"
# Gold Post-COMEX Overnight Long forward PAPER log (docs/GC_OVERNIGHT_WATCH_SPEC_20261217.md, SEALED CONFIRMED look 1778):
# 13:30 -> Next 08:20 ET (all nights baseline + Mon-Thu & 0.50/1.00 ADR stops), forward from 2026-12-18; blind counts -> gcOvernightPaper; read at 60 Mon-Thu nights or 2027-06-30. No orders.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/gc_overnight_forward.py log || echo "gc_overnight_forward log FAILED (non-fatal)"
# Post-OPEX Monday Unpinning forward PAPER log (docs/POST_OPEX_MONDAY_WATCH_SPEC_20261217.md, VAULT CONFIRMED look 1767 / SEALED look 1768):
# NQ & ES Long 09:30 -> 15:58 baseline + 09:30 -> 14:00 (+ 0.75 ADR stop), forward from 2026-12-18; blind counts -> postOpexMondayPaper; read at 12 events or 2027-12-31. No orders.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/post_opex_monday_forward.py log || echo "post_opex_monday_forward log FAILED (non-fatal)"
# Gold last-five-minutes FORWARD paper log (register row 514; docs/GOLD_AUCTION_LAST5_FORWARD_PREREG_20261214.md, frozen 2026-12-14): short one micro gold 10:25 -> 10:30 London, every
# session from 2026-12-14. Rebuilds the forward gold bar store from Sierra's gold tick files (gold_month_forward.build, under its lock), freezes each complete session once, BLIND counts ->
# public/forward_shadow_counts.json key goldAuctionPaper. No order, no setup row. Its one read (250 trades or 2027-12-17) is a separate command, never run from here. Non-fatal.
timed_step daily scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/gold_auction_forward.py log || echo "gold_auction_forward log FAILED (non-fatal)"
# Silver last-five-minutes FORWARD paper log (register row 557; study scripts/gold_crude/silver_auction_last5.py, look 1486): short one micro silver 11:55 -> 12:00 London, every London business day from 2026-12-15.
# Rebuilds its own forward SI bar store from Sierra's silver tick files (SIU26 on, under its own lock), freezes each complete day once, BLIND counts -> public/forward_shadow_counts.json key silverAuctionPaper. No order, no setup row.
# Its one read (250 days or 2027-12-17) is a separate command, never run from here. Non-fatal.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/silver_auction_forward.py log || echo "silver_auction_forward log FAILED (non-fatal)"
# Row 560 forward paper log (gold's fresh monthly level rule on micro silver, to the 13:25 settlement; study stage_m_si.py, look 1488): reuses the SI store the line above just rebuilt, freezes each counted trade from 2026-12-15, counts only under silverMonthPaper. No orders.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/silver_month_forward.py log || echo "silver_month_forward log FAILED (non-fatal)"
# Row 515 forward paper log (crude index roll; no orders): logs each roll month from 2027-01 once day 9 is complete; counts only under crudeRollPaper.
timed_step daily scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/crude_index_roll_forward.py log || echo "crude_index_roll_forward log FAILED (non-fatal)"
# Row 542 forward paper log (crude after the Tuesday 16:30 API report; docs/CRUDE_API_OVERNIGHT_FORWARD_PREREG_20261214.md): freezes each event Tuesday once Wed 10:25 bars exist; counts only under crudeApiPaper.
timed_step daily scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/crude_api_forward.py log || echo "crude_api_forward log FAILED (non-fatal)"
# Crude API Sim1 seat tape (design 9.7; 2026-12-14 review finding 1): set-once CL tape at Tue 18:05 / Wed 10:25 on the FIRE row, from the store the line above just rebuilt. Default date = yesterday, so only the Wednesday run matches a FIRE row; other nights update nothing.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/crude_api_live.py tape --write || echo "crude_api_live tape FAILED (non-fatal)"
# Row 544 forward paper log (NQ with its reaction to the 13:00 Treasury auction result; docs/NQ_AUCTION_REACTION_FORWARD_PREREG_20261214.md): reads the auction calendar, freezes each complete auction day; counts only under nqAuctionPaper.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/nq_auction_forward.py log || echo "nq_auction_forward log FAILED (non-fatal)"
# POC Rotation Join C4_IMPLIED_WIDE forward shadow paper log (docs/POC_JOIN_C4_FORWARD_PREREG_20261215.md): NQ cash top causal tercile of VXN_expected/ADR20, no-overlap, 0.12 ADR20 / 120m; blind counts under pocJoinC4Paper.
timed_step daily scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/poc_join_c4_forward.py log || echo "poc_join_c4_forward log FAILED (non-fatal)"
# WATCH LIST cohort 2 forward paper logs (row 578 phase B; prereg docs/WATCH_LIST_COHORT2_PREREG_20261215.md): 7 trackers (rows 546 / 571 / 573 x2 / 575 / 576 / look 1522), forward from 2026-12-16; must run BEFORE the scoreboard below.
timed_step daily scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/watch_list_c2_forward.py log || echo "watch_list_c2_forward log FAILED (non-fatal)"
# REPORT-DAY TRIAL BOOK paper log (register rows 593 / 594, user 2026-12-15 "build something for everything that shows"): 8 report x market cells (payrolls NQ / ES / RTY, ADP ZN, claims GC, GDP + retail SI, PPI 6E),
# each completed forward event from 2026-12-16 -> scratch/edge_plan/release_book_forward/rows.parquet (frozen at first insert); BLIND counts -> forward_shadow_counts.json key reportBookPaper. No orders.
timed_step daily scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/release_book_forward.py log || echo "release_book_forward log FAILED (non-fatal)"
timed_step daily scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/release_windows_forward.py log || echo "release_windows_forward log FAILED (non-fatal)"
# REPORT-DAY ROLLING MATRIX (register row 597, docs/RELEASE_MATRIX_PREREG_20261215.md): history panel x forward verdicts (HOLDING / FADING, counts only) per cell -> public/release_matrix.json + card key releaseMatrix in learning_monitor.json; flags a FADING Sim1 seat / book cell once.
timed_step daily scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/release_matrix.py nightly || echo "release_matrix nightly FAILED (non-fatal)"
# WATCH LIST scoreboard (register row 578; prereg docs/WATCH_LIST_SCOREBOARD_PREREG_20261215.md): reads the 18 forward paper logs above, scores each on an anytime-valid e-process (q 0.10 over all members), writes public/watch_list.json, flags watchlist_crossed_<key> HIGH when one crosses. Must run AFTER every member log.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/watch_list_scoreboard.py log || echo "watch_list_scoreboard log FAILED (non-fatal)"
# Roll-volume crossover re-measure (2026-12-14, docs/ROLL_WEEK_PROCESS.md; claim roll_volume_crossover_monday_20261214): reads Sierra NQ .dly files, writes
# scratch/roll_volume/latest.json; the rollReady health item warns if a completed roll crossed before the order switch Monday, or if this file goes stale.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/roll/roll_volume_crossover.py "$(grep -E '^SIERRA_DATA_PATH=' .env | cut -d= -f2-)" NQ --json scratch/roll_volume/latest.json > /dev/null || echo "roll_volume_crossover FAILED (non-fatal)"
# The 10:00 push health count (register row 309, user 2026-12-05 'Yes on both'): on each forward event day of the paper log, did the first second after 10:00:00 go the
# opening's way (raw trades written by msm-nightly at 17:15)? -> open_half_hour_push + counts key openHalfHourPush. Reads only decision columns. Non-fatal; a day without a
# trade file is retried the next night.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_push.py log || echo "opening_half_hour_push log FAILED (non-fatal)"
# Row 454 forward test (docs/BOX_BREAK_BOOK_FORWARD_PREREG_20261211.md): Globex box breaks, broken side pulled + breaking-side bubbles. Catches up every
# completed session since 2026-12-11 (ticks from msm-nightly 17:15; replays a missing day's .depth into TapeLens book bars), scores through the
# outcome gate (counts + verdict only) -> scratch/tape_state/box_break_forward/board.json (tracking-tournament side log). Non-fatal; retried next night.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/tape_state/box_break_forward.py log || echo "box_break_forward log FAILED (non-fatal)"
# Row 468 forward test (docs/TUSSLE_BOOK_FORWARD_PREREG_20261211.md): RTH box breakouts where all three print-flow reads agree and the broken side
# was eaten through (PULL_BAL <= 0), B1 0.10/0.10 ADR20 bracket vs the opposite side. From 2026-12-14; counts + verdict only ->
# scratch/tape_state/tussle_book_forward/board.json (tracking-tournament side log). Non-fatal; retried next night.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/tape_state/tussle_book_forward.py log || echo "tussle_book_forward log FAILED (non-fatal)"
# Row 471 paper forward log (docs/TUSSLE_10AM_PAPER_LOG_PREREG_20261212.md): NQ inside-the-tussle entry 10:00-10:59, no news shock in the prior hour ->
# scratch/tape_state/tussle_10am_forward/board.json (tracking-tournament side log, counts + verdict only). Non-fatal; retried next night.
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/tape_state/tussle_10am_forward.py log || echo "tussle_10am_forward log FAILED (non-fatal)"
# Second monitor build so the board and the Leads card show tonight's paper-log count (the first build above ran before the prices refresh).
timed_step daily /usr/bin/node scripts/learning_monitor_build.mjs || echo "learning_monitor_build (2nd) FAILED (non-fatal)"
# Research Lab store (P2): prices / IV / COT / setup fires for the lab-query sidecar, SEALED never written, BLIND outcomes nulled (needs the
# blind registry the catalog step just wrote, and the msm-nightly 17:15 fire_sim outcomes). Then roll yesterday's Lab trials into research_looks.
timed_step daily scratch/.venv/bin/python scripts/lab/build_store.py
timed_step daily /usr/bin/node scripts/lab/rollup_trials.mjs
# Lab trial seeds (design 5.2): append every family that spent the post-sealed window / the pre-sealed explore history to the Lab-only
# groups setups_recent_2026_06_15 / lab_market_explore_pre_sealed (append-only; groups used by registered preregs are never touched).
timed_step daily scratch/.venv/bin/python -I scripts/lab/recent_window_families.py --write
timed_step daily /usr/bin/node scripts/derive_day_types.js

# Day-type-conditioned IB_BEARISH/IB_BULLISH stop/target (2026-08-03,
# OPEN_DECISION ib_bearish_optimal_stop_not_day_type_conditioned) -- run after
# derive_day_types.js so today's day_type classification is available for the
# (setup_type, day_type) population join.
timed_step daily /usr/bin/node scripts/backtest_ib_daytype_stop_target.mjs

# DAY_TYPE_ALPHA (2026-08-05, RESEARCH_CLAIM ib_bullish_blocked_by_stale_daytype_alpha_realn0)
# -- was weekly-only (run_weekly_backtests.sh), while acd.js's IB real-N floor (~line 4839)
# consults it on EVERY poll to decide whether IB_BULLISH/BEARISH can fire at all. A stale
# real_n=0 cell silently nulled every IB_BULLISH candidate for 2+ days with zero trace, only
# found by reasoning backward from an unexplained RTH outage. This is the class fix: a live
# gate must never be staler than what it gates. Small/cheap (~seconds), safe to run daily
# alongside the IB stop/target calibration right above it.
timed_step daily /usr/bin/node scripts/backtest_day_type_alpha.js

# Wider-target-on-fast-resolving-trades mechanism, daily self-throttling recheck (2026-08-17,
# user request, docs/RUNNER_FOLLOWUPS_SPEC_20260817.md Item 0) -- --daily-check runs the full
# closed-loop audit every weekday while real armed N is thin, then self-throttles to a no-op
# (skips only the write/flag, the cheap computation still runs and logs) once N has already
# cleared the MIN_N=20 floor as of the last check, deferring back to the weekly-only cadence
# (run_weekly_backtests.sh, unflagged, always runs in full) -- no manual cron edit needed
# later when N clears the floor.
timed_step daily /usr/bin/node scripts/audit_wider_target_live.mjs --daily-check

# Standing invariant check (2026-07-17) -- previously only ever run manually ("run after
# any change touching acd.js..."), which meant its checks (including [6]'s
# UNCALIBRATED_SHADOW_TYPES staleness re-verification) only caught a real drift whenever
# someone happened to remember to invoke it by hand. Runs in <1s; placed right after
# backtest_setup_status.mjs since that's the exact script whose fresh SETUP_STATUS rows
# check [6] depends on -- a type can newly earn PROMOTE the same day this runs. Non-zero
# exit is expected/non-gating here (same convention as data_sanity_audit.mjs below) --
# read the output, don't treat exit code as build-breaking in this cron.
timed_step daily /usr/bin/node scripts/test_invariants.mjs

# Docs-split enforcement (2026-08-05, per external audit finding: this tool already existed
# but nothing ever ran it, so OPEN_THREADS.md silently grew back to 386KB/97K tokens between
# runs -- the mechanism was real, the cadence wasn't). --apply is safe/idempotent: it only
# moves already-dated sections older than the keep-window into OPEN_THREADS_ARCHIVE.md,
# nothing is deleted, and it no-ops cleanly when there's nothing old enough to move.
timed_step daily /usr/bin/node scripts/archive_open_threads.mjs --apply

# Wider-target MULTIPLIER calibration (2026-08-19, OPEN_DECISION
# wider_target_calib_needs_deepseek_review) -- distinct from audit_wider_target_live.mjs
# above, which just monitors the already-live fixed 1.5x mechanism. This sweeps candidate
# multipliers (1.0x/1.2x/1.5x/1.8x/2x/2.5x -- 1.0x deliberately included, see the script's
# own header comment) against real armed trades to ask what the multiplier SHOULD be,
# per-setup_type/bet_class. Daily, not weekly (user-confirmed 2026-08-19): if the market
# shifts regime, waiting up to 6 days for the next weekly run to reflect new real data is
# too slow -- the N>=20 floor, plateau/rigor checks are what prevent chasing noise, not run
# frequency. PROVISIONAL/descriptive only until DeepSeek's code review lands -- writes a
# RESEARCH_CLAIM, does not wire anything live.
timed_step daily /usr/bin/node scripts/backtest_calibrated_wider_target.mjs

# Cross-direction fast-flip live calibration (2026-09-02, moved here from
# run_weekly_backtests.sh per direct user request: "it should check itself daily if its
# firing too much and affecting real money"). Tests every real paired-direction family for a
# fast/medium/slow cross-direction-overlap flip gradient and writes performance_audit
# signal_type='CROSS_DIRECTION_FLIP_CALIB' per family -- both detectGlobexSetup() and the RTH
# level-fade engine read this live (cached per day) to decide which families' fast flips get
# routed to SHADOW instead of ACTIVE. This directly gates real trade eligibility, so -- same
# reasoning as backtest_calibrated_wider_target.mjs just above -- a week is too long to keep
# enforcing a gate against stale data if real forward trades start disagreeing with it. The
# N>=20 floor and the monotonic-pattern check (not just "fast is negative") are what prevent
# chasing daily noise, not the run cadence.
timed_step daily /usr/bin/node scripts/backtest_cross_direction_fast_flip.mjs

# Same-setup-type "refire gate" calibration (2026-09-03, user-designed rule mirroring the
# already-live sibling-reversal gate's event-based reset -- "blocked until a DIFFERENT setup
# fires", never a timer). Writes signal_type='SAME_TYPE_REFIRE_GATE_CALIB' per (setup_type,
# session). Daily per direct user request: same reasoning as the cross-direction-flip gate right
# above it -- this directly informs live trade-eligibility once wired, and per-type day-clustering
# here is severe enough (many rows at distinctDates=1-2) that it needs to react to new real data
# quickly, not wait a week. First real run (2026-09-03): 0 of 52 (type,session) rows + both pooled
# fallbacks cleared GATE -- every candidate is either THIN_N or fails computeRigor()'s clustered
# check, so nothing fires live from this yet. That's the correct, disciplined outcome of the rigor
# bar working as intended, not a bug -- self-recalibrates nightly as real N and distinct-days grow.
timed_step daily /usr/bin/node scripts/backtest_same_setup_refire_gate.mjs

# Direction-alternation-after-loss gate calibration (2026-09-05, user proposal, a variation of
# the sibling rule framed as "prevent sequential losses"). Daily for the same reason as the
# refire-gate/cross-direction-flip calibrations above: this is a candidate for gating real trade
# eligibility, and the recent-regime effect found so far is large enough (real 2026-08-01+ money)
# to want fresh data fast, not wait a week. Writes/updates RESEARCH_CLAIM
# direction_alternation_after_loss_gate_20260905. First run: recent-regime effect (-$2601.50
# avoided since 2026-08-01) is real and large but full-history reverses it (same account-wide
# edge-decay pattern as everything else tested this week) -- not wired live, see OPEN_DECISION
# direction_alternation_after_loss_gate_pending for the ship/shadow/shelve call.
timed_step daily /usr/bin/node scripts/backtest_direction_alternation_after_loss.mjs

# Self-checking live-execution confirmation for the prior-day-TREND sizeMultiplier gate
# (2026-09-07, OPEN_DECISION prior_day_trend_gate_pending_rth_confirmation_20260906). The gate
# itself was shipped fully statically/functionally verified but never observed firing against a
# real trade during real RTH hours (built and verified outside market hours). No-ops quietly
# until a real fire occurs on a real TREND-preceded day, then auto-resolves the OPEN_DECISION --
# no human or future Claude session needs to remember to check this by hand. Cheap (~1s), safe
# to run daily indefinitely.
timed_step daily /usr/bin/node scripts/verify_prior_day_trend_gate_live.mjs

# Two more self-checking rechecks (2026-09-07, same pattern/shared scaffold as the gate check
# just above -- scripts/lib/selfCheckingClaim.mjs) for findings from the same regime-filter
# session that were real but too thin to trust: no-op quietly until their own explicit
# recheck condition is met, then auto-update the RESEARCH_CLAIM with fresh real numbers.
timed_step daily /usr/bin/node scripts/verify_va_overlap_streak_real_coverage.mjs
timed_step daily /usr/bin/node scripts/verify_wide_ib_turbulent_exit_timing_recheck.mjs

# Same daily self-recalibration discipline, applied to the MAE/MFE quantile path-distribution
# gating finding (RESEARCH_CLAIM mae_mfe_quantile_pathdist_gate_20260924, 2026-09-24 --
# DeepSeek's proposal: predict the forward MAE/MFE distribution and derive stop/target from
# it via a rule, instead of directly fitting a parameter the way OPTIMAL_STOP does). Gates
# the level-pair combinatorial idea. Fade-only, RTH-only, tick-based.
timed_step daily /usr/bin/node scripts/recheck_quantile_model_finding.mjs

# Opening-drive counter-trade gate (LIVE force-SHADOW since 2026-09-25,
# server/services/openingDriveGate.js). Reuses the service's own pure functions; FROZEN
# percentile -- this script reports retrospective drift + the post-freeze prospective sample
# and fires the pre-registered look at >=20 distinct prospective days. It never changes the
# live P. See OPEN_DECISION opening_drive_gate_6week_revisit_20260925.
timed_step daily /usr/bin/node scripts/recheck_opening_drive_gate.mjs

# Rotation-direction gate forward monitor (pre-registered, frozen definitions; docs/ROTATION_GATE_FORWARD_MONITOR_PREREG_20261020.md,
# OPEN_DECISION rotation_gate_forward_first_look_20261020). Nightly run keeps the running AGREE/DISAGREE tally current and catches a
# broken script/data gap within a day; it prints "NO DATA YET" instead of any PASS/FAIL until the pre-registered first-look thresholds
# (>=20 forward dates and >=300 decided rows per side) are met, so checking nightly cannot cause optional stopping. Also runs weekly in
# run_weekly_backtests.sh. Read-only except one RESEARCH_CLAIM upsert; never changes live behavior.
timed_step daily /usr/bin/node scripts/monitor_rotation_gate_forward.mjs

# AMT daily-state passive tracker (scripts/amt_s1/PASSIVE_TRACKER_PREREG.md, frozen 2026-10-28): logs S1/S2/S3 states + outcomes for each completed RTH
# session into amt_daily_state. Idempotent (never rewrites a row), prints state COUNTS and "NO DATA YET" until the pre-registered look thresholds; never prints an
# outcome statistic, so nightly runs cannot cause optional stopping. Research only; nothing reads it live. OPEN_DECISION amt_s2_s3_forward_look_due.
timed_step daily ./venv/bin/python3 scripts/amt_s1/amt_daily_state.py

# Delta-flip tags for the live tell fires (scripts/amt_vbars/PREREG_FLIP_DISAGREE_FORWARD.md, frozen 2026-11-01): writes amt_tell_flip_tags (the approximate DDY flip vote at each live V1 tell fire,
# AGREE / DISAGREE / NONE) for today and the two previous weekdays, only from the forward start 2026-11-02. Outcome-blind (never reads net_dollars), idempotent, read-only against live data,
# a failed day is retried the next night and never fails this job. Scored by scripts/report_flip_disagree_forward.mjs at 100/200/300 DISAGREE fires. Decision amt_tell_flip_disagree_forward_test_20261101.
timed_step daily /bin/bash scripts/amt_tell_live/tag_flips_nightly.sh
timed_step daily /bin/bash scripts/amt_context/forecast_tag_nightly.sh   # 2026-11-02: outcome-blind busy-or-quiet forecast tags (docs/FORECAST_SERVICE_20261102.md)

# Regime gauge calibration (2026-11-02, docs/REGIME_GAUGE_20261102.md): fills the realized RTH range into regime_outlook for completed dates; prints COUNTS until 30 realized outlooks exist, then the mean realized range by bucket as a monitor. Never changes the model; always exits 0.
timed_step daily ./venv/bin/python3 scripts/regime/regime_calibration.py

# Nightly live attestation (docs/G0_GAP_AUDIT_20261101.md items 6 and 7): rebuilds today's tell trades from the tick file and compares EVERY one with what the live sidecar logged (decision hash, exit, P&L, stored bars hash),
# checks that every real ENTRY fill of today has a matching exit fill and nothing is left open after the close, and measures the model-vs-broker P&L gap. Writes live_attestations; a DIVERGENCE or ERROR also logs a line to
# scratch/server_errors.jsonl. Read-only against live data, checks today and the previous weekday (catch-up), mutation-tested 2026-11-01, never fails this job. Feeds the Stage 2 review (docs/AMT_TELL_STAGE2_REVIEW_RULE_20261101.md).
timed_step daily ./venv/bin/python3 scripts/attest_live_day.py --days 1
# Edge machine layer B (docs/EDGE_MACHINE_DESIGN_20261217.md section 4; 2026-12-17 user 'Ok letsbuild the plan'): per Sim1 roster seat over the last 10 sessions, fires / orders / fills,
# WHY each fire stayed on paper (design / fixed cap / plumbing / unknown), order contract vs the contract the signal was priced on, fill farther than the own stop, lag and gap
# against the seat's own history. Reads NO result. Writes reports/edge_machine/plumbing_<date>.{txt,json} + live_attestations 'edge_machine_plumbing' (the heartbeat). Never fails this job.
timed_step daily node scripts/edge_machine/plumbing_watch_nightly.mjs || echo "edge machine plumbing watch FAILED (non-fatal)"
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_machine/range_outlook_monthly.py run || echo "edge machine range outlook FAILED (non-fatal)"   # 2c: after the panel + CBOE IV refresh above, before the weekly page reads it
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_machine/book_alarm.py || echo "edge machine book alarm FAILED (non-fatal)"   # build item 4: layer C REPORT-ONLY word (row 687 replay: cuts nothing)
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_machine/scoreboard.py || echo "edge machine scoreboard FAILED (non-fatal)"   # plan 1b: WORDS ONLY (all live seats blind)
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/edge_machine/seat_alarm.py || echo "edge machine seat alarm FAILED (non-fatal)"   # build item 6: layer D REPORT-ONLY harm words
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/mining/selftest.py run --if-stale 28 || echo "miner monthly self-test RED or FAILED (non-fatal; the conveyor reads the file and stops moves)"   # protocol section 7
timed_step daily node scripts/mining/conveyor.mjs || echo "miner conveyor FAILED (non-fatal)"   # build item 2b: park at limit, slots, queue, heartbeat (outcome-blind)
# Edge machine build item 2: the weekly page (Fridays only; heartbeat of every edge-machine check, seat health, pipeline, pending decisions). reports/edge_machine/weekly_<date>.txt + live_attestations 'edge_machine_weekly'. Non-fatal.
timed_step daily node scripts/edge_machine/weekly_page.mjs || echo "edge machine weekly page FAILED (non-fatal)"

# Nightly per-second order-book summary, FORWARD-ONLY from 2026-11-04 (docs/DEPTH_LOGGING_FORWARD_20261104.md, user 2026-11-04 'Yes to both'): keeps the RTH per-second book summary of each completed session; outcome-blind, idempotent, never fails this job.
timed_step daily /bin/bash scripts/depth_persec_nightly.sh
# Row 670 forward PAPER log (docs/BOOK_THICKNESS_NEXT_HOUR_RANGE_EXPLORE_20261217.md): frozen thin-book hour-range model vs frozen base on each new session; needs tonight's
# per-second depth extract (line above) and refresh_prices.sh. Blind counts -> public/forward_shadow_counts.json key bookThicknessRangePaper; read at 60 sessions or 2027-06-30. Non-fatal.
timed_step daily scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/book_thickness_range_forward.py log || echo "book_thickness_range_forward log FAILED (non-fatal)"
# Row 673 forward check (docs/STACK_ADD_THIN_BOOK_FORWARD_PREREG_20261217.md): count of live stacked adds (no P&L) -> forward_shadow_counts key stackAddThinBookPaper; read at 60. Non-fatal.
timed_step daily scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/stack_add_thin_book_forward.py count || echo "stack_add_thin_book_forward count FAILED (non-fatal)"
# Stage 2 end rule (docs/TELL_STAGE2_END_RULE_20261104.md): counts the live linked tell trades and dates against the shared floors; at BOTH floors applies the written rule ONCE and flags a HIGH decision. Changes nothing itself.
timed_step daily /usr/bin/node scripts/tell_stage2_floor_check.mjs

# Stat book (register row 475, docs/STATBOOK_PREREG_20261212.md, user 2026-12-12 'Yea build it'): after refresh_prices.sh (line ~172) has rebuilt the
# full-history roll, rebuild the front-month minute caches, re-score the descriptive book on all data through today (one FORWARD look, tests = 0: it
# decides nothing), publish public/statbook.json + learning_monitor.json statBook, and refresh the pre-session readings (statBookToday). Research display only.
# Then the DAY OUTLOOK (row 476): rebuild its history table and grade the day's frozen outlooks in statbook_outlook (FORWARD look, tests=0).
timed_step daily /bin/bash -c 'scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/statbook/build_minutes.py && scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/statbook/stats.py nightly && scratch/.venv/bin/python -I -W ignore scripts/statbook/outlook.py nightly && scratch/.venv/bin/python -I -W ignore scripts/statbook/today.py'
timed_step daily scripts/msm/guard.sh 1500 scratch/.venv/bin/python -I -W ignore scripts/statbook/oob_tight_stop_forward.py log || echo "oob_tight_stop_forward log FAILED (non-fatal)"   # row 684 V3 paper log: after build_minutes (reads min_NQ.parquet)
# Expiry-week package forward PAPER log (register row 485, docs/EXPIRY_WEEK_PACKAGE_FORWARD_PREREG_20261213.md, frozen 2026-12-13 before the first session):
# rebuilds scratch/calendar_vault/forward/expiry_week_log.csv + summary from the minute caches just rebuilt above; FORWARD look (tests=0) only when outcomes
# are added; no p-value before the formal read (24 expiry weeks). Places no order. Separate step so a failure here never marks the stat book step failed.
timed_step daily scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/mining/expiry_week_forward.py nightly || echo "expiry_week_forward nightly FAILED (non-fatal)"

echo "=== Daily calibration complete: $(date) ==="
