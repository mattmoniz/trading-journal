#!/usr/bin/env python3
"""Register row 343 (docs/GAP_SIGN_AND_WEEK_DOWN_PREREG_20261206.md Part 1): does the opening gap say whether shorts at prior-day and
pivot levels pay? A plain stand-in rule on NQ minute bars to 2025-05-16 (not the live detector, hr-057). Stages: selftest | probe | run."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
for _p in ('fire_sim', 'quant', 'grind_up', 'msm'):
    sys.path.insert(0, os.path.join(ROOT, 'scripts', _p))

FAMILY, PREREG = 'gap_sign_level_shorts_10y_20261206', 'docs/GAP_SIGN_AND_WEEK_DOWN_PREREG_20261206.md'
SCRIPT = 'scripts/edge_plan/gap_sign_level_shorts.py'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'gap_sign_level_shorts')
LO, HIC, BR, COST, TICK = -0.26, 0.31, 0.05, 1.0, 0.25          # row 341's gap cut points; bracket in ADR20; points a round trip
ADR_NOW, USD_PT = 910.4, 2.0                                    # today's dollars: one MNQ (server/config/instruments.js, hr-005)
T0, T_IB, T_LAST, T_EXIT, SLIDE = 575, 630, 929, 954, 20        # New York minutes: entries 09:35..15:29, out at the close of the 15:54 bar
C_FROM, RECENT, PRIMARY = '2016-10-03', '2023-01-03', ('PD', 'FLOOR')


def table():
    """Day table to 2025-05-16 with yesterday's cash high / low / close, the gap and the roll flag; roll sessions dropped."""
    import big_days_anatomy as B
    import fire_sequence_big_days as M
    bars, code = M.bars_10y()
    T = B.day_table(bars, sorted(bars), since='2016-09-01')
    T['code'] = code.reindex(T.index)
    P = T.shift(1)
    T['ph'], T['pl'], T['pc'], T['roll'], T['gap_slid'] = P.hi, P.lo, P.c, T.code.ne(P.code), T.gap.shift(SLIDE)
    return bars, T[(T.index >= C_FROM) & T.adr.notna() & T.ph.notna() & T.gap.notna() & ~T.roll]


def gtype(g):
    return np.where(g < LO, 'lower', np.where(g > HIC, 'higher', np.where(np.isfinite(g), 'flat', 'none')))


def levels(ph, pl, pc):
    pp = (ph + pl + pc) / 3
    return {'PD': dict(PDH=ph, PDL=pl, PDC=pc), 'FLOOR': dict(PP=pp, R1=2 * pp - pl, S1=2 * pp - ph, R2=pp + (ph - pl), S2=pp - (ph - pl))}


def touch(h, l, em, X, side, t0):
    """First bar from t0 to T_LAST that trades at least one tick through X while the bar before was wholly on the near side."""
    cond = ((h[1:] >= X + TICK) & (h[:-1] < X)) if side < 0 else ((l[1:] <= X - TICK) & (l[:-1] > X))
    i = np.flatnonzero(cond & (em[1:] >= t0) & (em[1:] <= T_LAST))
    return int(i[0]) + 1 if len(i) else None


def trade(o, h, l, c, em, i, X, side, b, entry_stop=True):
    """Points before cost for an entry at X on bar i (side +1 long, -1 short), stop and target b away; and the no-bracket marks."""
    je = int(np.flatnonzero(em <= T_EXIT)[-1])
    adv = (l <= X - b) if side > 0 else (h >= X + b)
    fav = (h >= X + b) if side > 0 else (l <= X - b)
    if entry_stop and adv[i]:
        pnl, kind = -b, 'stop'
    else:
        a, f = np.flatnonzero(adv[i + 1:je + 1]), np.flatnonzero(fav[i + 1:je + 1])
        ja, jf = (i + 1 + int(a[0]) if len(a) else None), (i + 1 + int(f[0]) if len(f) else None)
        if ja is not None and (jf is None or ja <= jf):
            stop = X - side * b
            fill = min(stop, o[ja]) if side > 0 else max(stop, o[ja])        # a bar that opens beyond the stop fills at its open (cv-030)
            pnl, kind = side * (fill - X), 'stop'
        elif jf is not None:
            pnl, kind = b, 'target'
        else:
            pnl, kind = side * (c[je] - X), 'time'
    k = lambda mins: min(int(np.searchsorted(em, em[i] + mins)), je)
    return pnl, kind, side * (c[k(30)] - X), side * (c[k(60)] - X), side * (c[je] - X)


