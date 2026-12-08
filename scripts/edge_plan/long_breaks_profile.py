"""Register row 390 (family long_breaks_profile_20261208, DESCRIBED ONLY, 0 counted tests; plan docs/LONG_BREAKS_PROFILE_PREREG_20261208.md). The user 2026-12-08:
"Are you considering relative volume and all other factors we consider" / "How do longs look when they are most successful". Break and run's saved LONG breaks
(NQ 2016-10..2025-05): dollars a trade, winners and target hits by each factor known at the entry, one factor at a time, then the two-factor table the plan fixed.
Stages: selftest | run (logs ONE look first, hr-023)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/long_breaks_profile.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rotation_delta_breaks as RD  # noqa: E402

X = RD.X; ER, V, L, VG = X.ER, X.V, X.L, X.VG
OUT = os.path.join(ER.EP, 'long_breaks_profile'); FAMILY = CLAIM = 'long_breaks_profile_20261208'; PREREG = 'docs/LONG_BREAKS_PROFILE_PREREG_20261208.md'
RV_DAYS, RV_MIN = 20, 10


def rvol(tod, cumv, grp, i_break):
    """Trade-date volume so far at each break / the median of the same reading at the same minute of the session on the RV_DAYS trade dates before (at least RV_MIN)."""
    first = np.r_[0, np.flatnonzero(grp[1:] != grp[:-1]) + 1]; last = np.r_[first[1:], len(grp)]; g_of = np.searchsorted(first, i_break, side='right') - 1; out = np.full(len(i_break), np.nan)
    for k, (j, g) in enumerate(zip(i_break, g_of)):
        ref = []
        for q in range(max(0, g - RV_DAYS), g):
            a, b = first[q], last[q]; p = np.searchsorted(tod[a:b], tod[j], side='right') - 1
            if p >= 0:
                ref.append(cumv[a + p] - (cumv[a - 1] if a else 0.0))
        if len(ref) >= RV_MIN and np.median(ref) > 0:
            out[k] = (cumv[j] - (cumv[first[g] - 1] if first[g] else 0.0)) / np.median(ref)
    return out


def thirds_label(v):
    q1, q2 = np.nanquantile(v, [1 / 3, 2 / 3]); return np.where(~np.isfinite(v), 'none', np.where(v >= q2, 'high', np.where(v <= q1, 'low', 'mid')))


def selftest():
    ok = []; tod = np.tile(np.arange(10), 25); grp = np.repeat(np.arange(25), 10); vol = np.ones(250); vol[240:] = 3.0; r = rvol(tod, np.cumsum(vol), grp, np.array([244, 44]))
    ok.append(('relative volume: 3x the usual volume so far reads 3', bool(np.isclose(r[0], 3.0)))); ok.append(('fewer than the minimum prior days: no reading', bool(np.isnan(r[1]))))
    ok.append(('thirds label the top and bottom', list(thirds_label(np.arange(9.0)))[::4] == ['low', 'mid', 'high']))
    for n_, g_ in ok:
        print('PASS' if g_ else 'FAIL', n_)
    sys.exit(0 if all(g_ for _, g_ in ok) else 1)


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        lk = L.log_look(dict(family=FAMILY, dataWindow=f'{ER.LO}..{ER.HI} NQ saved break and run book (LONG breaks) + calib minutes + prior-close gauges + the rebuilt Expand gauge', kind='EXPLORE', tests=0,
                             script='scripts/edge_plan/long_breaks_profile.py', prereg=PREREG, claimSlug=CLAIM, ref='register row 390',
                             label="row 390: what break and run's LONG breaks look like when they pay, by every factor known at the entry (the user's question); described only", notes={'reads': 'break_more_trades BASE_with; calib NQ minutes; iv_daily_history; GEX csv; expand_NQ.parquet'}))
        assert lk is not None, 'the look was not logged: nothing is read'; open(mk, 'w').write(str(lk))
    E = pd.read_parquet(os.path.join(ER.EP, 'break_more_trades', 'trades_NQ_BASE_with.parquet')); E = E[E.cell.isin(['IB_BO', 'ON_BO']) & (E.side == 1)].sort_values('ns').reset_index(drop=True)
    B = V.frame('NQ', 'calib'); ns = B.ns.to_numpy(); td = pd.to_datetime(B.trade_date); grp = pd.factorize(td.astype(str) + '|' + B.contract.astype(str))[0]; ib = np.searchsorted(ns, E.ns.to_numpy()); assert (ns[ib] == E.ns.to_numpy()).all()
    et = pd.DatetimeIndex(ns, tz='UTC').tz_convert('America/New_York'); clock = et.hour.to_numpy() * 60 + et.minute.to_numpy(); tod = (clock - 1080) % 1440
    av, bv = np.nan_to_num(B.askv.to_numpy(float)), np.nan_to_num(B.bidv.to_numpy(float)); F, _ = RD.flows(ns, B.high.to_numpy(float), B.low.to_numpy(float), av, bv, grp, ib, np.ones(len(E)))
    dgrp = pd.factorize(td)[0]; rv = rvol(tod, np.cumsum(B.volume.to_numpy(float)), dgrp, ib)
    dc = B.groupby('trade_date').close.last(); dc.index = pd.to_datetime(dc.index); dates = dc.index; pos = dates.searchsorted(pd.to_datetime(E.trade_date).values); assert (dates[pos] == pd.to_datetime(E.trade_date).values).all()
    prev = np.where(pos >= 1, dc.to_numpy()[np.clip(pos - 1, 0, None)], np.nan); prev6 = np.where(pos >= 6, dc.to_numpy()[np.clip(pos - 6, 0, None)], np.nan); prev2 = np.where(pos >= 2, dc.to_numpy()[np.clip(pos - 2, 0, None)], np.nan)
    e_ns = ns[ib + 1]; bclock = clock[ib]; dow = et.dayofweek.to_numpy()[ib]; del B
    G = pd.read_parquet(X.GAUGE); gi = X.reading_at(G.ns.to_numpy(), e_ns); bucket = np.where(gi >= 0, G.bucket.to_numpy()[gi], np.nan); active = np.where(gi >= 0, G.active.to_numpy()[gi], np.nan); del G
    days = pd.DatetimeIndex(sorted(E.trade_date.unique())); pc = VG.session_pct(VG.gauges()[['VIX ratio', 'gamma']], days); di = np.searchsorted(days.values, E.trade_date.to_numpy())
    adr = E.adr.to_numpy(float); usd = E.gross.to_numpy(float) / adr * X.MULT - X.COST; win = (E.gross > 0).to_numpy(); tgt = (E.code == 1).to_numpy(); H = E.H.to_numpy(float)
    lab3 = lambda p: np.where(~np.isfinite(p), 'none', np.where(p >= 2 / 3, 'high', np.where(p <= 1 / 3, 'low', 'mid')))   # noqa: E731
    fac = {
        'which range': np.where(E.cell == 'ON_BO', 'overnight range', 'first-hour range'),
        'time of the break (ET)': np.select([bclock < 600, bclock < 660, bclock < 720, bclock < 840], ['09:30-10:00', '10:00-11:00', '11:00-12:00', '12:00-14:00'], '14:00 on'),
        'day of week': np.array(['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'])[dow],
        'range width / ADR': thirds_label(E.W.to_numpy(float) / adr),
        'relative volume so far': thirds_label(rv),
        'Expand bucket': np.where(~np.isfinite(bucket), 'none', np.where(bucket == 4, 'top', np.where(bucket == 0, 'bottom', 'middle three'))),
        'Expand base active': np.where(~np.isfinite(active), 'none', np.where(active == 1, 'active', 'quiet')),
        'delta, trade date so far': thirds_label(F[:, 2]), 'delta, rotation into the break': thirds_label(F[:, 0]), 'delta, last 60 minutes': thirds_label(F[:, 1]),
        'VIX9D / VIX, prior close': lab3(pc['VIX ratio'].to_numpy()[di]), 'dealer gamma, prior close': lab3(pc['gamma'].to_numpy()[di]),
        'broken high vs prior close / ADR': thirds_label((H - prev) / adr), 'prior day': np.where(~np.isfinite(prev2), 'none', np.where(prev > prev2, 'up day before', 'down day before')),
        'prior five days': np.where(~np.isfinite(prev6), 'none', np.where(prev > prev6, 'up week before', 'down week before')),
    }
    hmask = (E.trade_date < pd.Timestamp('2021-01-01')).to_numpy()

    def row(m):
        return dict(n=int(m.sum()), usd=round(float(usd[m].mean()), 2), win=round(float(win[m].mean()), 3), target=round(float(tgt[m].mean()), 3), usd_first_half=round(float(usd[m & hmask].mean()), 2) if (m & hmask).sum() >= 20 else None,
                    usd_second_half=round(float(usd[m & ~hmask].mean()), 2) if (m & ~hmask).sum() >= 20 else None) if m.sum() >= 20 else dict(n=int(m.sum()))
    res = {'look': open(mk).read().strip(), 'longs': int(len(E)), 'all': row(np.ones(len(E), bool)), 'one factor': {}, 'two factors': {}}
    for name, lab in fac.items():
        res['one factor'][name] = {str(k): row(lab == k) for k in sorted(set(lab)) if k != 'none'}
    a, b = fac['delta, trade date so far'], fac['relative volume so far']
    for x in ('high', 'mid', 'low'):
        for y in ('high', 'mid', 'low'):
            res['two factors'][f'delta {x} / relative volume {y}'] = row((a == x) & (b == y))
    top = usd >= np.quantile(usd, 0.9); res['top tenth of longs by result'] = dict(share_of_all_dollars=round(float(usd[top].sum() / usd.sum()), 2), usd=round(float(usd[top].mean()), 2), rest_usd=round(float(usd[~top].mean()), 2))
    json.dump(res, open(rp, 'w'), indent=1)
    print(res['look'], res['longs'], json.dumps(res['all'])); print(json.dumps(res['top tenth of longs by result']))
    for sec in ('one factor',):
        for name, d in res[sec].items():
            print(name)
            for k, r in d.items():
                print('   ', k, json.dumps(r))
    for k, r in res['two factors'].items():
        print(k, json.dumps(r))


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
