"""Break and run: does a nearer profit-take pay when the target is FAR? (the user's idea, 2026-12-08, from the day's long break:
the overnight run was already about 320 points when the edge broke, the rule asked for another 320, the trade made about +87 and came back.)

DESCRIPTION ONLY (tests = 0) on the label files of row 394 (look 1067): the 4,063 saved trades, 2016-10-07..2025-05-16, nothing later.
Frozen before reading:
  far = the target distance D as a share of the 20-day range (D = 4 x the stop distance; ADR20 = the book's `adr`), cut into thirds of the whole book.
  Per third, dollars a trade on one MNQ in today's terms (the map's formula): today's rule (P0), a 1R target (P1) minus P0, a 2R target (P2) minus P0,
  each with a day-blocked 90 % interval; and at the bar where the trade first reaches +1R: hold, out at the next open, stop to breakeven.
  Also the top third's P1 - P0 in the two halves of the years, and by range (overnight / first hour).
A cut chosen after one day's example on years already searched: a LEAD at most, never a result.
Usage: break_run_far_target.py run
"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

ROOT = '/home/mmoniz/trading-journal'
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'quant'))
import validate as QV  # noqa: E402

SRC = os.path.join(ROOT, 'scratch', 'edge_plan', 'break_run_model')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'break_run_far_target')
FAMILY = CLAIM = 'break_run_model_20261208'


def log_look(lk):
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged, nothing read: ' + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def day_ci(dates, x):
    """Mean a trade, with the day-blocked 90 % interval of the day-summed series rescaled to a trade."""
    s = pd.Series(np.asarray(x, float), index=pd.to_datetime(dates)).groupby(level=0).sum().sort_index()
    n = len(x)
    if len(s) < 10:
        return dict(n=int(n), days=int(len(s)), mean=round(float(np.mean(x)), 2), lo=None, hi=None)
    lo, hi = QV.block_ci(s.to_numpy(), 0.90)
    k = len(s) / n
    return dict(n=int(n), days=int(len(s)), mean=round(float(np.mean(x)), 2), lo=round(lo * k, 2), hi=round(hi * k, 2))


def run():
    os.makedirs(OUT, exist_ok=True)
    mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json')
    if not os.path.exists(mk):
        lk = log_look(dict(family=FAMILY, dataWindow='2016-10-07..2025-05-16 NQ: row 394 label files (4,063 saved break and run trades), nothing later', kind='EXPLORE', tests=0,
                           script='scripts/edge_plan/break_run_far_target.py', prereg='docs/BREAK_RUN_MODEL_DESIGN_20261208.md', claimSlug=CLAIM, ref='row 394 far-target description 20261208',
                           label="row 394 description (the user's idea): a nearer profit-take against today's rule by how far the target is (D / ADR20 thirds); description only",
                           notes={'reads': 'scratch/edge_plan/break_run_model/labels_trades.parquet, labels_points.parquet'}))
        assert lk is not None, 'the look was not logged: nothing is read'
        open(mk, 'w').write(str(lk))
    T = pd.read_parquet(os.path.join(SRC, 'labels_trades.parquet'))
    P = pd.read_parquet(os.path.join(SRC, 'labels_points.parquet'))
    assert len(T) == 4063 and pd.to_datetime(T.trade_date).max() <= pd.Timestamp('2025-05-16')
    T['far'] = 4.0 * T.risk / T.adr
    q1, q2 = (float(v) for v in T.far.quantile([1 / 3, 2 / 3]))
    T['third'] = np.where(T.far <= q1, 'near', np.where(T.far <= q2, 'middle', 'far'))
    T['d1'], T['d2'] = T.usd_p1 - T.usd_p0, T.usd_p2 - T.usd_p0
    res = dict(look=int(open(mk).read().strip()), cuts=dict(q1=round(q1, 4), q2=round(q2, 4)), far_share_median=round(float(T.far.median()), 4), thirds={}, at_1r={}, far_detail={})
    for g in ('near', 'middle', 'far'):
        S = T[T.third == g]
        res['thirds'][g] = dict(far_share_median=round(float(S.far.median()), 3), target_hit_share=round(float((S.p0_code == 1).mean()), 3), winners_share=round(float((S.usd_p0 > 0).mean()), 3),
                                p0=day_ci(S.trade_date, S.usd_p0), p1=day_ci(S.trade_date, S.usd_p1), p1_minus_p0=day_ci(S.trade_date, S.d1), p2_minus_p0=day_ci(S.trade_date, S.d2))
    one = P[P.pt_type.astype(str).str.lower().isin(['1r', '1.0r', 'r1', '1'])].merge(T[['trade_idx', 'third']], on='trade_idx')
    res['pt_types_seen'] = sorted(P.pt_type.astype(str).unique().tolist())
    for g in ('near', 'middle', 'far'):
        S = one[one.third == g]
        if len(S):
            res['at_1r'][g] = dict(hold=day_ci(S.trade_date, S.usd_hold), exit_next_open=day_ci(S.trade_date, S.usd_exit), exit_minus_hold=day_ci(S.trade_date, S.usd_exit - S.usd_hold),
                                   breakeven_minus_hold=day_ci(S.trade_date, S.usd_tighten_be - S.usd_hold), still_ends_a_loser_share=round(float((S.usd_hold < 0).mean()), 3))
    F = T[T.third == 'far']
    yr = pd.to_datetime(F.trade_date).dt.year
    res['far_detail'] = dict(years_to_2020=day_ci(F.trade_date[yr <= 2020], F.d1[yr <= 2020]), years_from_2021=day_ci(F.trade_date[yr >= 2021], F.d1[yr >= 2021]),
                             overnight_range=day_ci(F.trade_date[F.cell == 'ON_BO'], F.d1[F.cell == 'ON_BO']), first_hour_range=day_ci(F.trade_date[F.cell == 'IB_BO'], F.d1[F.cell == 'IB_BO']),
                             by_year={int(y): round(float(F.d1[yr == y].mean()), 2) for y in sorted(yr.unique())})
    json.dump(res, open(rp, 'w'), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'run':
        run()
    elif not (len(sys.argv) > 1 and sys.argv[1] == 'runup'):
        sys.exit('usage: break_run_far_target.py run|runup')


def runup():
    """Second description (the user, 2026-12-08: 'the break fired after it had run up quite a bit ... it should have had a tighter leash'). Frozen before reading:
    run-up = the map's pre30_range_adr (the range of the 30 minutes before the break bar / ADR20), thirds of the book. Same readings as `run`. Description only."""
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look_runup.txt')
    if not os.path.exists(mk):
        lk = log_look(dict(family=FAMILY, dataWindow='2016-10-07..2025-05-16 NQ: row 394 label files + the row 393 map factors, nothing later', kind='EXPLORE', tests=0, script='scripts/edge_plan/break_run_far_target.py',
                           prereg='docs/BREAK_RUN_MODEL_DESIGN_20261208.md', claimSlug=CLAIM, ref='row 394 run-up description 20261208',
                           label="row 394 description (the user's idea): a tighter leash by the run-up into the break (pre-break 30-minute range / ADR20 thirds); description only", notes={'reads': 'labels + map_factors.parquet'}))
        assert lk is not None; open(mk, 'w').write(str(lk))
    T = pd.read_parquet(os.path.join(SRC, 'labels_trades.parquet')); P = pd.read_parquet(os.path.join(SRC, 'labels_points.parquet'))
    M = pd.read_parquet(os.path.join(ROOT, 'scratch', 'edge_plan', 'trade_path_map', 'map_factors.parquet'), columns=['cell', 'ns', 'pre30_range_adr'])
    T = T.merge(M, on=['cell', 'ns'], how='left', validate='one_to_one'); T = T[np.isfinite(T.pre30_range_adr)].copy()
    q1, q2 = (float(v) for v in T.pre30_range_adr.quantile([1 / 3, 2 / 3]))
    T['third'] = np.where(T.pre30_range_adr <= q1, 'quiet', np.where(T.pre30_range_adr <= q2, 'middle', 'big run'))
    T['d1'] = T.usd_p1 - T.usd_p0; res = dict(look=int(open(mk).read().strip()), n=int(len(T)), cuts=[round(q1, 4), round(q2, 4)], thirds={})
    one = P[P.pt_type == '1r'].merge(T[['trade_idx', 'third']], on='trade_idx')
    for g in ('quiet', 'middle', 'big run'):
        S, O = T[T.third == g], one[one.third == g]
        res['thirds'][g] = dict(p0=day_ci(S.trade_date, S.usd_p0), winners=round(float((S.usd_p0 > 0).mean()), 3), p1_minus_p0=day_ci(S.trade_date, S.d1), reach_1r=int(len(O)),
                                exit_minus_hold=day_ci(O.trade_date, O.usd_exit - O.usd_hold), breakeven_minus_hold=day_ci(O.trade_date, O.usd_tighten_be - O.usd_hold),
                                prev_minus_hold=day_ci(O.trade_date, (O.usd_tighten_prev - O.usd_hold).fillna(0)), loser_after_1r=round(float((O.usd_hold < 0).mean()), 3))
    json.dump(res, open(os.path.join(OUT, 'result_runup.json'), 'w'), indent=1)
    f = lambda d: '%+.1f [%s, %s]' % (d['mean'], d['lo'], d['hi'])
    print('look', res['look'], 'n', res['n'], 'cuts', res['cuts'])
    for g, t in res['thirds'].items():
        print(g, '| rule', f(t['p0']), 'n', t['p0']['n'], 'win', t['winners'], '| 1R target - rule', f(t['p1_minus_p0']), '| at +1R n', t['reach_1r'], 'bank-hold', f(t['exit_minus_hold']), 'BE-hold', f(t['breakeven_minus_hold']), 'trail-hold', f(t['prev_minus_hold']), 'loser', t['loser_after_1r'])


if len(sys.argv) > 1 and sys.argv[1] == 'runup':
    runup()
