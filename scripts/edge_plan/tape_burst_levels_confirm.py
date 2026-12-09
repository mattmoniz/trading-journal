"""Row 419: fade the bounce burst at a level, the ONE look at 2021-01-01..2025-05-16 (prereg docs/TAPE_BURST_PREREG_20261209.md, addendum
row 419). Row 418's code unchanged (tape_burst_levels.collect_events / classify_burst); only the window differs.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/tape_burst_levels_confirm.py --go"""
import json
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import breadth_xray as X  # noqa: E402
import tape_burst as T  # noqa: E402
import tape_burst_levels as TL  # noqa: E402

OUT = os.path.join(T.OUTD, 'result_bounce_fade_conf.json')
if '--go' not in sys.argv:
    sys.exit('ONE look; pass --go')
if os.path.exists(OUT):
    sys.exit('the confirmation look is spent')
B = pd.read_parquet(T.BARS); B = B[(B.date >= T.CONF[0]) & (B.date <= T.CONF[1])]; S = T.signals(B, T.adr20()); L = X.session_levels(X.nq_raw())
look = T.log_look(1, 'row 419 fade the bounce burst at a level: the one look at 2021-01..2025-05-16', f'{T.CONF[0]}..{T.CONF[1]}')
E = TL.collect_events(S, L, T.CONF, kind='burst', compute_outcomes=True); E['kind'] = E.kind.astype(str); E.to_parquet(os.path.join(T.OUTD, 'level_events_conf.parquet'), index=False)
D, N = E[E.kind == 'BOUNCE'], E[E.kind == 'NO_LEVEL']; sp = T.SPLIT['conf']; r = T.mean_test(D, 'y20', -1.0)
res = dict(look=look, window=T.CONF, events=len(E), kinds=E.kind.value_counts().to_dict(), fade_bounce=r, parts=[T.mean_test(D[D.date < sp], 'y20', -1.0), T.mean_test(D[D.date >= sp], 'y20', -1.0)], flip_placebo_p=T.flip_p(D, 'y20', -1.0),
           fade_no_level=T.mean_test(N, 'y20', -1.0), by_level=D.groupby(D.level.astype(str)).y20.agg(['size', 'mean']).round(4).to_dict('index'), by_direction=D.groupby('d').y20.agg(['size', 'mean']).round(4).to_dict('index'),
           other_horizons_fade={k: round(float(-D[k].mean()), 4) for k in ('y10', 'y30m', 'yclose')}, break_y20=T.mean_test(E[E.kind == 'BREAK'], 'y20', 1.0))
json.dump(res, open(OUT, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))
