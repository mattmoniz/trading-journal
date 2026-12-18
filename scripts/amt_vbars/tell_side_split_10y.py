"""Row 634 EXPLORE (the user 2026-12-17: "Should we just trade shorts for the tell?"): the live tell (V1 book, split bars, 10:00-14:30) over the 10-year 500V cache,
LONG vs SHORT, and each side in rising vs falling markets (prior-close NQ above / below its close 20 sessions earlier: causal). Reuses history_10y_fires' loop and
core.replay exactly (hr-022); the only change is that the trade outcome (pts, net at the era's own prices) is kept. Dollars are also restated at today's ADR20 (872.1)
through the session's full-session ADR20 (the stat book's function). Window 2016-10-07..2026-12-01 (cache end); 2025-05-17..2026-06-14 sealed: EXCLUDED from outcomes.
Run: scripts/msm/guard.sh 2500 scratch/.venv/bin/python -I -W ignore scripts/amt_vbars/tell_side_split_10y.py"""
import datetime, glob, json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
import history_10y_fires as HF  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'edge_plan'))
OUT = os.path.join(ROOT, 'scratch', 'amt_tell_10y', 'tell_v1_outcomes.parquet'); SEALED = ('2025-05-17', '2026-06-14'); ADR_NOW = 872.1


def log():
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='tell_side_split_20261217', dataWindow='NQ 500V 2016-10-07..2026-12-01 minus sealed 2025-05-17..2026-06-14', kind='EXPLORE', tests=2,
                        label='row 634: live tell V1 book on 10 years, long vs short, rising vs falling market', script='scripts/amt_vbars/tell_side_split_10y.py', claimSlug='tell_side_split_20261217',
                        ref='register row 634 explore'))], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def build():
    HF.V.ROOT = os.path.join(ROOT, 'scratch', 'volbars500_10y')
    dates = sorted(os.path.basename(p)[:10] for p in glob.glob(os.path.join(HF.V.ROOT, '*.bars.tsv'))); hist, hd, rows = [], [], []
    for k, d in enumerate(dates):
        if SEALED[0] <= d <= SEALED[1]: continue        # sealed sessions are never loaded, not even as a baseline (the span check then skips ~20 sessions after it)
        try: S = HF.V.load_session(d)
        except Exception as e: print('skip', d, repr(e)[:100], flush=True); continue
        prior = hist[-HF.core.PRIOR_N:]
        ok = len(hd) >= HF.core.PRIOR_N and (datetime.date.fromisoformat(d) - datetime.date.fromisoformat(hd[-HF.core.PRIOR_N])).days <= HF.MAX_PRIOR_SPAN_DAYS
        if ok:
            inp = HF.core.baseline_inputs(prior)
            if inp is not None:
                ctx = HF.T.prep(S, inp[0], inp[1])
                if ctx is not None:
                    books, _ = HF.core.replay(ctx, books=('V1',), final=True)
                    for t in books['V1']: rows.append(dict(date=d, dir=int(t['dir']), pts=float(t['pts']), net=float(t['net']), reason=t['reason'], broke=bool(t['broke']), risk=float(t['risk'])))
        hist.append(HF.V.session_stats(S)); hd.append(d)
        if (k + 1) % 250 == 0: print(f'  {k + 1}/{len(dates)} ({d}) trades {len(rows)}', flush=True)
    F = pd.DataFrame(rows); F.to_parquet(OUT); return F


def features():
    """ADR20 (full session) and 'NQ prior close below its close 20 sessions earlier', built separately on the two windows so no sealed bar is read."""
    import fall_regime_split as FR
    G = FR.G; out = []
    for a, b in (('2016-08-01', '2025-05-16'), ('2026-06-15', '2026-12-16')):
        bb = pd.read_parquet(G.BARS, columns=['open', 'high', 'low', 'close', 'contract', 'trade_date'], filters=[('trade_date', '>=', pd.Timestamp(a)), ('trade_date', '<=', pd.Timestamp(b))])
        assert not ((bb.trade_date >= pd.Timestamp(SEALED[0])) & (bb.trade_date <= pd.Timestamp(SEALED[1]))).any()
        et = bb.index.tz_convert('America/New_York'); bb['hm'] = et.hour * 100 + et.minute; bb = bb.reset_index(drop=True)
        S = G.session_table(bb); idx = FR.chained_index(S, bb)
        S['C_down20'] = (idx.shift(1) < idx.shift(21)).astype(float).where(idx.shift(21).notna()); out.append(S)
    return pd.concat(out)


def main():
    print('look', log(), flush=True)
    F = pd.read_parquet(OUT) if os.path.exists(OUT) else build()
    S = features()
    F['td'] = pd.to_datetime(F.date); F = F.join(S[['adr', 'C_down20']], on='td')
    F['usd_now'] = F.pts / F.adr * ADR_NOW * 2 - 2
    F = F[F.adr.notna()]
    def row(lbl, X):
        if len(X) < 5: return f'  {lbl:34s} n {len(X)}'
        u = X.usd_now; day = u.groupby(X.td).sum(); t = day.mean() / (day.std() / np.sqrt(len(day)))
        return f'  {lbl:34s} n {len(X):5d} days {X.td.nunique():4d}  ${u.mean():+7.2f}/trade (era $ {X.net.mean():+6.2f})  win {100 * (X.pts > 0).mean():4.1f}%  t(days) {t:+4.1f}  total ${u.sum():+,.0f}'
    print(f'tell V1 book, {F.td.min().date()}..{F.td.max().date()} (sealed excluded), today\'s dollars at ADR20 {ADR_NOW}, 1 MNQ, $2 cost')
    for side, s in (('LONG', 1), ('SHORT', -1)):
        X = F[F.dir == s]; print(row(side + ' all', X))
        print(row(side + ' | market falling (20d)', X[X.C_down20 == 1])); print(row(side + ' | market rising (20d)', X[X.C_down20 == 0]))
        yr = X.groupby(X.td.dt.year).usd_now.sum().round(0); print('    by year: ' + ', '.join(f'{y} {v:+,.0f}' for y, v in yr.items()))
    print(row('BOTH sides', F))


if __name__ == '__main__':
    main()
