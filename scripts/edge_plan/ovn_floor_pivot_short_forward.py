#!/usr/bin/env python
"""Row 590: overnight floor-pivot shorts (pivot / R1 / R2 sold overnight), FORWARD paper log. No orders, no setup row: the SHADOW fires the
system already writes are priced by the nightly tick replay (scratch/fire_sim/fire_sim_outcomes.parquet, LIVE band); this script only
counts them. Prereg docs/OVN_FLOOR_PIVOT_SHORT_FORWARD_PREREG_20261215.md.
  insample : the figures the lean rests on (fires to 2026-12-15) -> scratch/edge_plan/ovn_floor_pivot_short/result.json
  log      : nightly; BLIND counts (no dollars) -> public/forward_shadow_counts.json key ovnFloorPivotShortPaper
  read     : the ONE read at TARGET trades or READ_BY; logs a FORWARD look first, then writes read.json"""
import os, sys, json, subprocess, datetime
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'ovn_floor_pivot_short'); COUNTS = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
KEY, TYPES = 'ovnFloorPivotShortPaper', ('FLOOR_PIVOT_FADE_SHORT_OVERNIGHT', 'FLOOR_R1_FADE_SHORT_OVERNIGHT', 'FLOOR_R2_FADE_SHORT_OVERNIGHT')
INSAMPLE_END, FWD_START, TARGET, READ_BY = '2026-12-15', '2026-12-16', 100, '2027-03-12'
PREREG, FAMILY = 'docs/OVN_FLOOR_PIVOT_SHORT_FORWARD_PREREG_20261215.md', 'ovn_floor_pivot_short_forward_20261215'


def fires():
    O = pd.read_parquet(os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'))
    O = O[O.setup_type.isin(TYPES) & O.is_cluster_primary.astype(bool) & (O.filled_LIVE == True)].copy(); O['d'] = O.session_date.astype(str); return O


def stat(x):
    p = x.dollars_LIVE.to_numpy(float); n = len(p)
    if n == 0: return dict(n=0)
    days, di = np.unique(x.d.to_numpy(), return_inverse=True); m = p.mean(); se = float(np.sqrt((np.bincount(di, weights=p - m) ** 2).sum()) / n); byd = np.sort(np.bincount(di, weights=p))[::-1]
    return dict(n=int(n), days=int(len(days)), usd_trade=round(float(m), 2), lo90=round(m - 1.645 * se, 2), hi90=round(m + 1.645 * se, 2), se=round(se, 2), total=round(float(p.sum()), 0), win=round(float((p > 0).mean()), 3),
                days_positive=round(float((byd > 0).mean()), 3), total_without_best3_days=round(float(byd[3:].sum()), 0), first=str(x.d.min()), last=str(x.d.max()))


def insample():
    X = fires(); X = X[X.d <= INSAMPLE_END]; os.makedirs(OUT, exist_ok=True)
    res = dict(through=INSAMPLE_END, pooled=stat(X), by_type={t: stat(X[X.setup_type == t]) for t in TYPES}, by_month={m: stat(g) for m, g in X.groupby(X.d.str[:7])})
    json.dump(res, open(os.path.join(OUT, 'result.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def block():
    X = fires(); X = X[X.d >= FWD_START]
    return dict(n=int(len(X)), sessions=int(X.d.nunique()), by_type={t: int((X.setup_type == t).sum()) for t in TYPES}, target=TARGET, read_by=READ_BY, since=FWD_START, through=str(X.d.max()) if len(X) else None,
                read_done=os.path.exists(os.path.join(OUT, 'read.json')), prereg=PREREG, updated=datetime.datetime.now().isoformat(timespec='seconds'))


def write_counts(b):
    """Merge only this script's own key into the CURRENT file (cv-130), atomic replace."""
    cur = json.load(open(COUNTS)) if os.path.exists(COUNTS) else {}; cur[KEY] = b; tmp = f'{COUNTS}.ofp.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, COUNTS)


def read():
    rp = os.path.join(OUT, 'read.json'); assert not os.path.exists(rp), 'already read once'
    X = fires(); X = X[X.d >= FWD_START]; today = datetime.date.today().isoformat(); assert len(X) >= TARGET or today >= READ_BY, f'not due: {len(X)} of {TARGET} trades, read by {READ_BY}'
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow=f'forward fires {FWD_START}..{X.d.max()}', kind='FORWARD', tests=1, script='scripts/edge_plan/ovn_floor_pivot_short_forward.py', prereg=PREREG, label='row 590 the one forward read'))], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]
    s = stat(X); z = s['usd_trade'] / s['se'] if s.get('se') else 0.0; from math import erf, sqrt
    s['p_one'] = round(0.5 * (1 - erf(z / sqrt(2))), 4); s['verdict'] = 'PASS' if s['usd_trade'] > 0 and s['p_one'] < 0.10 else ('NOT TOLD APART' if s['usd_trade'] > 0 else 'NEGATIVE')
    s['look'] = json.loads(r.stdout.strip().splitlines()[-1])['id']; s['by_type'] = {t: stat(X[X.setup_type == t]) for t in TYPES}; json.dump(s, open(rp, 'w'), indent=1); print(json.dumps(s, indent=1)); write_counts(block())


if __name__ == '__main__':
    c = sys.argv[1] if len(sys.argv) > 1 else ''
    if c == 'insample': insample()
    elif c == 'log': b = block(); write_counts(b); print('counts: ' + json.dumps({k: b[k] for k in ('n', 'sessions', 'target', 'read_by', 'through')}))
    elif c == 'read': read()
    else: print(__doc__)
