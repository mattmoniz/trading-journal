"""Volatility-control selling (Idea A of the forced-trader plan; register row 400; prereg docs/VOL_CONTROL_PREREG_20261208.md, frozen before any outcome read).
Design 1: after an ES volatility-jump day, short NQ 15:00-16:00 on the next 3 sessions vs the same hour on other days (episode bootstrap).
Design 2: every day, the forced cut X = 1 - sd20(before) / sd20(incl. the day) vs the NQ 15:50-15:59 return over the next 3 sessions (block bootstrap correlation).
Holm over the two. NQ 2016-10..2025-05-16 only, nothing later, no vault.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vol_control_selling.py selftest|run"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import break_run_model as BRM  # noqa: E402
import break_run_move_position as MP  # noqa: E402
QV = BRM.QV
ROOT = BRM.MAIN_ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'vol_control_selling')
LO, HI = pd.Timestamp('2016-10-01'), pd.Timestamp('2025-05-16')
USD = lambda g: g * 2 * 941.4 - 3.0  # noqa: E731
REPS, SEED = 4000, 1


def es_table(D=None, lo=LO):
    """ES daily: return, z, trigger, forced cut. Uses closes through day t only. D (trade_date, close, contract) defaults to the day cards; row 404's vault look passes vault ES closes."""
    if D is None:
        C = pd.read_parquet(os.path.join(ROOT, 'scratch', 'day_cards', 'cards.parquet'))
        D = C[(C.market == 'ES') & (C.trade_date <= HI)]
    D = D.sort_values('trade_date').reset_index(drop=True)
    r = np.log(D.close).diff(); r[D.contract != D.contract.shift(1)] = np.nan
    sd_b = r.rolling(20, min_periods=15).std().shift(1); sd_a = r.rolling(20, min_periods=15).std()
    z = (r / sd_b).abs(); cut = z.rolling(250, min_periods=120).quantile(0.95).shift(1)
    D['ret'] = r; D['trig'] = ((z >= cut) & D.trade_date.ge(lo)).to_numpy(); D['X'] = 1 - sd_b / sd_a
    ep, last, e = np.zeros(len(D), int), -99, 0
    for i in np.flatnonzero(D.trig.to_numpy()):
        if i - last > 5:
            e += 1
        ep[i] = e; last = i
    D['episode'] = ep
    return D[['trade_date', 'ret', 'trig', 'X', 'episode']]


def windows(B, A):
    """Per NQ session: long return (points / ADR20) over bars starting [a, b] minute (clock = start + 1), same contract only."""
    out = {}
    for nm, a, b in (('hour', 900, 959), ('last10', 950, 959), ('c1559', 959, 959)):
        S = B[(B.clock >= a + 1) & (B.clock <= b + 1)]
        g = S.groupby('trade_date').agg(o=('open', 'first'), c=('close', 'last'), k0=('contract', 'first'), k1=('contract', 'last'), n=('clock', 'size'))
        g = g[(g.k0 == g.k1) & (g.n >= (b - a + 1) * 0.8)]
        if nm == 'c1559':
            out['close'] = g.c; out['ctr'] = g.k1
        else:
            out[nm] = (g.c - g.o)
    W = pd.DataFrame(out); W.index = pd.to_datetime(W.index); W['adr'] = W.index.map(A)
    for nm in ('hour', 'last10'):
        W[nm] = W[nm] / W.adr
    return W


