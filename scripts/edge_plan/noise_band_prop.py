#!/usr/bin/env python3
"""Row 500 planning arithmetic (0 counted tests, in-sample earnings): the saved NQ trades of noise_band_momentum.py, each session's points rescaled to a chosen
current ADR20, through the 50K evaluation race. The race is opening_half_hour_prop.run_path (hr-022): end-of-day trailing loss limit 2,000, target 3,000.
Worlds: the edge as measured 2016-2025; half of it; none (each session's result minus the mean). Block bootstrap, 20-session blocks.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/noise_band_prop.py"""
import json, os, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, HERE)
import opening_half_hour_prop as PR  # noqa: E402
import noise_band_momentum as NB  # noqa: E402

OUT = NB.OUT; PATHS, BLOCK, SEED = 4000, 20, 500_13
PR.LIMIT, PR.TARGET = 2000.0, 3000.0


def session_table():
    g = NB.load('NQ'); F = NB.features(g); T = pd.read_parquet(os.path.join(OUT, 'trades_NQ.parquet')); days = g['days'][F['ok']]; adr = pd.Series(NB.adr20(g, F), index=g['days']).reindex(days)
    pts = T.pts.groupby(T.day).sum().reindex(days).fillna(0.0); n = T.groupby('day').size().reindex(days).fillna(0)
    D = pd.DataFrame({'g_adr': pts / adr, 'trades': n, 'adr': adr}).dropna(); return D


def dollars(D, adr_now, contracts, cost=2.0):
    return (2.0 * D.g_adr.to_numpy() * adr_now - cost * D.trades.to_numpy()) * contracts


def race(x, horizon, rng):
    L = len(x); nb = -(-horizon // BLOCK); out = np.zeros(PATHS); used = np.zeros(PATHS)
    for k in range(PATHS):
        st = rng.integers(0, L - BLOCK + 1, nb); seq = np.concatenate([x[s:s + BLOCK] for s in st])[:horizon]; out[k], used[k] = PR.run_path(seq, 0.0, False)
    return dict(passed=float((out == 1).mean()), failed=float((out == -1).mean()), undecided=float((out == 0).mean()), median_sessions_to_pass=float(np.median(used[out == 1])) if (out == 1).any() else None)


def main():
    D = session_table(); res = dict(sessions=int(len(D)), mean_adr=float(D.g_adr.mean()), sd_adr=float(D.g_adr.std()), worst_adr=float(D.g_adr.min()), best_adr=float(D.g_adr.max()), trades_per_session=float(D.trades.mean()))
    late = D[D.index >= pd.Timestamp('2023-01-01')]; res['late_2023_25'] = dict(sessions=int(len(late)), mean_adr=float(late.g_adr.mean()), sd_adr=float(late.g_adr.std()))
    print(json.dumps(res, indent=1))
    for adr_now in (628.0, 890.0):
        for c in (1, 2, 3):
            x = dollars(D, adr_now, c); mu = x.mean()
            row = dict(mean_day=round(float(mu), 2), sd_day=round(float(x.std()), 1), worst_day=round(float(x.min()), 0), median_63=round(float(pd.Series(x).rolling(63).sum().median()), 0))
            for world, y in (('as measured', x), ('half the edge', x - 0.5 * mu), ('no edge', x - mu)):
                for hz, lab in ((63, '3 months'), (126, '6 months'), (2000, 'no time limit')):
                    r = race(y, hz, np.random.default_rng(SEED)); row[f'{world} | {lab}'] = [round(r['passed'], 3), round(r['failed'], 3), round(r['undecided'], 3), r['median_sessions_to_pass']]
            res[f'ADR {adr_now:.0f} x {c} MNQ'] = row
            print(f"ADR {adr_now:.0f} x {c} MNQ: mean ${row['mean_day']}/session sd ${row['sd_day']} worst ${row['worst_day']} median 3-month ${row['median_63']}")
            for k, v in row.items():
                if '|' in k: print(f'     {k:32s} pass {v[0]:.0%} fail {v[1]:.0%} undecided {v[2]:.0%} median sessions to pass {v[3]}')
    json.dump(res, open(os.path.join(OUT, 'prop.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
