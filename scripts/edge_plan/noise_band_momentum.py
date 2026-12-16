#!/usr/bin/env python3
"""Row 500 (docs/NOISE_BAND_MOMENTUM_PREREG_20261213.md): the published whole-day trend rule, unchanged, on one micro NQ and one micro ES.
Source, read first-hand: Zarattini, Aziz & Barbon, 'Beat the Market: An Effective Intraday Momentum Strategy for S&P500 ETF (SPY)' (Swiss Finance Institute
RP 24-97, Feb 2025 version), section 2 and 3 (VM = 1, 14 days, checks at HH:00 / HH:30 from 10:00, stop = current band or VWAP, flat at the close).
  move[d, T]  = | price[d, T] / open[d, 09:30] - 1 |        price at T = close of the bar that STARTS at T - 1 min (the last trade known at T; cv-118)
  sigma[d, T] = mean of move over the 14 prior full sessions
  UB = max(open, yesterday's 16:00 close) x (1 + sigma);  LB = min(open, yesterday's close) x (1 - sigma)      (no gap term across a contract roll)
  at T in 10:00, 10:30 ... 15:30:  flat -> long if price > UB, short if price < LB
                                   long -> short if price < LB (reverse); else out if price < max(UB, VWAP)        (short: mirror)
  orders fill at the OPEN of the bar that starts at T; anything still open is closed at the close of the 15:59 bar.
  VWAP = session VWAP from 09:30, typical price (H + L + C) / 3, through the bar that starts at T - 1.
One contract, fixed (the paper's volatility sizing is shown beside in ADR20 units). Counted: mean net dollars a session on 1 MNQ and on 1 MES, 2 one-sided tests,
Holm 0.10. Stages: selftest | counts (no signed outcome) | run. Explore years only: 2016-09..2025-05-16."""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import screen_lib as L  # noqa: E402
import validate as QV  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
FAMILY = CLAIM = 'noise_band_momentum_20261213'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'noise_band_momentum')
LO, HI, HALF = {'NQ': '2016-09-09', 'ES': '2016-09-09'}, '2025-05-16', '2021-01-01'
SPEC = json.load(open(os.path.join(ROOT, 'scripts', 'quant', 'contract_specs.json')))['roots']
N_LOOK, VM, CHECKS, M0, NB, MIN_BARS = 14, 1.0, list(range(600, 931, 30)), 570, 390, 380


def spec(root):
    m, fee = SPEC[root]['micro'], SPEC[root]['prop_lucid']['fee_per_side_usd']; tu = m['tick'] * m['usd_per_point']
    return dict(tick=m['tick'], usd=m['usd_per_point'], cost=2 * tu + 2 * fee, ladder=[2 * tu + 2 * fee, 4 * tu + 2 * fee, 6 * tu + 2 * fee])


def load(root):
    """RTH minutes as day x minute arrays (prices in points). Days come from screen_lib.load (its guards: nothing after 2025-05-16, nothing in the vault, thin-front
    days dropped); volume is read from the same stitched file and joined on the bar's start time."""
    B = L.load(root, LO[root], HI)
    v = pd.read_parquet(os.path.join(L.V.STITCHED, f'stitched_1m_{root}.parquet'), columns=['volume'], filters=[('trade_date', '>=', pd.Timestamp(LO[root])), ('trade_date', '<=', pd.Timestamp(HI))])
    vi = pd.DatetimeIndex(v.index); vi = (vi.tz_localize('UTC') if vi.tz is None else vi.tz_convert('UTC')).as_unit('ns')
    B['volume'] = pd.Series(v.volume.to_numpy(), index=vi.asi8).reindex(B.ns.to_numpy()).to_numpy(); assert B.volume.notna().all()
    return grid(B, L.TICK[root] if root in L.TICK else SPEC[root]['micro']['tick'])


def grid(B, tick):
    R = B[(B.et >= M0) & (B.et < M0 + NB)]; days = np.sort(R.trade_date.unique()); di = np.searchsorted(days, R.trade_date.to_numpy()); mi = (R.et - M0).to_numpy()
    A = {k: np.full((len(days), NB), np.nan) for k in ('open', 'high', 'low', 'close', 'volume')}
    for k in A: A[k][di, mi] = R[k].to_numpy() * (1.0 if k == 'volume' else tick)
    con = pd.Series(R.contract.to_numpy()).groupby(di).first().to_numpy(); nb = np.bincount(di, minlength=len(days))
    return dict(days=pd.DatetimeIndex(days), contract=con, nbars=nb, **A)


