"""Synthetic checks of scripts/quant/evaluate.py (no market data; cv-120). Run: scratch/.venv/bin/python scripts/quant/test_evaluate.py"""
import json
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import evaluate as E  # noqa: E402

RESULTS = []


def check(name, ok, **info):
    RESULTS.append(bool(ok))
    print(json.dumps(dict(test=name, ok=bool(ok), **{k: (round(v, 4) if isinstance(v, float) else v) for k, v in info.items()}), default=str))


def test_instruments():
    check('PROP MNQ = $2/pt, Lucid $1.00 round trip', E.instrument('NQ', 'PROP') == (2.0, 0.25, 1.0))
    check('PROP M2K = $5/pt, tick 0.10, $1.00 round trip', E.instrument('RTY', 'PROP') == (5.0, 0.10, 1.0))
    bad = []
    for r in ('ZN', 'VX'):
        try:
            E.instrument(r, 'PROP'); bad.append(r)
        except ValueError:
            pass
    check('PROP refuses markets Lucid does not approve (ZN, VX)', not bad, accepted=bad)
    check('PERSONAL MES = $5/pt, provisional $2 round trip', E.instrument('ES', 'PERSONAL') == (5.0, 0.25, 2.0))


def test_pnl_from_positions():
    idx = pd.RangeIndex(5)
    panel = pd.DataFrame({'pts': [np.nan, 10.0, -4.0, 6.0, np.nan], 'roll': [False, False, False, True, False]}, index=idx)
    pos = [1, 1, 2, 2, 0]
    f = E.pnl_from_positions(panel, pos, 'ES', 'PERSONAL', slip_ticks=1.0)        # MES $5/pt, tick 0.25 -> slip $1.25, fee/2 $1
    side = 1.0 + 1.25
    exp_gross = [0.0, 1 * 10 * 5, 1 * -4 * 5, 2 * 6 * 5, 0.0]
    exp_cost = [1 * side, 0.0, 1 * side, 2 * 2 * side, 2 * side]               # entry, -, add 1, roll of 2 held, exit 2
    check('pnl_from_positions: gross = previous position x pts x $/pt', np.allclose(f.gross, exp_gross))
    check('pnl_from_positions: fees + slippage per change, one extra round trip per roll held', np.allclose(f.cost, exp_cost), cost=list(f.cost))
    check('pnl_from_positions: holding through a NaN pts row is flagged unpriced', bool(f.unpriced.iloc[4]) and not f.unpriced.iloc[:4].any())


def test_prop_days():
    hours = pd.DataFrame({'trade_date': ['d1'] * 3 + ['d2'] * 2, 'open': [100.0, 101.0, 103.0, 200.0, 199.0],
                          'high': [102.0, 104.0, 104.0, 201.0, 205.0], 'low': [99.0, 95.0, 101.0, 190.0, 198.0],
                          'close': [101.0, 103.0, 102.0, 199.0, 204.0]})
    pos = [1, 1, 0, -1, 0]                                                     # d1 long 2 hours; d2 short 1 hour
    d = E.prop_days_from_hourly(hours, pos, 'NQ', slip_ticks=0.0)            # MNQ $2/pt, Lucid $0.50 per side
    net1 = -0.5 + (101 - 100) * 2 + (103 - 101) * 2 - 0.5                     # entry at the first hour's OPEN, exit at hour 3 start
    dip1 = -0.5 + (95 - 101) * 2 + (101 - 100) * 2                            # hour 2 low against hour 1 close, after hour 1 gain
    net2 = -0.5 + -1 * (199 - 200) * 2 - 0.5
    dip2 = -0.5 + -1 * (201 - 200) * 2
    check('prop_days: net per day (open entry, flat at end, Lucid fees)', np.allclose(d.net, [net1, net2]), got=list(d.net))
    check('prop_days: dip = worst open equity using the hour high / low', np.allclose(d.dip, [min(0, dip1), min(0, dip2)]), got=list(d.dip))


def test_prop_race_rules():
    seq = pd.DataFrame({'net': [500.0, -100.0], 'dip': [0.0, -2001.0]})     # day 2: floor = 500 - 2000 = -1500; 500 - 2001 = -1501 -> bust
    r = E.prop_race(seq, sequential=True)
    check('prop_race: an intraday dip through the (fixed) floor busts even if the day closes fine', r['p_bust'] == 1.0)
    seq2 = pd.DataFrame({'net': [500.0, -100.0], 'dip': [0.0, -1999.0]})
    check('prop_race: a dip that stays above the floor does not bust', E.prop_race(seq2, sequential=True)['p_bust'] == 0.0)
    seq3 = pd.DataFrame({'net': [1500.0, 1500.0], 'dip': [0.0, 0.0]})
    check('prop_race: pass at +3,000 end-of-day', E.prop_race(seq3, sequential=True)['p_pass'] == 1.0)


def test_prop_race_theory():
    rng = np.random.default_rng(7)
    for mu in (0.0, 5.0):
        x = rng.normal(mu, 100.0, 4000); x = x - x.mean() + mu                  # exact mean, daily SD $100 (small steps: near-continuous)
        days = pd.DataFrame({'net': x, 'dip': np.minimum(0.0, x)})              # no intraday excursion beyond the close: EOD-equivalent
        r = E.prop_race(days, n_paths=6000, horizon=6000, mean_block=1.0, seed=11)
        th = E.diffusion_pass(x)
        check(f'prop_race matches the diffusion pass odds (drift {mu}/day, SD 100)', abs(r['p_pass'] - th) <= 0.03 and r['p_unresolved'] < 0.01,
              race=r['p_pass'], theory=th, unresolved=r['p_unresolved'])
    check('zero drift pass odds = e^(-3000/2000) = 0.223', abs(E.diffusion_pass(np.array([-1.0, 1.0] * 50)) - math.exp(-1.5)) < 1e-9)


def test_personal():
    x = np.array([100.0, -300.0, -800.0, 200.0, 50.0])
    p = E.personal_eval(x, capital=4000, max_loss=1000, n_trials=1)
    check('personal: max drawdown from the running peak', abs(p['max_drawdown_usd'] - (-1100.0)) < 1e-9, dd=p['max_drawdown_usd'])
    check('personal: loss limit day = first equity <= -1,000', p['loss_limit_hit_period'] == 2)
    t = E.personal_size_table(np.random.default_rng(3).normal(0, 50, 1000), capitals=(4000.0,), sizes=(1, 4))
    check('personal size table: risk of the loss limit rises with size', t.p_loss_limit_1y.iloc[1] > t.p_loss_limit_1y.iloc[0], table=t.to_dict('records'))


if __name__ == '__main__':
    for f in (test_instruments, test_pnl_from_positions, test_prop_days, test_prop_race_rules, test_prop_race_theory, test_personal):
        f()
    print(json.dumps(dict(summary='PASS' if all(RESULTS) else 'FAIL', passed=int(sum(RESULTS)), total=len(RESULTS))))
    sys.exit(0 if all(RESULTS) else 1)
