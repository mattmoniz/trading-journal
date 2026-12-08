"""Forced-trader Idea B: margin-call selling the morning after a big down close (register row 403; prereg docs/MARGIN_CALL_MORNING_PREREG_20261208.md, frozen before reading).
Stages: count (predictors only: trigger days, episodes; no outcome) | run (look logged first).
NQ 1-minute bars 2016-10..2025-05-16 only (calib frame), nothing later, no vault.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/margin_call_morning.py count|run"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import break_run_model as BRM  # noqa: E402
import break_run_move_position as MP  # noqa: E402
import vol_control_selling as VC  # noqa: E402
QV = BRM.QV; ROOT = BRM.MAIN_ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'margin_call_morning')
LO = pd.Timestamp('2016-10-01'); USD = lambda g: g * 2 * 941.4 - 3.0  # noqa: E731
REPS = 4000


def daily(B, lo=LO):
    """Per session, PREDICTORS from the cash session (09:30-15:59 bars): RTH close, high, low, contract. Known at 16:00."""
    st = B.clock - 1; R = B[(st >= 570) & (st <= 959)]
    g = R.groupby('trade_date').agg(c=('close', 'last'), h=('high', 'max'), l=('low', 'min'), k=('contract', 'last'), n=('close', 'size'))
    g = g[g.n >= 300]; g.index = pd.to_datetime(g.index)
    r = np.log(g.c).diff(); r[g.k != g.k.shift(1)] = np.nan
    sd = r.rolling(20, min_periods=15).std().shift(1); z = r / sd
    cut = z.rolling(250, min_periods=120).quantile(0.05).shift(1)
    g['z'] = z; g['loc'] = (g.c - g.l) / (g.h - g.l)
    g['trig'] = (z <= cut) & (g['loc'] <= 0.2) & (g.index >= lo)
    ep = np.zeros(len(g), int); last, e = -99, 0
    for i in np.flatnonzero(g.trig.to_numpy()):
        if i - last > 5: e += 1
        ep[i] = e; last = i
    g['ep'] = ep
    return g


def count():
    B = BRM.V.frame('NQ', 'calib'); B = B[B.ns <= BRM.CUTOFF_NS]; g = daily(B)
    print(json.dumps(dict(sessions=int((g.index >= LO).sum()), triggers=int(g.trig.sum()), episodes=int(g.ep.max()), by_year=g[g.trig].index.year.value_counts().sort_index().to_dict(),
                          down_z_only=int(((g.z <= g.z.rolling(250, min_periods=120).quantile(0.05).shift(1)) & (g.index >= LO)).sum()))))


def morning(B):
    """OUTCOMES: per session the 09:30 open, the 09:59 close, the 10:29 close, and the prior RTH close (for the overnight)."""
    st = B.clock - 1; M = B[(st >= 570) & (st <= 629)]
    g = M.groupby('trade_date').agg(o=('open', 'first'), c=('close', 'last'), k0=('contract', 'first'), k1=('contract', 'last'), n=('close', 'size'))
    h = B[(st >= 570) & (st <= 599)].groupby('trade_date').close.last()
    g = g[(g.k0 == g.k1) & (g.n >= 50)]; g.index = pd.to_datetime(g.index); h.index = pd.to_datetime(h.index); g['c30'] = h
    return g


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='margin_call_morning_20261208', dataWindow='2016-10..2025-05-16 NQ 1-minute bars (calib frame); nothing later', kind='EXPLORE', tests=2,
                            script='scripts/edge_plan/margin_call_morning.py', prereg='docs/MARGIN_CALL_MORNING_PREREG_20261208.md', ref='margin call morning 20261208',
                            label='forced-trader Idea B: after a big down close near the low, short NQ 09:30-10:30 next morning (design 1) and down-size vs next first hour over all days (design 2); Holm over 2', notes={}))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    B = BRM.V.frame('NQ', 'calib'); B = B[B.ns <= BRM.CUTOFF_NS].reset_index(drop=True); A = MP.adr20_table(B)
    g = daily(B); M = morning(B); days = g.index; nxt = pd.Series(days[1:].append(pd.DatetimeIndex([pd.NaT])), index=days)
    D = pd.DataFrame(dict(nd=nxt, trig=g.trig, ep=g.ep, z=g.z, c=g.c, k=g.k)); D = D[D.index >= LO]
    D['adr'] = D.nd.map(A); D['fh'] = D.nd.map((M.c - M.o)); D['h1'] = D.nd.map(M.c30 - M.o); D['h2'] = D.nd.map(M.c - M.c30)
    D['on'] = D.nd.map(M.o) - D.c; D.loc[D.nd.map(M.k0) != D.k, 'on'] = np.nan
    for x in ('fh', 'h1', 'h2', 'on'):
        D[x] = D[x] / D.adr
    D = D[np.isfinite(D.fh) & np.isfinite(D.adr)]
    res = dict(look=int(open(mk).read().strip()), n_days=int(len(D)), triggers=int(D.trig.sum()), episodes=int(D[D.trig].ep.nunique()))
    rng = np.random.default_rng(1)
    s = -D.fh.to_numpy(); t = D.trig.to_numpy(); ev, base, ep = s[t], s[~t], D.ep.to_numpy()[t]
    obs = ev.mean() - base.mean(); eps = np.unique(ep); by = {k: ev[ep == k] for k in eps}; d = []
    for _ in range(REPS):
        x = np.concatenate([by[k] for k in rng.choice(eps, len(eps))]); st_ = rng.integers(0, len(base) - 10, len(base) // 10 + 1); y = base[(st_[:, None] + np.arange(10)).ravel()[:len(base)]]; d.append(x.mean() - y.mean())
    d = np.array(d); p1 = float(min(1, (np.abs(d - d.mean()) >= abs(obs)).mean()))
    half = D.index[len(D) // 2]; hv = [float(s[t & (D.index < half)].mean() - s[~t & (D.index < half)].mean()), float(s[t & (D.index >= half)].mean() - s[~t & (D.index >= half)].mean())]
    res['design1'] = dict(short_after_trigger_adr=round(float(ev.mean()), 4), short_other_adr=round(float(base.mean()), 4), diff=round(float(obs), 4), ci90=[round(float(v), 4) for v in np.quantile(obs + d - d.mean(), [.05, .95])],
                          p=round(p1, 4), halves=[round(v, 4) for v in hv], usd_short_after_trigger=round(USD(float(ev.mean())), 1), win=round(float((ev > 0).mean()), 3))
    res['d1_desc'] = dict(first_half_hour_short=round(float(-D.h1[t].mean()), 4), second_half_hour_short=round(float(-D.h2[t].mean()), 4), overnight_after_trigger=round(float(D.on[t].mean()), 4), overnight_other=round(float(D.on[~t].mean()), 4))
    X = np.minimum(D.z.to_numpy(), 0); Y = D.fh.to_numpy(); m = np.isfinite(X) & np.isfinite(Y); x2, y2 = X[m], Y[m]; obs2 = float(np.corrcoef(x2, y2)[0, 1]); dd = []
    for _ in range(REPS):
        st_ = rng.integers(0, len(x2) - 20, len(x2) // 20 + 1); i = (st_[:, None] + np.arange(20)).ravel()[:len(x2)]; dd.append(np.corrcoef(x2[i], y2[i])[0, 1])
    dd = np.array(dd); p2 = float(min(1, (np.abs(dd - dd.mean()) >= abs(obs2)).mean())); hm = D.index[m] < half
    res['design2'] = dict(n=int(m.sum()), corr=round(obs2, 4), ci90=[round(float(v), 4) for v in np.quantile(obs2 + dd - dd.mean(), [.05, .95])], p=round(p2, 4),
                          halves=[round(float(np.corrcoef(x2[hm], y2[hm])[0, 1]), 4), round(float(np.corrcoef(x2[~hm], y2[~hm])[0, 1]), 4)])
    ps = sorted([('design1', p1), ('design2', p2)], key=lambda q: q[1])
    for i, (k, p) in enumerate(ps): res[k]['p_holm'] = round(min(1.0, max(ps[j][1] * (2 - j) for j in range(i + 1))), 4)
    res['design1']['shown'] = bool(res['design1']['p_holm'] < 0.05 and obs > 0 and all(v > 0 for v in hv))
    res['design2']['shown'] = bool(res['design2']['p_holm'] < 0.05 and obs2 > 0 and all(v > 0 for v in res['design2']['halves']))
    json.dump(res, open(rp, 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    {'count': count, 'run': run}[sys.argv[1]]()
