"""Register row 411: which days to take the closing-auction minute (row 409), and whether to hold past the close.
Prereg docs/CLOSE_AUCTION_FILTERS_PREREG_20261209.md; family close_auction_filters_20261209. One row a day, NQ full cash sessions.
  F1  volume:     the 15:50 bar's NQ volume above its usual level for that minute (robust z of log volume > 0)
  F2  agreement:  the NYSE TICK jolt at 15:50 has the sign of NQ's own 15:50 move
  F3  with day:   NQ's 15:50 move has the sign of NQ's move from 09:30 to 15:50
  F4  the hold:   does the reading say anything about the 15:59 close -> the 16:14 close (two-sided)
F1-F3 = the interaction of NQ's own z with the flag (slope on flagged days minus the others), one-sided. Reuses row 409's panel / statistic /
look logger and row 410's interaction + dollars (hr-022). Everything is known at 15:51:00.
  discover | freeze | confirm --dry | confirm --go
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/close_auction_filters.py discover|freeze|confirm --dry|confirm --go"""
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
import close_auction_nuances as CN  # noqa: E402  (its import points CA's look logger at row 410: re-pointed in main)

FAMILY, PREREG = 'close_auction_filters_20261209', 'docs/CLOSE_AUCTION_FILTERS_PREREG_20261209.md'
OUTD = os.path.join(BF.BD, 'close_auction_filters'); CAND = os.path.join(OUTD, 'candidates.json'); E, HOLD = 950, 974
FLAGS = {'F1': 'g1', 'F2': 'g2', 'F3': 'g3'}; TESTS = ('F1', 'F2', 'F3', 'F4'); T_FREEZE = 2.0; NPERM, SEED = 2000, 20261211; USD = 2.0


def panel(lo, hi):
    """Row 409's NQ rows + the three flags + the after-close move. Bars are cut to <= hi before anything is computed; the 60 days before lo
    are read for the volume reference only (volume is not an outcome)."""
    lo, hi = pd.Timestamp(lo), pd.Timestamp(hi); D = CA.scale_own(CA.panel(lo, hi), lo)
    G = pd.DataFrame({'x': D['ownz_950_NQ'].clip(-6, 6), 'pre': D['pre_950_NQ'], 'day': D['day_950_NQ'], 'y': D['y_950_NQ'], 'pts': D['pts_950_NQ'], 'j': D['j_ny_950'], 'adr': D['adr_NQ']})
    raw = CA.X.nq_raw(extra=('volume',)); raw = raw[(raw.trade_date >= lo - pd.Timedelta(days=60)) & (raw.trade_date <= hi) & (raw.minute_et.dt.normalize() == raw.trade_date)]
    b = {c: raw[raw.clock == c].drop_duplicates('trade_date').set_index('trade_date') for c in (E, 959, HOLD)}
    f = pd.DataFrame({'trade_date': b[E].index, 'clock': E, 'v': np.log(b[E].volume.to_numpy(float).clip(1))})
    G['vz'] = pd.Series(BF.same_clock_z(f, 'v'), index=b[E].index).reindex(G.index)
    same = (b[HOLD].contract == b[959].contract.reindex(b[HOLD].index)); d2 = (b[HOLD].close - b[959].close.reindex(b[HOLD].index)).where(same)
    G['pts2'] = d2.reindex(G.index); G['y2'] = G.pts2 / G.adr; sx = np.sign(G.x)
    G['g1'] = (G.vz > 0).astype(float).where(G.vz.notna())
    G['g2'] = (np.sign(G.j) == sx).astype(float).where(G.j.notna() & (G.j != 0) & (sx != 0))
    G['g3'] = (np.sign(G.day + G.pre) == sx).astype(float).where((sx != 0) & ((G.day + G.pre) != 0))
    return G.sort_index()


def t_of(k, G, m=None):
    G = G if m is None else G[m]
    if k == 'F4':
        return CA.ols_t(G.x, G.y2, [G.pre, G.day])
    g = G[FLAGS[k]]; return CA.ols_t((G.x * g).rename('xg'), G.y, [G.x, g, G.pre, G.day])


def stats(k, G, split):
    b, t, n = t_of(k, G); a = G.index < pd.Timestamp(split); return dict(n=n, beta=b, t=t, t_sub1=t_of(k, G, a)[1], t_sub2=t_of(k, G, ~a)[1])


def dollars(k, G):
    if k == 'F4':
        side = np.sign(G.x).where(G.x.abs() >= 1, 0.0); T = pd.DataFrame({'side': side, 'hold': side * G.pts2 * USD, 'base': side * G.pts * USD - CA.COST}).dropna(); T = T[T.side != 0]
        return dict(trades=len(T), exit_1559_usd=float(T.base.mean()), extra_from_holding_usd=float(T.hold.mean()), extra_t=float(T.hold.mean() / (T.hold.std() / np.sqrt(len(T)))), share_of_trades_that_gain=float((T.hold > 0).mean()))
    g = G[FLAGS[k]]; return {'flagged': CN.money(G, 'NQ', g == 1), 'unflagged': CN.money(G, 'NQ', g == 0), 'flagged_share': float(g.mean())}


