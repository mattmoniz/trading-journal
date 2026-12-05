"""Autopsy of row 298: is the 10:00 push still there on the held-back period? (plan in docs/OPENING_HALF_HOUR_FORWARD_PREREG_20261204.md,
"Autopsy of part A", written before this read; user go "Go".) A SECOND read of 2025-05-19..2026-12-04, from the raw trades, post hoc: a
diagnosis, not a test. The same functions as look 863 (opening_half_hour_why.tick_day / sec; hr-022) on both periods; the registered
minute-bar events on both sides. History = the per-second grids look 863 saved (no trade file read again).
Stages: grids (reads the held-back trades once, saves the grids; logs the look first) | report (from the saved grids).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/opening_half_hour_sealed_autopsy.py <stage>"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_why as W  # noqa: E402

V, sec = S.V, W.sec
OUT = os.path.join(S.OUT, 'autopsy'); NS = 10**9
ENTRIES = {-60: 'at 09:59:00 (the rule)', 0: 'at 10:00:00', 60: 'at 10:01', 120: 'at 10:02'}
PATH = (1, 60, 120, 600, 2100)


def grids():
    from multiprocessing import Pool
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look.txt')
    if not os.path.exists(mk):
        lk = dict(family=V.FAMILY, dataWindow='HELD-BACK 2025-05-19..2026-12-04 NQ+ES raw trades 09:40-12:00 ET, a SECOND read, post hoc (sealed look 888 already spent); history = saved grids of look 863',
                  kind='EXPLORE', tests=0, label='Row 298 autopsy: is the first-second push after 10:00:00 still there on the held-back period (share with the opening, path, exact rides by entry time, by year)',
                  script='scripts/edge_plan/opening_half_hour_sealed_autopsy.py', prereg=S.PREREG, claimSlug=S.CLAIM, ref='opening_half_hour_20261204_sealed_autopsy1', notes={'user_go': 'Go', 'post_hoc': True, 'second_read_of_held_back': True})
        open(mk, 'w').write(str(S.log_look(lk)) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    for root in ('NQ', 'ES'):
        E = pd.read_parquet(os.path.join(S.OUT, f'sealed_{root}.parquet')).sort_values('ns')
        tasks = [(root, d, int(t) + 60 * NS, c, float(a)) for d, t, c, a in zip(E.trade_date.dt.strftime('%Y-%m-%d'), E.start_ns, E.contract, E.adr)]   # t0 = 10:00:00
        with Pool(3) as pool:
            res = [r for r in pool.imap(W.tick_day, tasks, chunksize=8) if r is not None]
        np.savez_compressed(os.path.join(OUT, f'held_ticks_{root}.npz'), date=np.array([r['date'] for r in res]), cnt=np.stack([r['cnt'] for r in res]), before=np.stack([r['before'] for r in res]),
                            first=np.stack([r['first'] for r in res]), rides=np.stack([r['rides'] for r in res]))
        print(f'{root}: sessions {len(E)}, with a usable trade file {len(res)}', flush=True)


def wilson(k, n, z=1.645):
    if n == 0:
        return (float('nan'),) * 2
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return float(c - h), float(c + h)


def block(E, Z):
    """Arrays of one period aligned on the grids' dates: side, event flag, ADR20, year; the grids."""
    E = E.assign(date=E.trade_date.dt.strftime('%Y-%m-%d')).drop_duplicates('date').set_index('date').reindex(Z['date'])
    ok = E.s.notna().to_numpy()
    return dict(s=E.s.to_numpy(float)[ok], ev=E.fifth.fillna(False).to_numpy(bool)[ok], adr=E.adr.to_numpy(float)[ok], yr=pd.to_datetime(E.trade_date).dt.year.to_numpy()[ok],
                before=Z['before'][ok], cnt=Z['cnt'][ok].astype(float), rides=Z['rides'][ok])