def simulate(bars, T, br=BR, entry_stop=True):
    rows = []
    rt = lambda v: round(v / TICK) * TICK
    for d, t in T.iterrows():
        x = bars[d]
        m = (x['et_min'] >= 570) & (x['et_min'] <= 959)
        em, o, h, l, c = x['et_min'][m], x['open'][m], x['high'][m], x['low'][m], x['close'][m]
        if len(em) < 120 or em[-1] < T_EXIT:
            continue                                                       # a half day or a broken session: no trade
        b = max(rt(br * t.adr), 2 * TICK)
        L = levels(t.ph, t.pl, t.pc)
        e5, eib = em < 575, em < T_IB
        L['OR5'] = dict(OR5H=h[e5].max(), OR5L=l[e5].min()) if e5.any() else {}
        L['IB'] = dict(IBH=h[eib].max(), IBL=l[eib].min()) if eib.any() else {}
        for fam, lv in L.items():
            for name, X in lv.items():
                X = rt(float(X))
                for side in (-1, 1):
                    i = touch(h, l, em, X, side, T_IB if fam == 'IB' else T0)
                    if i is None:
                        continue
                    pnl, kind, m30, m60, mcl = trade(o, h, l, c, em, i, X, side, b, entry_stop)
                    rows.append((d, fam, name, side, int(em[i]), pnl, kind, m30, m60, mcl, t.adr))
    R = pd.DataFrame(rows, columns=['day', 'fam', 'level', 'side', 'em', 'pts', 'kind', 'm30', 'm60', 'mcl', 'adr'])
    R['r'] = R.pts / R.adr - COST / ADR_NOW          # amendment 1: the cost is 1 point at today's ADR20 in every year (a fixed point was 2% of ADR20 in 2016)
    for k in ('m30', 'm60', 'mcl'):
        R[k] = R[k] / R.adr
    R['gap'], R['gtyp'], R['gtyp_slid'] = R.day.map(T.gap), gtype(R.day.map(T.gap).to_numpy(float)), gtype(R.day.map(T.gap_slid).to_numpy(float))
    return R


def usd(r):
    return round(float(r) * ADR_NOW * USD_PT, 2)


def cell(g):
    if not len(g):
        return dict(n=0)
    return dict(n=int(len(g)), sessions=int(g.day.nunique()), per_fire=round(float(g.r.mean()), 5), usd_today=usd(g.r.mean()), win=round(float((g.pts > 0).mean()), 3),
                stop=round(float((g.kind == 'stop').mean()), 3), target=round(float((g.kind == 'target').mean()), 3))


def diff(S, col='gtyp'):
    import fire_sequence_big_days as M
    r = M.boot_two(S.r.to_numpy(), (S[col] == 'lower').to_numpy(), (S[col] == 'higher').to_numpy(), S.day.to_numpy())
    if 'diff' in r:
        r['usd_today'] = usd(r['diff'])
    return r


