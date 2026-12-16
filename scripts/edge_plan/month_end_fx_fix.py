#!/usr/bin/env python3
"""Row 498 (docs/MONTH_END_FX_FIX_PREREG_20261213.md): the MONTH-END CURRENCY FIX on the euro future (6E).
Mechanism (Melvin & Prins 2015, 'Equity hedging and exchange rates at the London 4 p.m. fix'): funds outside the US that hedge the dollar value of their US stocks
must resize the hedge on the last business day of the month, at the 16:00 London benchmark. After a month in which US stocks ROSE they sell dollars (euro up into the
fix); after a month in which they FELL they buy dollars (euro down).
  signal = sign of the ES month-to-date return through the PRIOR session's close (known the evening before).
  P1  WITH the signal, 11:00 London -> 16:00 London on the last weekday of the month.  Entry / exit = the open of the first bar that starts in the 5 minutes from each clock.
  P2  AGAINST the signal, 16:00 -> 18:00 London (the give-back after the fix).
Counted: 2 one-sided tests on the move after costs as a share of ADR20, Holm 0.10. Beside, counted 0: the same rule on ordinary days (10+ sessions into the month, not
the last 3 weekdays), the day before the last, the larger half of months by |signal|, quarter ends, the slope on the signal, halves, dollars on one 6E.
Cost and tick are row 360's (euro_london_fix.COST). Stages: selftest | power (no signed outcome) | run. Explore years only: 2016-09-16..2025-05-16."""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import euro_london_fix as EF  # noqa: E402
import screen_lib as L  # noqa: E402
import panel as P  # noqa: E402
import validate as QV  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
FAMILY = CLAIM = 'month_end_fx_fix_20261213'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'month_end_fx_fix')
LO, HI, HALF, COST, USD_TICK = '2016-09-16', '2025-05-16', '2021-01-01', EF.COST, 6.25
C11, C16, C18 = 11 * 60, 16 * 60, 18 * 60


def mtd_signal(es):
    """Per session: ES return from the last close of the prior month to the PRIOR session's close (NaN on a month's first session), and sessions so far this month."""
    r = es['ret'].astype(float); idx = pd.DatetimeIndex(es.index); key = idx.to_period('M')
    cum = (1 + r).groupby(key).cumprod(); prior = cum.groupby(key).shift(1) - 1
    return pd.DataFrame({'mtd': prior.to_numpy(), 'k': r.groupby(key).cumcount().to_numpy()}, index=idx)


def last_weekdays(lo, hi):
    """The last Monday-to-Friday date of every calendar month fully inside lo..hi, and the weekday before it."""
    days = pd.bdate_range(lo, hi); s = pd.Series(days, index=days.to_period('M')); g = s.groupby(level=0)
    last = g.last(); prev = g.nth(-2)
    full = [p for p in last.index if p.to_timestamp(how='end').normalize() <= pd.Timestamp(hi) and p.to_timestamp() >= pd.Timestamp(lo)]
    return pd.DatetimeIndex(last[full]), pd.DatetimeIndex(prev.groupby(level=0).last()[full])


def table(B, T, S):
    """One row a usable session: the three prices (ticks), adr, the signal."""
    F = pd.DataFrame({'p11': L.at_clock(B, 'ldn', C11, C11 + 4, 'open', 'first'), 'p16': L.at_clock(B, 'ldn', C16, C16 + 4, 'open', 'first'), 'p18': L.at_clock(B, 'ldn', C18, C18 + 4, 'open', 'first')})
    F['adr'] = T.adr; F = F[T.usable.reindex(F.index).fillna(False)].join(S, how='left').dropna()
    F['side'] = np.sign(F.mtd); F = F[F.side != 0]
    F['pre'] = F.side * (F.p16 - F.p11); F['post'] = -F.side * (F.p18 - F.p16)
    return F


