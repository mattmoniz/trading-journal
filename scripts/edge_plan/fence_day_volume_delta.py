"""Row 399 follow-up (the user 2026-12-08: 'isn't 32% versus 12% three times the size? ... does it keep increasing? What is the rate of the increase of volume as it
keeps going relative to the cumulative delta along the same route'). DESCRIPTION (tests = 0), NQ 1-minute bars 2016-10-01..2025-05-16 only (calib frame), nothing later.
Per day, known by 10:30 (bars that closed by 10:30): first-hour volume / the median of the 20 prior days (deciles); volume acceleration = 10:00-10:29 volume / 09:30-09:59
volume; first-hour cumulative delta = (ask volume - bid volume) / total, its sign and size. Outcome: the day ends a trend day (row 399's definition) and in which direction.
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/fence_day_volume_delta.py run"""
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import fence_day as FD  # noqa: E402
BRM, MP = FD.BRM, FD.MP
OUT = os.path.join(FD.ROOT, 'scratch', 'edge_plan', 'fence_day_volume_delta')


def run():
    os.makedirs(OUT, exist_ok=True); mk, rp = os.path.join(OUT, 'look.txt'), os.path.join(OUT, 'result.json'); assert not os.path.exists(rp), 'already run'
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FD.FAMILY, dataWindow='2016-10-01..2025-05-16 NQ 1-minute bars (calib); nothing later', kind='EXPLORE', tests=0,
                            script='scripts/edge_plan/fence_day_volume_delta.py', prereg='this file docstring (description only)', claimSlug='fence_day_20261208', ref='fence day volume delta 20261208',
                            label="row 399 follow-up: trend-day share by first-hour volume decile, volume acceleration, and first-hour cumulative delta direction / size", notes={}))], cwd=FD.ROOT, capture_output=True, text=True)
        assert r.returncode == 0, 'look not logged, nothing read: ' + r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    B = BRM.V.frame('NQ', 'calib'); B = B[B.ns <= BRM.CUTOFF_NS].reset_index(drop=True); adr = MP.adr20_table(B)
    D = FD.label(FD.day_table(B[['trade_date', 'clock', 'open', 'high', 'low', 'close', 'volume']]), adr)
    m = B.clock.to_numpy(int) - 1; fh = B[(m >= 570) & (m < 630)].copy(); fh['half'] = np.where(fh.clock.to_numpy(int) - 1 < 600, 0, 1); del B
    g = fh.groupby('trade_date'); A = pd.DataFrame(dict(ask=g.askv.sum(), bid=g.bidv.sum(), v1=fh[fh.half == 0].groupby('trade_date').volume.sum(), v2=fh[fh.half == 1].groupby('trade_date').volume.sum()))
    A.index = pd.to_datetime(A.index); D = D.merge(A, left_on='trade_date', right_index=True, how='left')
    D = D[(D.trade_date >= FD.LO) & (D.trade_date <= FD.HI) & D.trend.notna()].reset_index(drop=True)
    D['r_vol'] = D.fh_vol / D.fh_vol.shift(1).rolling(20, min_periods=20).median(); D['accel'] = D.v2 / D.v1
    D['dr'] = (D.ask - D.bid) / (D.ask + D.bid); D['dsign'] = np.sign(D.dr); D['is_trend'] = (D.trend != 0)
    D['trend_with_delta'] = D.trend == D.dsign; D['trend_against_delta'] = (D.trend == -D.dsign) & (D.trend != 0)
    D = D[D.r_vol.notna() & D.dr.notna()].reset_index(drop=True)
    res = dict(look=int(open(mk).read().strip()), days=int(len(D)), trend_share=round(float(D.is_trend.mean()), 4))
    D['vdec'] = pd.qcut(D.r_vol, 10, labels=False)
    res['by_volume_decile'] = {int(k): dict(n=int(len(S)), r_vol_median=round(float(S.r_vol.median()), 2), trend=round(float(S.is_trend.mean()), 4),
                                            with_delta=round(float(S.trend_with_delta.mean()), 4), against_delta=round(float(S.trend_against_delta.mean()), 4)) for k, S in D.groupby('vdec')}
    D['adec'] = pd.qcut(D.accel, 3, labels=['volume fading', 'steady', 'volume rising'])
    D['vthird'] = pd.qcut(D.r_vol, 3, labels=['light', 'medium', 'heavy'])
    D['dsize'] = pd.qcut(D.dr.abs(), 3, labels=['small delta', 'medium delta', 'big delta'])
    res['by_accel'] = {str(k): dict(n=int(len(S)), trend=round(float(S.is_trend.mean()), 4), with_delta=round(float(S.trend_with_delta.mean()), 4), against_delta=round(float(S.trend_against_delta.mean()), 4)) for k, S in D.groupby('adec', observed=True)}
    res['volume_x_delta'] = {f'{a} | {b}': dict(n=int(len(S)), trend=round(float(S.is_trend.mean()), 4), with_delta=round(float(S.trend_with_delta.mean()), 4), against_delta=round(float(S.trend_against_delta.mean()), 4))
                             for (a, b), S in D.groupby(['vthird', 'dsize'], observed=True)}
    res['volume_x_accel'] = {f'{a} | {b}': dict(n=int(len(S)), trend=round(float(S.is_trend.mean()), 4), with_delta=round(float(S.trend_with_delta.mean()), 4), against_delta=round(float(S.trend_against_delta.mean()), 4))
                             for (a, b), S in D.groupby(['vthird', 'adec'], observed=True)}
    mid = D.trade_date.iloc[len(D) // 2]
    res['halves_heavy_bigdelta'] = {nm: dict(n=int(len(S)), with_delta=round(float(S.trend_with_delta.mean()), 4), against_delta=round(float(S.trend_against_delta.mean()), 4))
                                    for nm, S in (('first half', D[(D.trade_date < mid) & (D.vthird == 'heavy') & (D.dsize == 'big delta')]), ('second half', D[(D.trade_date >= mid) & (D.vthird == 'heavy') & (D.dsize == 'big delta')]))}
    json.dump(res, open(rp, 'w'), indent=1); print(json.dumps(res, indent=1))


if __name__ == '__main__':
    {'run': run}[sys.argv[1]]()
