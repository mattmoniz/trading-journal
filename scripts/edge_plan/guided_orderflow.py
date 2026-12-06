"""The proven trades as the guide for the pull and the tell (register row 338; FROZEN prereg docs/BEST_TRADE_AND_GUIDED_FLOW_PREREG_20261206.md
section 2; family guided_orderflow_20261206). While a strong open or a break and run trade is OPEN, does a liquidity pull / tell fire in that
trade's direction make money over the next 30 minutes, and more than a random minute inside the same open trade?
Fires: row 248's rebuilt fires (orderflow_universe.load_orderflow_candidates, outcome-blind), NQ 2017-01..2025-05-16. Guide trades and bars:
roster_priority.book (row 337; explore only, the held-back year and 2010-2016 are not loaded). Flags are joined BEFORE any outcome is computed.
Stages:  selftest  synthetic only.     run  logs the look FIRST.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/guided_orderflow.py <stage>"""
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import roster_priority as RP  # noqa: E402     the roster trades with their open windows, the bars, the statistics kit (RP.VAL)

FAMILY, PREREG = 'guided_orderflow_20261206', RP.PREREG
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'guided_orderflow')
KINDS = {'VACUUM_EXP': 'PULL', 'AMT_TELL_V1': 'TELL', 'VACUUM_EXP_TURN': 'TURN'}
H_MAIN, H_ALL, K_RANDOM, SEED, NS = 30, (10, 30, 60), 20, 20261206, RP.NS
CLOCK_LO, CLOCK_HI = 572, 930                                                    # entry bars that START 09:31..15:29 (clock = the minute of the bar's close)
COST_SHARE = RP.COST / RP.ADR_NOW


def fires():
    sys.path.insert(0, os.path.join(ROOT, 'scripts', 'edge_factory'))
    import orderflow_universe as OU
    df, _ = OU.load_orderflow_candidates(start_date='2017-01-01', end_date=RP.HI, compute_gap_flag=False)
    df = df[df.detector.isin(list(KINDS))]
    return pd.DataFrame(dict(kind=df.detector.map(KINDS).to_numpy(), dir=df['dir'].astype(int).to_numpy(),
                             f_ns=pd.to_datetime(df.fire_utc, utc=True).dt.as_unit('ns').astype('int64').to_numpy()))


def horizon_moves(B):
    """For every bar j: close[j + H - 1] - open[j] when the H bars are contiguous minutes of one contract and one session, else NaN."""
    ns, o, c, k, td = B.ns.to_numpy(), B.open.to_numpy(float), B.close.to_numpy(float), B.contract.to_numpy(), B.trade_date.to_numpy()
    out = {}
    for H in H_ALL:
        m = np.full(len(B), np.nan); j = np.arange(len(B) - H + 1); e = j + H - 1
        ok = (ns[e] - ns[j] == (H - 1) * NS) & (k[e] == k[j]) & (td[e] == td[j])
        m[j[ok]] = c[e[ok]] - o[j[ok]]; out[H] = m
    return out


def join_guides(F, B, T):
    """Outcome-free: each fire's entry bar and, per guide (SO, BR), the open trade at that time (its side, its bar range, the day's ADR20)."""
    ns, clock = B.ns.to_numpy(), B.clock.to_numpy()
    ei = np.searchsorted(ns, F.f_ns.to_numpy(), 'left'); ok = ei < len(ns); ei = np.where(ok, ei, 0)
    ok &= (ns[ei] - F.f_ns.to_numpy() < 2 * NS) & (clock[ei] >= CLOCK_LO) & (clock[ei] <= CLOCK_HI)
    F = F[ok].assign(ei=ei[ok]).reset_index(drop=True); te = ns[F.ei.to_numpy()]
    day = pd.to_datetime(B.trade_date.to_numpy()[F.ei.to_numpy()])
    rows = []
    for guide, types in (('SO', ('SO',)), ('BR', ('BR_ON', 'BR_IB'))):
        G = T[T.type.isin(types)].sort_values('t_in'); by_day = {d: g for d, g in G.groupby('day')}
        for n in range(len(F)):
            g = by_day.get(day[n])
            if g is None:
                continue
            op = g[(g.t_in <= te[n]) & (g.t_out > te[n])]
            if len(op):
                r = op.iloc[0]                                                    # the earliest entered
                rows.append(dict(n=n, guide=guide, g_side=int(r.side), a=int(np.searchsorted(ns, r.t_in)), b=int(np.searchsorted(ns, r.t_out)), adr=float(r.adr)))
    J = pd.DataFrame(rows).merge(F.assign(n=np.arange(len(F)), day=day), on='n')
    J['label'] = np.where(J['dir'] == J.g_side, 'WITH', 'AGAINST')
    return F.assign(day=day), J