def read(R, T, deep=True):
    import validate as V
    era = lambda S, e: S[S.day < RECENT] if e == '2016-2022' else S[S.day >= RECENT]
    S = R[(R.side == -1) & R.fam.isin(PRIMARY)]
    Lg = R[(R.side == 1) & R.fam.isin(PRIMARY)]
    out = dict(sessions=int(len(T)), sessions_by_gap=pd.Series(gtype(T.gap.to_numpy(float))).value_counts().to_dict(),
               shorts={g: cell(S[S.gtyp == g]) for g in ('lower', 'flat', 'higher')}, longs={g: cell(Lg[Lg.gtyp == g]) for g in ('lower', 'flat', 'higher')},
               primary=diff(S), primary_by_period={e: diff(era(S, e)) for e in ('2016-2022', '2023-2025')}, placebo=diff(S, 'gtyp_slid'), longs_diff=diff(Lg))
    low_days = T.index[gtype(T.gap.to_numpy(float)) == 'lower']
    x = S[S.gtyp == 'lower'].groupby('day').r.sum().reindex(low_days).fillna(0.0)
    out['lower_open_shorts'] = dict(p_above_zero=V.stationary_boot_p(x.to_numpy()), per_session_usd=usd(x.mean()), band90_per_session=[usd(v) for v in V.block_ci(x.to_numpy())],
                                    recent_per_fire=cell(era(S[S.gtyp == 'lower'], '2023-2025')), top5_share=round(float(x.sort_values(ascending=False).head(5).sum() / x.sum()), 2) if x.sum() != 0 else None)
    d0, p0, d1 = out['primary'].get('diff', 0), out['primary'].get('p_one', 1), out['placebo'].get('diff', 0)
    out['pass'] = bool(p0 < 0.05 and d0 > 0 and all(out['primary_by_period'][e].get('diff', -1) > 0 for e in out['primary_by_period']) and d1 < 0.5 * d0)
    out['useful'] = bool(out['pass'] and out['lower_open_shorts']['p_above_zero'] < 0.05 and out['lower_open_shorts']['recent_per_fire'].get('per_fire', -1) > 0)
    if not deep:
        return out
    out['by_level'] = {lv: {g: [int(len(q[q.gtyp == g])), usd(q.r[q.gtyp == g].mean()) if (q.gtyp == g).any() else None] for g in ('lower', 'flat', 'higher')} for lv, q in S.groupby('level')}
    q5 = pd.qcut(T.gap, 5, labels=False)
    S5 = S.assign(q=S.day.map(q5))
    out['gap_fifths'] = dict(edges=[round(float(v), 2) for v in T.gap.quantile([0.2, 0.4, 0.6, 0.8])], shorts=[[int((S5.q == k).sum()), usd(S5.r[S5.q == k].mean())] for k in range(5)],
                             longs=[[int((Lg.day.map(q5) == k).sum()), usd(Lg.r[Lg.day.map(q5) == k].mean())] for k in range(5)])
    yr = S.assign(y=S.day.str[:4])
    out['by_year'] = {y: [usd(g.r[g.gtyp == 'lower'].mean()) if (g.gtyp == 'lower').any() else None, usd(g.r[g.gtyp == 'higher'].mean()) if (g.gtyp == 'higher').any() else None] for y, g in yr.groupby('y')}
    out['no_bracket_shorts'] = {g: {k: round(float(S[k][S.gtyp == g].mean()), 5) for k in ('m30', 'm60', 'mcl')} for g in ('lower', 'flat', 'higher')}
    out['no_bracket_diff_close'] = diff(S.assign(r=S.mcl))
    for fam in ('OR5', 'IB'):
        Q = R[(R.side == -1) & (R.fam == fam)]
        out['shorts_' + fam] = dict(cells={g: cell(Q[Q.gtyp == g]) for g in ('lower', 'flat', 'higher')}, diff=diff(Q))
    out['sign_only'] = dict(down=cell(S[S.gap < 0]), up=cell(S[S.gap > 0]))
    return out


