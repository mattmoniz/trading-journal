#!/usr/bin/env python3
"""Register row 673: FORWARD check (pre-registered before the first live add): are stack-onto-winners adds (tight 0.10 ADR20 stop) worse when the NQ book is thin
at the add? Prereg docs/STACK_ADD_THIN_BOOK_FORWARD_PREREG_20261217.md. Reads active_setups rows with stack_entry->>'stacked' = 'true' (Sim1, from 2026-12-18);
the book reading at each add is computed at read time from the nightly per-second extract (scratch/depth_persec_20261021), so nothing has to be logged live.
  count   number of stacked adds so far (no P&L read)
  read    the ONE read at 60 RTH adds (fired 09:45-15:59 ET) or 2027-04-30; logs a FORWARD look first
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/stack_add_thin_book_forward.py <count|read>"""
import datetime, json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import book_thickness_range as K  # noqa: E402  (same files, same contract match)
ROOT = K.ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'stack_add_thin_book_forward')
FWD_FROM, READ_N, READ_BY, PRIOR, PRIOR_MIN, WIN, MIN_S = '2026-12-18', 60, '2027-04-30', 20, 10, 900, 600
FAMILY = CLAIM = 'stack_add_thin_book_20261217'; PREREG = 'docs/STACK_ADD_THIN_BOOK_FORWARD_PREREG_20261217.md'


def adds(with_pnl):
    import psycopg2
    env = {}
    for line in open(os.path.join(ROOT, '.env')):
        if '=' in line and not line.strip().startswith('#'): k, v = line.strip().split('=', 1); env[k] = v.strip().strip('"').strip("'")
    c = psycopg2.connect(host=env.get('DB_HOST', 'localhost'), port=int(env.get('DB_PORT', 5432)), dbname=env['DB_NAME'], user=env['DB_USER'], password=env['DB_PASSWORD'])
    cols = 'id, setup_type, fired_at, status' + (', actual_pnl::float AS pnl, resolution_method' if with_pnl else '')
    X = pd.read_sql(f"SELECT {cols} FROM public.active_setups WHERE stack_entry->>'stacked' = 'true' AND fired_at >= %s ORDER BY fired_at", c, params=(FWD_FROM,)); c.close()
    X['fired_at'] = pd.to_datetime(X.fired_at); X['sec'] = X.fired_at.dt.hour * 3600 + X.fired_at.dt.minute * 60 + X.fired_at.dt.second
    X['rth'] = (X.sec >= 35100) & (X.sec < 57600); return X


def z_at(X):
    """z40 at each add: log median(b40+a40) over the 900 s before fired_at minus the mean of the same window on the prior 20 depth sessions (>= 10)."""
    K.HI = datetime.date.today().isoformat(); files = K.pick_files(K.bars()); dates = sorted(files); cache = {}
    def med(td, s):
        if td not in cache:
            x = pd.read_csv(files[td][0], sep='\t', header=None, usecols=[0, 7, 8], names=['s', 'b40', 'a40']); cache[td] = (x.s.to_numpy(), (x.b40 + x.a40).to_numpy(float))
        ss, b = cache[td]; w = b[(ss >= s - WIN) & (ss < s) & (b > 0)]
        return float(np.log(np.median(w))) if len(w) >= MIN_S else np.nan
    out = []
    for r in X.itertuples():
        td = pd.Timestamp(r.fired_at.date())
        if td not in files: out.append(np.nan); continue
        prev = [d for d in dates if d < td][-PRIOR:]; ref = [v for v in (med(d, r.sec) for d in prev) if np.isfinite(v)]
        out.append(med(td, r.sec) - np.mean(ref) if len(ref) >= PRIOR_MIN else np.nan)
    return np.array(out)


def count():
    X = adds(False); closed_rth = int((X.rth & (X.status != 'ACTIVE')).sum())
    blk = dict(row=673, since=FWD_FROM, stacked_adds=int(len(X)), rth_adds=int(X.rth.sum()), closed_rth=closed_rth, target=READ_N, read_by=READ_BY,
               ready_for_read=bool((closed_rth >= READ_N or datetime.date.today().isoformat() >= READ_BY) and not os.path.exists(os.path.join(OUT, 'read.json'))),
               updated=datetime.datetime.now().astimezone().isoformat(timespec='seconds'))
    path = os.path.join(ROOT, 'public', 'forward_shadow_counts.json')
    try: cur = json.load(open(path))
    except (OSError, ValueError): cur = {}
    cur['stackAddThinBookPaper'] = blk; tmp = f'{path}.sat.{os.getpid()}.tmp'; json.dump(cur, open(tmp, 'w'), indent=1); os.replace(tmp, path)   # cv-130: our key only
    print(json.dumps(blk))


def read():
    os.makedirs(OUT, exist_ok=True); rp = os.path.join(OUT, 'read.json'); assert not os.path.exists(rp), 'refused: read done'
    X = adds(False); X = X[X.rth & (X.status != 'ACTIVE')]
    if len(X) < READ_N and datetime.date.today().isoformat() < READ_BY: sys.exit(f'refused: {len(X)} closed RTH adds; read at {READ_N} or {READ_BY}')
    lk = dict(family=FAMILY, dataWindow=f'Sim1 stacked adds {FWD_FROM}..{datetime.date.today()}', kind='FORWARD', tests=1, label='row 673 read: stacked adds in a thin vs thick book',
              script='scripts/edge_plan/stack_add_thin_book_forward.py', prereg=PREREG, claimSlug=CLAIM, ref=FAMILY + '_read', notes={'n': int(len(X))})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged: ' + r.stderr[-300:])
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
    X = adds(True); X = X[X.rth & (X.status != 'ACTIVE')].reset_index(drop=True); X['z'] = z_at(X); X = X.dropna(subset=['z', 'pnl']); X['thin'] = X.z < X.z.median()
    X['day'] = X.fired_at.dt.date; per = X.groupby(['day', 'thin']).pnl.agg(['sum', 'count']).unstack('thin').fillna(0); days = per.index.to_numpy(); rng = np.random.default_rng(673)
    gap = lambda G: G[('sum', True)].sum() / max(1, G[('count', True)].sum()) - G[('sum', False)].sum() / max(1, G[('count', False)].sum())   # noqa: E731
    obs = float(gap(per)); bb = np.array([gap(per.loc[rng.choice(days, len(days))]) for _ in range(2000)])
    stop = lambda Y: float(Y.resolution_method.fillna('').str.contains('STOP').mean())   # noqa: E731
    out = dict(look=lid, n=int(len(X)), thin_usd=float(X[X.thin].pnl.mean()), thick_usd=float(X[~X.thin].pnl.mean()), gap_thin_minus_thick=obs, p_thin_worse=float((bb >= 0).mean()),
               stop_share_thin=stop(X[X.thin]), stop_share_thick=stop(X[~X.thin]))
    out['verdict'] = 'THIN BOOK HURTS THE ADDS' if obs < 0 and out['p_thin_worse'] <= 0.05 else 'NOT SHOWN'
    json.dump(out, open(rp, 'w'), indent=1); print(json.dumps(out))


if __name__ == '__main__':
    a = sys.argv[1:]; st = dict(count=count, read=read)
    if len(a) == 1 and a[0] in st: st[a[0]]()
    else: print(__doc__)
