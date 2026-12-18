#!/usr/bin/env python3
"""Register row 670 (explore, ONE counted test; prereg docs/BOOK_THICKNESS_NEXT_HOUR_RANGE_EXPLORE_20261217.md): does a thin NQ order book (for the time of day)
predict a bigger next-hour range, beyond the recent range?
Stages, each its own command:  look (logs the ledger look, writes the marker) | count (outcome-free: sessions and readings) | run (refused without the marker)
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/book_thickness_range.py <stage>"""
import glob, json, os, re, subprocess, sys
import numpy as np, pandas as pd
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
DEP = os.path.join(ROOT, 'scratch', 'depth_persec_20261021'); STITCHED = os.path.join(ROOT, 'scratch', 'quant', 'roll')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'book_thickness_range'); MK = os.path.join(OUT, 'look.txt')
LO, HI = '2026-06-15', '2026-12-16'                        # after the held-back year (ends 2026-06-14); pinned end (cv-021)
CLOCKS = [600, 660, 720, 780, 840, 900]                    # 10:00 .. 15:00 ET (minute of day)
WIN_S, MIN_S, NORM_N, NORM_MIN, ADR_N, MIN_BARS, BOOT = 900, 600, 20, 10, 20, 55, 2000
FAMILY = CLAIM = 'book_thickness_range_20261217'; PREREG = 'docs/BOOK_THICKNESS_NEXT_HOUR_RANGE_EXPLORE_20261217.md'; SCRIPT = 'scripts/edge_plan/book_thickness_range.py'


def key(c):
    m = re.match(r'NQ([A-Z])(\d+)$', c); return (m.group(1), m.group(2)[-1])


def bars():
    d = pd.read_parquet(os.path.join(STITCHED, 'stitched_1m_NQ.parquet'), columns=['contract', 'high', 'low', 'volume', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp(LO)), ('trade_date', '<=', pd.Timestamp(HI))])
    et = d.index.tz_convert('America/New_York'); d = d.assign(et=et.hour * 60 + et.minute, trade_date=pd.to_datetime(d.trade_date)); assert d.trade_date.min() >= pd.Timestamp(LO)
    return d


def pick_files(B):
    front = B[(B.et >= 570) & (B.et < 960)].groupby('trade_date').contract.agg(lambda s: s.mode()[0])
    out = {}
    for p in sorted(glob.glob(os.path.join(DEP, '*.tsv'))):
        dt, tag = os.path.basename(p).split('.')[:2]; td = pd.Timestamp(dt)
        if td not in front.index or key(tag) != key(front[td]): continue
        n = sum(1 for _ in open(p)); cur = out.get(td)
        if cur is None or n > cur[1] or (n == cur[1] and len(tag) > len(cur[2])): out[td] = (p, n, tag)
    return out


def depth_readings(files):
    rows = []
    for td, (p, n, tag) in sorted(files.items()):
        x = pd.read_csv(p, sep='\t', header=None, usecols=[0, 5, 6, 7, 8], names=['s', 'b10', 'a10', 'b40', 'a40'])
        for c in CLOCKS:
            w = x[(x.s >= c * 60 - WIN_S) & (x.s < c * 60)]
            if len(w) >= MIN_S: rows.append(dict(trade_date=td, clock=c, d40=float((w.b40 + w.a40).median()), d10=float((w.b10 + w.a10).median()), tag=tag))
    D = pd.DataFrame(rows).sort_values(['clock', 'trade_date']); D = D[(D.d40 > 0) & (D.d10 > 0)]
    for col in ('d40', 'd10'):
        lg = np.log(D[col]); D['z' + col[1:]] = lg - lg.groupby(D.clock).transform(lambda s: s.shift(1).rolling(NORM_N, min_periods=NORM_MIN).mean())
    return D


