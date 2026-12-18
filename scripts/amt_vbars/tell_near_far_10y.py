"""Row 635 EXPLORE (docs/TELL_NEAR_EDGE_EXPLORE_20261217.md, frozen before any outcome): the live tell over the 10-year 500V cache split by NEAR / FAR range edge,
V1 and V3 books, against a no-tell NEAR-edge baseline (busy two-sided bars, same second-node stop, same engine). Sealed 2025-05-17..2026-06-14 never loaded.
Reuses core.replay / trade.py unchanged (hr-022); the only new code is the near/far tag and the baseline walk.
Run: scripts/msm/guard.sh 2500 scratch/.venv/bin/python -I -W ignore scripts/amt_vbars/tell_near_far_10y.py"""
import datetime, glob, json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
import history_10y_fires as HF  # noqa: E402
import tell_side_split_10y as TS  # noqa: E402  (features(): ADR20 + 20-session market direction, sealed-safe)
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant')); import validate as VA  # noqa: E402
T, V, core = HF.T, HF.V, HF.core
OUT = os.path.join(ROOT, 'scratch', 'amt_tell_10y', 'tell_near_far.parquet'); SEALED = TS.SEALED; ADR_NOW = TS.ADR_NOW


def log():
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='tell_near_edge_20261217', dataWindow='NQ 500V 2016-10-07..2026-12-01 minus sealed 2025-05-17..2026-06-14', kind='EXPLORE', tests=2,
                        label='row 635: live tell near-edge vs far-edge fires (V1, V3) vs a no-tell near-edge baseline, 10 years', script='scripts/amt_vbars/tell_near_far_10y.py',
                        prereg='docs/TELL_NEAR_EDGE_EXPLORE_20261217.md', claimSlug='tell_near_edge_20261217', ref='register row 635 explore'))], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0: sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def edges(ctx, i):
    c = ctx['S']['c'][i]; return T.boundary(ctx, i, 1) - c, c - T.boundary(ctx, i, -1)


def baseline(ctx, variant):
    """Busy two-sided bars with no tell either way, price inside the range, direction toward the nearer edge; same stop rule, engine, exits; one position at a time."""
    S = ctx['S']; n = ctx['n']; end = S['end']; prof = T.Prof(ctx); out = []; i = V.MOVE_N
    while i < n - 1:
        if not (T.ENTRY_FROM <= end[i] <= T.ENTRY_TO) or not S['comp'][i] or not (ctx['fast'][i] and ctx['flip'][i] and ctx['osc'][i]): i += 1; continue
        if not (T.inside_range(ctx, i, 1) and T.inside_range(ctx, i, -1)): i += 1; continue
        if any(T.ncomp_at(ctx, prof, i, d, need_nodes=False)[1] for d in (1, -1)): i += 1; continue
        up, dn = edges(ctx, i); d = 1 if up < dn else -1
        P = prof.upto(i); sp = T.stop_price(ctx, P, i, d, 2)
        if sp is None or d * (S['o'][i + 1] + d * T.SLIP - sp[0]) <= 0: i += 1; continue
        tr = T.run_position(ctx, prof, i + 1, d, sp[0], variant, end[i]); tr['sig'] = int(i); out.append(tr); i = tr['xj'] + 1
    return out


def build():
    V.ROOT = os.path.join(ROOT, 'scratch', 'volbars500_10y')
    dates = sorted(os.path.basename(p)[:10] for p in glob.glob(os.path.join(V.ROOT, '*.bars.tsv'))); hist, hd, rows = [], [], []
    for k, d in enumerate(dates):
        if SEALED[0] <= d <= SEALED[1]: continue
        try: S = V.load_session(d)
        except Exception as e: print('skip', d, repr(e)[:100], flush=True); continue
        prior = hist[-core.PRIOR_N:]
        ok = len(hd) >= core.PRIOR_N and (datetime.date.fromisoformat(d) - datetime.date.fromisoformat(hd[-core.PRIOR_N])).days <= HF.MAX_PRIOR_SPAN_DAYS
        if ok:
            inp = core.baseline_inputs(prior)
            ctx = T.prep(S, inp[0], inp[1]) if inp is not None else None
            if ctx is not None:
                books, _ = core.replay(ctx, books=('V1', 'V3'), final=True)
                for b, trs in books.items():
                    for t in trs:
                        up, dn = edges(ctx, t['sig']); rows.append(dict(date=d, kind='tell', book=b, dir=int(t['dir']), near=bool((t['dir'] == 1) == (up < dn)), pts=float(t['pts']), reason=t['reason'], broke=bool(t['broke'])))
                for b in ('V1', 'V3'):
                    for t in baseline(ctx, b):
                        rows.append(dict(date=d, kind='base', book=b, dir=int(t['dir']), near=True, pts=float(t['pts']), reason=t['reason'], broke=bool(t['broke'])))
        hist.append(V.session_stats(S)); hd.append(d)
        if (k + 1) % 250 == 0: print(f'  {k + 1}/{len(dates)} ({d}) rows {len(rows)}', flush=True)
    F = pd.DataFrame(rows); F.to_parquet(OUT); return F


