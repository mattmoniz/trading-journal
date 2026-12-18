#!/usr/bin/env python
"""Register row 663: four with-the-move SHADOW setups after a down week, FORWARD paper log. Prereg docs/WITH_MOVE_SHADOW_DOWN_WEEK_FORWARD_PREREG_20261217.md.
No orders, no setup row: the SHADOW fires are priced by the nightly tick replay (scratch/fire_sim/fire_sim_outcomes.parquet, LIVE band); the week label is the
LIVE priorWeekDownFor (scratch/edge_plan/with_move_down_week/week_flags.json, written by with_move_down_week_flags.mjs).
  log  : nightly; BLIND counts (no dollars) -> public/forward_shadow_counts.json key withMoveDownWeekPaper
  read : the ONE read at READ_BY; logs a FORWARD look first, then writes read.json"""
import os, sys, json, subprocess, datetime
import numpy as np, pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'with_move_down_week'); COUNTS = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
KEY, PATTERN = 'withMoveDownWeekPaper', r'^(BRACKET_BREAKOUT|OPEN_DRIVE|STACK_VOL_BREAK_LIVE|MAJOR_PIVOT_DEFENDED_BREAK)_(LONG|SHORT)$'
FWD_START, READ_BY = '2026-12-18', '2027-12-17'
PREREG, FAMILY = 'docs/WITH_MOVE_SHADOW_DOWN_WEEK_FORWARD_PREREG_20261217.md', 'with_move_shadow_down_week_forward_20261217'


def fires():
    O = pd.read_parquet(os.path.join(ROOT, 'scratch', 'fire_sim', 'fire_sim_outcomes.parquet'))
    O = O[O.setup_type.str.match(PATTERN) & (O.session == 'RTH') & O.is_cluster_primary.astype(bool) & (O.filled_LIVE == True)].copy()
    O['d'] = O.session_date.astype(str); O = O[O.d >= FWD_START]
    F = json.load(open(os.path.join(OUT, 'week_flags.json'))) if os.path.exists(os.path.join(OUT, 'week_flags.json')) else {}
    O['down'] = O.d.map(lambda d: (F.get(d) or {}).get('down')); O['week'] = O.d.map(lambda d: (F.get(d) or {}).get('week'))
    O['fam'] = O.setup_type.str.replace(r'_(LONG|SHORT)$', '', regex=True); return O


def block():
    X = fires(); L = X.dropna(subset=['down'])
    return dict(n=int(len(X)), labelled=int(len(L)), after_down=int((L.down == 1).sum()), after_up=int((L.down == 0).sum()), weeks=int(L.week.nunique()), down_weeks=int(L[L.down == 1].week.nunique()),
                by_family={f: int((X.fam == f).sum()) for f in sorted(X.fam.unique())}, read_by=READ_BY, since=FWD_START, through=str(X.d.max()) if len(X) else None,
                read_done=os.path.exists(os.path.join(OUT, 'read.json')), prereg=PREREG, updated=datetime.datetime.now().isoformat(timespec='seconds'))


def write_counts(b):
    """Merge only this script's own key into the CURRENT file (cv-130), atomic replace."""
    cur = json.load(open(COUNTS)) if os.path.exists(COUNTS) else {}; cur[KEY] = b; tmp = f'{COUNTS}.wmd.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, COUNTS)


def diff(Z): return float(Z[Z.down == 1].dollars_LIVE.mean() - Z[Z.down == 0].dollars_LIVE.mean())


def read():
    rp = os.path.join(OUT, 'read.json'); assert not os.path.exists(rp), 'already read once'
    today = datetime.date.today().isoformat(); assert today >= READ_BY, f'not due: read by {READ_BY}'
    X = fires().dropna(subset=['down'])
    r = subprocess.run(['node', 'scripts/log_look_generic_20261124.mjs', json.dumps(dict(family=FAMILY, dataWindow=f'forward fires {FWD_START}..{X.d.max()}', kind='FORWARD', tests=1, script='scripts/edge_plan/with_move_down_week_forward.py',
                        prereg=PREREG, label='row 663 forward read: with-the-move shadow setups after down vs up weeks', ref=f'{FAMILY}_read'))], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]
    obs = diff(X); G = {k: v for k, v in X.groupby('week')}; wk = list(G); rng = np.random.default_rng(663)
    bs = np.array([diff(pd.concat([G[k] for k in rng.choice(wk, len(wk))])) for _ in range(4000)]); p = float(np.nanmean(bs <= 0))
    s = dict(n=int(len(X)), weeks=len(wk), diff=round(obs, 2), ci90=[round(float(np.nanquantile(bs, .05)), 2), round(float(np.nanquantile(bs, .95)), 2)], p_one=round(p, 4),
             verdict='PASS' if obs > 0 and p < 0.10 else 'NOT TOLD APART', look=r.stdout.strip().splitlines()[-1],
             by_family={f: dict(n=int(len(g)), diff=round(diff(g), 2)) for f, g in X.groupby('fam')})
    json.dump(s, open(rp, 'w'), indent=1); print(json.dumps(s, indent=1)); write_counts(block())


if __name__ == '__main__':
    c = sys.argv[1] if len(sys.argv) > 1 else ''
    if c == 'log': b = block(); write_counts(b); print('counts: ' + json.dumps({k: b[k] for k in ('n', 'labelled', 'after_down', 'after_up', 'weeks', 'read_by')}))
    elif c == 'read': read()
    else: print(__doc__)
