"""Register row 409: THE CLOSING-AUCTION MINUTE. Prereg docs/BREADTH_CLOSE_AUCTION_PREREG_20261209.md; family breadth_close_auction_20261209.
At 15:50 ET the exchanges publish the closing-auction imbalances; the NYSE TICK is jolted in that minute every year 2016-2025 (outcome-blind
check). Question: does the jolt (and NQ's own reaction in that minute) say which way NQ / ES go from the 15:51 open to the 15:59 close?
One observation a day. Entry 60 seconds after the publication, so this is not a speed trade.
  discover   2016-10-03..2020-12-31 only: every cell (event minute x reading x market x raw / controlled) + placebo minutes; logs its look
  freeze     pre-specified cells that pass the mechanical rule -> candidates.json (+ sha256)
  confirm    --dry (discovery rows, must reproduce) | --go (the ONE look at 2021-01-01..2025-05-16, Holm over the frozen cells)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/breadth_close_auction.py discover|freeze|confirm --dry|confirm --go"""
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd
from scipy.stats import norm

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import breadth_features as BF  # noqa: E402
import breadth_xray as X  # noqa: E402

REPO = BF.REPO; OUTD = os.path.join(BF.BD, 'close_auction'); FAMILY, PREREG = 'breadth_close_auction_20261209', 'docs/BREADTH_CLOSE_AUCTION_PREREG_20261209.md'
DISC = ('2016-10-03', '2020-12-31'); CONF = ('2021-01-01', '2025-05-16'); SPLIT = {'disc': '2019-01-01', 'conf': '2023-03-01'}
EVENTS = (930, 935, 940, 945, 950, 955)      # 15:30 .. 15:55; 15:50 is the event, 15:30-15:40 are placebo minutes (no publication)
LAST = 959                                   # exit = close of the 15:59 bar
PRESPEC = [('j_ny', 950, 'NQ'), ('own', 950, 'NQ'), ('j_ny', 950, 'ES')]   # H1, H2, H3 (written before any outcome was read)
T_FREEZE = 2.5; USD_PT, COST = 2.0, 4.0; NPERM, SEED = 2000, 20261209
CAND = os.path.join(OUTD, 'candidates.json')


