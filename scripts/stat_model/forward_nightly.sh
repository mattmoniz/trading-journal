#!/bin/bash
# Statistical Edge Model v2/v3 + T5A + HTF Direction (row 238) FORWARD SHADOW & Setup Fire Tagger, nightly (prereg docs/STAT_MODEL_V2_GLOBEX_WIDE_PREREG_20261130.md Revision 1 MF6,
# docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md 7 F, docs/SETUP_FIRES_V3_T5A_TAG_PREREG_20261201.md, docs/STAT_MODEL_HTF_DIRECTION_PREREG_20261201.md). NO ORDERS, research only.
# Runs after the RTH close (weekdays 17:05 ET after the 17:00 session end, before msm-nightly at 17:15): refresh the 1-minute bars of every contract Sierra is still writing
# (snapshot copies, never the live files in place), causal rolls, events, v2/v3 bar & htf features, the stat-model tick store for the last calendar days,
# score the completed Globex sessions (forward_shadow.py) and republish the Models > History card, run v3 all-hours forward shadow (step 6),
# run T5A move-size forecast + watch-only setup fire tagging (step 7), score v3 gated by T5A (step 8, row 239), run the HTF bigger-picture lean
# forward shadow (step 9, row 238), then republish the card (step 10). On Dec 14 the forward models are retrained first.
set -u -o pipefail
cd /home/mmoniz/trading-journal
PY="nice -n 10 scratch/.venv/bin/python"
SM=scratch/stat_model
LOG=$SM/forward/nightly.log
mkdir -p $SM/forward $SM/snap
exec >> "$LOG" 2>&1
echo "=== $(date '+%F %T %Z') stat-model forward nightly"
D=/mnt/c/SierraChart-DTC/Data
# 0. daily VIX family (prior closes) and the weekly CFTC TFF report, refreshed BEFORE features. CBOE has NOT published today's row at 16:20, so
#    features_bars.f_vix_daily gives a trade date past the file's last row that file's last close (Opus final review MF-B); COT reports newer than the
#    saved zip come from the CFTC public reporting API after a parity check (MF-C). forward_shadow prints DATA WARNING lines for stale inputs.
timeout 600 $PY scripts/ingest_cboe_iv.py --db | tail -1 || echo "cboe iv ingest FAILED"
timeout 600 $PY scripts/stat_model/fetch_cot.py | tail -3 || echo "cot fetch FAILED"
# 1. contracts Sierra wrote in the last 6 hours (the live ones) (front + next of NQ / ES / ZN, VX months): snapshot, then ingest (ingest skips files < 120 s old)
for f in $(find "$D" -maxdepth 1 -mmin -360 \( -name 'NQ[HMUZ][0-9][0-9].scid' -o -name 'ES[HMUZ][0-9][0-9].scid' -o -name 'ZN[HMUZ][0-9][0-9].scid' -o -name 'VX[FGHJKMNQUVXZ][0-9][0-9]_FUT_CFE.scid' \)); do
  b=$(basename "$f"); cp "$f" "$SM/snap/$b" && touch -d '10 minutes ago' "$SM/snap/$b"
  timeout 900 $PY -I scripts/stat_model/ingest_scid.py "$SM/snap/$b" | cut -c1-200 || echo "ingest $b FAILED"
