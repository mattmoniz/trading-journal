#!/bin/bash
# After-close BY-HAND loader for the other markets (RTY, 6E, ZN, GC, CL) + day_cards.py nightly.
# Idempotent. Never edits live Sierra files in place; snapshots first.
# Leaves scratch/stat_model/stitched_1m_{NQ,ES}.parquet untouched.
set -euo pipefail
cd /home/mmoniz/trading-journal

D=/mnt/c/SierraChart-DTC/Data
SM=scratch/stat_model
PY="scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore"
mkdir -p "$SM/snap" "$SM/bars_1m"

echo "=== $(date '+%F %T %Z') load_other_markets ==="

# 1. Snapshot + ingest_scid every RTY / 6E / ZN / GC / CL .scid modified in the last 72h
echo "--- 1. Snapshot + ingest_scid (last 72h: RTY, 6E, ZN, GC, CL) ---"
mapfile -t candidates < <(find "$D" -maxdepth 1 -mmin -4320 \( \
    -name 'RTY[HMUZ][0-9][0-9].scid' \
    -o -name '6E[HMUZ][0-9][0-9].scid' \
    -o -name 'ZN[HMUZ][0-9][0-9].scid' \
    -o -name 'GC[FGHJKMNQUVXZ][0-9][0-9].scid' \
    -o -name 'CL[FGHJKMNQUVXZ][0-9][0-9].scid' \
  \) | sort)

ingested=0
if [ "${#candidates[@]}" -gt 0 ]; then
  mapfile -t changed < <(scratch/.venv/bin/python -I -W ignore -c "
import json, os, sys
sm = sys.argv[1]
for p in sys.argv[2:]:
    c = os.path.basename(p).rsplit('.', 1)[0]
    mp = os.path.join(sm, 'bars_1m', f'{c}.meta.json')
    st = os.stat(p)
    if os.path.exists(mp):
        try:
            m = json.load(open(mp))
            if m.get('src_size') == st.st_size and (m.get('src_mtime') == int(st.st_mtime) or m.get('status') == 'EMPTY'):
                continue
        except Exception:
            pass
    print(p)
" "$SM" "${candidates[@]}")

  for f in "${changed[@]}"; do
    b=$(basename "$f")
    cp -p "$f" "$SM/snap/$b"
    now_s=$(date +%s)
    src_mtime=$(stat -c %Y "$f")
    if [ $((now_s - src_mtime)) -lt 120 ]; then
      touch -d '10 minutes ago' "$SM/snap/$b"
    fi
    timeout 900 $PY scripts/stat_model/ingest_scid.py "$SM/snap/$b" | cut -c1-200
    ingested=$((ingested + 1))
  done
fi
echo "candidates_72h=${#candidates[@]} ingested=$ingested skipped_unchanged=$((${#candidates[@]} - ingested))"

# 2. Causal rolls in scratch/stat_model/ (RTY, 6E, ZN; GC, CL with --skip-thin-prior)
echo "--- 2. roll.py (RTY, 6E, ZN; GC, CL --skip-thin-prior) ---"
timeout 900 $PY scripts/stat_model/roll.py --root RTY --root 6E --root ZN | cut -c1-200
timeout 900 $PY scripts/stat_model/roll.py --root GC --root CL --skip-thin-prior | cut -c1-200

# 3. Refresh scratch/quant/roll/stitched_1m_<ROOT>.parquet for NQ, ES, RTY, ZN, 6E
echo "--- 3. roll_full.py --keep-stitched (NQ, ES, RTY, ZN, 6E) ---"
timeout 1800 $PY scripts/quant/roll_full.py --keep-stitched | cut -c1-200

# 4. Per-root status: last bar time, last trade_date, and STALE warning if newest Sierra file > 24h
echo "--- 4. Per-root status ---"
$PY -c "
import datetime as dt, glob, os, time
import pandas as pd, pyarrow.parquet as pq

D = '/mnt/c/SierraChart-DTC/Data'
ROOTS = [
    ('RTY', 'scratch/quant/roll/stitched_1m_RTY.parquet', 'RTY[HMUZ][0-9][0-9].scid'),
    ('6E',  'scratch/quant/roll/stitched_1m_6E.parquet',  '6E[HMUZ][0-9][0-9].scid'),
    ('ZN',  'scratch/quant/roll/stitched_1m_ZN.parquet',  'ZN[HMUZ][0-9][0-9].scid'),
    ('GC',  'scratch/stat_model/stitched_1m_GC.parquet',  'GC[FGHJKMNQUVXZ][0-9][0-9].scid'),
    ('CL',  'scratch/stat_model/stitched_1m_CL.parquet',  'CL[FGHJKMNQUVXZ][0-9][0-9].scid'),
]
now = time.time()
for root, pq_path, pat in ROOTS:
    pf = pq.ParquetFile(pq_path)
    last_rg = pf.read_row_group(pf.num_row_groups - 1, columns=['ts_utc', 'trade_date']).to_pandas()
    last_bar = pd.Timestamp(last_rg.index.max()).tz_convert('America/New_York')
    last_td = pd.Timestamp(last_rg['trade_date'].max()).date()
    scids = glob.glob(os.path.join(D, pat))
    if not scids:
        print(f'{root:<3} last_bar={last_bar} last_trade_date={last_td} | STALE: no Sierra files matching {pat}')
        continue
    newest = max(scids, key=os.path.getmtime)
    mt = os.path.getmtime(newest)
    age_h = (now - mt) / 3600.0
    mt_str = dt.datetime.fromtimestamp(mt).strftime('%Y-%m-%d %H:%M')
    b = os.path.basename(newest)
    status = f'STALE ({b} mtime={mt_str}, {age_h:.1f}h old > 24h)' if age_h > 24.0 else f'OK ({b} mtime={mt_str}, {age_h:.1f}h old)'
    print(f'{root:<3} last_bar={last_bar} last_trade_date={last_td} | {status}')
"

# 5. Post-market day cards (nightly)
echo "--- 5. day_cards.py nightly ---"
timeout 900 $PY scripts/edge_plan/day_cards.py nightly

echo "=== done $(date '+%T') ==="