def log_look(tests, label, window):
    payload = {'family': FAMILY, 'dataWindow': window, 'kind': 'EXPLORE', 'tests': tests, 'label': label, 'script': 'scripts/edge_plan/breadth_close_auction.py', 'prereg': PREREG,
               'commit': subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=REPO, capture_output=True, text=True).stdout.strip()}
    r = subprocess.run(['node', os.path.join(REPO, 'scripts', 'msm', 'log_look.mjs'), json.dumps(payload)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f'look not logged: {r.stderr}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def bars(root):
    if root == 'NQ':
        raw = X.nq_raw()
    else:
        st = pd.read_parquet(os.path.join(BF.SM, f'stitched_1m_{root}.parquet'), columns=['contract', 'open', 'high', 'low', 'close', 'trade_date'])
        et = st.index.tz_convert('America/New_York').tz_localize(None); st = st.assign(minute_et=et, clock=et.hour * 60 + et.minute); st['trade_date'] = pd.to_datetime(st['trade_date'])
        raw = st[(st.trade_date >= BF.START) & (st.minute_et <= BF.END)]
    return X.nq_minutes(raw), X.session_levels(raw)


def panel(lo, hi):
    """One row per full cash session in [lo, hi]. Bars and breadth are cut to <= hi BEFORE anything is computed; outcomes exist only for dates >= lo
    (breadth 90 days before lo is read for the causal scale only)."""
    lo, hi = pd.Timestamp(lo), pd.Timestamp(hi); D = None
    for root in ('NQ', 'ES'):
        st, L = bars(root); st = st[(st.trade_date >= lo) & (st.trade_date <= hi) & (st.close_clock == 960)]
        O, C = st.pivot(index='trade_date', columns='clock', values='open'), st.pivot(index='trade_date', columns='clock', values='close')
        d = pd.DataFrame(index=O.index); a = L.adr20.reindex(O.index); d[f'adr_{root}'] = a
        for E in EVENTS:
            d[f'own_{E}_{root}'] = (C[E] - O[E]) / a; d[f'pre_{E}_{root}'] = (O[E] - O[E - 5]) / a; d[f'day_{E}_{root}'] = (O[E - 5] - O[570]) / a
            d[f'y_{E}_{root}'] = (C[LAST] - O[E + 1]) / a; d[f'pts_{E}_{root}'] = C[LAST] - O[E + 1]
            if E + 5 <= LAST:
                d[f'y5_{E}_{root}'] = (C[E + 4] - O[E + 1]) / a
        D = d if D is None else D.join(d, how='inner')
    for sym, p in (('TICK-NYSE', 'ny'), ('TICK-NQ', 'nq')):
        b = BF.load_minutes(sym, ['mean']); b = b[(b.trade_date >= lo - pd.Timedelta(days=90)) & (b.trade_date <= hi)]
        pv = b.pivot(index='trade_date', columns='clock', values='mean'); fr = []
        for E in EVENTS:
            fr.append(pd.DataFrame({'trade_date': pv.index, 'clock': E, 'j': (pv[E] - pv[[E - k for k in range(1, 6)]].mean(axis=1)).to_numpy()}))
        fr = pd.concat(fr, ignore_index=True); fr['z'] = BF.same_clock_z(fr, 'j')      # (x - median) / MAD of the prior 20 sessions, same minute
        for E in EVENTS:
            D[f'j_{p}_{E}'] = fr[fr.clock == E].set_index('trade_date').z.reindex(D.index)
    return D.sort_index()


def scale_own(D, lo):
    """own_E as a causal z too (prior 20 sessions, same minute), so every reading is in the same unit."""
    fr = pd.concat([pd.DataFrame({'trade_date': D.index, 'clock': E, 'v': D[f'own_{E}_{r}'].to_numpy(), 'r': r}) for E in EVENTS for r in ('NQ', 'ES')], ignore_index=True)
    for r in ('NQ', 'ES'):
        f = fr[fr.r == r].reset_index(drop=True); f['z'] = BF.same_clock_z(f, 'v')
        for E in EVENTS:
            D[f'ownz_{E}_{r}'] = f[f.clock == E].set_index('trade_date').z.reindex(D.index)
    return D


def xy(D, reading, E, root, controlled):
    x = D[f'ownz_{E}_{root}'] if reading == 'own' else D[f'{reading}_{E}']
    cols = [D[f'pre_{E}_{root}'], D[f'day_{E}_{root}']] + ([D[f'own_{E}_{root}']] if reading != 'own' else [])
    return x.clip(-6, 6), D[f'y_{E}_{root}'], (cols if controlled else [])


def ols_t(x, y, cols):
    """Slope of y on x with the controls, HC1 standard error (one row a day)."""
    M = pd.concat([x.rename('x'), y.rename('y')] + [c.rename(f'c{i}') for i, c in enumerate(cols)], axis=1).dropna()
    A = np.column_stack([np.ones(len(M)), M.x.to_numpy()] + [M[f'c{i}'].to_numpy() for i in range(len(cols))]); yy = M.y.to_numpy()
    b, *_ = np.linalg.lstsq(A, yy, rcond=None); e = yy - A @ b; XtX = np.linalg.inv(A.T @ A)
    V = XtX @ (A.T * (e ** 2)) @ A @ XtX * len(M) / (len(M) - A.shape[1])
    return float(b[1]), float(b[1] / np.sqrt(V[1, 1])), len(M)


def cell(D, reading, E, root, controlled, split):
    x, y, cols = xy(D, reading, E, root, controlled); b, t, n = ols_t(x, y, cols)
    a, c = D.index < pd.Timestamp(split), D.index >= pd.Timestamp(split)
    return dict(reading=reading, E=E, root=root, controlled=controlled, n=n, beta=b, t=t, t_sub1=ols_t(x[a], y[a], [k[a] for k in cols])[1], t_sub2=ols_t(x[c], y[c], [k[c] for k in cols])[1])


def discover():
    look = log_look(72, 'Closing-auction minute: discovery cells (event + placebo minutes x reading x NQ / ES x raw / controlled), discovery half only', f'{DISC[0]}..{DISC[1]} NQ + ES cash session, TICK-NYSE / TICK-NQ')
    D = scale_own(panel(*DISC), DISC[0]); os.makedirs(OUTD, exist_ok=True)
    rows = [cell(D, r, E, root, c, SPLIT['disc']) for E in EVENTS for r in ('j_ny', 'j_nq', 'own') for root in ('NQ', 'ES') for c in (False, True)]
    T = pd.DataFrame(rows); T.to_parquet(os.path.join(OUTD, 'discovery_cells.parquet'), index=False)
    show = T[T.controlled].pivot_table(index=['reading', 'root'], columns='E', values='t').round(2); show.columns = [f'{c // 60}:{c % 60:02d}' for c in show.columns]
    print('look', look, '| sessions', len(D)); print('t of the slope, controlled (15:30-15:40 = placebo minutes, 15:50 = the event):'); print(show.to_string())
    raw = T[~T.controlled].pivot_table(index=['reading', 'root'], columns='E', values='t').round(2); raw.columns = show.columns; print('raw (no controls):'); print(raw.to_string())
    pre = T[T.controlled & T.apply(lambda r: (r.reading, r.E, r.root) in PRESPEC, axis=1)]
    print('pre-specified cells:'); print(pre[['reading', 'E', 'root', 'n', 'beta', 't', 't_sub1', 't_sub2']].round(3).to_string(index=False))
    # plateau (shown only): the same reading to the 5-minute exit
    for r, E, root in PRESPEC:
        x, _, cols = xy(D, r, E, root, True); print(f'   {r} {E} {root}: to the close of 15:54 instead, t', round(ols_t(x, D[f'y5_{E}_{root}'], cols)[1], 2))
    json.dump(dict(look=look, sessions=len(D)), open(os.path.join(OUTD, 'discovery.json'), 'w'))


def freeze():
    T = pd.read_parquet(os.path.join(OUTD, 'discovery_cells.parquet')); out = []
    for r, E, root in PRESPEC:
        c = T[T.controlled & (T.reading == r) & (T.E == E) & (T.root == root)].iloc[0]
        if abs(c.t) >= T_FREEZE and np.sign(c.t_sub1) == np.sign(c.t) and np.sign(c.t_sub2) == np.sign(c.t) and min(abs(c.t_sub1), abs(c.t_sub2)) >= 1:
            out.append(dict(reading=r, E=int(E), root=root, sign=int(np.sign(c.t)), t_disc=float(c.t)))
    json.dump(out, open(CAND, 'w'), indent=1); print(json.dumps(out)); print('sha256', hashlib.sha256(open(CAND, 'rb').read()).hexdigest())


def money(D, x, sign, E, root='NQ'):
    side = np.where(x >= 1, sign, np.where(x <= -1, -sign, 0)); T = pd.DataFrame({'side': side, 'pts': side * D[f'pts_{E}_{root}'].to_numpy()}, index=D.index)
    T = T[(T.side != 0) & T.pts.notna()]; T['usd'] = T.pts * USD_PT - COST
    return dict(trades=len(T), per_session=len(T) / len(D), usd_per_trade=float(T.usd.mean()), usd_median=float(T.usd.median()), winners=float((T.usd > 0).mean()), total=float(T.usd.sum()),
                total_without_top5=float(T.usd.sum() - T.usd.sort_values(ascending=False).head(5).sum()), by_year={int(k): [int(v['size']), round(float(v['mean']), 2)] for k, v in T.groupby(T.index.year).usd.agg(['size', 'mean']).iterrows()})


def confirm(dry, go):
    if dry == go:
        sys.exit('pass exactly one of --dry (discovery rows) or --go (the ONE confirmation look)')
    cand = json.load(open(CAND)); win, split = (DISC, SPLIT['disc']) if dry else (CONF, SPLIT['conf'])
    if not cand:
        sys.exit('no frozen candidates: nothing to confirm')
    look = log_look(0 if dry else len(cand), ('DRY (discovery rows): ' if dry else 'CONFIRMATION, the one look: ') + f'{len(cand)} frozen closing-auction cells', f'{win[0]}..{win[1]} NQ + ES cash session, TICK-NYSE / TICK-NQ')
    buf_lo = str((pd.Timestamp(win[0]) - pd.Timedelta(days=90)).date())
    D = scale_own(panel(buf_lo, win[1]), win[0])
    D = D[D.index >= pd.Timestamp(win[0])]
    rng = np.random.default_rng(SEED); res = []
    for c in cand:
        r = cell(D, c['reading'], c['E'], c['root'], True, split); x, y, cols = xy(D, c['reading'], c['E'], c['root'], True)
        r['p'] = float(norm.sf(c['sign'] * r['t'])); r['sign'] = c['sign']; r['t_disc'] = c['t_disc']
        # placebo: the reading from a DIFFERENT session (sessions permuted inside 20-session blocks)
        idx = np.arange(len(x)); pl = []
        for _ in range(NPERM):
            perm = np.concatenate([rng.permutation(idx[k:k + 20]) for k in range(0, len(idx), 20)]); pl.append(ols_t(pd.Series(x.to_numpy()[perm], index=x.index), y, cols)[1])
        r['placebo_p'] = float((c['sign'] * np.array(pl) >= c['sign'] * r['t']).mean()); r['subs_same_sign'] = bool(np.sign(r['t_sub1']) == c['sign'] and np.sign(r['t_sub2']) == c['sign'])
        r['money_1MNQ'] = money(D, x, c['sign'], c['E'], 'NQ') if c['root'] == 'NQ' else None; res.append(r)
    order = sorted(range(len(res)), key=lambda i: res[i]['p']); stop = False
    for rank, i in enumerate(order):
        res[i]['holm_alpha'] = 0.05 / (len(res) - rank); ok = (not stop) and res[i]['p'] < res[i]['holm_alpha']; stop = stop or not ok
        res[i]['PASS'] = bool(ok and res[i]['placebo_p'] < 0.05 and res[i]['subs_same_sign'])
    out = dict(look=look, dry=dry, window=list(win), sessions=len(D), candidates_sha256=hashlib.sha256(open(CAND, 'rb').read()).hexdigest(), results=res)
    json.dump(out, open(os.path.join(OUTD, 'confirm_dry.json' if dry else 'confirmation.json'), 'w'), indent=1); print(json.dumps(out, indent=1))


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
