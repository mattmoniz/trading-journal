"""Register row 410: nuances of the closing-auction minute (row 409). Prereg docs/CLOSE_AUCTION_NUANCES_PREREG_20261209.md; family close_auction_nuances_20261209.
  N1  ES:  its own 15:50-minute return (robust z) -> ES from the 15:51 open to the 15:59 close        (1 MES)
  N2  RTY: the same on the Russell                                                                   (1 M2K)
  N3  NQ noise filter: is the continuation stronger on days the NYSE TICK was jolted at 15:50 (|jolt z| >= 1) than on days it was not?
Reuses breadth_close_auction's bars / statistic / look logger (hr-022). One row a day.
  discover | freeze | confirm --dry | confirm --go
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/close_auction_nuances.py discover|freeze|confirm --dry|confirm --go"""
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import breadth_features as BF  # noqa: E402
import breadth_close_auction as CA  # noqa: E402

CA.FAMILY, CA.PREREG = 'close_auction_nuances_20261209', 'docs/CLOSE_AUCTION_NUANCES_PREREG_20261209.md'     # log_look reads these at call time
OUTD = os.path.join(BF.BD, 'close_auction_nuances'); CAND = os.path.join(OUTD, 'candidates.json'); E = 950
SPEC = {'ES': dict(usd=5.0, cost=7.0, name='1 MES'), 'RTY': dict(usd=5.0, cost=4.0, name='1 M2K'), 'NQ': dict(usd=2.0, cost=4.0, name='1 MNQ')}   # cost = 2 commission + 2 ticks each way (M2K provisional)
T_FREEZE, T_FREEZE_GATE, GATE = 2.5, 2.0, 1.0; NPERM, SEED = 2000, 20261210


def root_panel(root, lo, hi):
    """One row per full cash session of `root` in [lo, hi]; bars cut to <= hi before anything is computed."""
    lo, hi = pd.Timestamp(lo), pd.Timestamp(hi); st, L = CA.bars(root); st = st[(st.trade_date >= lo) & (st.trade_date <= hi) & (st.close_clock == 960)]
    O, C = st.pivot(index='trade_date', columns='clock', values='open'), st.pivot(index='trade_date', columns='clock', values='close'); a = L.adr20.reindex(O.index)
    D = pd.DataFrame({'own': (C[E] - O[E]) / a, 'pre': (O[E] - O[E - 5]) / a, 'day': (O[E - 5] - O[570]) / a, 'y': (C[CA.LAST] - O[E + 1]) / a, 'pts': C[CA.LAST] - O[E + 1]}, index=O.index)
    f = pd.DataFrame({'trade_date': D.index, 'clock': E, 'v': D.own.to_numpy()}); D['x'] = pd.Series(BF.same_clock_z(f, 'v'), index=D.index).clip(-6, 6)
    return D.sort_index()


def gate_panel(lo, hi):
    """NQ rows from the row 409 panel + g = 1 when the NYSE TICK jolt at 15:50 is large in either direction."""
    D = CA.scale_own(CA.panel(lo, hi), lo); G = pd.DataFrame({'x': D['ownz_950_NQ'].clip(-6, 6), 'pre': D['pre_950_NQ'], 'day': D['day_950_NQ'], 'y': D['y_950_NQ'], 'pts': D['pts_950_NQ'], 'j': D['j_ny_950']})
    G['g'] = (G.j.abs() >= GATE).astype(float).where(G.j.notna()); return G


def t_main(D, m=None):
    D = D if m is None else D[m]; return CA.ols_t(D.x, D.y, [D.pre, D.day])


def t_gate(G, m=None):
    G = G if m is None else G[m]; return CA.ols_t((G.x * G.g).rename('xg'), G.y, [G.x, G.g, G.pre, G.day])      # the slope of x on jolted days minus the slope on quiet days


def stats(kind, D, split):
    f = t_gate if kind == 'N3' else t_main; b, t, n = f(D); a = D.index < pd.Timestamp(split)
    return dict(n=n, beta=b, t=t, t_sub1=f(D, a)[1], t_sub2=f(D, ~a)[1])


def money(D, root, mask=None):
    D = D if mask is None else D[mask]; side = np.sign(D.x).where(D.x.abs() >= 1, 0.0); T = pd.DataFrame({'side': side, 'pts': side * D.pts}).dropna(); T = T[T.side != 0]
    if not len(T):
        return dict(trades=0)
    T['usd'] = T.pts * SPEC[root]['usd'] - SPEC[root]['cost']
    return dict(contract=SPEC[root]['name'], trades=len(T), per_session=round(len(T) / len(D), 3), usd_per_trade=float(T.usd.mean()), usd_median=float(T.usd.median()), winners=float((T.usd > 0).mean()), total=float(T.usd.sum()),
                total_without_top5=float(T.usd.sum() - T.usd.sort_values(ascending=False).head(5).sum()), by_year={int(k): [int(v['size']), round(float(v['mean']), 2)] for k, v in T.groupby(T.index.year).usd.agg(['size', 'mean']).iterrows()})


