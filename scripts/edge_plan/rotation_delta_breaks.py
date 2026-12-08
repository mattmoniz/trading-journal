"""Register row 388 (family rotation_delta_short_breaks_20261208, one counted test; plan docs/ROTATION_DELTA_SHORT_BREAKS_PREREG_20261208.md). The user 2026-12-08:
"Can we hone in shorts with a rotational cumulative delta". Break and run's saved book (BRK:IB_BO + BRK:ON_BO, NQ 2016-10..2025-05): the cumulative delta share of the rotation
into each break (from the bar after the 240-minute extreme to the break bar), signed WITH the trade; short breaks, top third minus bottom third, dollars a trade.
Stages: selftest | run (logs ONE look first, hr-023)
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/rotation_delta_breaks.py <stage>"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import expand_retest as X  # noqa: E402

ER, V, L = X.ER, X.V, X.L
OUT = os.path.join(ER.EP, 'rotation_delta_breaks'); FAMILY = CLAIM = 'rotation_delta_short_breaks_20261208'; PREREG = 'docs/ROTATION_DELTA_SHORT_BREAKS_PREREG_20261208.md'
LOOKBACK, MIN_BARS, SPLIT = 240, 5, '2021-01-01'


def flows(ns, h, l, av, bv, grp, i_break, side):
    """Per event: flow with the trade over (rotation, last 60 bars, trade date so far), and the rotation's length. grp = an id constant within one trade date and contract.
    The break bar is included (closed at the entry); the rotation starts the bar AFTER the extreme of the LOOKBACK bars ending at the break bar."""
    n = len(i_break); out = np.full((n, 3), np.nan); length = np.full(n, np.nan); d = av - bv; t = av + bv; cd, ct = np.concatenate([[0.0], np.cumsum(d)]), np.concatenate([[0.0], np.cumsum(t)])
    first = np.r_[0, np.flatnonzero(grp[1:] != grp[:-1]) + 1]; start_of = first[np.searchsorted(first, np.arange(len(grp)), side='right') - 1]
    share = lambda a, b: (cd[b + 1] - cd[a]) / (ct[b + 1] - ct[a]) if b >= a and ct[b + 1] > ct[a] else np.nan   # noqa: E731
    for k in range(n):
        j = int(i_break[k]); s0 = int(start_of[j]); a = max(s0, j - LOOKBACK + 1); s = side[k]
        if j - a + 1 < MIN_BARS:
            continue
        x = a + (int(np.argmax(h[a:j + 1])) if s == -1 else int(np.argmin(l[a:j + 1])))
        if j - x >= MIN_BARS:
            out[k, 0] = s * share(x + 1, j); length[k] = j - x
        out[k, 1] = s * share(max(s0, j - 59), j); out[k, 2] = s * share(s0, j)
    return out, length


def thirds(v, m):
    q1, q2 = np.nanquantile(v[m], [1 / 3, 2 / 3]); ok = m & np.isfinite(v)
    return ok & (v >= q2), ok & (v > q1) & (v < q2), ok & (v <= q1)


def selftest():
    ok = []; n = 30; ns = np.arange(n); h = np.full(n, 100.0); l = np.full(n, 99.0); h[10] = 105.0; av = np.full(n, 10.0); bv = np.full(n, 10.0); bv[11:21] = 30.0; grp = np.zeros(n, int)
    f, ln = flows(ns, h, l, av, bv, grp, np.array([20]), np.array([-1.0]))
    ok.append(('a short break: rotation = the bars after the high, selling-led flow reads WITH the trade', bool(np.isclose(f[0, 0], 0.5) and ln[0] == 10)))
    ok.append(('trade-date-so-far uses every bar from the session start', bool(np.isclose(f[0, 2], (30 * 10 - 10 * 10) / (21 * 10 + 11 * 10 + 10 * 30)))))
    f2, _ = flows(ns, h, l, av, bv, grp, np.array([20]), np.array([1.0])); ok.append(('a long reads the same flow with the opposite sign on the shared windows', bool(np.isclose(f2[0, 2], -f[0, 2]))))
    grp2 = grp.copy(); grp2[15:] = 1; f3, _ = flows(ns, h, l, av, bv, grp2, np.array([20]), np.array([-1.0])); ok.append(('no bar from another trade date is used', bool(np.isclose(f3[0, 2], 0.5))))
    for n_, g_ in ok:
        print('PASS' if g_ else 'FAIL', n_)
    sys.exit(0 if all(g_ for _, g_ in ok) else 1)


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        lk = L.log_look(dict(family=FAMILY, dataWindow=f'{ER.LO}..{ER.HI} NQ saved break and run book + calib minutes (ask / bid volume)', kind='EXPLORE', tests=1, script='scripts/edge_plan/rotation_delta_breaks.py', prereg=PREREG,
                             claimSlug=CLAIM, ref='register row 388', label="row 388: break and run's SHORT breaks by the cumulative delta share of the rotation into the break (the user's idea); top third minus bottom third, two-sided 0.10",
                             notes={'reads': 'break_more_trades BASE_with (IB_BO, ON_BO); calib NQ minutes'}))
        assert lk is not None, 'the look was not logged: nothing is read'; open(mk, 'w').write(str(lk))
    E = pd.read_parquet(os.path.join(ER.EP, 'break_more_trades', 'trades_NQ_BASE_with.parquet')); E = E[E.cell.isin(['IB_BO', 'ON_BO'])].sort_values('ns').reset_index(drop=True)
    B = V.frame('NQ', 'calib'); ns = B.ns.to_numpy(); grp = pd.factorize(pd.to_datetime(B.trade_date).astype(str) + '|' + B.contract.astype(str))[0]; ib = np.searchsorted(ns, E.ns.to_numpy()); assert (ns[ib] == E.ns.to_numpy()).all()
    side = E.side.to_numpy(float); F, length = flows(ns, B.high.to_numpy(float), B.low.to_numpy(float), np.nan_to_num(B.askv.to_numpy(float)), np.nan_to_num(B.bidv.to_numpy(float)), grp, ib, side); del B
    usd = E.gross.to_numpy(float) / E.adr.to_numpy(float) * X.MULT - X.COST; win = (E.gross > 0).to_numpy(); days = pd.DatetimeIndex(sorted(E.trade_date.unique())); di = np.searchsorted(days.values, E.trade_date.to_numpy()); T = len(days)
    res = {'look': open(mk).read().strip(), 'trades': int(len(E)), 'counted': {}, 'described': {}}

    def cut(v, m, seed):
        top, mid, bot = thirds(v, m); r = X.day_diff(X.per_day(di, T, usd, top), X.per_day(di, T, usd, bot), seed=seed, days=days, split=SPLIT)
        r.update(top_usd=round(float(usd[top].mean()), 2), middle_usd=round(float(usd[mid].mean()), 2), bottom_usd=round(float(usd[bot].mean()), 2), top_winrate=round(float(win[top].mean()), 3), middle_winrate=round(float(win[mid].mean()), 3),
                 bottom_winrate=round(float(win[bot].mean()), 3), n_top=int(top.sum()), n_bottom=int(bot.sum()), top_flow_min=round(float(np.nanmin(v[top])), 3), bottom_flow_max=round(float(np.nanmax(v[bot])), 3))
        return r
    sh, lg = side == -1, side == 1; c = cut(F[:, 0], sh, 388_001); c['verdict'] = ER.verdict(c['diff'], c['p_two'], c['p_two'], c['halves']); res['counted']['SHORT breaks, rotation flow with the trade, top minus bottom third'] = c
    D = res['described']; D['SHORT last 60 minutes'] = cut(F[:, 1], sh, 388_002); D['SHORT trade date so far'] = cut(F[:, 2], sh, 388_003)
    D['LONG rotation'] = cut(F[:, 0], lg, 388_004); D['LONG last 60 minutes'] = cut(F[:, 1], lg, 388_005); D['LONG trade date so far'] = cut(F[:, 2], lg, 388_006)
    for cl in ('IB_BO', 'ON_BO'):
        D[f'SHORT rotation, {cl}'] = cut(F[:, 0], sh & (E.cell == cl).to_numpy(), 388_010 + len(D))
    D['rotation length, bars'] = dict(short_median=float(np.nanmedian(length[sh])), long_median=float(np.nanmedian(length[lg])), short_with_a_rotation=int(np.isfinite(F[sh, 0]).sum()), shorts=int(sh.sum()))
    D['short side, all'] = dict(usd=round(float(usd[sh].mean()), 2), n=int(sh.sum())); D['long side, all'] = dict(usd=round(float(usd[lg].mean()), 2), n=int(lg.sum()))
    json.dump(res, open(rp, 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