def features(g):
    """Per day and check: price, exec price, sigma, UB, LB, VWAP; plus the session's last close and usable flag. Causal: day d uses days before d only."""
    C = pd.DataFrame(g['close']).ffill(axis=1).to_numpy(); O, H, Lo, V = g['open'], g['high'], g['low'], np.nan_to_num(g['volume'])
    open0 = O[:, 0]; usable = (g['nbars'] >= MIN_BARS) & np.isfinite(open0)
    ks = np.array([c - M0 for c in CHECKS]); price = C[:, ks - 1]; ex = np.where(np.isfinite(O[:, ks]), O[:, ks], price)
    move = np.abs(price / open0[:, None] - 1.0); mv = pd.DataFrame(np.where(usable[:, None], move, np.nan))
    u_idx = np.flatnonzero(usable); roll = mv.iloc[u_idx].rolling(N_LOOK, min_periods=N_LOOK).mean().shift(1)
    sigma = np.full(move.shape, np.nan); sigma[u_idx] = roll.to_numpy()
    last_close = np.array([C[d, np.flatnonzero(np.isfinite(g['close'][d]))[-1]] if g['nbars'][d] else np.nan for d in range(len(open0))])
    pc = np.r_[np.nan, last_close[:-1]]; same = np.r_[False, g['contract'][1:] == g['contract'][:-1]]; pc = np.where(same, pc, np.nan)
    hi_ref, lo_ref = np.where(np.isfinite(pc), np.maximum(open0, pc), open0), np.where(np.isfinite(pc), np.minimum(open0, pc), open0)
    UB, LB = hi_ref[:, None] * (1 + VM * sigma), lo_ref[:, None] * (1 - VM * sigma)
    tp = (np.nan_to_num(H) + np.nan_to_num(Lo) + np.nan_to_num(g['close'])) / 3.0; cv, cpv = np.cumsum(V, axis=1), np.cumsum(tp * V, axis=1)
    with np.errstate(invalid='ignore', divide='ignore'): vw = (cpv / cv)[:, ks - 1]
    ok = usable & np.isfinite(sigma).all(axis=1)
    return dict(price=price, ex=ex, sigma=sigma, UB=UB, LB=LB, vwap=vw, final=C[:, NB - 1], open0=open0, ok=ok, usable=usable)


def walk(F, d):
    """One session's trades: list of (side, entry check, entry px, exit check or -1 for the close, exit px, reason)."""
    pos, ent_k, ent_px, out = 0, -1, np.nan, []
    for k in range(len(CHECKS)):
        p, ub, lb, vw, x = F['price'][d, k], F['UB'][d, k], F['LB'][d, k], F['vwap'][d, k], F['ex'][d, k]
        want = pos
        if pos == 0:
            want = 1 if p > ub else -1 if p < lb else 0
        elif pos == 1:
            want = -1 if p < lb else 0 if p < max(ub, vw) else 1
        else:
            want = 1 if p > ub else 0 if p > min(lb, vw) else -1
        if want != pos:
            if pos != 0: out.append((pos, ent_k, ent_px, k, x, 'reverse' if want != 0 else 'stop'))
            if want != 0: ent_k, ent_px = k, x
            pos = want
    if pos != 0: out.append((pos, ent_k, ent_px, -1, F['final'][d], 'close'))
    return out


def trades(g, F):
    rows = []
    for d in np.flatnonzero(F['ok']):
        for side, ek, epx, xk, xpx, why in walk(F, d):
            rows.append((g['days'][d], side, CHECKS[ek], epx, CHECKS[xk] if xk >= 0 else 960, xpx, why, side * (xpx - epx)))
    return pd.DataFrame(rows, columns=['day', 'side', 'entry_min', 'entry', 'exit_min', 'exit', 'why', 'pts'])


def adr20(g, F):
    r = pd.Series(np.nanmax(g['high'], axis=1) - np.nanmin(g['low'], axis=1)).where(F['usable']); return r.shift(1).rolling(20, min_periods=15).mean().to_numpy()


def daily(g, F, T, sp, cost=None):
    cost = sp['cost'] if cost is None else cost; days = g['days'][F['ok']]; net = (T.pts * sp['usd'] - cost).groupby(T.day).sum().reindex(days).fillna(0.0)
    return net


