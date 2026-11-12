"""Prereg amendment A23 (docs/FABLE_REVIEW_DIAGNOSTIC_BATTERY_PREREG_20261111.md; work plan step 8, query Q6): are the library's RTH entries better placed than random minutes of the
same day, same side, same within-day volatility third? 30-minute favourable / adverse / end move in units of the 60-bar 1-minute sigma. 5 counted tests (one per A2 family), Holm 0.10.
Stages: bars (export NQ 1-minute OHLC 2026-06-14..2026-10-12, no outcome) | test | count (no outcome) | run (one look, family fable_review_excursion_random_20261112).
Usage: ./venv/bin/python3 scripts/fable_review_20261112/excursion_random.py <stage>"""
import os, sys, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(ROOT, 'scripts', 'fable_review_20261111'))
from families import family, side
OUT = os.path.join(ROOT, 'scratch', 'fable_review_20261112'); BARS = os.path.join(OUT, 'nq1m_ohlc_real.csv'); ROWS = os.path.join(ROOT, 'scratch', 'fable_review_20261111', 'real_rows.csv')
SEED = 20261112; K = 20; H = 30; SIGW = 60; SIGMIN = 30; DRAWS = 10000; FAMS = ('fade', 'break', 'sweep', 'ib', 'other'); GAIN = 0.10


def export_bars():
    sql = ("\\copy (SELECT ts, open::float, high::float, low::float, close::float FROM price_bars_primary WHERE symbol = 'NQ' AND ts >= '2026-06-14' AND ts < '2026-10-12' ORDER BY ts) TO '" + BARS + "' CSV HEADER")
    env = dict(os.environ); r = subprocess.run(['bash', '-c', f'set -a; . {ROOT}/.env; set +a; PGPASSWORD="$DB_PASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -c "{sql}"'], capture_output=True, text=True, env=env)
    print(r.stdout.strip(), r.stderr.strip()[-300:])


def day_frame(b):
    """One calendar date's bars on a full minute grid: sigma (60-bar std of close changes, at least 30), forward 30-bar max high / min low / close, all from bars t+1..t+30 only."""
    g = b.set_index('ts').asfreq('min'); c = g.close
    sig = c.diff().rolling(SIGW, min_periods=SIGMIN).std()
    fh = g.high[::-1].rolling(H, min_periods=H).max()[::-1].shift(-1); fl = g.low[::-1].rolling(H, min_periods=H).min()[::-1].shift(-1); fc = c.shift(-H)
    return pd.DataFrame(dict(c=c, sig=sig, fh=fh, fl=fl, fc=fc))

def moves(F, t, s):
    """(FAV, ADV, END) in sigma for an entry at the close of minute t on side s; None when any input is missing."""
    if t not in F.index: return None
    r = F.loc[t]
    if not np.isfinite([r.c, r.sig, r.fh, r.fl, r.fc]).all() or r.sig <= 0: return None
    fav = (r.fh - r.c) if s == 1 else (r.c - r.fl); adv = (r.c - r.fl) if s == 1 else (r.fh - r.c); end = s * (r.fc - r.c)
    return fav / r.sig, adv / r.sig, end / r.sig

def run_tests():
    ts = pd.date_range('2026-07-01 09:00', periods=200, freq='min'); rng = np.random.default_rng(1); c = 100 + np.cumsum(rng.normal(0, 1, 200))
    b = pd.DataFrame(dict(ts=ts, open=c, high=c + 0.5, low=c - 0.5, close=c)); F = day_frame(b)
    t = ts[100]; m = moves(F, t, 1); sg = np.diff(c[40:101]).std(ddof=1)
    assert abs(F.loc[t].sig - sg) < 1e-9, 'sigma = std of the 60 close changes ending at t (closes 40..100)'
    assert abs(m[0] - ((c[101:131] + 0.5).max() - c[100]) / sg) < 1e-9 and abs(m[1] - (c[100] - (c[101:131] - 0.5).min()) / sg) < 1e-9 and abs(m[2] - (c[130] - c[100]) / sg) < 1e-9
    ms = moves(F, t, -1); assert abs(ms[0] - m[1]) < 1e-9 and abs(ms[2] + m[2]) < 1e-9, 'short mirrors long'
    assert moves(F, ts[180], 1) is None, 'fewer than 30 forward bars'; assert moves(F, ts[20], 1) is None, 'fewer than 30 sigma bars'
    b2 = b.drop(index=[110]); F2 = day_frame(b2); assert moves(F2, ts[100], 1) is None, 'a missing forward minute drops the row'
    c2 = c.copy(); c2[131:] += 1000; b3 = b.copy(); b3['close'] = c2; b3['high'] = c2 + 0.5; b3['low'] = c2 - 0.5
    assert abs(moves(day_frame(b3), t, 1)[0] - m[0]) < 1e-9, 'bars after t+30 do not change the result (no lookahead beyond the window)'
    assert family('PD_VAH_FADE_SHORT') == 'fade' and side('PD_VAH_FADE_SHORT') == -1 and family('IB_BULLISH') == 'ib' and side('IB_BULLISH') == 1 and family('STOP_SWEEP_LONG') == 'sweep'
    print('unit tests: all pass')


