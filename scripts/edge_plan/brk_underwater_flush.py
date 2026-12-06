"""A pull fire while an open break and run trade is under water (register row 339; FROZEN prereg docs/BEST_TRADE_AND_GUIDED_FLOW_PREREG_20261206.md
section 3; family brk_underwater_flush_20261206). A LEAD CHECK on the same data as the lead (look 977's audit), not a confirmation.
R1: the first pull fire (either side) of an open, under-water break trade -> one MNQ with the trade for 30 minutes. C1: matched under-water minutes
with no pull nearby (clock bucket x depth third). R2: the bars-only twin (first under-water minute whose previous-5-minute range is in the rolling
top tenth). NQ 2017-01..2025-05-16 (explore; roster_priority.bars refuses the held-back year and 2010-2016).
Stages:  selftest  synthetic only.     run  logs the look FIRST.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/brk_underwater_flush.py <stage>"""
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import guided_orderflow as GO  # noqa: E402
import roster_priority as RP  # noqa: E402

FAMILY, PREREG = 'brk_underwater_flush_20261206', RP.PREREG
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'brk_underwater_flush')
FROM, NEAR, R5, PCT, ROLL, MIN_PRIOR = '2017-01-01', 2, 5, 0.90, 60, 20
BUCKETS = (600, 660, 780)                                                        # clock (minute of the bar's close): to 10:00, to 11:00, to 13:00, later


def minutes(B, T, fire_ei):
    """Every eligible minute inside every open break trade: its state (depth, the previous 5 minutes' range) and what an entry with the trade earns."""
    ns, clock, o, td = B.ns.to_numpy(), B.clock.to_numpy(), B.open.to_numpy(float), B.trade_date.to_numpy()
    M = GO.horizon_moves(B)[GO.H_MAIN]; elig = (clock >= GO.CLOCK_LO) & (clock <= GO.CLOCK_HI)
    rng5 = (B.high.rolling(R5).max().shift(1) - B.low.rolling(R5).min().shift(1)).to_numpy(float)
    same = np.zeros(len(B), bool); same[R5:] = td[R5:] == td[:-R5]; rng5 = np.where(same, rng5, np.nan)   # the 5 bars before this one, same session
    near = np.zeros(len(B), bool)
    for k in range(-NEAR, NEAR + 1):
        idx = fire_ei + k; near[idx[(idx >= 0) & (idx < len(B))]] = True
    fire = np.zeros(len(B), bool); fire[fire_ei] = True
    rows = []
    for tid, r in enumerate(T.itertuples()):
        j = np.arange(np.searchsorted(ns, r.t_in), np.searchsorted(ns, r.t_out)); j = j[elig[j]]
        if not len(j):
            continue
        px_exit = r.entry + r.side * r.gross
        rows.append(pd.DataFrame(dict(tid=tid, day=r.day, side=r.side, j=j, clock=clock[j], mark=r.side * (o[j] - r.entry) / r.adr, r5=rng5[j] / r.adr,
                                      z30=r.side * M[j] / r.adr - GO.COST_SHARE, zexit=r.side * (px_exit - o[j]) / r.adr - GO.COST_SHARE, fire=fire[j], near=near[j])))
    A = pd.concat(rows, ignore_index=True)
    A['bucket'] = np.searchsorted(np.array(BUCKETS), A.clock.to_numpy(), 'left')
    return A


def first_per_trade(X):
    X = X.sort_values('j').groupby('tid').head(1)                                # the whole first ROW (groupby.first() would skip missing values column by column)
    return X.drop_duplicates(['j', 'side']).reset_index(drop=True)


def rolling_cut(U):
    """Per session: the PCT quantile of r5 among under-water open-trade minutes of the prior ROLL sessions that had any (causal)."""
    days = pd.DatetimeIndex(sorted(U.day.unique())); per = [U.r5[U.day == d].to_numpy() for d in days]
    cut = [float(np.quantile(np.concatenate(per[max(0, i - ROLL):i]), PCT)) if i >= MIN_PRIOR else np.nan for i in range(len(days))]
    return pd.Series(cut, index=days).reindex(pd.DatetimeIndex(U.day)).to_numpy()