def stats(x, days):
    x = np.asarray(x, float); h = pd.DatetimeIndex(days) < pd.Timestamp(HALF); t = QV.hac_mean_test(x); eq = np.cumsum(x); dd = float((np.maximum.accumulate(np.r_[0, eq])[1:] - eq).max())
    return dict(n_days=int(len(x)), mean=float(x.mean()), t=t['t'], p_one=t['p_one'], boot_p=QV.stationary_boot_p(x, reps=5000, seed=11), ci90=QV.block_ci(x, 0.90), halves=[float(x[h].mean()), float(x[~h].mean())],
                total=float(x.sum()), sd=float(x.std(ddof=1)), sharpe_annual=float(x.mean() / x.std(ddof=1) * np.sqrt(252)), max_drawdown=dd, worst_day=float(x.min()), best_day=float(x.max()), up_days=float((x > 0).mean()),
                zero_days=float((x == 0).mean()), by_year={str(y): [int((pd.DatetimeIndex(days).year == y).sum()), round(float(x[pd.DatetimeIndex(days).year == y].sum()), 0)] for y in sorted(set(pd.DatetimeIndex(days).year))})


def measure(root):
    g = load(root); F = features(g); T = trades(g, F); sp = spec(root); days = g['days'][F['ok']]; net = daily(g, F, T, sp); A = pd.Series(adr20(g, F), index=g['days']).reindex(days)
    gross_pts = T.pts.groupby(T.day).sum().reindex(days).fillna(0.0); r = stats(net.to_numpy(), days)
    w, l = T.pts[T.pts > 0], T.pts[T.pts <= 0]
    r.update(root=root, cost_usd=sp['cost'], trades=int(len(T)), trades_per_day=float(len(T) / len(days)), hit=float((T.pts > 0).mean()), avg_win_pts=float(w.mean()), avg_loss_pts=float(l.mean()), mean_pts_trade=float(T.pts.mean()),
             net_usd_trade=float(T.pts.mean() * sp['usd'] - sp['cost']), mean_adr_day=float((gross_pts / A).dropna().mean()), adr_t=QV.hac_mean_test((gross_pts / A).dropna().to_numpy())['t'],
             ladder_mean_day={f'{c:g}': float(daily(g, F, T, sp, c).mean()) for c in sp['ladder']}, long=dict(n=int((T.side > 0).sum()), pts=float(T.pts[T.side > 0].mean())), short=dict(n=int((T.side < 0).sum()), pts=float(T.pts[T.side < 0].mean())),
             by_exit={k: [int(v.size), round(float(v.mean()), 2)] for k, v in T.groupby('why').pts}, by_entry_min={str(k): [int(v.size), round(float(v.mean()), 2)] for k, v in T.groupby('entry_min').pts},
             by_dow={str(k): round(float(v), 2) for k, v in net.groupby(pd.DatetimeIndex(days).dayofweek).mean().items()})
    return r, T, net


def counts():
    """No signed outcome: sessions, entries a day, share of sessions with a trade, time in the market, the spread of a session's result (its sd), what the test finds, the cost."""
    os.makedirs(OUT, exist_ok=True); res = {}
    for root in ('NQ', 'ES'):
        g = load(root); F = features(g); T = trades(g, F); sp = spec(root); days = g['days'][F['ok']]; net = daily(g, F, T, sp)
        res[root] = dict(sessions=int(len(g['days'])), usable=int(F['usable'].sum()), tested=int(len(days)), first=str(days.min().date()), last=str(days.max().date()), trades=int(len(T)), trades_per_day=round(len(T) / len(days), 2),
                         days_with_trade=round(float(T.day.nunique() / len(days)), 3), long_share=round(float((T.side > 0).mean()), 3), median_hold_min=float((T.exit_min - T.entry_min).median()), cost_usd=sp['cost'],
                         sd_day_usd=round(float(net.std()), 1), finds_80pct_usd_day=round(float(2.49 * net.std() / np.sqrt(len(days))), 2), abs_trade_pts_median=round(float(T.pts.abs().median()), 2))
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ and ES 1-minute bars; nothing later', kind='EXPLORE', tests=2,
                            script='scripts/edge_plan/noise_band_momentum.py', prereg='docs/NOISE_BAND_MOMENTUM_PREREG_20261213.md', claimSlug=CLAIM, ref='noise band momentum 20261213',
                            label='Row 500: the published noise-band intraday trend rule (Zarattini, Aziz, Barbon), unchanged, on 1 MNQ and 1 MES: mean net dollars a session, 2 counted one-sided tests'))], cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    res = dict(look=int(open(mk).read().strip()))
    for root in ('NQ', 'ES'):
        res[root], T, net = measure(root); T.to_parquet(os.path.join(OUT, f'trades_{root}.parquet')); net.rename('net').to_frame().to_parquet(os.path.join(OUT, f'daily_{root}.parquet'))
    hp = QV.holm([res['NQ']['p_one'], res['ES']['p_one']])
    for root, p in zip(('NQ', 'ES'), hp):
        r = res[root]; r['holm_p'] = float(p); both = all(h > 0 for h in r['halves'])
        r['verdict'] = 'PASS' if (p <= 0.10 and r['mean'] > 0 and both) else 'LEAN' if (r['p_one'] <= 0.10 and r['mean'] > 0 and both) else 'NOT SHOWN'
    json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