def attach(J, B, M, seed=SEED):
    """The move in the guide's direction after the fire, and after K random eligible minutes inside the same open trade (shares of ADR20, net)."""
    clock = B.clock.to_numpy(); rng = np.random.default_rng(seed); J = J.copy()
    elig = (clock >= CLOCK_LO) & (clock <= CLOCK_HI)
    for H in H_ALL:
        J[f'z{H}'] = J.g_side * M[H][J.ei.to_numpy()] / J.adr - COST_SHARE
    rnd = np.full(len(J), np.nan)
    for i, r in enumerate(J.itertuples()):
        pool = np.arange(r.a, max(r.b, r.a + 1)); pool = pool[elig[pool]]
        if len(pool):
            rnd[i] = np.nanmean(M[H_MAIN][rng.choice(pool, K_RANDOM)]) * r.g_side / r.adr - COST_SHARE
    J['r30'] = rnd
    return J


def cell_stats(g):
    z = g[f'z{H_MAIN}'].dropna(); gg = g.loc[z.index]; d = z.groupby(gg.day).sum(); late = z[gg.day >= RP.LATE]
    ex = (gg[f'z{H_MAIN}'] - gg.r30).dropna()
    r = dict(fires=int(len(z)), sessions=int(len(d)), usd_a_fire=RP.usd(float(z.mean())), usd_a_fire_2023_25=RP.usd(float(late.mean())) if len(late) else None,
             fires_2023_25=int(len(late)), share_up=float((z + COST_SHARE > 0).mean()), usd_placebo=RP.usd(float(gg.r30.mean())), usd_excess=RP.usd(float(ex.mean())),
             usd_spread_a_fire=RP.usd(float(z.std())))
    for H in H_ALL:
        r[f'usd_{H}m'] = RP.usd(float(g[f'z{H}'].mean()))
    if len(d) >= 10:
        r['p_one_sided'] = RP.VAL.stationary_boot_p(d.to_numpy()); lo, hi = RP.VAL.block_ci(d.to_numpy(), 0.90)
        r['ci90_usd_a_fire'] = [RP.usd(lo) * len(d) / len(z), RP.usd(hi) * len(d) / len(z)]
        ed = ex.groupby(gg.loc[ex.index].day).sum(); r['p_excess'] = RP.VAL.stationary_boot_p(ed.to_numpy())
    return r


