"""Register row 483: the other side of the stat book, two whole trades on NQ and ES (FROZEN prereg docs/STATBOOK_OTHER_SIDE_PREREG_20261213.md).
T1 = the range isn't used up (stat book S20, with the new extreme, out at the close); T2 = down opens get bought back (stat book S13, long from 09:35 to
yesterday's low, 1:1 far-side stop, out at the close). Events come from the stat book's own code (stats.s20_trigger, the S13 condition), the baseline from
its own donor method (stats.Engine.donors). Research only: writes scratch/statbook/other_side/ and ledger rows, nothing live.
Stages: selftest | run      Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/statbook/other_side.py <stage>"""
import os, sys, json, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
import days as DY  # noqa: E402
import stats as ST  # noqa: E402
from validate import stationary_boot_p, block_ci, holm  # noqa: E402

PREREG = 'docs/STATBOOK_OTHER_SIDE_PREREG_20261213.md'; SCRIPT = 'scripts/statbook/other_side.py'; FAMILY = 'statbook_other_side_20261213'
OUT = os.path.join(REPO, 'scratch', 'statbook', 'other_side')
LO, HI = pd.Timestamp('2016-01-01'), pd.Timestamp('2026-12-11'); SEALED = DY.SEALED
COST_PTS = {'NQ': 1.5, 'ES': 0.9}; USD = {'NQ': 2.0, 'ES': 5.0}
T2_ENTRY = 5          # RTH minute index 5 = 09:35; entry at the 09:34 bar's close (cv-057 dead zone ends 09:34:59)
Z_MDE = 1.645 + 0.842  # one-sided 5%, 80% power


def t1_side(H, L, tr, rh, rl):
    """+1 if minute tr set the new running high, -1 the new low, 0 if both or neither."""
    up = tr == 0 or H[tr] > rh[tr - 1]; dn = tr == 0 or L[tr] < rl[tr - 1]
    return 0 if up == dn else (1 if up else -1)


def bracket(Hp, Lp, Cl, a):
    """Pure: offsets from the entry. Target +a, stop -a (a > 0), else the close offset Cl. Same-minute target and stop = the stop. Rows = paths."""
    Hp, Lp = np.atleast_2d(Hp), np.atleast_2d(Lp); Cl = np.atleast_1d(Cl)
    tu = np.where((Hp >= a).any(axis=1), (Hp >= a).argmax(axis=1), 10 ** 9)
    ts = np.where((Lp <= -a).any(axis=1), (Lp <= -a).argmax(axis=1), 10 ** 9)
    return np.where(ts <= tu, np.where(ts < 10 ** 9, -a, Cl), a)


def events(root, D, E):
    s = D.s; T = D.H.shape[1]; adr = s.adr20.to_numpy(); m20, s20 = s.rr_m20.to_numpy(), s.rr_s20.to_numpy()
    o, pdl, pdh = s.o.to_numpy(), s.pd_l.to_numpy(), s.pd_h.to_numpy(); dates = s.trade_date.to_numpy()
    keep = (pd.DatetimeIndex(dates) >= LO) & (pd.DatetimeIndex(dates) <= HI) & ~((pd.DatetimeIndex(dates) >= SEALED[0]) & (pd.DatetimeIndex(dates) <= SEALED[1]))
    keep &= np.isfinite(adr) & (adr > 0)
    rows = []
    for d in np.where(keep)[0]:
        idx = E.donors(d, f'os|{root}'); sc = adr[d] / adr[idx]
        # T1
        if np.isfinite(m20[d]) and np.isfinite(s20[d]):
            trig = ST.s20_trigger(D, d, m20, s20, T)
            if trig is not None:
                tr, rh, rl = trig; side = t1_side(D.H[d], D.L[d], tr, rh, rl)
                if side:
                    real = side * (D.C[d, T - 1] - D.C[d, tr])
                    base = float(np.nanmean(side * (D.C[idx, T - 1] - D.C[idx, tr]) * sc))
                    rows.append(dict(trade='T1', root=root, date=dates[d], side=side, minute=tr, real_pts=real, base_pts=base, adr=adr[d]))
        # T2 (and its contrast T2X: open above yesterday's high, short back to it)
        for tag, cond, sgn, lvl in (('T2', o[d] < pdl[d], 1, pdl[d]), ('T2X', o[d] > pdh[d], -1, pdh[d])):
            if not (cond and np.isfinite(lvl)):
                continue
            P = D.C[d, T2_ENTRY - 1]; a = sgn * (lvl - P)
            if not a > 0:                                             # already back at / through the level by 09:35: no trade
                continue
            Hp, Lp = ST.Engine.paths(E, np.array([d]), T2_ENTRY, None, np.array([1.0]))
            Hs, Ls = (Hp, Lp) if sgn == 1 else (-Lp, -Hp)              # a short is a long on the mirrored path
            Cl = sgn * (D.C[d, T - 1] - P)
            real = float(bracket(Hs, Ls, Cl, a)[0])
            Hd, Ld = ST.Engine.paths(E, idx, T2_ENTRY, None, sc)
            Hds, Lds = (Hd, Ld) if sgn == 1 else (-Ld, -Hd)
            Cld = sgn * (D.C[idx, T - 1] - D.C[idx, T2_ENTRY - 1]) * sc
            base = float(np.nanmean(bracket(Hds, Lds, Cld, a)))
            rows.append(dict(trade=tag, root=root, date=dates[d], side=sgn, minute=T2_ENTRY, real_pts=real, base_pts=base, adr=adr[d], a_pts=a))
    df = pd.DataFrame(rows)
    df['net_pts'] = df.real_pts - COST_PTS[root]; df['net_adr'] = df.net_pts / df.adr; df['base_adr'] = (df.base_pts - COST_PTS[root]) / df.adr
    df['usd'] = df.net_pts * USD[root]
    return df


