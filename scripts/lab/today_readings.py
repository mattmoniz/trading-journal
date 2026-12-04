"""Research Lab hub, 'today's model readings' (P1, docs/RESEARCH_LAB_DESIGN_20261204.md v2 section 3a): the latest daily-lean reading per
root (row 238's frozen model, replicated in row 279), with its strength as a percentile of |lean| over the previous 250 blocks.
Reads ONLY decision_ts and s_lean (predictions, never the outcome columns y / y_c), through the tournament's own loader
(scripts/fire_sim/daily_lean_skip.lean_series, hr-022). Writes public/lab_today.json. The T5A / day-size readings come live from
server/services/moveOutlook.js at request time, not from here. Usage: scratch/.venv/bin/python scripts/lab/today_readings.py"""
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'fire_sim'))
import daily_lean_skip as DLS  # noqa: E402

HTF = os.path.join(ROOT, 'scratch', 'stat_model', 'htf_dir')
OUT = os.path.join(ROOT, 'public', 'lab_today.json')
WINDOW = 250


def lean_reading(root):
    s = DLS.lean_series(os.path.join(HTF, f'preds_{root}.parquet'), os.path.join(HTF, 'forward', f'{root}_forward_log.parquet'))
    if len(s) == 0:
        return {'root': root, 'status': 'NO_DATA'}
    last = s.iloc[-1]
    prev = np.abs(s.s_lean.iloc[-WINDOW - 1:-1].to_numpy())
    pct = float((prev < abs(last.s_lean)).mean()) if len(prev) >= 20 else None
    return {
        'root': root, 'status': 'OK', 'asOf': last.decision_ts.isoformat(), 'lean': float(last.s_lean),
        'side': 'UP' if last.s_lean > 0 else ('DOWN' if last.s_lean < 0 else 'NONE'),
        'strengthPct': None if pct is None else round(pct * 100), 'refBlocks': int(len(prev)),
        'note': "Leans the next ~day's move; direction skill confirmed on never-scored 2013-19 (row 279), money not proven. Blocks land one night late.",
    }


def main():
    out = {'generatedAt': datetime.now(timezone.utc).isoformat(), 'dailyLean': [lean_reading(r) for r in ('NQ', 'ES')]}
    tmp = OUT + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(out, f, indent=1)
    os.replace(tmp, OUT)
    print('[lab today]', json.dumps(out['dailyLean']))


if __name__ == '__main__':
    main()
