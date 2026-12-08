"""Row 400: the ONE look at the held-back months for the vol-control last-10-minutes rule (prereg docs/VOL_CONTROL_PREREG_20261208.md, last section).
Stages: check (explore window only: ES minute closes == day-card closes, and the rule reproduces look 1086 exactly) | spend (2025-05-17..2026-12-07, once).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vol_control_held.py check|spend"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import vol_control_selling as VC  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402   load(root, a, b, held): the only path that may open the held-back year
BRM, MP, QV = VC.BRM, VC.MP, VC.QV
OUT = VC.OUT; HELD = ('2025-05-17', '2026-12-07'); EXP = ('2016-10-01', '2025-05-16'); FAMILY = 'vol_control_20261208'


def es_daily(B):
    g = B.groupby('trade_date').agg(close=('close', 'last'), contract=('contract', 'last')).reset_index(); g['trade_date'] = pd.to_datetime(g.trade_date); return g


def X_of(D):
    D = D.sort_values('trade_date').reset_index(drop=True); r = np.log(D.close).diff(); r[D.contract != D.contract.shift(1)] = np.nan
    sd_b = r.rolling(20, min_periods=15).std().shift(1); sd_a = r.rolling(20, min_periods=15).std(); return pd.Series((1 - sd_b / sd_a).to_numpy(), index=D.trade_date)


def rule(ESd, B, lo, hi):
    W = VC.windows(B, MP.adr20_table(B)); W = W[(W.index >= pd.Timestamp(EXP[0])) & np.isfinite(W.adr)]; days = W.index; n = len(days)
    X = X_of(ESd).reindex(days).to_numpy(); L10 = W.last10.to_numpy()
    Xs = pd.Series(X, index=days); Sx = Xs.shift(1).rolling(3, min_periods=2).mean()
    qh = Sx.rolling(250, min_periods=120).quantile(0.8).shift(1); ql = Sx.rolling(250, min_periods=120).quantile(0.2).shift(1)
    side = np.where(Sx > qh, -1, np.where(Sx < ql, 1, 0)); usd = side * L10 * 2 * 941.4 - 3.0
    win = (days >= pd.Timestamp(lo)) & (days <= pd.Timestamp(hi)); tr = (side != 0) & np.isfinite(L10) & win
    Y = np.array([np.nanmean(L10[i + 1:i + 4]) if i + 3 < n and np.isfinite(L10[i + 1:i + 4]).any() else np.nan for i in range(n)])
    m = np.isfinite(X) & np.isfinite(Y) & win
    return days, side, usd, tr, X, Y, m


def summary(days, side, usd, tr, X, Y, m):
    u = usd[tr]; s = pd.Series(u, index=days[tr]).groupby(level=0).sum()
    lo, hi = QV.block_ci(s.to_numpy(), 0.90); k = len(s) / len(u)
    rng = np.random.default_rng(1); bm = np.array([s.to_numpy()[QV._stationary_idx(len(s), QV.optimal_block(s.to_numpy()), 1, rng)[0]].mean() for _ in range(4000)]) * k
    return dict(n=int(tr.sum()), usd=round(float(u.mean()), 2), ci90=[round(lo * k, 1), round(hi * k, 1)], p_one_sided=round(float((bm <= 0).mean()), 4), win=round(float((u > 0).mean()), 3),
                short=dict(n=int((tr & (side == -1)).sum()), usd=round(float(usd[tr & (side == -1)].mean()), 1)), long=dict(n=int((tr & (side == 1)).sum()), usd=round(float(usd[tr & (side == 1)].mean()), 1)),
                corr=round(float(np.corrcoef(X[m], Y[m])[0, 1]), 4), corr_n=int(m.sum()))


def check():
    Bn = BRM.V.frame('NQ', 'calib'); Bn = Bn[Bn.ns <= BRM.CUTOFF_NS].reset_index(drop=True)
    Be = S.load('ES', EXP[0], EXP[1], held=False); E = es_daily(Be)
    C = pd.read_parquet(os.path.join(VC.ROOT, 'scratch', 'day_cards', 'cards.parquet')); C = C[(C.market == 'ES') & (C.trade_date <= EXP[1])][['trade_date', 'close', 'contract']]
    J = C.merge(E, on='trade_date', suffixes=('_c', '_m')); eq = int(((J.close_c - J.close_m).abs() < 1e-9).sum()); print('ES closes equal', eq, 'of', len(J), 'cards', len(C), 'minute days', len(E))
    r = summary(*rule(E, Bn, EXP[0], EXP[1])); print(r)
    A = json.load(open(os.path.join(OUT, 'audit.json')))['trade_all']; ok = r['n'] == A['n'] and abs(r['usd'] - A['usd']) < 0.06
    print('REPRODUCES look 1086' if ok else 'DOES NOT REPRODUCE', A); sys.exit(0 if ok else 1)


def spend():
    rp, mk = os.path.join(OUT, 'held_result.json'), os.path.join(OUT, 'held_look.txt'); assert not os.path.exists(rp), 'already spent'
    if not os.path.exists(mk):
        def log(lk):
            r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=VC.ROOT, capture_output=True, text=True); assert r.returncode == 0, r.stderr[-300:]; return json.loads(r.stdout.strip().splitlines()[-1])['id']
        base = dict(family=FAMILY, script='scripts/edge_plan/vol_control_held.py', prereg='docs/VOL_CONTROL_PREREG_20261208.md (held-back section)', claimSlug='vol_control_selling_20261208', notes={'user_go': '2026-12-08 Do the one more look'})
        a = log(dict(base, dataWindow='2025-05-17..2026-06-14 NQ 1-min + ES closes', kind='SEALED', tests=1, label='Row 400: the vol-control last-10-minutes rule on the sealed year (one look, read with the months after)', ref='vol_control_20261208_sealed'))
        b = log(dict(base, dataWindow='2026-06-15..2026-12-07 NQ 1-min + ES closes', kind='EXPLORE', tests=0, label='Row 400: the same look, the months after the sealed year', ref='vol_control_20261208_post_sealed'))
        open(mk, 'w').write(f'sealed look {a}, post-sealed look {b}\n')
    Bn0 = BRM.V.frame('NQ', 'calib'); Bn0 = Bn0[Bn0.ns <= BRM.CUTOFF_NS]; Bn1 = S.load('NQ', HELD[0], HELD[1], held=True)
    Bn = pd.concat([Bn0, Bn1[Bn0.columns]], ignore_index=True).sort_values('ns').reset_index(drop=True)
    Be = pd.concat([S.load('ES', EXP[0], EXP[1], held=False), S.load('ES', HELD[0], HELD[1], held=True)], ignore_index=True)
    out = rule(es_daily(Be), Bn, *HELD); res = dict(looks=open(mk).read().strip(), window=HELD, all=summary(*out))
    days = out[0]; half = pd.Timestamp('2026-06-14')
    for nm, a_, b_ in (('sealed_year', HELD[0], '2026-06-14'), ('months_after', '2026-06-15', HELD[1])):
        res[nm] = summary(*rule(es_daily(Be), Bn, a_, b_))
    res['history_usd'] = 25.2; json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


if __name__ == '__main__':
    {'check': check, 'spend': spend}[sys.argv[1]]()
