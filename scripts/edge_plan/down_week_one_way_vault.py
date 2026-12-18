"""Register row 647: are cash days more one-way after a down week? ONE look at 2010-2016 (prereg docs/DOWN_WEEK_ONE_WAY_VAULT_PREREG_20261217.md, frozen 11:37).
Stages: check (2016-09..2025-05 reproduce row 342 + vault counts + power) | vault --user-go "<words>"
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/down_week_one_way_vault.py <stage>"""
import os, sys, json, hashlib
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import opening_half_hour_vault as V  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
from break_down_week_vault import week_flag  # noqa: E402
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'down_week_one_way_vault'); os.makedirs(OUT, exist_ok=True)
FAMILY = CLAIM = 'down_week_one_way_vault_20261217'; PREREG = 'docs/DOWN_WEEK_ONE_WAY_VAULT_PREREG_20261217.md'; SCRIPT = 'scripts/edge_plan/down_week_one_way_vault.py'
HALF = {'calib': '2021-01-01', 'vault': '2013-06-10'}; ALPHA = 0.05

def code_hash(): return hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()

def days(root, stage):
    B = V.frame(root, stage); D = week_flag(B); B = B[~B.thin]; st = (B.clock - 1) % 1440; R = B[(st >= 570) & (st <= 959)]
    g = R.groupby('trade_date'); T = pd.DataFrame({'o': g.open.first(), 'c': g.close.last(), 'hi': g.high.max(), 'lo': g.low.min(), 'n': g.size()})
    T = T[(T.n >= 60) & (T.hi > T.lo)]; T['one_way'] = (T.c - T.o).abs() / (T.hi - T.lo); T['down_day'] = (T.c < T.o).astype(float)
    T = T.join(D[['down', 'week']], how='left').dropna(subset=['down']); T['root'] = root
    pw = D.groupby('week').cc.sum(); T['prev_net'] = T.week.map(dict(zip(pw.index, pw.shift(1))))
    return T.reset_index().rename(columns={'index': 'trade_date'})

def gap(z): return z[z.down == 1].one_way.mean() - z[z.down == 0].one_way.mean()

def test(Z, half, seed=647):
    obs = gap(Z); wk = Z.week.unique(); G = {k: v for k, v in Z.groupby('week')}; rng = np.random.default_rng(seed)
    bs = np.array([gap(pd.concat([G[k] for k in rng.choice(wk, len(wk))])) for _ in range(3000)]); h = Z.trade_date < pd.Timestamp(half)
    return dict(n=int(len(Z)), n_down=int((Z.down == 1).sum()), n_up=int((Z.down == 0).sum()), after_down=float(Z[Z.down == 1].one_way.mean()), after_up=float(Z[Z.down == 0].one_way.mean()),
                gap=float(obs), ci90=[float(np.quantile(bs, .05)), float(np.quantile(bs, .95))], p_one=float((bs <= 0).mean()), se=float(bs.std()), halves=[float(gap(Z[h])), float(gap(Z[~h]))])

def describe(Z):
    out = {'by_year': {str(y): round(float(gap(g)), 3) for y, g in Z.groupby(Z.trade_date.dt.year)}}
    for lab, m in (('after_down', Z.down == 1), ('after_up', Z.down == 0)):
        z = Z[m]; out[lab] = dict(share_down_days=round(float(z.down_day.mean()), 3), one_way_down_days=round(float(z[z.down_day == 1].one_way.mean()), 3), one_way_up_days=round(float(z[z.down_day == 0].one_way.mean()), 3))
    q = Z.prev_net.groupby(Z.root).transform(lambda s: s.rank(pct=True)); out['dose_prev_week_thirds'] = {k: round(float(v), 3) for k, v in Z.groupby(pd.cut(q, [0, 1/3, 2/3, 1], labels=['most_down', 'mid', 'most_up'])).one_way.mean().items()}
    return out