def load():
    d = pd.read_csv(ROWS); d = d[d.is_rth == 't'].copy(); d['side'] = d.setup_type.map(side); d = d[d.side != 0].copy(); d['fam'] = d.setup_type.map(family)
    d['t0'] = pd.to_datetime(d.fired_at, format='mixed').dt.floor('min'); d['date'] = d.t0.dt.strftime('%Y-%m-%d')
    assert d.date.max() <= '2026-10-11' and d.date.min() >= '2026-06-15'
    B = pd.read_csv(BARS, parse_dates=['ts']); B['date'] = B.ts.dt.strftime('%Y-%m-%d'); return d, B

def count():
    d, B = load(); print(f'real RTH rows with a side: {len(d)} on {d.date.nunique()} days; bars {len(B)} on {B.date.nunique()} dates')
    for f in FAMS: x = d[d.fam == f]; print(f'  {f:6s} N {len(x):5d} days {x.date.nunique():3d} longs {(x.side > 0).sum():5d} ACTIVE {(x.origin_status == "ACTIVE").sum():5d}')

def build():
    d, B = load(); recs = []; drop = dict(row=0)
    for date, rows in d.groupby('date'):
        F = day_frame(B[B.date == date][['ts', 'open', 'high', 'low', 'close']]); win = F[(F.index.strftime('%H:%M') >= '09:30') & (F.index.strftime('%H:%M') <= '15:59') & F.sig.notna()]
        if len(win) < 3: drop['row'] += len(rows); continue
        terc = np.quantile(win.sig.values, [1 / 3, 2 / 3]); third = lambda v: int(np.searchsorted(terc, v, side='right'))
        cand = {k: win.index[[third(v) == k for v in win.sig.values]] for k in range(3)}
        for _, r in rows.iterrows():
            m = moves(F, r.t0, int(r.side))
            if m is None: drop['row'] += 1; continue
            pool = cand[third(F.loc[r.t0].sig)]; rng = np.random.default_rng([SEED, int(r.id)]); cm = []
            for t in rng.choice(pool, min(K, len(pool)), replace=False) if len(pool) else []:
                x = moves(F, pd.Timestamp(t), int(r.side))
                if x is not None: cm.append(x)
            if not cm: drop['row'] += 1; continue
            cm = np.array(cm).mean(0); recs.append(dict(id=r.id, date=date, fam=r.fam, origin=r.origin_status, side=r.side, fav=m[0], adv=m[1], end=m[2], cfav=cm[0], cadv=cm[1], cend=cm[2], nctl=len(cm)))
    R = pd.DataFrame(recs); R.to_csv(os.path.join(OUT, 'excursion_random_events.csv'), index=False); print(f'rows scored {len(R)}; dropped (missing sigma / forward bars / no control) {drop["row"]}'); return R

def boot(x, v):
    ud = np.array(sorted(x.date.unique())); k = np.searchsorted(ud, x.date.values); s = np.bincount(k, weights=v, minlength=len(ud)); n = np.bincount(k, minlength=len(ud)).astype(float)
    pick = np.random.default_rng(SEED).integers(0, len(ud), (DRAWS, len(ud))); m = s[pick].sum(1) / n[pick].sum(1); return m

def line(x, col, tag):
    v = (x[col] - x['c' + col]).values; m = boot(x, v); ud = sorted(x.date.unique()); h1 = x.date.values < ud[len(ud) // 2]
    print(f'    {tag:24s} N {len(x):5d} days {x.date.nunique():3d} | row {x[col].mean():6.3f} ctl {x["c" + col].mean():6.3f} diff {v.mean():+.3f} [{np.percentile(m, 5):+.3f}, {np.percentile(m, 95):+.3f}] p {np.mean(m <= 0):.4f} | halves {v[h1].mean():+.3f} / {v[~h1].mean():+.3f} | MDE {2.12 * m.std():.3f}')
    return v.mean(), float(np.mean(m <= 0))

def report(R):
    print('\nCOUNTED T17a-e: favourable 30-minute move minus the random-minute control (sigma units)')
    res = {f: line(R[R.fam == f], 'fav', f'FAV {f}') for f in FAMS}
    ps = np.array([res[f][1] for f in FAMS]); o = np.argsort(ps); adj = np.empty(5); mx = 0.0
    for r_, i in enumerate(o): mx = max(mx, min(1.0, ps[i] * (5 - r_))); adj[i] = mx
    for f, a in zip(FAMS, adj): print(f'  {f:6s} Holm-adjusted p {a:.4f}; doing something (p < 0.10 and diff >= {GAIN}): {bool(a < 0.10 and res[f][0] >= GAIN)}')
    print('\nDESCRIPTIVE'); line(R, 'fav', 'FAV all families')
    for f in FAMS:
        x = R[R.fam == f]; line(x, 'adv', f'ADV {f} (lower is better)'); line(x, 'end', f'END {f}')
    for o_ in ('ACTIVE', 'SHADOW'): line(R[R.origin == o_], 'fav', f'FAV origin {o_}'); line(R[R.origin == o_], 'end', f'END origin {o_}')


if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else 'test'
    if st == 'bars': export_bars()
    elif st == 'test': run_tests()
    elif st == 'count': run_tests(); count()
    elif st == 'run': run_tests(); report(build())
    else: raise SystemExit('stage: bars | test | count | run')
