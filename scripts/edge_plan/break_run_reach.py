"""Register row 397 (plan docs/BREAK_RUN_MODEL_DESIGN_20261208.md section 11; look 1074). The user's idea: forecast how far a break will run (its REACH, in R)
from everything known at the break, and put the target there. Walk-forward by year on the 4,063 saved trades (2016-10-07..2025-05-16, nothing later).
Counted: the dynamic target minus today's rule, and minus the best fixed target of each training window, dollars a day, one-sided, Holm 0.10.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/break_run_reach.py selftest|run"""
import json
import os
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import QuantileRegressor

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import break_run_advisor as ADV  # noqa: E402
BRM = ADV.BRM; QV = BRM.QV
OUT = os.path.join(BRM.MAIN_ROOT, 'scratch', 'edge_plan', 'break_run_reach'); MARK, RES = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
QS, GRID, LO_R, HI_R, YEARS, GAP = (0.5, 0.6, 0.7, 0.8), (0.5, 1.0, 1.5, 2.0, 3.0, 4.0), 0.5, 4.0, range(2019, 2026), pd.Timedelta(days=5)


def reach_r(h, l, i0, i1, side, e, stp, unit=None):
    """The furthest favourable move in R before the original stop or the end, no target. A bar that hits the stop adds nothing (stop first)."""
    risk = abs(e - stp) if unit is None else unit; m = 0.0
    for k in range(i0, i1):
        if (l[k] <= stp) if side == 1 else (h[k] >= stp):
            break
        m = max(m, (h[k] - e) if side == 1 else (e - l[k]))
    return m / risk


def usd_at(o, h, l, c, i0, i1, side, e, stp, adr, r_target, unit=None):
    risk = abs(e - stp) if unit is None else unit; tg = ADV._grid(e + side * r_target * risk, side == 1)
    _, _, g = BRM._walk_segment(o, h, l, c, i0, i1, side, e, tg, stp); return float(BRM._to_usd(g, adr))


def selftest():
    h = np.array([101., 103., 102., 108.]); l = np.array([99.5, 100.5, 97.0, 100.])
    ok = [('reach stops counting at the stop bar: 3 points on a 2-point stop = 1.5R', abs(reach_r(h, l, 0, 4, 1, 100.0, 98.0) - 1.5) < 1e-12),
          ('a short mirrors it', abs(reach_r(-l, -h, 0, 4, -1, -100.0, -98.0) - 1.5) < 1e-12)]
    o = np.array([100., 101., 102., 103.]); c = o + 0.5; hh = o + 1.0; ll = o - 0.5
    ok.append(('a 1R target on a 2-point stop fills at 102', abs(usd_at(o, hh, ll, c, 0, 4, 1, 100.0, 98.0, 941.4, 1.0) - float(BRM._to_usd(2.0, 941.4))) < 1e-9))
    for n, v in ok:
        print('PASS' if v else 'FAIL', n)
    sys.exit(0 if all(v for _, v in ok) else 1)


def day_test(dates, x):
    s = pd.Series(np.asarray(x, float), index=pd.to_datetime(dates)).groupby(level=0).sum().sort_index(); lo, hi = QV.block_ci(s.to_numpy(), 0.90)
    v = s.to_numpy(); top = np.sort(v)[:-5].sum() / len(v)
    return dict(days=int(len(s)), mean_day=round(float(v.mean()), 2), lo=round(lo, 2), hi=round(hi, 2), p=round(QV.stationary_boot_p(v), 4), without_best_5_days=round(float(top), 2),
                by_year={int(y): round(float(g.mean()), 2) for y, g in s.groupby(s.index.year)})