def stats(X, col):
    v = X[col].dropna(); g = X.loc[v.index]; d = v.groupby(g.day).sum(); late = v[g.day >= RP.LATE]; mid = g.day.sort_values().iloc[len(g) // 2]
    lo, hi = RP.VAL.block_ci(d.to_numpy(), 0.90); k = len(d) / len(v)
    return dict(entries=int(len(v)), sessions=int(len(d)), usd=RP.usd(float(v.mean())), usd_2023_25=RP.usd(float(late.mean())) if len(late) else None, n_2023_25=int(len(late)),
                usd_first_half=RP.usd(float(v[g.day < mid].mean())), usd_second_half=RP.usd(float(v[g.day >= mid].mean())), win=float((v > 0).mean()),
                p=RP.VAL.stationary_boot_p(d.to_numpy()), ci90=[RP.usd(lo) * k, RP.usd(hi) * k], usd_spread=RP.usd(float(v.std())))


def evaluate(A):
    U = A[A.mark < 0]
    r1 = first_per_trade(U[U.fire]).copy(); edges = r1.mark.quantile([1 / 3, 2 / 3]).to_numpy()
    third = lambda m: np.searchsorted(edges, m.to_numpy(), 'left')                # noqa: E731
    C = U[~U.near].assign(third=lambda x: third(x.mark)); r1['third'] = third(r1.mark)
    cm = C.groupby(['bucket', 'third']).z30.agg(['mean', 'size'])
    r1 = r1.join(cm, on=['bucket', 'third']); r1['excess'] = r1.z30 - r1['mean']
    Ur = U[U.r5.notna()].copy(); Ur['cut'] = rolling_cut(Ur); r2 = first_per_trade(Ur[Ur.r5 >= Ur.cut])
    dip = first_per_trade(U)
    res = dict(R1=stats(r1, 'z30'), R1_minus_C1=stats(r1, 'excess'), R2=stats(r2, 'z30'), R1_to_exit=stats(r1, 'zexit'), R2_to_exit=stats(r2, 'zexit'),
               first_under_water_minute=stats(dip, 'z30'), first_under_water_minute_to_exit=stats(dip, 'zexit'))
    res['control'] = dict(minutes=int(len(C)), usd=RP.usd(float(C.z30.mean())), smallest_cell=int(cm['size'].min()), usd_matched=RP.usd(float(r1['mean'].mean())))
    m = r2.merge(r1[['tid', 'j']], on='tid', suffixes=('', '_r1')); res['r2_within_2_min_of_r1'] = int(((m.j - m.j_r1).abs() <= 2).sum())
    prim = ['R1', 'R1_minus_C1', 'R2']
    for c, h in zip(prim, RP.VAL.holm([res[c]['p'] for c in prim])):
        res[c]['holm_p'] = float(h)
    ok = lambda c: bool(res[c]['holm_p'] < 0.10 and res[c]['usd'] > 0)          # noqa: E731
    res['R1_stands'] = bool(ok('R1') and ok('R1_minus_C1') and (res['R1']['usd_2023_25'] or 0) > 0)
    res['R2_stands'] = bool(ok('R2') and (res['R2']['usd_2023_25'] or 0) > 0)
    return res, r1, r2


def pull_entry_bars(B):
    """The entry bar of every pull fire: the first minute bar starting at or after the fire, 09:31-15:29 (the same three lines as guided_orderflow.join_guides)."""
    F0 = GO.fires(); f = F0.f_ns[F0.kind == 'PULL'].to_numpy(); ns, clock = B.ns.to_numpy(), B.clock.to_numpy()
    ei = np.searchsorted(ns, f, 'left'); ok = ei < len(ns); ei = np.where(ok, ei, 0)
    ok &= (ns[ei] - f < 2 * RP.NS) & (clock[ei] >= GO.CLOCK_LO) & (clock[ei] <= GO.CLOCK_HI)
    return np.unique(ei[ok])


def log_look():
    code = hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()[:16]
    lk = dict(family=FAMILY, dataWindow=f'NQ {FROM}..{RP.HI}: row 248 rebuilt pull fires, the saved break and run book, 1m stitched bars (explore; SAME data as look 977, a lead check)', kind='EXPLORE', tests=3,
              label='While an open break and run trade is under water: the first pull fire (R1) above zero and above matched under-water minutes; the bars-only twin (R2) above zero. Holm 0.10',
              script='scripts/edge_plan/brk_underwater_flush.py', prereg=PREREG, claimSlug=FAMILY, notes={'lead_from': 'audit of look 977', 'code_sha256_16': code})
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-300:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def run():
    B = RP.bars(); T, parity = RP.book(B); assert all(v >= 0.99 for v in parity.values()), parity
    T = T[T.type.isin(['BR_ON', 'BR_IB']) & (T.day >= FROM)].reset_index(drop=True); fire_ei = pull_entry_bars(B)
    print(f'break trades {len(T)} | pull entry bars {len(fire_ei)}')
    look = log_look(); print('look', look)                                       # everything above is outcome-free
    A = minutes(B, T, fire_ei); res, r1, r2 = evaluate(A)
    print(f"open-trade minutes {len(A)} | under water {int((A.mark < 0).sum())} | control: {res['control']['minutes']} minutes, $ {res['control']['usd']:+.2f}, matched to R1 {res['control']['usd_matched']:+.2f}, smallest cell {res['control']['smallest_cell']}")
    for c in ('R1', 'R1_minus_C1', 'R2', 'R1_to_exit', 'R2_to_exit', 'first_under_water_minute', 'first_under_water_minute_to_exit'):
        r = res[c]
        print(f"  {c:34s} entries {r['entries']:5d} sess {r['sessions']:4d} | $ {r['usd']:+7.2f} (2023-25 {(r['usd_2023_25'] if r['usd_2023_25'] is not None else float('nan')):+7.2f}, n {r['n_2023_25']}; halves {r['usd_first_half']:+.2f} / {r['usd_second_half']:+.2f})"
              f" | win {r['win']:.1%} | p {r['p']:.4f}" + (f" Holm {r['holm_p']:.4f}" if 'holm_p' in r else '') + f" | 90% [{r['ci90'][0]:+.1f}, {r['ci90'][1]:+.1f}] | spread {r['usd_spread']:.0f}")
    print(f"R2 entries within 2 minutes of the same trade's R1 entry: {res['r2_within_2_min_of_r1']} | R1 stands: {res['R1_stands']} | R2 stands: {res['R2_stands']}")
    os.makedirs(OUT, exist_ok=True); json.dump(dict(look=look, **res), open(os.path.join(OUT, 'result.json'), 'w'), indent=1, default=float)
    r1.to_parquet(os.path.join(OUT, 'r1.parquet')); r2.to_parquet(os.path.join(OUT, 'r2.parquet'))


def selftest():
    d = pd.Timestamp('2020-01-02'); n = 300; ns = np.arange(n, dtype=np.int64) * RP.NS
    px = np.where(np.arange(n) < 60, 100.0 - np.arange(n) * 0.05, 97.0 + (np.arange(n) - 60) * 0.1)      # a dip to 97 by minute 60, then a climb
    B = pd.DataFrame(dict(ns=ns, open=px, high=px + 0.05, low=px - 0.05, close=px, contract='X', trade_date=d, clock=np.arange(n) + 571))
    T = pd.DataFrame([dict(type='BR_ON', day=d, side=1, t_in=5 * RP.NS, t_out=200 * RP.NS, entry=99.75, gross=10.0, adr=100.0)])
    A = minutes(B, T, np.array([40, 120])); res = []
    res.append(('minutes only inside the open trade', A.j.min() == 5 and A.j.max() == 199))
    res.append(('under water where the open is below the entry', bool((A.mark[A.j == 40] < 0).all()) and bool((A.mark[A.j == 120] > 0).all())))
    r1 = first_per_trade(A[(A.mark < 0) & A.fire]); want = (px[69] - px[40]) / 100.0 - GO.COST_SHARE
    res.append(('R1 = the first under-water pull minute, with its 30-minute move', len(r1) == 1 and r1.j[0] == 40 and abs(r1.z30[0] - want) < 1e-9))
    res.append(('to-exit uses the trade\'s own exit price', abs(r1.zexit[0] - ((99.75 + 10.0 - px[40]) / 100.0 - GO.COST_SHARE)) < 1e-9))
    res.append(('minutes near a pull are kept out of the control', bool(A.near[A.j.isin([38, 39, 40, 41, 42])].all()) and not bool(A.near[A.j == 43].any())))
    rng = np.random.default_rng(1); days = pd.bdate_range('2020-02-03', periods=45); nb = 390; frames, trades = [], []      # the whole evaluate() path on noise
    for i, dd in enumerate(days):
        w = 100.0 + np.cumsum(rng.normal(0, 0.2, nb)); t0 = (i * 1440 + np.arange(nb)).astype(np.int64) * RP.NS
        frames.append(pd.DataFrame(dict(ns=t0, open=w, high=w + 0.2, low=w - 0.2, close=w + rng.normal(0, 0.05, nb), contract='X', trade_date=dd, clock=np.arange(nb) + 571)))
        trades.append(dict(type='BR_ON', day=dd, side=int(rng.choice([-1, 1])), t_in=int(t0[20]), t_out=int(t0[300]), entry=float(w[20]), gross=float(rng.normal(0, 3)), adr=20.0))
    Bn = pd.concat(frames, ignore_index=True); Tn = pd.DataFrame(trades); fe = np.sort(rng.choice(len(Bn), 2500, replace=False))
    out, a1, a2 = evaluate(minutes(Bn, Tn, fe))
    res.append(('evaluate() runs end to end on noise and reports every cell', all(k in out for k in ('R1', 'R1_minus_C1', 'R2', 'R1_stands', 'R2_stands')) and len(a1) > 10 and len(a2) > 5))
    res.append(('one entry a trade', a1.tid.is_unique and a2.tid.is_unique))
    for name, ok in res:
        print('ok  ' if ok else 'FAIL', name)
    sys.exit(0 if all(ok for _, ok in res) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}[sys.argv[1] if len(sys.argv) > 1 else 'selftest']()