def synth_day(path, vol=100.0):
    """A one-day grid from a minute close path (390 values)."""
    c = np.asarray(path, float); o = np.r_[c[0], c[:-1]]
    return o, np.maximum(o, c), np.minimum(o, c), c, np.full(NB, vol)


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    rng = np.random.default_rng(4); nd = 40; days = pd.bdate_range('2020-01-02', periods=nd); A = {k: np.full((nd, NB), np.nan) for k in ('open', 'high', 'low', 'close', 'volume')}; px = 10000.0
    for d in range(nd):
        path = px + np.cumsum(rng.normal(0, 2.0, NB))
        if d == 30: path = px + np.linspace(0, 300, NB)                      # a one-way up day
        if d == 31: path = px + np.r_[np.linspace(0, 150, 120), np.linspace(150, -100, 270)]   # up, then a full reversal
        for k, v in zip(('open', 'high', 'low', 'close', 'volume'), synth_day(path)): A[k][d] = v
        px = path[-1]
    g = dict(days=days, contract=np.array(['X'] * nd), nbars=np.full(nd, NB), **A); F = features(g)
    d, k = 20, 3; T_min = CHECKS[k] - M0
    chk('price at a check = close of the bar that starts one minute before it', F['price'][d, k] == A['close'][d, T_min - 1] and F['ex'][d, k] == A['open'][d, T_min])
    mv = np.abs(A['close'][d - 14:d, T_min - 1] / A['open'][d - 14:d, 0] - 1).mean(); chk('sigma = mean |move from the open| over the 14 sessions BEFORE the day', abs(F['sigma'][d, k] - mv) < 1e-12)
    hi = max(A['open'][d, 0], A['close'][d - 1, -1]); lo = min(A['open'][d, 0], A['close'][d - 1, -1])
    chk('bands: max / min of the open and yesterday\'s close, times (1 +- sigma)', abs(F['UB'][d, k] - hi * (1 + mv)) < 1e-9 and abs(F['LB'][d, k] - lo * (1 - mv)) < 1e-9)
    tp = (A['high'][d, :T_min] + A['low'][d, :T_min] + A['close'][d, :T_min]) / 3; chk('VWAP runs from 09:30 through the bar before the check', abs(F['vwap'][d, k] - tp.mean()) < 1e-9)
    chk('the first 14 sessions are not traded', not F['ok'][:14].any() and F['ok'][14:].all())
    w30 = walk(F, 30); chk('one-way up day: one long from 10:00 held to the close', len(w30) == 1 and w30[0][0] == 1 and w30[0][1] == 0 and w30[0][5] == 'close' and w30[0][4] == A['close'][30, -1])
    w31 = walk(F, 31); chk('up then reversal: the long is stopped at a half-hour check, later a short', w31[0][0] == 1 and w31[0][5] in ('stop', 'reverse') and any(t[0] == -1 for t in w31))
    T = trades(g, F); chk('points = side x (exit - entry); entries only on the half hour', np.allclose(T.pts, T.side * (T.exit - T.entry)) and set(T.entry_min) <= set(CHECKS))
    g2 = dict(g); g2['contract'] = g['contract'].copy(); g2['contract'][d:] = 'Y'; F2 = features(g2); chk('no gap term across a contract change', abs(F2['UB'][d, k] - A['open'][d, 0] * (1 + mv)) < 1e-9)
    sp = dict(usd=2.0, cost=2.0); net = daily(g, F, T, sp); chk('a session\'s dollars = sum of (points x 2 - cost); no-trade sessions are zero', abs(net.sum() - (T.pts * 2 - 2).sum()) < 1e-9 and len(net) == int(F['ok'].sum()))
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'run': run}[sys.argv[1]]()