def range_table(B):
    """Prior-hour and next-hour high-low at each clock (bars stamped at their START), ADR20, the clock norm, relative volume: all causal except the outcome."""
    sess = B.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min')); adr = (sess.h - sess.l).shift(1).rolling(ADR_N, min_periods=ADR_N).mean()
    rows = []
    for td, g in B.groupby('trade_date'):
        for c in CLOCKS:
            nx, pr = g[(g.et >= c) & (g.et <= c + 59)], g[(g.et >= c - 60) & (g.et <= c - 1)]
            if len(nx) >= MIN_BARS and len(pr) >= MIN_BARS:
                rows.append(dict(trade_date=td, clock=c, nxt=float(nx.high.max() - nx.low.min()), prv=float(pr.high.max() - pr.low.min()), v15=float(g[(g.et >= c - 15) & (g.et <= c - 1)].volume.sum())))
    R = pd.DataFrame(rows).sort_values(['clock', 'trade_date']); R['adr'] = R.trade_date.map(adr)
    R['norm'] = np.log(R.nxt).groupby(R.clock).transform(lambda s: s.shift(1).rolling(NORM_N, min_periods=NORM_MIN).mean())
    R['rv'] = np.log(R.v15) - np.log(R.v15).groupby(R.clock).transform(lambda s: s.shift(1).rolling(NORM_N, min_periods=NORM_MIN).mean())
    return R


def table():
    B = bars(); files = pick_files(B); D = depth_readings(files); R = range_table(B)
    X = R.merge(D, on=['trade_date', 'clock']).dropna(subset=['z40', 'adr', 'norm']).reset_index(drop=True)
    X = X[(X.prv > 0) & (X.nxt > 0)].reset_index(drop=True)
    X['y'], X['lprv'], X['ladr'] = np.log(X.nxt), np.log(X.prv), np.log(X.adr)
    return X, files


def design(X, zcol='z40', with_z=True, controls=True):
    cols = ([X[zcol].to_numpy()] if with_z else []) + ([X.lprv.to_numpy(), X.ladr.to_numpy(), X.norm.to_numpy()] if controls else [])
    dums = [(X.clock == c).astype(float).to_numpy() for c in CLOCKS]                # clock intercepts (no global intercept)
    return np.column_stack(cols + dums)


def fit(X, zcol='z40', controls=True):
    A = design(X, zcol, True, controls); b, *_ = np.linalg.lstsq(A, X.y.to_numpy(), rcond=None); return float(b[0])


def boot(X, zcol='z40', controls=True, seed=670):
    days = X.trade_date.unique(); idx = {d: np.flatnonzero(X.trade_date.to_numpy() == d) for d in days}; rng = np.random.default_rng(seed); out = []
    for _ in range(BOOT):
        pick = rng.choice(days, len(days)); rows = np.concatenate([idx[d] for d in pick]); out.append(fit(X.iloc[rows], zcol, controls))
    return np.array(out)


def log_look():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'): sys.exit('look already logged: ' + open(MK).read().strip())
    lk = dict(family=FAMILY, dataWindow=f'NQ per-second book RTH + stitched 1-min bars {LO}..{HI} (after the held-back year)', kind='EXPLORE', tests=1,
              label='row 670: thin book for the time of day -> bigger next-hour range beyond the recent range?', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
              notes={'counted': 'z40 coefficient with controls, day-blocked bootstrap one-sided, both halves'})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged: ' + r.stderr[-400:])
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']; open(MK, 'w').write(str(lid) + '\n'); print('look', lid)


def count():
    X, files = table(); print(json.dumps(dict(files=len(files), sessions=int(X.trade_date.nunique()), rows=int(len(X)), first=str(X.trade_date.min().date()), last=str(X.trade_date.max().date()),
                                              by_clock=X.clock.value_counts().sort_index().to_dict(), tags=pd.Series([v[2] for v in files.values()]).value_counts().to_dict())))