def cell(X):
    if len(X) < 20: return dict(n=len(X))
    u = X.usd; day = u.groupby(X.td).mean(); ci = VA.block_ci(day.to_numpy(), level=0.90); t = day.mean() / (day.std() / np.sqrt(len(day)))
    h = X.td < pd.Timestamp('2021-01-01')
    return dict(n=len(X), days=int(X.td.nunique()), usd=round(float(u.mean()), 2), win=round(float((X.pts > 0).mean()), 3), t=round(float(t), 2), ci90=[round(v, 2) for v in ci],
                halves=[round(float(u[h].mean()), 2), round(float(u[~h].mean()), 2)], broke=round(float(X.broke.mean()), 3))


def diff_ci(A, B):
    """Per-day mean of A minus per-day mean of B on days with both; 90% block CI."""
    a = A.groupby(A.td).usd.mean(); b = B.groupby(B.td).usd.mean(); x = (a - b).dropna()
    return dict(days=len(x), diff=round(float(x.mean()), 2), ci90=[round(v, 2) for v in VA.block_ci(x.to_numpy(), level=0.90)])


def main():
    print('look', log(), flush=True)
    F = pd.read_parquet(OUT) if os.path.exists(OUT) else build()
    S = TS.features(); F['td'] = pd.to_datetime(F.date); F = F.join(S[['adr', 'C_down20']], on='td'); F = F[F.adr.notna()].copy()
    F['usd'] = F.pts / F.adr * ADR_NOW * 2 - 2
    from zn_auction_concession import iv_close  # noqa: E402
    r = (iv_close('VIX9D') / iv_close('VIX')).dropna(); pos = r.index.searchsorted(F.td, 'left') - 1; F['stress'] = np.where(pos >= 0, r.values[np.clip(pos, 0, None)] >= 1, np.nan)
    print(f'live tell, 10-year 500V cache {F.td.min().date()}..{F.td.max().date()} (sealed skipped); today\'s dollars, 1 MNQ, $2 cost; days = unit')
    for b in ('V1', 'V3'):
        X = F[F.book == b]; tl = X[X.kind == 'tell']; bs = X[X.kind == 'base']
        print(f'\n=== {b} ===')
        for lbl, Z in (('tell ALL', tl), ('tell NEAR', tl[tl.near]), ('tell FAR', tl[~tl.near]), ('baseline NEAR (no tell)', bs)):
            print(f'  {lbl:26s}', json.dumps(cell(Z)))
        print('  NEAR tell minus NEAR baseline (same days):', json.dumps(diff_ci(tl[tl.near], bs)))
        print('  NEAR tell minus ALL tell (same days):', json.dumps(diff_ci(tl[tl.near], tl)))
        nt = tl[tl.near]
        for lbl, Z in (('NEAR longs', nt[nt.dir == 1]), ('NEAR shorts', nt[nt.dir == -1]), ('NEAR | market falling', nt[nt.C_down20 == 1]), ('NEAR | market rising', nt[nt.C_down20 == 0]),
                       ('NEAR | VIX9D/VIX >= 1', nt[nt.stress == 1]), ('NEAR | VIX9D/VIX < 1', nt[nt.stress == 0]), ('NEAR | 2026-06..12', nt[nt.td >= pd.Timestamp('2026-06-15')])):
            print(f'    {lbl:24s}', json.dumps(cell(Z)))
        yr = nt.groupby(nt.td.dt.year).usd.sum().round(0); print('    NEAR by year: ' + ', '.join(f'{y} {v:+,.0f}' for y, v in yr.items()))


if __name__ == '__main__':
    main()