def selftest():
    em = np.arange(570, 960)
    o = np.full(len(em), 100.0); h = o + 0.25; l = o - 0.25; c = o.copy()
    h2 = h.copy(); h2[10] = 101.5
    assert touch(h2, l, em, 101.0, -1, T0) == 10 and touch(h2, l, em, 101.0, -1, 600) is None
    assert trade(o, h2, l, c, em, 10, 101.0, -1, 1.0)[:2] == (1.0, 'target')            # the 09:41 bar's low of 99.75 is the target
    h3 = h2.copy(); h3[12] = 102.25; l3 = l + 0.9
    assert trade(o, h3, l3, c, em, 10, 101.0, -1, 1.0)[:2] == (-1.0, 'stop')
    assert trade(o, h2, l3, c, em, 10, 101.0, -1, 1.0)[:2] == (1.0, 'time')              # no stop, no target: out at the 15:54 close (100)
    h4 = h2.copy(); h4[10] = 102.5
    assert trade(o, h4, l3, c, em, 10, 101.0, -1, 1.0)[:2] == (-1.0, 'stop')             # stop inside the entry bar
    o5 = o.copy(); o5[12] = 103.0; h5 = h3.copy(); h5[12] = 103.5
    assert trade(o5, h5, l3, c, em, 10, 101.0, -1, 1.0)[0] == -2.0                       # opened beyond the stop: filled at the open
    l6 = l.copy(); l6[10] = 98.5
    assert touch(h, l6, em, 99.0, 1, T0) == 10 and trade(o, h + 0.9, l6, c, em, 10, 99.0, 1, 1.0)[:2] == (1.0, 'target')
    assert gtype(np.array([-0.3, 0.0, 0.4, np.nan])).tolist() == ['lower', 'flat', 'higher', 'none']
    lv = levels(110.0, 90.0, 100.0)
    assert lv['FLOOR']['PP'] == 100.0 and lv['FLOOR']['R1'] == 110.0 and lv['FLOOR']['S2'] == 80.0
    print('selftest ok')


def probe():
    """Counts only: sessions and fires by gap type and side. No result is printed."""
    bars, T = table()
    R = simulate(bars, T)
    P = R[R.fam.isin(PRIMARY)]
    print(json.dumps(dict(sessions=int(len(T)), first=T.index[0], last=T.index[-1], by_gap=pd.Series(gtype(T.gap.to_numpy(float))).value_counts().to_dict(),
                          fires={f'{"short" if s < 0 else "long"} {g}': int(((P.side == s) & (P.gtyp == g)).sum()) for s in (-1, 1) for g in ('lower', 'flat', 'higher')},
                          fires_other_families=R[~R.fam.isin(PRIMARY)].groupby('fam').size().to_dict(), median_bracket_pts=float((BR * T.adr).median()))))


def run():
    import fire_sequence_big_days as M
    os.makedirs(OUT, exist_ok=True)
    rp = os.path.join(OUT, 'result.json')
    if os.path.exists(rp):
        sys.exit('result.json exists: this look was already taken')
    lk = M.look(FAMILY, 'NQ stitched 1-minute bars 2016-09..2025-05-16 (explore), NYSE sessions', 2, 'Opening gap vs shorts at prior-day and pivot levels (stand-in rule); primary difference + lower-open shorts above zero',
                script=SCRIPT, out=OUT, prereg=PREREG, user_words='Do both (the opening-gap sign for shorts on 10 years)')
    bars, T = table()
    R = simulate(bars, T)
    res = dict(look=lk, **read(R, T))
    for br in (0.03, 0.10):
        Rb = simulate(bars, T, br)
        res[f'bracket_{br}'] = {k: v for k, v in read(Rb, T, deep=False).items() if k in ('shorts', 'primary', 'primary_by_period')}
    R.to_parquet(os.path.join(OUT, 'trades.parquet'))
    json.dump(res, open(rp, 'w'), indent=1, default=str)
    print(json.dumps(dict(look=lk, passed=res['pass'], useful=res['useful'])), 'written', rp)