def panels(win):
    return {'N1': ('ES', root_panel('ES', *win)), 'N2': ('RTY', root_panel('RTY', *win)), 'N3': ('NQ', gate_panel(*win))}


def discover():
    look = CA.log_look(3, 'Closing-auction nuances: discovery (ES, RTY, the NYSE-jolt noise filter on NQ), discovery half only', f'{CA.DISC[0]}..{CA.DISC[1]} ES / RTY / NQ cash session, TICK-NYSE')
    os.makedirs(OUTD, exist_ok=True); out = {}
    for k, (root, D) in panels(CA.DISC).items():
        out[k] = dict(root=root, sessions=len(D), **stats(k, D, CA.SPLIT['disc']))
        out[k]['money'] = money(D, root) if k != 'N3' else {'jolted': money(D, root, D.g == 1), 'quiet': money(D, root, D.g == 0), 'jolted_share': float(D.g.mean())}
        print(k, json.dumps(out[k], default=float))
    out['look'] = look; json.dump(out, open(os.path.join(OUTD, 'discovery.json'), 'w'), indent=1, default=float)


def freeze():
    d = json.load(open(os.path.join(OUTD, 'discovery.json'))); out = []
    for k in ('N1', 'N2', 'N3'):
        c = d[k]; need = T_FREEZE_GATE if k == 'N3' else T_FREEZE
        if c['t'] >= need and c['t_sub1'] > 0 and c['t_sub2'] > 0 and (k == 'N3' or min(c['t_sub1'], c['t_sub2']) >= 1):
            out.append(dict(test=k, root=c['root'], t_disc=c['t']))
    json.dump(out, open(CAND, 'w'), indent=1); print(json.dumps(out)); print('sha256', hashlib.sha256(open(CAND, 'rb').read()).hexdigest())


def confirm(dry, go):
    if dry == go:
        sys.exit('pass exactly one of --dry or --go')
    cand = json.load(open(CAND)); win, split = (CA.DISC, CA.SPLIT['disc']) if dry else (CA.CONF, CA.SPLIT['conf'])
    if not cand:
        sys.exit('no frozen candidates: nothing to confirm')
    look = CA.log_look(0 if dry else len(cand), ('DRY (discovery rows): ' if dry else 'CONFIRMATION, the one look: ') + f'{len(cand)} frozen closing-auction nuances', f'{win[0]}..{win[1]} ES / RTY / NQ cash session, TICK-NYSE')
    P = panels(win); rng = np.random.default_rng(SEED); res = []
    for c in cand:
        k = c['test']; root, D = P[k]; r = dict(test=k, root=root, sessions=len(D), t_disc=c['t_disc'], **stats(k, D, split)); r['p'] = float(norm.sf(r['t'])); idx = np.arange(len(D)); pl = []
        for _ in range(NPERM):                                 # placebo: the reading (N1 / N2) or the jolt flag (N3) from a different session of the same 20-session block
            perm = np.concatenate([rng.permutation(idx[i:i + 20]) for i in range(0, len(idx), 20)]); Dp = D.copy(); col = 'g' if k == 'N3' else 'x'; Dp[col] = D[col].to_numpy()[perm]
            pl.append((t_gate if k == 'N3' else t_main)(Dp)[1])
        r['placebo_p'] = float((np.array(pl) >= r['t']).mean()); r['subs_positive'] = bool(r['t_sub1'] > 0 and r['t_sub2'] > 0)
        r['money'] = money(D, root) if k != 'N3' else {'jolted': money(D, root, D.g == 1), 'quiet': money(D, root, D.g == 0), 'jolted_share': float(D.g.mean())}; res.append(r)
    order = sorted(range(len(res)), key=lambda i: res[i]['p']); stop = False
    for rank, i in enumerate(order):
        res[i]['holm_alpha'] = 0.05 / (len(res) - rank); ok = (not stop) and res[i]['p'] < res[i]['holm_alpha']; stop = stop or not ok
        res[i]['PASS'] = bool(ok and res[i]['placebo_p'] < 0.05 and res[i]['subs_positive'])
    out = dict(look=look, dry=dry, window=list(win), candidates_sha256=hashlib.sha256(open(CAND, 'rb').read()).hexdigest(), results=res)
    json.dump(out, open(os.path.join(OUTD, 'confirm_dry.json' if dry else 'confirmation.json'), 'w'), indent=1, default=float); print(json.dumps(out, indent=1, default=float))


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'discover':
        discover()
    elif cmd == 'freeze':
        freeze()
    elif cmd == 'confirm':
        confirm('--dry' in sys.argv, '--go' in sys.argv)
    else:
        print('commands: discover | freeze | confirm --dry | confirm --go')