def one(x_ticks, adr, days, cost=COST):
    x_ticks, adr = np.asarray(x_ticks, float), np.asarray(adr, float); g, n = x_ticks / adr, (x_ticks - cost) / adr; h = pd.DatetimeIndex(days) < pd.Timestamp(HALF)
    hm = lambda m: float(g[m].mean()) if m.sum() else None
    return dict(n=int(len(g)), gross=float(g.mean()), gross_t=QV.hac_mean_test(g, 0)['t'] if len(g) > 2 else None, net=float(n.mean()), p_one=QV.hac_mean_test(n, 0)['p_one'] if len(g) > 2 else None,
                boot_p=QV.stationary_boot_p(n, mean_block=1, reps=5000, seed=7), ticks=float(x_ticks.mean()), usd_before=float(x_ticks.mean() * USD_TICK), usd_after=float((x_ticks.mean() - cost) * USD_TICK),
                win=float((x_ticks > 0).mean()), halves_gross=[hm(h), hm(~h)], ci90_net=QV.block_ci(n, 0.90, mean_block=1) if len(g) > 9 else None)


def pick(F):
    last, prev = last_weekdays(LO, HI); M = F[F.index.isin(last)]; D = F[F.index.isin(prev)]
    days = pd.bdate_range(LO, HI); per = days.to_period('M'); rank_from_end = pd.Series(days, index=days).groupby(per).cumcount(ascending=False)
    ordinary = F[(F.k >= 10) & ~F.index.isin(days[rank_from_end.to_numpy() < 3])]
    return M, D, ordinary, last


def measure(F):
    M, D, O, last = pick(F); res = dict(months_in_window=int(len(last)), months_used=int(len(M)), dropped=[str(d.date()) for d in last if d not in M.index])
    res['P1'] = one(M.pre, M.adr, M.index); res['P2'] = one(M.post, M.adr, M.index)
    hp = QV.holm([res['P1']['p_one'], res['P2']['p_one']]); res['P1']['holm_p'], res['P2']['holm_p'] = float(hp[0]), float(hp[1])
    big = M.mtd.abs() >= M.mtd.abs().median(); q = M.index.month.isin([3, 6, 9, 12])
    res['beside'] = dict(ordinary_days_pre=one(O.pre, O.adr, O.index), ordinary_days_post=one(O.post, O.adr, O.index), day_before_pre=one(D.pre, D.adr, D.index),
                         big_signal_pre=one(M.pre[big], M.adr[big], M.index[big]), small_signal_pre=one(M.pre[~big], M.adr[~big], M.index[~big]),
                         quarter_end_pre=one(M.pre[q], M.adr[q], M.index[q]), other_month_pre=one(M.pre[~q], M.adr[~q], M.index[~q]),
                         up_months_pre=one(M.pre[M.side > 0], M.adr[M.side > 0], M.index[M.side > 0]), down_months_pre=one(M.pre[M.side < 0], M.adr[M.side < 0], M.index[M.side < 0]),
                         raw_drift_last_day=float(((M.p16 - M.p11) / M.adr).mean()), corr_signal_move=float(np.corrcoef(M.mtd, (M.p16 - M.p11) / M.adr)[0, 1]),
                         by_year={str(y): [int((M.index.year == y).sum()), round(float((M.pre / M.adr)[M.index.year == y].mean()), 4)] for y in sorted(set(M.index.year))})
    for k in ('P1', 'P2'):
        r = res[k]; ok_h = all(h is not None and h > 0 for h in r['halves_gross'])
        r['verdict'] = 'PASS' if (r['holm_p'] <= 0.10 and r['net'] > 0 and ok_h) else 'LEAN' if (r['p_one'] <= 0.10 and r['net'] > 0 and ok_h) else 'NOT SHOWN'
    return res, M


def build():
    B = L.load('6E', LO, HI); T = L.sessions(B); es = P.load('ES', 'daily'); es = es[es.index <= pd.Timestamp(HI)]
    return table(B, T, mtd_signal(es))