def run():
    assert os.path.exists(MARK), 'no look logged'; assert not os.path.exists(RES), 'already run'
    TR, _ = ADV._load_fit_frames(); E = ADV._load_saved_book(); assert (TR.ns.to_numpy() == E.ns.to_numpy()).all()
    B = BRM.V.frame('NQ', 'calib'); B = B[B.ns <= BRM.CUTOFF_NS].reset_index(drop=True); ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close')); del B
    i0 = np.searchsorted(ns, E.ns.to_numpy()) + 1; i1 = np.searchsorted(ns, E.end_ns.to_numpy()) + 1; n = len(TR)
    side, ent, risk, adr = TR.side.to_numpy(int), TR.entry.to_numpy(float), TR.risk.to_numpy(float), TR.adr.to_numpy(float); stp = ent - side * risk; unit = E.dist.to_numpy(float) / 4.0   # R = a quarter of the rule's own distance D, so 4R is exactly today's target (the stop sits on the tick grid)
    reach = np.array([reach_r(h, l, int(i0[k]), int(i1[k]), int(side[k]), ent[k], stp[k], unit[k]) for k in range(n)])
    U = {r: np.array([usd_at(o, h, l, c, int(i0[k]), int(i1[k]), int(side[k]), ent[k], stp[k], adr[k], r, unit[k]) for k in range(n)]) for r in GRID}
    p0 = TR.usd_p0.to_numpy(float); assert np.allclose(U[4.0], p0, atol=1e-6), 'the 4R target does not reproduce today\'s rule'
    td = pd.to_datetime(TR.trade_date); dyn, fixed, tgt, pred_all, chosen = (np.full(n, np.nan) for _ in range(5)); picks = {}

    def fitq(tr, q):
        st = BRM._fit_preprocessor(TR.iloc[tr], extra_cols=ADV.EXTRA_ENTRY_COLS); Xa, _ = BRM._transform_features(TR.iloc[tr], st)
        m = QuantileRegressor(quantile=q, alpha=0.0, solver='highs').fit(Xa, reach[tr]); return st, m

    def policy_usd(idx, pred):
        t = np.clip(pred, LO_R, HI_R); return np.array([usd_at(o, h, l, c, int(i0[k]), int(i1[k]), int(side[k]), ent[k], stp[k], adr[k], float(tk), unit[k]) for k, tk in zip(idx, t)]), t

    for y in YEARS:
        te = np.flatnonzero(td.dt.year.to_numpy() == y); tr = np.flatnonzero((td < pd.Timestamp(f'{y}-01-01') - GAP).to_numpy())
        cut = int(len(tr) * 0.7); a, b = tr[:cut], tr[cut:]; b = b[(td.iloc[b] > td.iloc[a].max() + GAP).to_numpy()]; best = None
        for q in QS:
            st, m = fitq(a, q); Xb, _ = BRM._transform_features(TR.iloc[b], st); u, _ = policy_usd(b, m.predict(Xb)); s = float(u.mean())
            if best is None or s > best[0]:
                best = (s, q)
        q = best[1]; st, m = fitq(tr, q); Xt, _ = BRM._transform_features(TR.iloc[te], st); pr = m.predict(Xt); u, t = policy_usd(te, pr)
        dyn[te], tgt[te], pred_all[te], chosen[te] = u, t, pr, q; fx = max(GRID, key=lambda r: U[r][tr].mean()); fixed[te] = U[fx][te]; picks[y] = dict(quantile=q, best_fixed_target_r=fx, train=int(len(tr)), decide=int(len(te)))
        print(y, picks[y], 'dyn-p0 a trade', round(float((u - p0[te]).mean()), 2), flush=True)
    d = np.isfinite(dyn); D = td[d]
    t1, t2 = day_test(D, dyn[d] - p0[d]), day_test(D, dyn[d] - fixed[d]); adj = QV.holm([t1['p'], t2['p']])
    third = pd.qcut(pred_all[d], 3, labels=['low', 'middle', 'high']); R, T = reach[d], tgt[d]; sees = {}
    for g in ('low', 'middle', 'high'):
        k = np.asarray(third == g); sees[g] = dict(n=int(k.sum()), forecast_median_r=round(float(np.median(pred_all[d][k])), 2), reach_median_r=round(float(np.median(R[k])), 2), reach_mean_r=round(float(R[k].mean()), 2),
                                                   reached_half_r=round(float((R[k] >= 0.5).mean()), 3), reached_1r=round(float((R[k] >= 1).mean()), 3), reached_2r=round(float((R[k] >= 2).mean()), 3), reached_4r=round(float((R[k] >= 4).mean()), 3),
                                                   usd_rule=round(float(p0[d][k].mean()), 2), usd_dynamic=round(float(dyn[d][k].mean()), 2))
    rho = float(pd.Series(pred_all[d]).corr(pd.Series(R), method='spearman'))
    res = dict(look=int(open(MARK).read().strip()), trades=int(d.sum()), picks=picks, per_trade=dict(rule=round(float(p0[d].mean()), 2), dynamic=round(float(dyn[d].mean()), 2), best_fixed=round(float(fixed[d].mean()), 2),
               fixed_grid_all_decision_years={str(r): round(float(U[r][d].mean()), 2) for r in GRID}),
               counted=dict(dynamic_minus_rule=dict(t1, holm_p=round(float(adj[0]), 4)), dynamic_minus_best_fixed=dict(t2, holm_p=round(float(adj[1]), 4))),
               forecast_sees_reach=dict(spearman=round(rho, 3), thirds=sees), targets_set=dict(median_r=round(float(np.median(T)), 2), share_at_floor=round(float((T <= LO_R + 1e-9).mean()), 3), share_at_cap=round(float((T >= HI_R - 1e-9).mean()), 3),
               quartiles_r=[round(float(x), 2) for x in np.quantile(T, [0.25, 0.5, 0.75])]), reach_all=dict(median_r=round(float(np.median(R)), 2), reached_1r=round(float((R >= 1).mean()), 3), reached_4r=round(float((R >= 4).mean()), 3)))
    json.dump(res, open(RES, 'w'), indent=1); pd.DataFrame(dict(ns=TR.ns[d], trade_date=D, reach=R, pred=pred_all[d], target=T, usd_rule=p0[d], usd_dyn=dyn[d], usd_fixed=fixed[d])).to_parquet(os.path.join(OUT, 'trades.parquet'))
    print(json.dumps({k: res[k] for k in ('per_trade', 'counted', 'forecast_sees_reach', 'targets_set', 'reach_all')}, indent=1))


if __name__ == '__main__':
    {'selftest': selftest, 'run': run}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
