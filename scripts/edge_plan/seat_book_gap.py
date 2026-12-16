#!/usr/bin/env python3
"""Row 565 (docs/SEAT_BOOK_GAP_PREREG_20261214.md): the gap reversal seat added to row 509's saved seat book, with its busy hold on strong open (so) and the
opening-range break (oob) on gap days. Described, in-sample, 0 counted tests. Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/seat_book_gap.py"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import seat_book_today as SB  # noqa: E402  (row 509: usd_of, quarter, reading, book_rows, CB)
import authors_gap_reversal as AG  # noqa: E402
import authors_gap_preopen as AP  # noqa: E402
import context_pass as CP  # noqa: E402
NB = SB.NB; CB = SB.CB
FAMILY = CLAIM = 'seat_book_gap_20261214'; OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'seat_book_gap')


def gap_points():
    """Per day: side, points (09:30 open -> 09:59 close), adr, worst adverse excursion in ADR units (for the unmodelled 0.75 stop count)."""
    g, F, idx, days, sp = AG.setup('NQ'); A = NB.adr20(g, F); z, cut = AG.pct_cut(g, idx, A); O, C, K = AP.preopen('NQ', g['days'][idx]); parts = {}
    for sig in ('T3', 'T1'):
        b = AP.book(g, idx, A, O, C, 570, sig, cut); b['day'] = pd.DatetimeIndex(b.day); parts[sig] = b
    u = pd.concat([parts['T3'], parts['T1']]).drop_duplicates('day', keep='first').sort_values('day').reset_index(drop=True)
    d_of = {pd.Timestamp(x): i for i, x in enumerate(g['days'])}; adr, mae = [], []
    for r in u.itertuples():
        d = d_of[pd.Timestamp(r.day)]; adr.append(float(A[d]))
        lo, hi = np.nanmin(g['low'][d][AG.E0:AG.X0959 + 1]), np.nanmax(g['high'][d][AG.E0:AG.X0959 + 1])
        mae.append(((r.entry - lo) if r.side > 0 else (hi - r.entry)) / A[d])
    u['adr'], u['mae_adr'] = adr, mae
    m = u.merge(parts['T1'][['day', 'pts']], on='day', how='inner', suffixes=('', '_t1')); assert np.allclose(m.pts, m.pts_t1), 'T3/T1 same day, different points'
    return u


def main():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look.txt')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=0, script='scripts/edge_plan/seat_book_gap.py', prereg='docs/SEAT_BOOK_GAP_PREREG_20261214.md', claimSlug=CLAIM,
                            ref=f'{FAMILY}_run', dataWindow='NQ 2016-10-10..2025-05-05 (row 509 saved sessions; in-sample, already opened)', label="Row 565: the gap reversal seat in row 509's seat book race, with its busy hold on gap days (described)"))],
                           cwd=REPO, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    S = pd.read_parquet(os.path.join(SB.OUT, 'sessions.parquet')); now = float(json.load(open(os.path.join(SB.OUT, 'result.json')))['now'])
    G = gap_points(); G = G[G.day.isin(set(pd.DatetimeIndex(S.day)))].set_index('day')
    sadr = S.set_index('day').adr.reindex(G.index); dif = float(np.abs(sadr - G.adr).max())
    print(f'GATE adr match on {len(G)} gap days: max diff {dif:.2e}', 'PASS' if dif < 1e-6 else 'FAIL'); assert dif < 1e-6
    gap = pd.Series(SB.usd_of(G.pts.to_numpy(float), G.adr.to_numpy(float), now), index=G.index).reindex(pd.DatetimeIndex(S.day)).fillna(0.0).to_numpy()
    on = pd.DatetimeIndex(S.day).isin(G.index)
    ser = {k: S[f'{k}_usd_drops'].to_numpy(float) for k in SB.SEATS}
    held = dict(ser); held['so'] = np.where(on, 0.0, ser['so']); held['oob'] = np.where(on, 0.0, ser['oob']); held['gap'] = gap
    stack = dict(ser); stack['gap'] = gap
    rows = {'ALL4 (row 509)': SB.book_rows(ser), 'ALL4 + gap, busy hold (as built)': SB.book_rows(held), 'ALL4 + gap, no hold': SB.book_rows(stack),
            'NB alone': SB.book_rows({'nb': ser['nb']}), 'NB + gap': SB.book_rows({'nb': ser['nb'], 'gap': gap})}
    for k, r in rows.items(): print(f'{k:34s} {SB.fmt(r)}')
    g_only = gap[on]; st = CB.series_stats(g_only)
    lost = dict(so=float(ser['so'][on].sum()), oob=float(ser['oob'][on].sum()), so_n=int((S.so_n_drops.to_numpy()[on] > 0).sum()), oob_n=int((S.oob_n_drops.to_numpy()[on] > 0).sum()))
    print(f"gap seat: {int(on.sum())} days ({on.mean():.1%}), mean ${st['mean']:+.2f} t {st['t']:+.2f} sum ${g_only.sum():+.0f}; held off on those days: strong open {lost['so_n']} trades ${lost['so']:+.0f}, ORB {lost['oob_n']} trades ${lost['oob']:+.0f}")
    print(f"unmodelled 0.75 ADR20 stop would trigger on {(G.mae_adr >= 0.75).sum()} of {len(G)} gap days (max adverse {G.mae_adr.max():.2f} ADR)")
    v = {}
    for nm, b in (('as built', rows['ALL4 + gap, busy hold (as built)']), ('no hold', rows['ALL4 + gap, no hold'])):
        a = rows['ALL4 (row 509)']; v[nm] = SB.reading(dict(measured=a['race_measured'], quarter=a['race_quarter']), dict(measured=b['race_measured'], quarter=b['race_quarter']))
        print(f'reading ({nm}): {v[nm][0]} ' + ' '.join(f'{x}={y:+.4f}' for x, y in v[nm][1].items()))
    json.dump(dict(look=int(open(mk).read()), now=now, gap_days=int(on.sum()), gap_stats=st, lost=lost, books=rows, reading=v), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=str)


if __name__ == '__main__':
    main()