done
# 2. rolls, events, v2 bar features + NQ v3 bar/htf features (full rebuild: deterministic, causal)
timeout 900 $PY -I scripts/stat_model/roll.py --root NQ --root ES --root ZN | cut -c1-200 || { echo "roll FAILED"; exit 1; }
timeout 900 $PY scripts/stat_model/events.py --root NQ || { echo "events FAILED"; exit 1; }
timeout 1800 $PY scripts/stat_model/features_bars.py --root NQ > /dev/null || { echo "features_bars FAILED"; exit 1; }
timeout 600 $PY scripts/stat_model/features_v3_fix.py --root NQ | tail -1 || echo "v3 features_v3_fix NQ FAILED"
timeout 600 $PY scripts/stat_model/halt_calendar.py --write --root NQ | head -1 || echo "v3 halt calendar NQ FAILED"
timeout 1800 $PY scripts/stat_model/features_htf.py --root NQ | head -1 | cut -c1-200 || echo "v3 features_htf NQ FAILED"
# 3. stat-model NQ tick store: rewrite the last 3 calendar days (evening ticks complete the previous day's file) and add any new ones
FROM=$(date -d '3 days ago' +%F); TO=$(date +%F)
timeout 1800 $PY scripts/msm/tick_store.py --sym NQ --contracts roll --from "$FROM" --to "$TO" --workers 3 --overwrite | tail -2
# 4. Dec 14: retrain the forward model for the new window (walk-forward rule)
W=$($PY -c "import sys; sys.path.insert(0,'scripts/stat_model'); import forward_shadow as F, pandas as pd; print(F.window_for(pd.Timestamp.now(tz='America/New_York').tz_localize(None)))" 2>/dev/null)
[ -n "$W" ] || { echo "window lookup FAILED: model steps skipped"; W=none; }
# Opus final review (2026-12-02): a v2 retrain failure skips v2 scoring only; it no longer exits and silently skips steps 6-10 every night.
V2OK=1
[ -f "$SM/forward/model_${W}_long.txt" ] || timeout 3600 $PY scripts/stat_model/forward_model.py || { echo "forward_model FAILED: v2 scoring skipped tonight"; V2OK=0; }
# 5. score completed sessions, then the card
[ "$V2OK" = 1 ] && timeout 1800 $PY scripts/stat_model/forward_shadow.py | grep -E "DATA WARNING|EID DRIFT|events, fired|^\{" | cut -c1-600 || echo "forward_shadow FAILED"
timeout 600 $PY scripts/stat_model/results_page.py --publish | tail -1 || echo "card publish FAILED"
# 6. v3 ALL-HOURS forward shadow, NQ + ES (docs/STAT_MODEL_V3_ALL_HOURS_PREREG_20261201.md 7 F; NO ORDERS). Failures here never stop v2 above.
#    ES inputs (events, v2 bar features, tick store), the halt calendar and the higher-timeframe inputs for both roots, then the saved window model
#    (retrained on Dec 14, forward_model_v3.py) and the scorer, which only scores sessions completed before today (all-hours sessions end at 17:00).
if ls $SM/v3/forward/model_NQ_*_long.txt >/dev/null 2>&1; then
  timeout 900 $PY scripts/stat_model/events.py --root ES || echo "v3 events ES FAILED"
  timeout 1800 $PY scripts/stat_model/features_bars.py --root ES > /dev/null || echo "v3 features_bars ES FAILED"
  timeout 600 $PY scripts/stat_model/features_v3_fix.py --root ES | tail -1 || echo "v3 features_v3_fix ES FAILED"
  timeout 1800 $PY scripts/msm/tick_store.py --sym ES --contracts roll --from "$FROM" --to "$TO" --workers 3 --overwrite | tail -1
  timeout 600 $PY scripts/stat_model/halt_calendar.py --write --root ES | head -1 || echo "v3 halt calendar ES FAILED"
  timeout 1800 $PY scripts/stat_model/features_htf.py --root ES | head -1 | cut -c1-200 || echo "v3 features_htf ES FAILED"
  for R in NQ ES; do
    [ -f "$SM/v3/forward/model_${R}_${W}_long.txt" ] || timeout 3600 $PY scripts/stat_model/forward_model_v3.py --root $R || echo "v3 forward_model $R FAILED"
  done
  timeout 3600 $PY scripts/stat_model/forward_shadow_v3.py | grep -E "DATA WARNING|^\{" | cut -c1-400 || echo "v3 forward_shadow FAILED"
fi
# 7. T5A Move-Size Forecast (NQ + ES) + watch-only setup fire tagger (docs/SETUP_FIRES_V3_T5A_TAG_PREREG_20261201.md; NO ORDERS).
if [ -f "$SM/v3/t5a_size_ES.json" ]; then
  for R in NQ ES; do
    [ -f "$SM/v3/forward/model_t5a_${R}_${W}.txt" ] || timeout 3600 $PY scripts/stat_model/forward_model_t5a.py --root $R || echo "t5a forward_model $R FAILED"
    [ -f "$SM/v3/forward/model_t5a_${R}_${W}.txt" ] && timeout 3600 $PY scripts/stat_model/forward_size_t5a.py --root $R | grep -E "DATA WARNING|^\{" | cut -c1-400 || echo "t5a forward_size $R FAILED"
  done
  timeout 600 $PY scripts/stat_model/tag_setup_fires.py | grep -E "^\{" | cut -c1-400 || echo "t5a tag_setup_fires FAILED"