def literal(o, h, l, c, em, X, side, b, t0):
    """The same rule written as a plain bar-by-bar loop (audit only)."""
    i = None
    for k in range(1, len(em)):
        if t0 <= em[k] <= T_LAST and ((side < 0 and h[k] >= X + TICK and h[k - 1] < X) or (side > 0 and l[k] <= X - TICK and l[k - 1] > X)):
            i = k
            break
    if i is None:
        return None
    je = max(j for j in range(len(em)) if em[j] <= T_EXIT)
    stop, tgt = X - side * b, X + side * b
    hs = lambda j: (l[j] <= stop) if side > 0 else (h[j] >= stop)
    ht = lambda j: (h[j] >= tgt) if side > 0 else (l[j] <= tgt)
    if hs(i):
        return int(em[i]), -b
    for j in range(i + 1, je + 1):
        if hs(j):
            return int(em[i]), side * ((min(stop, o[j]) if side > 0 else max(stop, o[j])) - X)
        if ht(j):
            return int(em[i]), b
    return int(em[i]), side * (c[je] - X)


def audit():
    """After the read: a literal recount on 150 sessions, the entry-bar assumption, and the scale of the bracket by year."""
    bars, T = table()
    R = pd.read_parquet(os.path.join(OUT, 'trades.parquet'))
    P = R[R.fam.isin(PRIMARY)].set_index(['day', 'level', 'side'])
    rt = lambda v: round(v / TICK) * TICK
    seen = same = missing = 0
    for d in np.random.default_rng(7).choice(T.index.to_numpy(), 150, replace=False):
        x, t = bars[d], T.loc[d]
        m = (x['et_min'] >= 570) & (x['et_min'] <= 959)
        em, o, h, l, c = x['et_min'][m], x['open'][m], x['high'][m], x['low'][m], x['close'][m]
        if len(em) < 120 or em[-1] < T_EXIT:
            continue
        b = max(rt(BR * t.adr), 2 * TICK)
        for fam, lv in levels(t.ph, t.pl, t.pc).items():
            for name, X in lv.items():
                for side in (-1, 1):
                    got = literal(o, h, l, c, em, rt(float(X)), side, b, T0)
                    key = (d, name, side)
                    if got is None:
                        missing += int(key in P.index)
                        continue
                    seen += 1
                    same += int(key in P.index and int(P.loc[key, 'em']) == got[0] and abs(float(P.loc[key, 'pts']) - got[1]) < 1e-9)
    Rv = simulate(bars, T, BR, entry_stop=False)
    J = R.merge(Rv, on=['day', 'fam', 'level', 'side'], suffixes=('', '_v'))
    S = J[(J.side == -1) & J.fam.isin(PRIMARY)]
    v = read(Rv, T, deep=False)
    out = dict(literal_recount=dict(trades=seen, identical=same, in_run_but_not_literal=missing),
               entry_bar_stop_share={e: round(float((q.pts != q.pts_v).mean()), 3) for e, q in (('2016-2019', S[S.day < '2020']), ('2020-2022', S[(S.day >= '2020') & (S.day < RECENT)]), ('2023-2025', S[S.day >= RECENT]))},
               entry_bar_ignored=dict(shorts={g: [x.get('n'), x.get('usd_today'), x.get('win')] for g, x in v['shorts'].items()}, primary=v['primary'], by_period=v['primary_by_period']),
               adr_median_by_year={y: round(float(g.adr.median()), 1) for y, g in T.groupby(T.index.str[:4])})
    json.dump(out, open(os.path.join(OUT, 'audit.json'), 'w'), indent=1, default=str)
    for k, x in out.items():
        print(k, json.dumps(x, default=str))


if __name__ == '__main__':
    {'selftest': selftest, 'probe': probe, 'run': run, 'audit': audit}[sys.argv[1] if len(sys.argv) > 1 else 'selftest']()
