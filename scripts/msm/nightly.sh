#!/usr/bin/env bash
# Nightly market-state model update (docs/MSM_HEAD1_LEARNING_POLICY_V1_20261117.md item 1). v2 after Hydrogen High's NO-GO review (scratch/hydrogen_msm_nightly_review_20261117.md).
# Run ONCE per evening after 17:05 ET (the 16:00 close and the 17:00 Globex halt have passed). Steps, each under the memory guard with <= 2 workers (WSL ~7 GB):
#   contract map for every new weekday from the DB's own front-month bars -> tick store NQ + ES for EVERY calendar day since the last successful run, re-extracting with
#   --overwrite (a file written before its 18:00-23:59 evening existed is refreshed; the evening belongs to the next session) -> validation -> minute layers -> events,
#   inputs (tag _live) -> labels of completed sessions -> learning policy -> TOMORROW's live state (scratch/msm/policy/live_state_<pop>.json).
# Safety: flock (no overlapping runs); every script writes atomically; scratch/msm/nightly/last_done is advanced ONLY after every step succeeded, so a failed or missed
# night is redone in full next time. Holidays: no DB bars -> no contract entry -> the tick store skips that day; the next NYSE session is computed from the exchange calendar.
# Known cost (Hydrogen item 5, accepted for now): validation, minute layers and the step-2 inputs are rebuilt for all eras (about 30-40 minutes at 2 workers).
set -euo pipefail
cd /home/mmoniz/trading-journal
# systemd / cron start with a bare PATH: node lives under nvm (newest installed version wins)
for _nb in "$HOME"/.nvm/versions/node/*/bin; do NODEBIN="$_nb"; done; export PATH="${NODEBIN:+$NODEBIN:}$PATH"
mkdir -p scratch/msm/nightly
exec 9> scratch/msm/nightly/.lock
flock -n 9 || { echo "msm nightly: another run holds the lock; exiting"; exit 0; }
D=$(TZ=America/New_York date +%F); H=$(TZ=America/New_York date +%H%M)
exec >> "scratch/msm/nightly/$D.log" 2>&1
echo "=== msm nightly $D $(TZ=America/New_York date +%T) ==="
if [ "$H" -lt 1705 ]; then echo "before 17:05 ET: today's session is not complete; exiting"; exit 0; fi
LAST=$(cat scratch/msm/nightly/last_done 2>/dev/null || echo 2026-11-16)
G="scripts/msm/guard.sh 1200 scratch/.venv/bin/python -W ignore"
# every calendar day from LAST itself (its 18:00-23:59 evening was written after the last run) through today
DAYS=$(scratch/.venv/bin/python - "$LAST" "$D" <<'PY'
import sys, datetime
a, b = (datetime.date.fromisoformat(x) for x in sys.argv[1:3]); out = []
while a <= b: out.append(a.isoformat()); a += datetime.timedelta(days=1)
print(' '.join(out))
PY
)
echo "calendar days to (re)extract: $DAYS"
scratch/.venv/bin/python - $DAYS <<'PY'
# Contract map for every weekday in the range from the DATABASE's own front-month bars (price_bars_primary records the contract of each stored minute); never a copy of a previous day.
import json, sys, datetime
sys.path.insert(0, 'scripts'); from ml_meta_labeling.db import get_connection
p = 'scratch/contract_by_date_20261020.json'; c = json.load(open(p)); cur = get_connection().cursor(); changed = False
for d in sys.argv[1:]:
    if datetime.date.fromisoformat(d).weekday() >= 5: continue
    cur.execute("SELECT contract, count(*) FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= %s::date + time '09:30' AND ts < %s::date + time '16:00' GROUP BY 1 ORDER BY 2 DESC LIMIT 1", (d, d))
    r = cur.fetchone()
    if r is None: print('contract map: no DB RTH bars for', d, '(holiday or feed gap): not added'); continue
    if c.get(d) != r[0]:
        prev = [c[k] for k in sorted(c) if k < d][-1:]; c[d] = r[0]; changed = True
        print('contract map:', d, '->', r[0], ('ROLL from ' + prev[0]) if prev and prev[0] != r[0] else '')
if changed:
    import os; json.dump(c, open(p + '.tmp', 'w')); os.replace(p + '.tmp', p)
PY
$G scripts/msm/tick_store.py --dates $DAYS --workers 2 --overwrite
$G scripts/msm/tick_store.py --sym ES --dates $DAYS --workers 2 --overwrite
$G scripts/ingest_cboe_iv.py --db || echo 'cboe iv ingest FAILED (non-fatal)'   # 2026-11-22 spec v3 section 6: CBOE daily IV closes -> iv_daily_history (prior-session closes only are used)
$G scripts/vx_flow/vx_book_features.py || echo 'vx book features FAILED (non-fatal)'   # 2026-11-25 door 5B: outcome-blind per-minute VIX book features (scratch/vx_book/), new depth files only
node scripts/build_nq_roll_stitches.mjs      # keep the stitch / bad-bar list current (the Dec 2026 roll) before the exclusions read it (Hydrogen)
$G scripts/msm/validate_ticks.py --workers 2
$G scripts/msm/build_minutes.py --workers 2
$G scripts/msm/build_minutes.py --sym ES --to "$D" --workers 2
export MSM_ERA_TO="$D" MSM_TAG=_live
$G scripts/msm/events.py
$G scripts/msm/features.py
$G scripts/msm/features2.py --workers 2
$G scripts/msm/update_labels.py
$G scripts/msm/policy_state.py --to "$D"
# Grind-up SHADOW detector audit (2026-11-30, docs/GRIND_UP_SHADOW_SETUP_DESIGN_20261130.md; design review): each new session's LIVE decisions (grind_live_events)
# must equal a replay of that session on the stored ticks with the same code. Writes grind_live_days.audit_ok and scratch/grind_up/audit_latest.json (detectorHealth WARN
# on a mismatch). Non-fatal: never blocks the nightly or last_done.
for dd in $DAYS; do
  [ "$(date -d "$dd" +%u)" -ge 6 ] && continue
  [[ "$dd" < 2026-11-30 ]] && continue
  $G scripts/grind_up/grind_live.py --audit "$dd" || echo "grind audit: $dd MISMATCH or FAILED (non-fatal; see grind_live_days.audit_ok)"
done
# Tell + trade-flow call FORWARD log (2026-11-30, user "1 and 2 yes do both"; docs/TRADE_FLOW_CUE_FORWARD_PREREG_20261130.md): the pause window is built once through
# today, then every new weekday since the last run is logged into tell_flow_calls (watch-only, counts only until the frozen reads). Non-fatal.
$G scripts/trade_flow_cue/forward_log.py --day "$D" --build-pauses || echo "tell flow log: $D FAILED (non-fatal)"
for dd in $DAYS; do
  [ "$(date -d "$dd" +%u)" -ge 6 ] && continue
  [[ "$dd" < 2026-12-01 || "$dd" == "$D" ]] && continue
  $G scripts/trade_flow_cue/forward_log.py --day "$dd" || echo "tell flow log: $dd FAILED (non-fatal)"
done
# 60-minute model WATCH-ONLY log (2026-11-18; user 2026-11-17 "Yes log", "Fires are fine"; docs/MSM_H60_SCALEFREE_GATEA_RESULT_20261117.md Option 5):
# score each new weekday session with the frozen scale-free model, then write BLIND counts + recent fires (no outcome, no P&L, never --label, never orders).
# Non-fatal: a failure here is logged and never blocks the nightly or last_done.
for dd in $DAYS; do
  [ "$(date -d "$dd" +%u)" -ge 6 ] && continue
  [[ "$dd" < 2026-11-18 ]] && continue
  $G scripts/msm/forward_h60.py --model sf --day "$dd" || echo "h60 watch: --day $dd FAILED (non-fatal)"
done
$G scripts/msm/forward_h60.py --model sf --count || echo "h60 watch: --count FAILED (non-fatal)"
# Head 2 forward shadow (2026-11-25, J104; docs/MSM_HEAD2_FORWARD_SHADOW_PREREG_20261125.md): build features -> join prior-night outcomes -> weekly expanding refit -> score -> blind counts (no orders).
$G scripts/msm/head2_forward.py --nightly || echo "head2_forward: FAILED (non-fatal)"
# Every-fire simulation + shrinkage leaderboard (2026-11-18, user "Yes. Build it."; telemetry only). Incremental: only ended sessions after the watermark. Non-fatal.
node scripts/fire_sim/extract_fires.mjs --from 2026-06-15 --to "$D" --out scratch/fire_sim/fires.parquet > /dev/null || echo "fire_sim: extract FAILED (non-fatal)"
$G scripts/fire_sim/bar_duration_features.py --nightly || echo "fire_sim: bar_duration_features FAILED (non-fatal)"   # 2026-11-26 (J107): incremental causal 500V bar-duration + P99 large-trade features per fire
$G scripts/amt_tell_live/bar_speed_shadow_tag.py --nightly || echo "tell_bar_speed: FAILED (non-fatal)"   # 2026-11-26 user go: log-only tell bar-speed skip tags (prereg docs/TELL_BAR_SPEED_SKIP_FORWARD_PREREG_20261126.md)
node scripts/fire_sim/live_lag.mjs > /dev/null || echo "fire_sim: live_lag FAILED (non-fatal)"
$G scripts/fire_sim/simulate_fires.py || echo "fire_sim: simulate FAILED (non-fatal)"
node scripts/fire_sim/load_to_db.mjs || echo "fire_sim: load FAILED (non-fatal)"
node scripts/fire_sim/live_gap.mjs || echo "fire_sim: live_gap FAILED (non-fatal)"
$G scripts/fire_sim/onoff_shadow_journal.py || echo "fire_sim: onoff shadow journal FAILED (non-fatal)"   # 2026-11-24: forward SHADOW record of the day-level come-and-go switch + level lock (docs/ONOFF_SHADOW_JOURNAL_PREREG_20261125.md); no orders
$G scripts/fire_sim/engine_b_ml.py --shadow-next || echo "fire_sim: engine B-ML shadow calls FAILED (non-fatal)"   # 2026-11-25: Engine B-ML day-level model shadow calls (logistic + GBM), docs/ENGINE_B_ML_PREREG_20261125.md; no orders
$G scripts/fire_sim/signal_skip_ml.py --shadow-latest || echo "fire_sim: phase 2 signal-skip shadow tags FAILED (non-fatal)"   # 2026-11-25: phase 2 per-signal skip model shadow tags (docs/SIGNAL_SKIP_ML_PREREG_20261125.md); no orders
$G scripts/fire_sim/signal_skip_ml_v2.py --shadow-latest || echo "fire_sim: phase 2 signal-skip v2 shadow tags FAILED (non-fatal)"   # 2026-11-26: J114 phase 2 v2 per-signal skip shadow tags on _v2 VIX inputs (docs/PHASE2_SKIP_V2_PREREG_20261126.md); no orders
$G scripts/fire_sim/setup_priority_conflicts.py --window-end "$D" --dims-only > /dev/null || echo "fire_sim: mechanics dims FAILED (non-fatal)"   # 2026-11-27: per-fire causal participation / velocity / speed buckets for the C2 tournament challenger (docs/MECHANICS_LEADS_TOURNAMENT_PREREG_20261127.md); features only
$G scripts/fire_sim/unified_account.py || echo "fire_sim: unified paper account FAILED (non-fatal)"   # 2026-11-25: one paper account, every fire, day switch + off-for-the-day stacked (user: see the models together on one chart)
$G scripts/fire_sim/tournament.py || echo "fire_sim: shadow tournament FAILED (non-fatal)"   # 2026-11-25: shadow-only 5-book self-improvement tournament (docs/SHADOW_TOURNAMENT_PREREG_20261125.md); no orders
$G scripts/fire_sim/leaderboard.py || echo "fire_sim: leaderboard FAILED (non-fatal)"
$G scripts/fire_sim/model_r_shadow.py || echo "fire_sim: model_r_shadow FAILED (non-fatal)"
timeout 300 $G scripts/fire_sim/model_r_forecast_sizing.py --mode forward || echo "fire_sim: model_r_forecast_sizing FAILED (non-fatal)"
timeout 3600 $G scripts/fire_sim/model_r_forecast_sizing.py --mode cap-check || echo "fire_sim: model_r_forecast_sizing cap-check FAILED (non-fatal)"
$G scripts/fire_sim/cum_pnl.py || echo "fire_sim: cum_pnl FAILED (non-fatal)"
$G scripts/vol_clock_live/publish_denoms.py || echo "vol_clock_live: publish_denoms FAILED (non-fatal)"   # 2026-11-26 J117: nightly D(u,d) for next session (log-only watcher, no orders)
scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/fire_sim/forward_variants.py || echo "fire_sim: forward_variants FAILED (non-fatal)"
timeout 300 scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/noise_band_hold_forward.py || echo "noise_band_hold_forward FAILED (non-fatal)"
$G scripts/fire_sim/ovn_lock_forward.py || echo "fire_sim: ovn_lock_forward FAILED (non-fatal)"
$G scripts/fire_sim/regime_forward.py || echo "fire_sim: regime_forward FAILED (non-fatal)"
echo "$D" > scratch/msm/nightly/last_done.tmp && mv scratch/msm/nightly/last_done.tmp scratch/msm/nightly/last_done
echo "=== done $(TZ=America/New_York date +%T) ==="