def log_look():
    code = hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()[:16]
    lk = dict(family=FAMILY, dataWindow=f'row 248 rebuilt pull / tell fires 2017-01..{RP.HI} NQ (live code); 1m stitched bars (explore; held-back year and 2010-2016 not loaded)', kind='EXPLORE', tests=4,
              label='While a strong open or break and run trade is open, does a pull / tell fire WITH it make money over 30 minutes, and beat random minutes inside the same trade? 4 cells, Holm 0.10',
              script='scripts/edge_plan/guided_orderflow.py', prereg=PREREG, claimSlug=FAMILY, notes={'user_words': 'What about guiding the liquidity pull or only firing the tell when its going to be successful', 'code_sha256_16': code})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def run():
    B = RP.bars(); T, parity = RP.book(B); assert all(v >= 0.99 for v in parity.values()), parity
    F0 = fires(); F, J = join_guides(F0, B, T)                                   # flags joined before any outcome
    print(f'fires {len(F0)} | with a cash-hours entry bar 09:31-15:29: {len(F)} ({F.kind.value_counts().to_dict()}) | inside an open guide trade: '
          + str({f'{k} x {gd}': int(n) for (k, gd), n in J.groupby(['kind', 'guide']).size().items()}))
    look = log_look(); print('look', look)
    M = horizon_moves(B); J = attach(J, B, M); res = {}
    for (kind, guide, label), g in J.groupby(['kind', 'guide', 'label']):
        res[f'{kind} x {guide} {label}'] = cell_stats(g)
    prim = [f'{k} x {gd} WITH' for k in ('PULL', 'TELL') for gd in ('SO', 'BR')]
    hp = RP.VAL.holm([res[c]['p_one_sided'] for c in prim])
    for c, h in zip(prim, hp):
        r = res[c]; r['holm_p'] = float(h); r['passes'] = bool(h < 0.10 and (r['usd_a_fire_2023_25'] or 0) > 0 and r['usd_excess'] > 0)
    # the fire's own side with no guide open (described): the 30-minute move in the fire's direction
    free = F[~F.index.isin(J.n.unique())]; z = free['dir'].to_numpy() * M[H_MAIN][free.ei.to_numpy()]
    adr = pd.concat([T[['day', 'adr']]]).drop_duplicates('day').set_index('day').adr.reindex(free.day).to_numpy()
    zf = pd.Series(z / adr - COST_SHARE, index=free.index).dropna()
    for kind in ('PULL', 'TELL'):
        x = zf[free.loc[zf.index, 'kind'] == kind]; res[f'{kind} no guide, own side'] = dict(fires=int(len(x)), usd_a_fire=RP.usd(float(x.mean())), share_up=float((x + COST_SHARE > 0).mean()))
    for c, r in res.items():
        if 'usd_placebo' not in r:
            print(f"  {c:26s} fires {r['fires']:5d} | $ a fire {r['usd_a_fire']:+7.2f} | right side {r['share_up']:.1%}"); continue
        tail = (f" | p {r['p_one_sided']:.3f}" + (f" Holm {r['holm_p']:.3f} PASS {r['passes']}" if 'holm_p' in r else '') + f" | 90% [{r['ci90_usd_a_fire'][0]:+.1f}, {r['ci90_usd_a_fire'][1]:+.1f}] | p beats placebo {r['p_excess']:.3f}") if 'p_one_sided' in r else ''
        print(f"  {c:26s} fires {r['fires']:5d} sess {r['sessions']:4d} | $ a fire 30m {r['usd_a_fire']:+7.2f} (2023-25 {(r['usd_a_fire_2023_25'] if r['usd_a_fire_2023_25'] is not None else float('nan')):+7.2f}, n {r['fires_2023_25']})"
              f" | 10m {r['usd_10m']:+6.2f} 60m {r['usd_60m']:+7.2f} | guide side right {r['share_up']:.1%} | random minute {r['usd_placebo']:+6.2f} | fire minus random {r['usd_excess']:+6.2f}" + tail)
    os.makedirs(OUT, exist_ok=True)
    json.dump(dict(look=look, cells=res), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    J.drop(columns=['a', 'b']).to_parquet(os.path.join(OUT, 'fires_guided.parquet'))


def selftest():
    d = pd.Timestamp('2020-01-02'); n = 300; ns = np.arange(n, dtype=np.int64) * NS; px = 100.0 + np.arange(n) * 0.1      # a steady climb of 0.1 a minute
    B = pd.DataFrame(dict(ns=ns, open=px, high=px + 0.05, low=px - 0.05, close=px + 0.1, contract='X', trade_date=d, clock=np.arange(n) + 571))
    T = pd.DataFrame([dict(type='SO', day=d, side=1, t_in=10 * NS, t_out=130 * NS, entry=101.0, gross=5.0, adr=100.0)])
    F0 = pd.DataFrame(dict(kind=['PULL', 'PULL', 'TELL'], dir=[1, -1, 1], f_ns=[20 * NS - 5, 30 * NS - 5, 200 * NS - 5]))
    F, J = join_guides(F0, B, T); M = horizon_moves(B); J = attach(J, B, M); res = []
    res.append(('two fires inside the open trade, one after it', len(F) == 3 and len(J) == 2 and list(J.label) == ['WITH', 'AGAINST']))
    res.append(('entry at the first bar starting at or after the fire', list(J.ei) == [20, 30]))
    want = (30 * 0.1) / 100.0 - COST_SHARE                                       # close of the 30th bar minus the entry bar's open = 3.0 points with the guide
    res.append(('the 30-minute move in the guide direction, net', abs(J.z30[0] - want) < 1e-9 and abs(J.z30[1] - want) < 1e-9))
    res.append(('the random minutes sit inside the same trade and give the same climb', abs(J.r30[0] - want) < 1e-9))
    for name, ok in res:
        print('ok  ' if ok else 'FAIL', name)
    sys.exit(0 if all(ok for _, ok in res) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1] if len(sys.argv) > 1 else 'selftest']()