def boot_diff(ev, ev_ep, base, rng):
    eps = np.unique(ev_ep); by = {k: ev[ev_ep == k] for k in eps}; d = []
    nb = len(base); blk = 10
    for _ in range(REPS):
        pick = rng.choice(eps, len(eps)); x = np.concatenate([by[k] for k in pick])
        st = rng.integers(0, nb - blk, nb // blk + 1); y = base[(st[:, None] + np.arange(blk)).ravel()[:nb]]
        d.append(x.mean() - y.mean())
    return np.array(d)


def boot_corr(x, y, rng, blk=20):
    n = len(x); d = []
    for _ in range(REPS):
        st = rng.integers(0, n - blk, n // blk + 1); i = (st[:, None] + np.arange(blk)).ravel()[:n]; d.append(np.corrcoef(x[i], y[i])[0, 1])
    return np.array(d)


def p2(d, obs):
    """two-sided p: share of the bootstrap distribution centred at 0 at least as far out as obs."""
    c = d - d.mean(); return float(min(1.0, (np.abs(c) >= abs(obs)).mean()))


def selftest():
    ok = []
    x = np.arange(100, dtype=float); ok.append(('p2 of a centred value is ~1', p2(x, 0.0) == 1.0))
    ok.append(('p2 of a far value is 0', p2(x, 1e6) == 0.0))
    E = pd.DataFrame(dict(close=[100, 101, 99, 102.], contract=['A', 'A', 'B', 'B']))
    r = np.log(E.close).diff(); r[E.contract != E.contract.shift(1)] = np.nan
    ok.append(('no return across a roll', np.isnan(r[2]) and np.isfinite(r[3])))
    for nm, v in ok:
        print('PASS' if v else 'FAIL', nm)
    sys.exit(0 if all(v for _, v in ok) else 1)


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='vol_control_20261208', dataWindow='2016-10..2025-05-16 NQ 1-minute bars + ES daily closes (day cards); nothing later', kind='EXPLORE', tests=2,
                            script='scripts/edge_plan/vol_control_selling.py', prereg='docs/VOL_CONTROL_PREREG_20261208.md', ref='vol control selling 20261208',
                            label='forced-trader Idea A: volatility-control selling after an ES vol jump; design 1 (trigger -> short NQ last hour x3 days) and design 2 (forced cut vs last 10 minutes, all days); Holm over 2', notes={}))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    E = es_table()
    B = BRM.V.frame('NQ', 'calib'); B = B[B.ns <= BRM.CUTOFF_NS].reset_index(drop=True); A = MP.adr20_table(B)
    W = windows(B, A); W = W[(W.index >= LO) & (W.index <= HI) & np.isfinite(W.adr)]
    days = W.index.to_numpy(); pos = {d: i for i, d in enumerate(days)}
    E = E[E.trade_date.isin(W.index) | E.trig].reset_index(drop=True)
    # map each ES day t to the NQ session index of t (same calendar trade_date)
    E['i'] = E.trade_date.map(pos)
    res = dict(look=int(open(mk).read().strip()), n_days=int(len(W)), triggers=int(E.trig.sum()), episodes=int(E.episode.max()))
    rng = np.random.default_rng(SEED)

    # ---- design 1
    fol, fol_ep, fol_up = {}, {}, {}
    for _, row in E[E.trig & E.i.notna()].iterrows():
        for k in (1, 2, 3):
            j = int(row.i) + k
            if j < len(days) and j not in fol:
                fol[j] = 1; fol_ep[j] = int(row.episode); fol_up[j] = bool(row.ret > 0)
    fj = np.array(sorted(fol)); is_f = np.zeros(len(days), bool); is_f[fj] = True
    short_h = -W.hour.to_numpy(); ok = np.isfinite(short_h)
    ev_m = is_f & ok; base_m = ~is_f & ok
    ev, base = short_h[ev_m], short_h[base_m]; ev_ep = np.array([fol_ep[j] for j in np.flatnonzero(ev_m)])
    obs1 = ev.mean() - base.mean(); d1 = boot_diff(ev, ev_ep, base, rng); p1 = p2(d1, obs1)
    half = days[len(days) // 2]
    h1 = [float(short_h[ev_m & (days < half)].mean() - short_h[base_m & (days < half)].mean()), float(short_h[ev_m & (days >= half)].mean() - short_h[base_m & (days >= half)].mean())]
    res['design1'] = dict(n_follow=int(ev_m.sum()), n_base=int(base_m.sum()), short_follow_adr=round(float(ev.mean()), 4), short_base_adr=round(float(base.mean()), 4),
                          diff_adr=round(float(obs1), 4), ci90=[round(float(v), 4) for v in np.quantile(obs1 + d1 - d1.mean(), [.05, .95])], p=round(p1, 4),
                          halves=[round(v, 4) for v in h1], usd_follow_short=round(USD(float(ev.mean())), 1), usd_base_short=round(USD(float(base.mean())), 1))
    # description
    upm = np.array([fol_up.get(j, False) for j in range(len(days))])
    s10 = -W.last10.to_numpy()
    res['d1_desc'] = dict(
        up_triggers_short_hour_adr=round(float(short_h[ev_m & upm].mean()), 4), up_n=int((ev_m & upm).sum()),
        down_triggers_short_hour_adr=round(float(short_h[ev_m & ~upm].mean()), 4), down_n=int((ev_m & ~upm).sum()),
        last10_short_follow=round(float(np.nanmean(s10[is_f])), 4), last10_short_base=round(float(np.nanmean(s10[~is_f])), 4))
    cl, ctr, adr = W.close.to_numpy(), W.ctr.to_numpy(), W.adr.to_numpy(); hold, buy = [], []
    for _, row in E[E.trig & E.i.notna()].iterrows():
        i = int(row.i)
        if i + 3 < len(days) and ctr[i] == ctr[i + 3]:
            hold.append(-(cl[i + 3] - cl[i]) / adr[i + 1])
        for k in (21, 22, 23):
            if i + k < len(days) and np.isfinite(W.hour.iloc[i + k]):
                buy.append(W.hour.iloc[i + k])
    res['d1_desc'].update(hold3_short_adr=round(float(np.mean(hold)), 4), hold3_n=len(hold), hold3_usd=round(USD(float(np.mean(hold))), 1),
                          buyback_long_hour_adr=round(float(np.mean(buy)), 4), buyback_n=len(buy), base_long_hour_adr=round(float(-base.mean()), 4))

    # ---- design 2
    X = np.full(len(days), np.nan); X[E.i.dropna().astype(int).to_numpy()] = E.loc[E.i.notna(), 'X'].to_numpy()
    def fwd(v):
        f = np.full(len(days), np.nan)
        for i in range(len(days) - 3):
            f[i] = np.nanmean(v[i + 1:i + 4]) if np.isfinite(v[i + 1:i + 4]).any() else np.nan
        return f
    Y10, Yh = fwd(W.last10.to_numpy()), fwd(W.hour.to_numpy())
    m2 = np.isfinite(X) & np.isfinite(Y10); x2, y2 = X[m2], Y10[m2]
    obs2 = float(np.corrcoef(x2, y2)[0, 1]); dd = boot_corr(x2, y2, rng); pp2 = p2(dd, obs2)
    hm = days[m2] < half
    res['design2'] = dict(n=int(m2.sum()), corr=round(obs2, 4), ci90=[round(float(v), 4) for v in np.quantile(obs2 + dd - dd.mean(), [.05, .95])], p=round(pp2, 4),
                          halves=[round(float(np.corrcoef(x2[hm], y2[hm])[0, 1]), 4), round(float(np.corrcoef(x2[~hm], y2[~hm])[0, 1]), 4)])
    mh = np.isfinite(X) & np.isfinite(Yh)
    q = pd.qcut(x2, 5, labels=False)
    res['d2_desc'] = dict(hour_corr=round(float(np.corrcoef(X[mh], Yh[mh])[0, 1]), 4),
                          last10_long_by_X_fifth=[round(float(y2[q == k].mean()), 5) for k in range(5)],
                          X_fifth_cuts=[round(float(v), 4) for v in np.quantile(x2, [.2, .4, .6, .8])])
    # Holm over 2
    ps = sorted([('design1', p1), ('design2', pp2)], key=lambda t: t[1]); holm = {}
    for r_, (nm, p) in enumerate(ps):
        holm[nm] = min(1.0, max(ps[k][1] * (2 - k) for k in range(r_ + 1)))
    for nm in holm:
        res[nm]['p_holm'] = round(holm[nm], 4)
    res['design1']['shown'] = bool(holm['design1'] < 0.05 and obs1 > 0 and all(v > 0 for v in h1))
    res['design2']['shown'] = bool(holm['design2'] < 0.05 and obs2 < 0 and all(v < 0 for v in res['design2']['halves']))
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    print(json.dumps(res, indent=1, default=str))


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1]]()