fi
# 8. v3 gated by T5A Move-Size Forecast, NQ + ES (docs/STAT_MODEL_V3_SIZE_GATE_FORWARD_PREREG_20261201.md section 9; register row 239; NO ORDERS).
if [ -f "$SM/v3/forward/NQ_forward_labels.parquet" ] && [ -f "$SM/v3/forward/NQ_t5a_forecast.parquet" ]; then
  timeout 1800 $PY scripts/stat_model/forward_size_gate_v3.py | grep -E "^\{" | cut -c1-400 || echo "v3 forward_size_gate FAILED"
fi
# 9. Row 238 Bigger-Picture Lean (HTF direction) forward shadow, NQ + ES (docs/STAT_MODEL_HTF_DIRECTION_PREREG_20261201.md; NO ORDERS).
if [ -f "$SM/htf_dir/feature_list_frozen.json" ]; then
  for R in NQ ES; do
    [ -f "$SM/htf_dir/forward/model_${R}_${W}.txt" ] || timeout 3600 $PY scripts/stat_model/htf_forward_model.py --root $R || echo "htf forward_model $R FAILED"
    [ -f "$SM/htf_dir/forward/model_${R}_${W}.txt" ] && timeout 3600 $PY scripts/stat_model/htf_forward.py --root $R | grep -E "DATA WARNING|^\{" | cut -c1-400 || echo "htf forward $R FAILED"
  done
fi
# 9a. Research Lab hub: latest daily-lean reading per root (predictions only, never outcomes) -> public/lab_today.json (docs/RESEARCH_LAB_DESIGN_20261204.md).
timeout 300 $PY scripts/lab/today_readings.py | cut -c1-300 || echo "lab today readings FAILED"
# 9b. Row 251 order-flow timing rules forward SHADOW scorer (docs/ORDERFLOW_TIMING_SHADOW_FORWARD_PREREG_20261202.md; NO ORDERS;
#     counts-only summary scratch/edge_factory/forward/orderflow_forward_summary.json; P&L blind until the 2027-06-03 read).
if [ -f "scripts/edge_factory/orderflow_timing_forward.py" ]; then
  timeout 1800 $PY -W ignore scripts/edge_factory/orderflow_timing_forward.py | grep -E "through_date|fires_total" | cut -c1-400 || echo "orderflow_timing_forward FAILED"
fi
# 9c. Row 252 NASDAQ breadth leads forward (docs/BREADTH_LEADS_FORWARD_PREREG_20261202.md; NO ORDERS; counts only until the read):
#     VX cache from the 11-19 builder (parity-proven), T1 / T2 runner (11-19 code), T3 counts (T5A forward log + advance-decline).
if [ -f "scripts/breadth_forward/breadth_forward.mjs" ]; then
  timeout 900 $PY scripts/breadth_forward/build_vx_1m_forward.py | cut -c1-160 || echo "breadth vx cache FAILED"
  timeout 1800 node --max-old-space-size=4096 scripts/breadth_forward/breadth_forward.mjs 2>&1 | tail -2 | cut -c1-300 || echo "breadth_forward FAILED"
  timeout 900 $PY -W ignore scripts/stat_model/next_tests/breadth_t3_forward.py | cut -c1-300 || echo "breadth_t3_forward FAILED"
fi
# 9d. Row 258 / mining C5 forward SKIP arm (docs/SIZE_SKIP_FORWARD_PREREG_20261203.md; NO ORDERS): paper B0 book skipping fires whose
#     fresh same-hour T5A forecast is top-tercile vs 20 day-matched random-skip twins; counts + verdict only (e-path hidden).
#     Needs step 7's NQ_t5a_forecast.parquet. Exit status kept (no pipe before ||).
if false && [ -f "scripts/stat_model/c5_skip_forward.py" ]; then   # C5 PARKED 2026-12-03 (user): off; re-enable only if unparked
  c5out=$(timeout 3600 $PY -W ignore scripts/stat_model/c5_skip_forward.py 2>&1) || echo "c5_skip_forward FAILED: $(echo "$c5out" | tail -1 | cut -c1-200)"
  echo "$c5out" | tail -1 | cut -c1-400
fi
# 10. republish the card so steps 6-9 counts show tonight (results_page reads their summaries)
timeout 600 $PY scripts/stat_model/results_page.py --publish | tail -1 || echo "card republish FAILED"
echo "=== done $(date '+%T')"