def describe(tag, D, m):
    s, adr, before, R = D['s'][m], D['adr'][m], D['before'][m], D['rides'][m]
    mv = lambda a, b: s * (before[:, sec(b)] - before[:, sec(a)]) / adr * 100          # noqa: E731  signed move, percent of ADR20
    m1 = mv(0, 1); up, dn = int((m1 > 0).sum()), int((m1 < 0).sum()); lo, hi = wilson(up, up + dn); se = np.nanstd(m1) / np.sqrt(len(m1))
    br = D['cnt'][m][:, sec(0)] / np.maximum(np.median(D['cnt'][m][:, sec(-120):sec(0)], axis=1), 1.0)
    out = dict(n=int(m.sum()), with_=up, against=dn, flat=int((m1 == 0).sum()), share=up / max(up + dn, 1), ci90=[lo, hi], first_second=float(np.nanmean(m1)), first_second_se=float(se))
    print(f"{tag}: n {out['n']} | first second after 10:00:00: with the opening {up}, against {dn}, flat {out['flat']} -> share with {out['share']:.3f} [90% {lo:.3f}, {hi:.3f}]; mean {out['first_second']:+.3f}% of ADR20 (se {se:.3f})")
    print('   path from just before 10:00:00, % of ADR20: ' + ' | '.join(f'{h} s {np.nanmean(mv(0, h)):+.2f}' for h in PATH) + f' || the 09:59 minute {np.nanmean(mv(-60, 0)):+.2f}'
          + f' || burst of trades in the 10:00:00 second: median x{np.median(br):.1f}, share of days x10 or more {float((br >= 10).mean()):.2f}; share with on those days {((m1 > 0) & (br >= 10)).sum() / max(((m1 != 0) & (br >= 10)).sum(), 1):.2f}, on the others {((m1 > 0) & (br < 10)).sum() / max(((m1 != 0) & (br < 10)).sum(), 1):.2f}')
    for q, k in enumerate(W.KS):
        cells = []
        for dl, nm in ENTRIES.items():
            j = W.DELAYS.index(dl); a = np.where(s == 1, R[:, j, q, 0], R[:, j, q, 2]); f = np.isfinite(a); cells.append(f'{nm}: {np.nanmean(a):+.3f} (n {int(f.sum())})'); out[f'ride_{k}_{dl}'] = float(np.nanmean(a))
        print(f'   exact-fill rides, +-{k} ADR20: ' + ' | '.join(cells))
    return out


def report():
    res = {}
    for root in ('NQ', 'ES'):
        Bh = V.frame(root, 'calib'); Eh = V.table(Bh, S.SPEC['clock'], S.SPEC['reading']); del Bh
        H = block(Eh, np.load(os.path.join(W.OUT, f'why_ticks_{root}.npz'), allow_pickle=False))
        N = block(pd.read_parquet(os.path.join(S.OUT, f'sealed_{root}.parquet')), np.load(os.path.join(OUT, f'held_ticks_{root}.npz'), allow_pickle=False))
        print(f'===== {root}: history sessions with grids {len(H["s"])} (events {int(H["ev"].sum())}); held-back {len(N["s"])} (events {int(N["ev"].sum())})')
        h = describe('HISTORY 2016-09..2025-05, event days', H, H['ev']); n = describe('HELD-BACK 2025-05..2026-12, event days', N, N['ev'])
        describe('   history, non-event days (side of the median)', H, ~H['ev']); describe('   held-back, non-event days', N, ~N['ev'])
        late = H['ev'] & (H['yr'] >= 2023); describe('   history, event days 2023-01..2025-05 only', H, late)
        ph = h['share']; lo, hi = n['ci90']; verdict = 'INTACT' if (lo <= ph <= hi and lo > 0.5) else ('GONE' if (lo <= 0.5 <= hi and not (lo <= ph <= hi)) else 'IN BETWEEN')
        print(f"   READING ({root}): history share {ph:.3f}; held-back {n['share']:.3f} [90% {lo:.3f}, {hi:.3f}] -> {verdict}")
        yrs = []
        for D in (H, N):
            for y in sorted(set(D['yr'][D['ev']])):
                m = D['ev'] & (D['yr'] == y); s, adr, b = D['s'][m], D['adr'][m], D['before'][m]; m1 = s * (b[:, sec(1)] - b[:, sec(0)]) / adr * 100; u, d_ = int((m1 > 0).sum()), int((m1 < 0).sum())
                yrs.append(f"{y}{'*' if D is N else ''}: {u / max(u + d_, 1):.2f} ({u}/{d_}), {np.nanmean(m1):+.2f}%")
        print('   first second by year [share with (with/against), mean % of ADR20; * = held-back part]: ' + ' | '.join(yrs), flush=True)
        res[root] = dict(history=h, held=n, verdict=verdict)
    json.dump(res, open(os.path.join(OUT, 'autopsy.json'), 'w'), indent=1)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('stage', choices=['grids', 'report']); a = ap.parse_args()
    {'grids': grids, 'report': report}[a.stage]()
