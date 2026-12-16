#!/usr/bin/env python3
"""Row 572 (docs/ROTATION_TREND_PREREG_20261214.md): does the trend rule earn more on the index that has led NQ / ES / RTY over the trailing 20 sessions? 1 counted test.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/rotation_trend.py"""
import json, os, subprocess, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..')); sys.path.insert(0, os.path.join(REPO, 'scripts', 'quant'))
import validate as QV  # noqa: E402
FAMILY = CLAIM = 'rotation_trend_20261214'; OUT = os.path.join(REPO, 'scratch', 'edge_plan', 'rotation_trend'); HI = pd.Timestamp('2025-05-16')
NETS = {'NQ': 'scratch/edge_plan/noise_band_momentum/daily_NQ.parquet', 'ES': 'scratch/edge_plan/noise_band_momentum/daily_ES.parquet', 'RTY': 'scratch/edge_plan/russell_trend_rules/daily_NOISE_BAND.parquet'}


def daily_closes(root):
    """Last RTH (09:30-15:59 ET) close per trade_date and its contract; nothing after HI is read."""
    d = pd.read_parquet(os.path.join(REPO, 'scratch', 'quant', 'roll', f'stitched_1m_{root}.parquet'), columns=['contract', 'close', 'trade_date', 'ts_utc'],
                        filters=[('trade_date', '>=', pd.Timestamp('2016-06-01')), ('trade_date', '<=', HI)])
    if 'ts_utc' not in d.columns: d = d.reset_index()
    et = pd.DatetimeIndex(d.ts_utc).tz_convert('America/New_York') if pd.DatetimeIndex(d.ts_utc).tz is not None else pd.DatetimeIndex(d.ts_utc).tz_localize('UTC').tz_convert('America/New_York')
    m = et.hour * 60 + et.minute; d = d[(m >= 570) & (m < 960)]
    g = d.sort_values('ts_utc').groupby('trade_date').agg(close=('close', 'last'), contract=('contract', 'last'))
    g.index = pd.DatetimeIndex(g.index); return g


def trailing_return(g, n=20):
    r = np.log(g.close).diff(); r[g.contract != g.contract.shift()] = np.nan          # roll day dropped
    return r.rolling(n, min_periods=15).sum().shift(1)                                # sessions BEFORE the day only


def main():
    os.makedirs(OUT, exist_ok=True); mk = os.path.join(OUT, 'look.txt')
    if not os.path.exists(mk):
        r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(dict(family=FAMILY, kind='EXPLORE', tests=1, script='scripts/edge_plan/rotation_trend.py', prereg='docs/ROTATION_TREND_PREREG_20261214.md', claimSlug=CLAIM,
                            ref=f'{FAMILY}_run', dataWindow='NQ / ES / RTY 2016-09..2025-05-16 (saved trend-rule nets + stitched closes; in-sample, already opened)', label='Row 572: trend rule on the 20-session leader of NQ / ES / RTY vs other days (1 counted test)'))],
                           cwd=REPO, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-300:]; open(mk, 'w').write(str(json.loads(r.stdout.strip().splitlines()[-1])['id']))
    TR = pd.DataFrame({k: trailing_return(daily_closes(k)) for k in NETS})
    N = {k: pd.read_parquet(os.path.join(REPO, p)).net for k, p in NETS.items()}
    days = sorted(set(N['NQ'].index) & set(N['ES'].index) & set(N['RTY'].index) & set(TR.dropna().index)); days = pd.DatetimeIndex(days)
    T = TR.reindex(days); leader = T.idxmax(axis=1)
    print(f'sessions {len(days)} ({days.min().date()}..{days.max().date()}); leader days: ' + ', '.join(f'{k} {int((leader == k).sum())}' for k in NETS))
    rows, per = [], {}
    for k in NETS:
        x = N[k].reindex(days).astype(float); z = x / x.std(); on = (leader == k).to_numpy()
        per[k] = dict(on_n=int(on.sum()), on_mean=float(x[on].mean()), off_mean=float(x[~on].mean()), diff_usd=float(x[on].mean() - x[~on].mean()), diff_z=float(z[on].mean() - z[~on].mean()))
        rows.append(pd.DataFrame({'day': days, 'z': z.to_numpy(), 'on': on, 'root': k}))
    P = pd.concat(rows)
    # day-blocked test: per day, sum of z on the leader minus mean z of the other two (each day one paired value), HAC t on the day series
    W = P.pivot(index='day', columns='root', values='z'); L = leader.reindex(W.index)
    pair = np.array([W.loc[d, L[d]] - W.loc[d, [c for c in NETS if c != L[d]]].mean() for d in W.index])
    hac = QV.hac_mean_test(pair); p_one = float(hac.get('p_one', 1 - __import__('scipy').stats.norm.cdf(hac['t'])))
    every = all(per[k]['diff_z'] > 0 for k in NETS); verdict = 'PASS' if (p_one <= 0.10 and every and pair.mean() > 0) else 'NOT SHOWN'
    for k, v in per.items(): print(f"{k}: leader days {v['on_n']}, net ${v['on_mean']:+.2f} a session vs other days ${v['off_mean']:+.2f} (diff ${v['diff_usd']:+.2f}, {v['diff_z']:+.3f} sd)")
    h1 = pair[W.index < pd.Timestamp('2021-01-01')]; h2 = pair[W.index >= pd.Timestamp('2021-01-01')]
    print(f'COUNTED: leader minus the other two, {pair.mean():+.4f} sd a day (t {hac["t"]:+.2f}, one-sided p {p_one:.4f}); halves {h1.mean():+.4f} / {h2.mean():+.4f}; every index positive: {every} -> {verdict}')
    nq = N['NQ'].reindex(days).astype(float); onq = (leader == 'NQ').to_numpy()
    print(f'1 MNQ: every day ${nq.mean():+.2f} a session (sum ${nq.sum():+.0f}); NQ-leader days only ${nq[onq].sum():+.0f} on {onq.sum()} sessions (${nq[onq].mean():+.2f} each)')
    json.dump(dict(look=int(open(mk).read()), sessions=len(days), per=per, counted=dict(mean=float(pair.mean()), t=float(hac['t']), p_one=p_one, halves=[float(h1.mean()), float(h2.mean())]), verdict=verdict), open(os.path.join(OUT, 'result.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