def power():
    """No signed outcome: months, up / down split, the direction-free spread of each window's move, what the test finds, the cost."""
    os.makedirs(OUT, exist_ok=True); F = build(); M, D, O, last = pick(F); a, b = (M.p16 - M.p11) / M.adr, (M.p18 - M.p16) / M.adr
    res = dict(months_in_window=int(len(last)), months_used=int(len(M)), up_months=int((M.side > 0).sum()), down_months=int((M.side < 0).sum()), ordinary_days=int(len(O)), adr_ticks_median=float(M.adr.median()),
               cost_ticks=COST, cost_share=float((COST / M.adr).median()), cost_usd=COST * USD_TICK, abs_move_11_16_median_ticks=float((M.p16 - M.p11).abs().median()), abs_move_16_18_median_ticks=float((M.p18 - M.p16).abs().median()),
               sd_pre=float(a.std()), sd_post=float(b.std()), finds_80pct_pre=float(2.49 * a.std() / np.sqrt(len(M))), finds_80pct_post=float(2.49 * b.std() / np.sqrt(len(M))),
               finds_pre_ticks=float(2.49 * a.std() / np.sqrt(len(M)) * M.adr.median()))
    json.dump(res, open(os.path.join(OUT, 'power.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-09-16..2025-05-16 6E 1-minute bars + ES daily closes; nothing later', kind='EXPLORE', tests=2,
                            script='scripts/edge_plan/month_end_fx_fix.py', prereg='docs/MONTH_END_FX_FIX_PREREG_20261213.md', claimSlug=CLAIM, ref='month end fx fix 20261213',
                            label='Row 498: the month-end currency fix on 6E: with the sign of the ES month so far, 11:00 to 16:00 London on the last weekday of the month, and against it 16:00 to 18:00; 2 counted tests'))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    res, M = measure(build()); res['look'] = int(open(mk).read().strip()); M.to_parquet(os.path.join(OUT, 'months.parquet')); json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


def selftest():
    ok = []
    def chk(nm, c): ok.append(bool(c)); print(('PASS ' if c else 'FAIL ') + nm)
    idx = pd.DatetimeIndex(['2020-01-30', '2020-01-31', '2020-02-03', '2020-02-04', '2020-02-05']); es = pd.DataFrame({'ret': [0.01, 0.02, 0.01, -0.03, 0.05]}, index=idx); S = mtd_signal(es)
    chk('signal on a month\'s first session is empty', np.isnan(S.mtd.loc['2020-02-03']))
    chk('signal uses only closes before the day: 02-04 sees +1%, 02-05 sees 1.01 x 0.97 - 1', abs(S.mtd.loc['2020-02-04'] - 0.01) < 1e-12 and abs(S.mtd.loc['2020-02-05'] - (1.01 * 0.97 - 1)) < 1e-12)
    chk('signal does not cross the month boundary', abs(S.mtd.loc['2020-01-31'] - 0.01) < 1e-12)
    last, prev = last_weekdays('2020-01-01', '2020-06-15')
    chk('last weekdays: Jan 31, Feb 28, Mar 31, Apr 30, May 29 2020; the unfinished June is left out', [str(d.date()) for d in last] == ['2020-01-31', '2020-02-28', '2020-03-31', '2020-04-30', '2020-05-29'])
    chk('weekday before: May 28 2020', str(prev[-1].date()) == '2020-05-28')
    B = L.synthetic('6E', n_days=260, seed=3, start='2020-01-02'); T = L.sessions(B); days = pd.DatetimeIndex(sorted(B.trade_date.unique()))
    S2 = pd.DataFrame({'mtd': np.where(np.arange(len(days)) % 2 == 0, 0.02, -0.02), 'k': 12}, index=days); F = table(B, T, S2); d0 = F.index[40]; Z = B[B.trade_date == d0]
    chk('entry = the open of the first bar from 11:00 London', F.p11.loc[d0] == Z[(Z.ldn >= C11) & (Z.ldn < C11 + 5)].open.iloc[0] and F.p16.loc[d0] == Z[(Z.ldn >= C16) & (Z.ldn < C16 + 5)].open.iloc[0])
    chk('pre = side x (16:00 - 11:00); post = -side x (18:00 - 16:00)', F.pre.loc[d0] == F.side.loc[d0] * (F.p16.loc[d0] - F.p11.loc[d0]) and F.post.loc[d0] == -F.side.loc[d0] * (F.p18.loc[d0] - F.p16.loc[d0]))
    rng = np.random.default_rng(1); adr = np.full(100, 150.0); dts = pd.bdate_range('2018-01-01', periods=100, freq='BME'); x0 = rng.normal(0, 40, 100); r0 = one(x0, adr, dts); r1 = one(x0 + 25, adr, dts)
    chk('no effect: not significant; planted 25 ticks: found', r0['p_one'] > 0.02 and r1['p_one'] < 0.01)
    chk('dollars: (ticks - cost) x 6.25', abs(r1['usd_after'] - (r1['ticks'] - COST) * 6.25) < 1e-9 and abs(r1['net'] - (r1['ticks'] - COST) / 150) < 1e-12)
    print(f'{sum(ok)}/{len(ok)}'); sys.exit(0 if all(ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'power': power, 'run': run}[sys.argv[1]]()
