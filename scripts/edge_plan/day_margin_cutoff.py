"""Register row 495: THE DAY-MARGIN CUTOFF, 16:45 NEW YORK. Prereg docs/DAY_MARGIN_CUTOFF_PREREG_20261213.md (frozen before any outcome read).
Retail futures brokers end reduced "day-trade" margin 15 minutes before the 17:00 close (NinjaTrader, StoneX, Optimus, AMP pages: 15:45 Chicago = 16:45 New York); a position
that cannot meet full margin then "may be liquidated". Evaluation / funded accounts must also be flat before 17:00. So every session has a forced exit of small accounts in
16:45-17:00. The rule does not say which side they hold, so the test is TWO-SIDED: does NQ move WITH or AGAINST the day's move (09:30 -> 16:44) in 16:45 -> 16:59?
  y = (close of the 16:58 bar - open of the 16:45 bar) / ADR20;  w = the day's move / its trailing typical size (median |move| of the prior 60 sessions), held to [-2, +2].
  PRIMARY = mean(w x y), two-sided. Beside it: the same hold 15 minutes earlier (16:30 -> 16:44, signal to 16:29), eras, up / down days, size thirds, the money read.
Stages: selftest | counts (no outcome) | power (spread only) | run (ONE look, logged first).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/day_margin_cutoff.py selftest|counts|power|run"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import merqube_friday_reset as MR  # noqa: E402   at_clock, stats, diff_p, synthetic, load_nq (row 494's kit)
VC, MP, QV = MR.VC, MR.MP, MR.QV
ROOT = MR.ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'day_margin_cutoff'); FAMILY = CLAIM = 'day_margin_cutoff_20261213'
LO, HI = '2016-10-01', '2025-05-16'
ERAS = (('2016-10..2019-04 before the micros', '2016-10-01', '2019-04-30'), ('2019-05..2021-12 micros, some brokers cut at 16:00', '2019-05-01', '2021-12-31'), ('2022-01..2025-05 today\'s rule', '2022-01-01', '2025-05-16'))
MED_WIN, MED_MIN, WCLIP = 60, 40, 2.0
COST, STRESS, USD_PT, ADR_TODAY = 4.0, 6.0, 2.0, 890.0      # one MNQ: 2 dollars commission + 2 ticks a side in the thin last quarter hour (assumed, not measured); stress 3 ticks a side
REPS, SEED = 4000, 11


def first_open(B, lo, hi):
    S = B[(B.clock >= lo) & (B.clock <= hi)]; g = S.groupby('trade_date').open.first(); g.index = pd.to_datetime(g.index); return g


def table(B):
    """One row per session. Signals use bars that END by 16:44 (main) / 16:29 (the earlier hold); nothing later."""
    A = pd.Series(MP.adr20_table(B)); A.index = pd.to_datetime(A.index); T = pd.DataFrame(index=A.index.sort_values()); T['adr'] = A
    k = B.groupby('trade_date').contract.nunique(); k.index = pd.to_datetime(k.index); T['one_contract'] = k.reindex(T.index) == 1
    T['o930'] = first_open(B, 571, 575); T['c1644'] = MR.at_clock(B, 1004); T['o1645'] = first_open(B, 1006, 1008); T['c1659'] = MR.at_clock(B, 1019)
    T['c1629'] = MR.at_clock(B, 989, 20); T['o1630'] = first_open(B, 991, 993)
    for nm, sig, o, c in (('main', 'c1644', 'o1645', 'c1659'), ('early', 'c1629', 'o1630', 'c1644')):
        mv = ((T[sig] - T.o930) / T.adr).where(T.one_contract); typ = mv.abs().rolling(MED_WIN, min_periods=MED_MIN).median().shift(1)
        T[f'move_{nm}'] = mv; T[f'w_{nm}'] = (mv / typ).clip(-WCLIP, WCLIP); T[f'side_{nm}'] = np.sign(mv).where(mv.abs() >= typ, 0.0).fillna(0.0); T[f'y_{nm}'] = ((T[c] - T[o]) / T.adr).where(T.one_contract)
    return T


def two_sided(x):
    s = MR.stats(x)
    if 'p_one' in s:
        s['p_two'] = round(float(min(1.0, 2 * min(s['p_one'], 1 - s['p_one']))), 4)
    return s


def money(side, y, adr, cost):
    m = np.isfinite(y) & (side != 0)
    if not m.any():
        return dict(n=0)
    pts = (side * y * adr)[m]; u = pts * USD_PT - cost; ut = (side * y)[m] * ADR_TODAY * USD_PT - cost
    return dict(n=int(m.sum()), pts=round(float(pts.mean()), 3), usd_own_range=round(float(u.mean()), 2), usd_today_range=round(float(ut.mean()), 2), win=round(float((u > 0).mean()), 3))


def measure(T):
    ok = (T.index >= pd.Timestamp(LO)) & (T.index <= pd.Timestamp(HI)) & np.isfinite(T.w_main) & np.isfinite(T.y_main); x = T.w_main * T.y_main; R = {}
    d = T.index[ok]; half = d[len(d) // 2]
    R['primary'] = dict(two_sided(x[ok]), halves=[two_sided(x[ok & (T.index < half)]), two_sided(x[ok & (T.index >= half)])], split=str(half.date()))
    sgn = 1.0 if (R['primary'].get('mean') or 0) >= 0 else -1.0; R['direction_found'] = 'WITH the day' if sgn > 0 else 'AGAINST the day'
    R['eras'] = {nm: two_sided(x[ok & (T.index >= pd.Timestamp(a)) & (T.index <= pd.Timestamp(b))]) for nm, a, b in ERAS}
    R['up_days'] = two_sided(x[ok & (T.w_main > 0)]); R['down_days'] = two_sided(x[ok & (T.w_main < 0)])
    q = T.move_main.abs()[ok].rank(pct=True); xs = (np.sign(T.move_main) * T.y_main)[ok]; R['sign_by_size_third'] = [two_sided(xs[(q > a) & (q <= b)]) for a, b in ((0, 1 / 3), (1 / 3, 2 / 3), (2 / 3, 1))]
    R['plain_move_1645_1659'] = two_sided(T.y_main[ok]); R['by_weekday'] = {int(k): [int(v.size), round(float(v.mean()), 5)] for k, v in x[ok].groupby(T.index[ok].dayofweek)}
    oke = (T.index >= pd.Timestamp(LO)) & (T.index <= pd.Timestamp(HI)) & np.isfinite(T.w_early) & np.isfinite(T.y_early); xe = T.w_early * T.y_early
    R['same_hold_15_min_earlier'] = two_sided(xe[oke]); R['main_minus_earlier'] = MR.diff_p(sgn * x[ok], sgn * xe[oke], np.random.default_rng(SEED))
    tr = ok & (T.side_main != 0); side = sgn * T.side_main.where(tr, 0.0)      # the money read trades the direction FOUND HERE: in-sample by construction
    R['money_in_the_found_direction'] = dict(cost4=money(side, T.y_main, T.adr, COST), cost6=money(side, T.y_main, T.adr, STRESS), before_cost=money(side, T.y_main, T.adr, 0.0),
                                             last_era=money(side.where(T.index >= pd.Timestamp('2022-01-01'), 0.0), T.y_main, T.adr, COST))
    return R


def verdict(R):
    p = R['primary']; h = p.get('halves', [{}, {}]); same = len({np.sign(q.get('mean') or 0) for q in h} | {np.sign(p.get('mean') or 0)}) == 1; m = R['money_in_the_found_direction']['cost4']
    if p.get('p_two', 1) <= 0.05 and same and m.get('usd_own_range', -1) > 0:
        return 'SHOWN ON THESE YEARS (direction learned here: needs unseen years)'
    if p.get('p_two', 1) <= 0.05 and same:
        return 'REAL BUT UNDER THE COST'
    if p.get('p_two', 1) <= 0.20 and same and m.get('usd_own_range', -1) > 0:
        return 'LEAN'
    return 'NOT SHOWN'


def counts():
    os.makedirs(OUT, exist_ok=True); B = MR.load_nq(); T = table(B); ok = (T.index >= pd.Timestamp(LO)) & (T.index <= pd.Timestamp(HI)) & np.isfinite(T.w_main) & np.isfinite(T.y_main)
    V = B[(B.clock >= 991) & (B.clock <= 1020)].assign(q=lambda d: np.where(d.clock >= 1006, 'v1645', 'v1630')).groupby(['trade_date', 'q']).volume.sum().unstack(); V.index = pd.to_datetime(V.index)
    res = dict(sessions=int(ok.sum()), rule_trades=int((ok & (T.side_main != 0)).sum()), up_share=round(float((T.w_main[ok] > 0).mean()), 3), typical_move_adr=round(float(T.move_main.abs()[ok].median()), 3),
               volume_1645_1659_over_1630_1644={nm: round(float((V.v1645 / V.v1630)[(V.index >= pd.Timestamp(a)) & (V.index <= pd.Timestamp(b))].median()), 3) for nm, a, b in ERAS},
               nq_contracts_1645_1659_median={nm: int(V.v1645[(V.index >= pd.Timestamp(a)) & (V.index <= pd.Timestamp(b))].median()) for nm, a, b in ERAS})
    json.dump(res, open(os.path.join(OUT, 'counts.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def power():
    T = table(MR.load_nq()); ok = (T.index >= pd.Timestamp(LO)) & (T.index <= pd.Timestamp(HI)) & np.isfinite(T.w_main) & np.isfinite(T.y_main)
    x = (T.w_main * T.y_main)[ok]; sd = float((x - x.mean()).std(ddof=1)); n = int(ok.sum()); m2 = float((T.w_main[ok] ** 2).mean()); adr = float(T.adr[ok].median()); v = (1.96 + 0.842) * sd / np.sqrt(n) / m2
    res = dict(n=n, sd=round(sd, 5), sd_plain_15_min=round(float(T.y_main[ok].std(ddof=1)), 5), median_adr_points=round(adr, 1), cost4_adr=round(COST / USD_PT / adr, 5),
               finds_4_in_5_per_typical_day=dict(adr=round(v, 5), points=round(v * adr, 2), usd_before_cost=round(v * adr * USD_PT, 2)))
    json.dump(res, open(os.path.join(OUT, 'power.json'), 'w'), indent=1); print(json.dumps(res, indent=1))


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, dataWindow='2016-10..2025-05-16 NQ 1-minute bars; nothing later', kind='EXPLORE', tests=1, script='scripts/edge_plan/day_margin_cutoff.py',
                            prereg='docs/DAY_MARGIN_CUTOFF_PREREG_20261213.md', claimSlug=CLAIM, ref='day margin cutoff 20261213', label='Row 495: the retail day-margin cutoff, NQ 16:45-16:59 with / against the day (two-sided), the earlier hold and eras described', notes={}))],
                           cwd=ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    T = table(MR.load_nq()); res = dict(look=int(open(mk).read().strip()), **measure(T)); res['verdict'] = verdict(res)
    T.to_parquet(os.path.join(OUT, 'days.parquet')); json.dump(res, open(rp, 'w'), indent=1, default=str); print(json.dumps(res, indent=1, default=str))


def selftest():
    ok = []; B, nyse, D, iv = MR.synthetic(seed=5, a='2019-01-02', b='2020-12-31'); T = table(B); f = T.index[300]
    one = B[pd.to_datetime(B.trade_date) == f]; g = lambda c, col: float(one[one.clock == c][col].iloc[0])  # noqa: E731
    ok.append(('entry = the open of the 16:45 bar, exit = the close of the 16:58 bar', abs(T.y_main.loc[f] * T.adr.loc[f] - (g(1019, 'close') - g(1006, 'open'))) < 1e-9))
    ok.append(('the day move runs from the 09:30 open to the close of the bar ending 16:44', abs(T.move_main.loc[f] * T.adr.loc[f] - (g(1004, 'close') - g(571, 'open'))) < 1e-9))
    ok.append(('the earlier hold: 16:30 open to the 16:44 close, signal to 16:29', abs(T.y_early.loc[f] * T.adr.loc[f] - (g(1004, 'close') - g(991, 'open'))) < 1e-9 and abs(T.move_early.loc[f] * T.adr.loc[f] - (g(989, 'close') - g(571, 'open'))) < 1e-9))
    Bx = B.copy(); m = (pd.to_datetime(Bx.trade_date) == f) & (Bx.clock >= 1005); Bx.loc[m, ['open', 'high', 'low', 'close']] += 37.0; Tx = table(Bx)
    ok.append(('no peeking: bars from 16:44 on do not change the weight or the side', abs(T.w_main.loc[f] - Tx.w_main.loc[f]) < 1e-12 and T.side_main.loc[f] == Tx.side_main.loc[f]))
    ok.append(('the typical size uses earlier sessions only', abs((T.move_main.loc[f] / T.w_main.loc[f]) - T.move_main.abs().loc[:f].iloc[:-1].tail(MED_WIN).median()) < 1e-9 or abs(T.w_main.loc[f]) == WCLIP))
    rng = np.random.default_rng(2); Tp = T.copy(); Tp['y_main'] = -0.004 * Tp.w_main.fillna(0) + rng.normal(0, 0.01, len(Tp)); Rp = measure(Tp)
    ok.append(('a planted push AGAINST the day is found two-sided with the right direction', Rp['primary']['mean'] < 0 and Rp['primary']['p_two'] <= 0.05 and Rp['direction_found'] == 'AGAINST the day' and Rp['money_in_the_found_direction']['before_cost']['pts'] > 0))
    Tn = T.copy(); Tn['y_main'] = rng.normal(0, 0.01, len(Tn)); ok.append(('pure noise is not called SHOWN', not verdict(measure(Tn)).startswith('SHOWN')))
    ok.append(('money: dollars = points x 2 - cost', abs(money(pd.Series([1.0]), pd.Series([0.01]), pd.Series([400.0]), 4.0)['usd_own_range'] - (0.01 * 400 * 2 - 4)) < 1e-9))
    for nm, v in ok:
        print('PASS' if v else 'FAIL', nm)
    print(f'{sum(bool(v) for _, v in ok)} of {len(ok)} passed'); sys.exit(0 if all(bool(v) for _, v in ok) else 1)


if __name__ == '__main__':
    {'selftest': selftest, 'counts': counts, 'power': power, 'run': run}[sys.argv[1]]()
