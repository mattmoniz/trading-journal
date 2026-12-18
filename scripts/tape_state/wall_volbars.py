"""Volume-bar boundaries for the depth-chart redraw (wall_chart_render.py): every V contracts traded = one bar, from the contract's own Sierra .scid tick file
(record layout as scripts/stat_model/ingest_scid.py: o == 0 and c != 0 = a trade at c, tv = its volume; dt = microseconds since 1899-12-30 UTC, the depth files' clock).
  bars ROOT START_UTC_US END_UTC_US V  -> array of bar START times (us)
No outcome is read (bar boundaries only)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'stat_model'))
from ingest_scid import open_records  # noqa: E402

SCID = {'CL': 'CLG27', 'GC': 'GCG27', 'NQ': 'NQZ26', 'ES': 'ESH27'}; DIRS = ['/mnt/c/SierraChart/Data', '/mnt/c/SierraChart-DTC/Data']


def scid_path(root):
    c = [os.path.join(d, f'{SCID[root]}.scid') for d in DIRS if os.path.exists(os.path.join(d, f'{SCID[root]}.scid'))]
    return max(c, key=os.path.getsize) if c else None


def bar_starts(root, t0, t1, V):
    rec, _ = open_records(scid_path(root)); dt = rec['dt']; i0, i1 = np.searchsorted(dt, t0), np.searchsorted(dt, t1)
    r = rec[i0:i1]; tr = (r['o'] == 0.0) & (r['c'] != 0.0); t = r['dt'][tr]; v = r['tv'][tr].astype(np.int64)
    if len(t) == 0: return np.array([], np.int64)
    cv = np.cumsum(v) - v; b = cv // V; first = np.r_[True, b[1:] != b[:-1]]; return t[first]
