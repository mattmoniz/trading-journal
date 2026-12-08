"""Audit of row 400 design 2 (look 1085 SHOWN): description only (tests = 0), same data window (NQ 2016-10..2025-05-16, nothing later).
Checks: rank correlation, without 2020, per year; partial on the ES day's own return (is it the funds or the day's direction?); split by up/down day;
a tradeable rule with ROLLING cutoffs (pending forced cut over the last 3 days vs the prior 250 days' fifths) in dollars after $3, day-blocked 90 %.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/vol_control_audit.py run"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import vol_control_selling as VC  # noqa: E402
BRM, MP, QV = VC.BRM, VC.MP, VC.QV
OUT = VC.OUT


def run():
    mk, rp = os.path.join(OUT, 'audit_look.txt'), os.path.join(OUT, 'audit.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family='vol_control_20261208', dataWindow='2016-10..2025-05-16 NQ 1-minute bars + ES daily closes; nothing later', kind='EXPLORE', tests=0,
                            script='scripts/edge_plan/vol_control_audit.py', prereg='docs/VOL_CONTROL_PREREG_20261208.md (audit of the shown design 2, description)', ref='vol control audit 20261208',
                            label='audit of row 400 design 2: rank corr, ex-2020, per year, partial on the day return, up/down split, rolling-cutoff trade in dollars', notes={}))], cwd=VC.ROOT, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    E = VC.es_table(); B = BRM.V.frame('NQ', 'calib'); B = B[B.ns <= BRM.CUTOFF_NS].reset_index(drop=True); A = MP.adr20_table(B)
    W = VC.windows(B, A); W = W[(W.index >= VC.LO) & (W.index <= VC.HI) & np.isfinite(W.adr)]
    days = W.index; n = len(days); E = E.set_index('trade_date').reindex(days)
    X, R = E.X.to_numpy(), E.ret.to_numpy(); L10 = W.last10.to_numpy()
    Y = np.array([np.nanmean(L10[i + 1:i + 4]) if i + 3 < n and np.isfinite(L10[i + 1:i + 4]).any() else np.nan for i in range(n)])
    m = np.isfinite(X) & np.isfinite(Y) & np.isfinite(R); x, y, r, d = X[m], Y[m], R[m], days[m]
    res = dict(look=int(open(mk).read().strip()), n=int(m.sum()))
    res['pearson'] = round(float(np.corrcoef(x, y)[0, 1]), 4)
    res['spearman'] = round(float(pd.Series(x).corr(pd.Series(y), method='spearman')), 4)
    k = d.year != 2020; res['pearson_ex2020'] = round(float(np.corrcoef(x[k], y[k])[0, 1]), 4)
    res['by_year'] = {int(yr): round(float(np.corrcoef(x[d.year == yr], y[d.year == yr])[0, 1]), 3) for yr in sorted(set(d.year))}
    # partial: regress y on x, r, |r|
    Z = np.column_stack([np.ones(len(x)), x, r, np.abs(r)]); b = np.linalg.lstsq(Z, y, rcond=None)[0]
    Z0 = np.column_stack([np.ones(len(x)), r, np.abs(r)]); ex = x - Z0 @ np.linalg.lstsq(Z0, x, rcond=None)[0]; ey = y - Z0 @ np.linalg.lstsq(Z0, y, rcond=None)[0]
    res['partial_corr_given_day_return'] = round(float(np.corrcoef(ex, ey)[0, 1]), 4); res['ols_x_r_absr'] = [round(float(v), 5) for v in b]
    top = x >= np.quantile(x, 0.8)
    res['top_fifth_split'] = dict(up_day_long_last10=round(float(y[top & (r > 0)].mean()), 5), up_n=int((top & (r > 0)).sum()),
                                  down_day_long_last10=round(float(y[top & (r < 0)].mean()), 5), down_n=int((top & (r < 0)).sum()), all_days_mean=round(float(y.mean()), 5))
    # tradeable: pending forced cut S_d = mean X over d-3..d-1; rolling fifths from the prior 250 days
    Xs = pd.Series(X, index=days); S = Xs.shift(1).rolling(3, min_periods=2).mean()
    hi = S.rolling(250, min_periods=120).quantile(0.8).shift(1); lo = S.rolling(250, min_periods=120).quantile(0.2).shift(1)
    side = np.where(S > hi, -1, np.where(S < lo, 1, 0)); g = side * L10; usd = g * 2 * 941.4 - 3.0
    trade = (side != 0) & np.isfinite(L10)
    def ci(mask):
        u, dd = usd[mask], days[mask]; s = pd.Series(u, index=dd); lo_, hi_ = QV.block_ci(s.to_numpy(), 0.90)
        return dict(n=int(mask.sum()), usd=round(float(u.mean()), 1), ci90=[round(lo_, 1), round(hi_, 1)], win=round(float((u > 0).mean()), 3))
    res['trade_all'] = ci(trade); res['trade_short'] = ci(trade & (side == -1)); res['trade_long'] = ci(trade & (side == 1))
    half = days[n // 2]; res['trade_halves'] = [ci(trade & (days < half)), ci(trade & (days >= half))]
    res['long_every_day_last10_usd'] = round(float(np.nanmean(L10) * 2 * 941.4 - 3), 1)
    res['trade_by_year'] = {int(yr): round(float(usd[trade & (days.year == yr)].mean()), 1) for yr in sorted(set(days.year))}
    json.dump(res, open(rp, 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    {'run': run}[sys.argv[1]]()