def describe(x):
    if not len(x):
        return dict(n=0)
    yr = pd.DatetimeIndex(x.date).year
    return dict(n=int(len(x)), net_adr=round(float(x.net_adr.mean()), 4), base_adr=round(float(x.base_adr.mean()), 4), real_minus_base_adr=round(float((x.net_adr - x.base_adr).mean()), 4),
                net_pts=round(float(x.net_pts.mean()), 2), usd_a_trade=round(float(x.usd.mean()), 2), median_usd=round(float(x.usd.median()), 2), winners=round(float((x.net_pts > 0).mean()), 3),
                worst_usd=round(float(x.usd.min()), 1), by_year={int(y): dict(n=int(len(g)), net_adr=round(float(g.net_adr.mean()), 4)) for y, g in x.groupby(yr)},
                longs=dict(n=int((x.side == 1).sum()), net_adr=round(float(x.net_adr[x.side == 1].mean()), 4)) if (x.side == 1).any() else None,
                shorts=dict(n=int((x.side == -1).sum()), net_adr=round(float(x.net_adr[x.side == -1].mean()), 4)) if (x.side == -1).any() else None)


def test(T, today_adr_nq):
    day = T.groupby('date').net_adr.mean().sort_index(); n = len(day)
    p = stationary_boot_p(day.to_numpy()); ci = block_ci(day.to_numpy())
    mid = day.index[n // 2]; h1, h2 = float(day[day.index < mid].mean()), float(day[day.index >= mid].mean())
    mde = Z_MDE * float(day.std(ddof=1)) / np.sqrt(n)
    return dict(days=n, mean_day_adr=round(float(day.mean()), 4), ci90=[round(c, 4) for c in ci], p=round(p, 4), halves=[round(h1, 4), round(h2, 4)],
                mde_adr=round(mde, 4), mde_nq_pts_today=round(mde * today_adr_nq, 1),
                per_market={r: round(float(g.net_adr.mean()), 4) for r, g in T.groupby('root')})


def log_look():
    lk = dict(family=FAMILY, dataWindow=f'{LO.date()}..2025-05-16 + 2026-06-15..{HI.date()} NQ+ES RTH (sealed and pre-2016 vault excluded)', kind='EXPLORE', tests=2,
              label="row 483: the other side of the stat book, T1 range-not-used-up (S20) + T2 down opens bought back (S13), NQ+ES (the user: 'think if the statistic says this, then what about the other side of the coin')",
              script=SCRIPT, prereg=PREREG, claimSlug=FAMILY, ref='register row 483', notes=json.dumps({'counted': 'T1, T2 pooled NQ+ES day series, Holm 0.05', 'described': 'donor base, per market, T2X contrast, MDE'}))
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def run():
    os.makedirs(OUT, exist_ok=True)
    look = log_look(); print('look', look)
    parts, today_adr = [], None
    for root in ('NQ', 'ES'):
        D = DY.load(root); E = ST.Engine(D)
        assert not ((D.dates >= SEALED[0]) & (D.dates <= SEALED[1])).any(), 'a sealed date was loaded'
        if root == 'NQ':
            today_adr = float(D.s.adr20.dropna().iloc[-1])
        df = events(root, D, E); df.to_parquet(f'{OUT}/trades_{root}.parquet'); parts.append(df)
        print(root, df.groupby('trade').size().to_dict())
    A = pd.concat(parts, ignore_index=True)
    res = dict(look=look, today_nq_adr20=round(today_adr, 1), tests={})
    for t in ('T1', 'T2'):
        res['tests'][t] = test(A[A.trade == t], today_adr)
    hp = holm([res['tests'][t]['p'] for t in ('T1', 'T2')])
    for t, h in zip(('T1', 'T2'), hp):
        x = res['tests'][t]; x['holm_p'] = round(float(h), 4)
        x['confirmed'] = bool(h < 0.05 and all(v > 0 for v in x['per_market'].values()) and all(v > 0 for v in x['halves']))
        x['verdict'] = 'CONFIRMED' if x['confirmed'] else 'NOT SHOWN'
    res['described'] = {f'{t} {r}': describe(A[(A.trade == t) & (A.root == r)]) for t in ('T1', 'T2', 'T2X') for r in ('NQ', 'ES')}
    json.dump(res, open(f'{OUT}/result.json', 'w'), indent=1, default=float)
    for t in ('T1', 'T2'):
        x = res['tests'][t]
        print(f"{t}: {x['days']} days | mean {x['mean_day_adr']:+.4f} ADR20 a day (90% {x['ci90'][0]:+.4f}..{x['ci90'][1]:+.4f}) p {x['p']:.4f} Holm {x['holm_p']:.4f} | "
              f"halves {x['halves']} | NQ {x['per_market'].get('NQ')} ES {x['per_market'].get('ES')} | MDE {x['mde_adr']} ADR20 = {x['mde_nq_pts_today']} NQ pts today -> {x['verdict']}")
    for k, v in res['described'].items():
        if v.get('n'):
            print(f"  {k}: n {v['n']} | net {v['net_adr']:+.4f} ADR (base {v['base_adr']:+.4f}, real-base {v['real_minus_base_adr']:+.4f}) | {v['net_pts']:+.2f} pts = {v['usd_a_trade']:+.2f} $ a trade on one micro | "
                  f"median {v['median_usd']:+.1f} | win {v['winners']:.0%} | worst {v['worst_usd']:+.0f}" + (f" | longs {v['longs']} shorts {v['shorts']}" if k.startswith('T1') else ''))


def selftest():
    H = np.array([10, 11, 12, 12.5, 12.2]); L = np.array([9, 10, 11, 11.5, 8.5]); rh = np.maximum.accumulate(H); rl = np.minimum.accumulate(L)
    ok = [('T1 side: a minute setting a new high is long', t1_side(H, L, 3, rh, rl) == 1), ('T1 side: a new low is short', t1_side(H, L, 4, rh, rl) == -1)]
    Hp = np.array([[0.5, 1.0, 2.1]]); Lp = np.array([[-0.5, -1.0, -1.0]])
    ok.append(('bracket: target first = +a', float(bracket(Hp, Lp, 0.3, 2.0)[0]) == 2.0))
    ok.append(('bracket: stop first = -a', float(bracket(np.array([[0.5, 1.0, 2.1]]), np.array([[-2.5, -1.0, -1.0]]), 0.3, 2.0)[0]) == -2.0))
    ok.append(('bracket: both in one minute = the stop', float(bracket(np.array([[2.5]]), np.array([[-2.5]]), 0.0, 2.0)[0]) == -2.0))
    ok.append(('bracket: neither = the close offset', float(bracket(np.array([[0.5]]), np.array([[-0.5]]), 0.3, 2.0)[0]) == 0.3))
    for name, v in ok:
        print('PASS' if v else 'FAIL', name)
    sys.exit(0 if all(v for _, v in ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