def vix_ratio():
    import psycopg2
    env = {}
    for line in open(os.path.join(ROOT, '.env')):
        if '=' in line and not line.strip().startswith('#'): k, v = line.strip().split('=', 1); env[k] = v.strip().strip('"').strip("'")
    c = psycopg2.connect(host=env.get('DB_HOST', 'localhost'), port=int(env.get('DB_PORT', 5432)), dbname=env['DB_NAME'], user=env['DB_USER'], password=env['DB_PASSWORD'])
    V = pd.read_sql("SELECT trade_date, symbol, close::float AS c FROM iv_daily_history WHERE symbol IN ('VIX','VIX9D') AND trade_date >= '2026-06-01' AND trade_date <= %s", c, params=(HI,)); c.close()
    P = V.pivot_table(index='trade_date', columns='symbol', values='c'); P.index = pd.to_datetime(P.index); return (P.VIX9D / P.VIX).dropna().sort_index()


def run():
    assert os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'), 'refused: log the look first (stage look, its own command)'
    X, files = table(); X.to_parquet(os.path.join(OUT, 'table.parquet')); days = np.sort(X.trade_date.unique()); mid = days[len(days) // 2]
    b = fit(X); bb = boot(X); p = float((bb >= 0).mean()); halves = [fit(X[X.trade_date < mid]), fit(X[X.trade_date >= mid])]
    passed = bool(b < 0 and p <= 0.05 and max(halves) < 0)
    # described
    A0 = design(X, with_z=False); c0, *_ = np.linalg.lstsq(A0, X.y.to_numpy(), rcond=None); res = X.y.to_numpy() - A0 @ c0; q = X.z40.rank(pct=True).to_numpy()
    thin_thick = float(np.exp(res[q <= 0.2].mean() - res[q > 0.8].mean()))
    raw = fit(X, controls=False); near = fit(X, 'z10'); near_p = float((boot(X, 'z10', seed=671) >= 0).mean())
    by_clock = {f'{c // 60}:00': [int((X.clock == c).sum()), round(fit(X[X.clock == c].assign()), 3) if (X.clock == c).sum() > 30 else None] for c in CLOCKS}
    vr = vix_ratio(); X['vr'] = [float(vr[vr.index < d].iloc[-1]) if (vr.index < d).any() else np.nan for d in X.trade_date]
    ctx = {}
    for nm, col in (('vix9d_vix', 'vr'), ('rel_volume', 'rv')):
        Y = X.dropna(subset=[col]); m = Y[col].median(); ctx[nm] = dict(high=[int((Y[col] > m).sum()), round(fit(Y[Y[col] > m]), 3)], low=[int((Y[col] <= m).sum()), round(fit(Y[Y[col] <= m]), 3)])
    r = dict(sessions=int(len(days)), rows=int(len(X)), coef=b, ci90=[float(np.quantile(bb, 0.05)), float(np.quantile(bb, 0.95))], p_one=p, halves=halves, passed=passed,
             described=dict(no_controls=raw, thin_fifth_over_thick_fifth_next_hour=thin_thick, near_book_z10=[near, near_p], by_clock=by_clock, context=ctx, look=open(MK).read().strip()))
    json.dump(r, open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    print(f"COUNTED z40 (thin book -> bigger hour?) coef {b:+.4f} log-range per unit z (90% {r['ci90'][0]:+.4f}..{r['ci90'][1]:+.4f}) p {p:.4f}; halves {halves[0]:+.4f} / {halves[1]:+.4f}; "
          f"{len(days)} sessions, {len(X)} hours -> {'PASS' if passed else 'NOT SHOWN'}")
    print(f"  no controls {raw:+.4f} | thinnest fifth vs thickest fifth: next hour x{thin_thick:.3f} after the baseline | near book z10 {near:+.4f} (p {near_p:.4f})")
    print('  by clock', by_clock); print('  context', ctx)


if __name__ == '__main__':
    a = sys.argv[1:]; st = dict(look=log_look, count=count, run=run)
    if len(a) == 1 and a[0] in st: st[a[0]]()
    else: print(__doc__)