def passes_freeze(k, c):
    if k == 'F4':
        return abs(c['t']) >= T_FREEZE and np.sign(c['t_sub1']) == np.sign(c['t']) and np.sign(c['t_sub2']) == np.sign(c['t'])
    return c['t'] >= T_FREEZE and c['t_sub1'] > 0 and c['t_sub2'] > 0


def discover():
    look = CA.log_look(4, 'Closing-minute filters: discovery (volume, TICK agreement, with the day, the hold past the close), discovery half only', f'{CA.DISC[0]}..{CA.DISC[1]} NQ cash session + 16:00-16:14, TICK-NYSE')
    os.makedirs(OUTD, exist_ok=True); G = panel(*CA.DISC); out = {}
    for k in TESTS:
        out[k] = dict(**stats(k, G, CA.SPLIT['disc']), money=dollars(k, G)); print(k, json.dumps(out[k], default=float))
    out['look'] = look; out['sessions'] = len(G); json.dump(out, open(os.path.join(OUTD, 'discovery.json'), 'w'), indent=1, default=float)


def freeze():
    d = json.load(open(os.path.join(OUTD, 'discovery.json'))); out = [dict(test=k, t_disc=d[k]['t']) for k in TESTS if passes_freeze(k, d[k])]
    json.dump(out, open(CAND, 'w'), indent=1); print(json.dumps(out)); print('sha256', hashlib.sha256(open(CAND, 'rb').read()).hexdigest())


def confirm(dry, go):
    if dry == go:
        sys.exit('pass exactly one of --dry or --go')
    cand = json.load(open(CAND)); win, split = (CA.DISC, CA.SPLIT['disc']) if dry else (CA.CONF, CA.SPLIT['conf'])
    if not cand:
        sys.exit('no frozen candidates: nothing to confirm')
    look = CA.log_look(0 if dry else len(cand), ('DRY (discovery rows): ' if dry else 'CONFIRMATION, the one look: ') + f'{len(cand)} frozen closing-minute filters', f'{win[0]}..{win[1]} NQ cash session + 16:00-16:14, TICK-NYSE')
    G = panel(*win); rng = np.random.default_rng(SEED); res = []; idx = np.arange(len(G))
    for c in cand:
        k = c['test']; r = dict(test=k, sessions=len(G), t_disc=c['t_disc'], **stats(k, G, split)); two = k == 'F4'
        r['p'] = float(2 * norm.sf(abs(r['t'])) if two else norm.sf(r['t'])); col = 'x' if two else FLAGS[k]; pl = []
        for _ in range(NPERM):                                  # placebo: the flag (F1-F3) or the reading (F4) from a different session of the same 20-session block
            perm = np.concatenate([rng.permutation(idx[i:i + 20]) for i in range(0, len(idx), 20)]); Gp = G.copy(); Gp[col] = G[col].to_numpy()[perm]; pl.append(t_of(k, Gp)[1])
        pl = np.array(pl); r['placebo_p'] = float((np.abs(pl) >= abs(r['t'])).mean() if two else (pl >= r['t']).mean())
        sg = np.sign(c['t_disc']) if two else 1.0; r['same_sign_as_discovery'] = bool(np.sign(r['t']) == sg); r['subs_agree'] = bool(np.sign(r['t_sub1']) == sg and np.sign(r['t_sub2']) == sg)
        r['money'] = dollars(k, G); res.append(r)
    order = sorted(range(len(res)), key=lambda i: res[i]['p']); stop = False
    for rank, i in enumerate(order):
        res[i]['holm_alpha'] = 0.05 / (len(res) - rank); ok = (not stop) and res[i]['p'] < res[i]['holm_alpha']; stop = stop or not ok
        res[i]['PASS'] = bool(ok and res[i]['placebo_p'] < 0.05 and res[i]['subs_agree'] and res[i]['same_sign_as_discovery'])
    out = dict(look=look, dry=dry, window=list(win), candidates_sha256=hashlib.sha256(open(CAND, 'rb').read()).hexdigest(), results=res)
    json.dump(out, open(os.path.join(OUTD, 'confirm_dry.json' if dry else 'confirmation.json'), 'w'), indent=1, default=float); print(json.dumps(out, indent=1, default=float))


if __name__ == '__main__':
    CA.FAMILY, CA.PREREG = FAMILY, PREREG            # log_look reads these at call time
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'discover':
        discover()
    elif cmd == 'freeze':
        freeze()
    elif cmd == 'confirm':
        confirm('--dry' in sys.argv, '--go' in sys.argv)
    else:
        print('commands: discover | freeze | confirm --dry | confirm --go')
