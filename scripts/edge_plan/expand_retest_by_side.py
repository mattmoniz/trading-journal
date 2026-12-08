"""Row 386 addendum (docs/EXPAND_RETEST_PREREG_20261207.md section 7): T1's retest entry against the market entry, LONG breaks and SHORT breaks apart. The user 2026-12-07:
"I think retests may work better for longs". Same events, arm and window as expand_retest.py (its functions are imported, nothing re-tuned). Logs ONE look first.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/expand_retest_by_side.py run"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import expand_retest as X  # noqa: E402

ER, GBR, V, L = X.ER, X.GBR, X.V, X.L


def run():
    mk, rp = os.path.join(X.OUT, 'look_by_side.txt'), os.path.join(X.OUT, 'result_by_side.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        lk = L.log_look(dict(family=X.FAMILY, dataWindow=f'{X.USE_FROM}..{ER.HI} NQ saved break and run book, retest arm by side', kind='EXPLORE', tests=2, script='scripts/edge_plan/expand_retest_by_side.py',
                             prereg=X.PREREG, claimSlug=X.CLAIM, ref='register row 386 addendum (by side)', label="row 386 addendum: the retest entry against the market entry, long and short breaks apart (the user's idea); two-sided, Holm 0.10",
                             notes={'reads': 'break_more_trades BASE_with (IB_BO, ON_BO); calib NQ minutes'}))
        assert lk is not None, 'the look was not logged: nothing is read'; open(mk, 'w').write(str(lk))
    E = pd.read_parquet(os.path.join(ER.EP, 'break_more_trades', 'trades_NQ_BASE_with.parquet')); E = E[E.cell.isin(['IB_BO', 'ON_BO'])].sort_values('ns').reset_index(drop=True)
    B = V.frame('NQ', 'calib'); ns, o, h, l, c = (B[x].to_numpy() for x in ('ns', 'open', 'high', 'low', 'close')); fill, e_r, cd_r, g_r, rk_r, wb = X.retest(ns, o, h, l, c, E); del B
    use = (E.trade_date >= pd.Timestamp(X.USE_FROM)).to_numpy(); adr = E.adr.to_numpy(float); usd_m = E.gross.to_numpy(float) / adr * X.MULT - X.COST; usd_r = np.where(fill, np.nan_to_num(g_r) / adr * X.MULT - X.COST, 0.0)
    win = (E.gross > 0).to_numpy(); side = E.side.to_numpy(); res = {'look': open(mk).read().strip(), 'counted': {}, 'described': {}}
    for k, (nm, s) in enumerate((('LONG', 1.0), ('SHORT', -1.0))):
        m = use & (side == s); days = pd.DatetimeIndex(sorted(E.trade_date[m].unique())); di = np.searchsorted(days.values, E.trade_date.to_numpy()); T = len(days); ones = np.ones(T)
        sm, _ = X.per_day(di, T, usd_m, m); sr, _ = X.per_day(di, T, usd_r, m); r = X.day_diff((sr, ones), (sm, ones), seed=386_100 + k, days=days, split=X.SPLIT)
        r.update(market_usd_per_day=round(float(sm.mean()), 2), retest_usd_per_day=round(float(sr.mean()), 2), days=T, trades=int(m.sum())); res['counted'][nm] = r
        res['described'][nm] = dict(share_that_retest=round(float(fill[m].mean()), 3), winners_that_retest=round(float(fill[m & win].mean()), 3), market_usd_per_trade=round(float(usd_m[m].mean()), 2),
                                    market_winrate=round(float(win[m].mean()), 3), retest_usd_per_filled_trade=round(float(usd_r[m & fill].mean()), 2), retest_winrate=round(float((g_r[m & fill] > 0).mean()), 3),
                                    market_usd_when_it_comes_back=round(float(usd_m[m & fill].mean()), 2), market_usd_when_it_never_does=round(float(usd_m[m & ~fill].mean()), 2), n_never=int((m & ~fill).sum()))
    adj = X.VG.holm(np.array([res['counted'][k]['p_two'] for k in ('LONG', 'SHORT')]))
    for k, a in zip(('LONG', 'SHORT'), adj):
        r = res['counted'][k]; r['p_holm'] = round(float(a), 4); r['verdict'] = ER.verdict(r['diff'], r['p_two'], a, r['halves'])
    json.dump(res, open(rp, 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    {'run': run}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