def check():
    mk = os.path.join(OUT, 'look_check.txt')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='2016-09-09..2025-05-16 NQ + ES cash sessions (already read; row 342) + vault COUNTS', kind='EXPLORE', tests=0,
            label='Row 647 check (cv-111): reproduce row 342 one-way gap, vault session counts + power', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_check'))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    N = days('NQ', 'calib'); E = days('ES', 'calib'); rn = test(N, HALF['calib']); rp = test(pd.concat([N, E], ignore_index=True), HALF['calib'])
    print('explore NQ:', json.dumps({k: round(v, 4) if isinstance(v, float) else v for k, v in rn.items()}), flush=True)
    print('explore POOLED:', json.dumps({k: round(v, 4) if isinstance(v, float) else v for k, v in rp.items()}), flush=True)
    vn = days('NQ', 'vault'); ve = days('ES', 'vault'); nv = len(vn) + len(ve); nd = int((vn.down == 1).sum() + (ve.down == 1).sum())
    se_v = rp['se'] * np.sqrt(rp['n'] / nv); from statistics import NormalDist; z = NormalDist()
    pw = {f: float(1 - z.cdf(1.645 - f * rp['gap'] / se_v)) for f in (1.0, 0.5)}
    print(f'vault COUNTS (no outcome): NQ {len(vn)} sessions, ES {len(ve)}; after down {nd} of {nv}; se {se_v:.4f}; power at the explore gap {pw[1.0]:.2f}, at half {pw[0.5]:.2f}', flush=True)
    ok = abs(rn['gap'] - 0.053) <= 0.02 and pw[0.5] >= 0.5
    json.dump(dict(hash=code_hash() if ok else None, explore_nq=rn, explore_pooled=rp, vault_sessions=nv, power=pw), open(os.path.join(OUT, 'check.json'), 'w'), indent=1, default=float)
    print('check', 'PASSED' if ok else 'FAILED', flush=True)

def vault(user_go):
    res = os.path.join(OUT, 'vault_result.json'); chk = os.path.join(OUT, 'check.json'); mk = os.path.join(OUT, 'look_vault.txt')
    if os.path.exists(res): sys.exit('already opened: ' + res)
    if not user_go: sys.exit("refused: needs --user-go with the user's words")
    if (json.load(open(chk)) if os.path.exists(chk) else {}).get('hash') != code_hash(): sys.exit('refused: run `check` on this exact script first (cv-111)')
    if not os.path.exists(mk) or open(mk).read().strip() in ('', 'None'):
        open(mk, 'w').write(str(S.log_look(dict(family=FAMILY, dataWindow='VAULT 2010-03-11..2016-09-08 NQ + ES cash sessions: one-way after down vs up weeks', kind='EXPLORE', tests=1,
            label='Row 647, the ONE look at 2010-2016: are cash days more one-way after a down week (NQ + ES pooled)', script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_vault',
            notes={'user_go': user_go, 'vault': True}))) + '\n')
    print('look', open(mk).read().strip(), flush=True)
    N = days('NQ', 'vault'); E = days('ES', 'vault'); Z = pd.concat([N, E], ignore_index=True)
    R = test(Z, HALF['vault']); R['NQ_alone'] = test(N, HALF['vault']); R['ES_alone'] = test(E, HALF['vault']); R['described'] = describe(Z)
    R['verdict'] = 'CONFIRMED' if (R['gap'] > 0 and R['p_one'] < ALPHA and min(R['halves']) > 0) else ('NOT CONFIRMED' if R['gap'] > 0 else 'NOT SUPPORTED')
    R['user_go'] = user_go; R['look'] = open(mk).read().strip(); json.dump(R, open(res, 'w'), indent=1, default=float)
    print(json.dumps(R, indent=1, default=lambda v: round(v, 4) if isinstance(v, float) else v), flush=True)

if __name__ == '__main__':
    st = sys.argv[1] if len(sys.argv) > 1 else ''
    if st == 'check': check()
    elif st == 'vault': vault(sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == '--user-go' else '')
    else: sys.exit('stages: check | vault --user-go "<words>"')
