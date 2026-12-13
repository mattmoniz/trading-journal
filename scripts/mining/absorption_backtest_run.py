"""Register row 488 driver: runs the user's VERBATIM script (scripts/mining/absorption_backtest_user_20261213.py) on our NQ 1-minute bars with delta.
PREREG docs/ABSORPTION_USER_SCRIPT_PREREG_20261213.md (FROZEN 13:21 ET 2026-12-13). Nothing in the user's Config is changed.

Bars: scratch/stat_model/bars_1m/<contract>.parquet (built from Sierra .scid ticks: bid_volume / ask_volume per minute), front contract by the causal
roll calendar scratch/stat_model/roll_NQ.parquet; delta = ask_volume - bid_volume; bar timestamps = minute START (Sierra), converted to ET.
The script's prepare_causal_arrays has a per-day mask loop that is quadratic in days, so it runs one calendar year at a time and the trades are pooled.

  scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/mining/absorption_backtest_run.py
"""
import os, sys, json, subprocess, dataclasses, time
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path[:0] = [HERE, os.path.join(REPO, 'scripts', 'quant')]
import absorption_backtest_user_20261213 as U  # noqa: E402  (the user's script, unmodified)
import validate as V                            # noqa: E402

BARS = os.path.join(REPO, 'scratch', 'stat_model', 'bars_1m')
OUT = os.path.join(REPO, 'scratch', 'absorption_user_20261213'); os.makedirs(OUT, exist_ok=True)
PREREG = 'docs/ABSORPTION_USER_SCRIPT_PREREG_20261213.md'
EXPLORE = ('2016-09-09', '2025-05-16'); RECENT = ('2026-06-15', '2026-12-11')   # sealed 2025-05-17..2026-06-14 left out
HOUSE_RT = 2.00                                                                 # hr-005 / server/config/instruments.js MNQ round trip


def log_look():
    lk = dict(family='absorption_user_script_20261213', dataWindow=f'NQ 1-min bars with delta {EXPLORE[0]}..{EXPLORE[1]} + {RECENT[0]}..{RECENT[1]} (sealed out, vault not read)',
              kind='EXPLORE', tests=1, script='scripts/mining/absorption_backtest_run.py', prereg=PREREG, claimSlug='absorption_user_script_20261213',
              label="Row 488: the user's absorption script as given (MAIN vs placebo-location and delta-blind controls), one counted test", ref='absorption_user_script_20261213 run 1')
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def front_bars(lo, hi, roll):
    lo, hi = pd.Timestamp(lo), pd.Timestamp(hi)
    rr = roll[(roll.trade_date >= lo) & (roll.trade_date <= hi)]
    want = dict(zip(rr.trade_date.dt.date, rr.contract))
    parts = []
    for code in sorted(set(rr.contract)):
        b = pd.read_parquet(os.path.join(BARS, f'{code}.parquet'), columns=['open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume'])
        ts = b.index.tz_convert('America/New_York')
        td = (ts + pd.Timedelta(hours=6)).date
        keep = np.array([want.get(x) == code for x in td])
        if keep.any():
            parts.append(pd.DataFrame({'timestamp': ts[keep], 'open': b.open.to_numpy()[keep], 'high': b.high.to_numpy()[keep], 'low': b.low.to_numpy()[keep],
                                       'close': b.close.to_numpy()[keep], 'volume': b.volume.to_numpy(float)[keep],
                                       'delta': (b.ask_volume.to_numpy(float) - b.bid_volume.to_numpy(float))[keep], 'contract': code}))
    df = pd.concat(parts).sort_values('timestamp').reset_index(drop=True)
    assert df.timestamp.is_unique, 'duplicate minutes across contracts'
    return df


def segments():
    out = []
    for y in range(2016, 2026):
        lo = max(pd.Timestamp(f'{y}-01-01'), pd.Timestamp(EXPLORE[0])); hi = min(pd.Timestamp(f'{y}-12-31'), pd.Timestamp(EXPLORE[1]))
        if lo <= hi: out.append(('explore', str(y), lo.date().isoformat(), hi.date().isoformat()))
    out.append(('recent', '2026', RECENT[0], RECENT[1]))
    return out


def house(trades):
    """Same trades at the house $2.00 round trip (the script charges $1.24): pnl_usd - 0.76, r recomputed."""
    out = []
    for t in trades:
        pnl = t.pnl_usd - (HOUSE_RT - U.Config().commission_rt)
        out.append(dataclasses.replace(t, pnl_usd=pnl, r_mult=pnl / (t.risk_pts * U.Config().point_value) if t.risk_pts > 0 else 0.0))
    return out


def daily(trades):
    s = pd.Series([t.pnl_usd for t in trades], index=pd.to_datetime([t.trading_day for t in trades]))
    return s.groupby(level=0).sum().sort_index()


def main():
    lid = log_look(); print('look', lid)
    roll = pd.read_parquet(os.path.join(REPO, 'scratch', 'stat_model', 'roll_NQ.parquet'), columns=['trade_date', 'contract'])
    roll['trade_date'] = pd.to_datetime(roll.trade_date)
    cfg_m, cfg_p = U.Config(), U.Config(entry_mode='passive_retest')
    res = {w: {k: [] for k in ('MAIN', 'PLACEBO_LOCATION', 'CONTROL_DELTA_BLIND', 'MAIN_PASSIVE')} for w in ('explore', 'recent')}
    days = {'explore': [], 'recent': []}; rows = []
    for win, lab, lo, hi in segments():
        t0 = time.time(); df = front_bars(lo, hi, roll)
        data = U.prepare_causal_arrays(df, cfg_m)
        days[win].append(data['day'])
        for mode in ('MAIN', 'PLACEBO_LOCATION', 'CONTROL_DELTA_BLIND'):
            tr = U.run_backtest(data, cfg_m, mode); res[win][mode] += tr
            rows += [dict(window=win, seg=lab, mode=mode, **{k: v for k, v in t.__dict__.items() if k != 'mode'}) for t in tr]
        trp = U.run_backtest(data, cfg_p, 'MAIN'); res[win]['MAIN_PASSIVE'] += trp
        rows += [dict(window=win, seg=lab, mode='MAIN_PASSIVE', **{k: v for k, v in t.__dict__.items() if k != 'mode'}) for t in trp]
        print(f"{lab} {lo}..{hi}: {len(df)} bars, contracts {sorted(df.contract.unique())}, MAIN {sum(1 for r in rows if r['seg'] == lab and r['window'] == win and r['mode'] == 'MAIN')} trades ({time.time() - t0:.0f}s)", flush=True)
    pd.DataFrame(rows).to_parquet(os.path.join(OUT, 'trades.parquet'))
    summary = {'look': lid}
    for win in ('explore', 'recent'):
        alld = np.concatenate(days[win])
        for cost, conv in (('as written ($1.24 RT)', lambda x: x), ('HOUSE ($2.00 RT)', house)):
            print(f'\n######## {win.upper()} | cost {cost}')
            R = {k: conv(v) for k, v in res[win].items()}
            U.print_report({k: R[k] for k in ('MAIN', 'PLACEBO_LOCATION', 'CONTROL_DELTA_BLIND')}, alld, cfg_m)
            st = U.summarize_trades(R['MAIN_PASSIVE'], alld, cfg_p)
            if st['n_trades']:
                print(f"  [MAIN passive_retest, described] trades {st['n_trades']} win {st['win_rate']:.1%} mean R {st['mean_r']:+.3f} exp ${st['exp_usd']:+.2f} total ${st['total_usd']:+.0f} maxDD ${st['max_dd_usd']:+.0f}")
            if cost.startswith('HOUSE'):
                dm = daily(R['MAIN']); s = U.summarize_trades(R['MAIN'], alld, cfg_m)
                p = V.stationary_boot_p(dm.to_numpy()); ci = V.block_ci(dm.to_numpy())
                d = {}
                for other in ('PLACEBO_LOCATION', 'CONTROL_DELTA_BLIND'):
                    d[other] = U.paired_day_bootstrap(R['MAIN'], R[other], alld, cfg_m)
                summary[win] = dict(n=s['n_trades'], trade_days=len(dm), win=s['win_rate'], mean_r=s['mean_r'], exp_usd=s['exp_usd'], total_usd=s['total_usd'],
                                    max_dd=s['max_dd_usd'], pf=s['profit_factor'], daily_p=p, daily_ci90=ci, vs_placebo=d['PLACEBO_LOCATION'], vs_blind=d['CONTROL_DELTA_BLIND'])
                print(f'  validate.py on MAIN daily net (trade days {len(dm)}): mean ${dm.mean():+.2f}/day, stationary p {p:.4f}, 90% block CI [{ci[0]:+.2f}, {ci[1]:+.2f}]')
                tdf = pd.DataFrame([t.__dict__ for t in R['MAIN']])
                if len(tdf):
                    tdf['year'] = pd.to_datetime(tdf.trading_day).dt.year
                    print('  MAIN by level:', tdf.groupby('level_name').agg(n=('r_mult', 'size'), mean_r=('r_mult', 'mean'), usd=('pnl_usd', 'mean')).round(3).to_dict('index'))
                    print('  MAIN by year:', tdf.groupby('year').agg(n=('r_mult', 'size'), mean_r=('r_mult', 'mean'), usd=('pnl_usd', 'mean'), tot=('pnl_usd', 'sum')).round(2).to_dict('index'))
                    print('  MAIN exits:', tdf.exit_reason.value_counts().to_dict(), '| median risk pts', round(float(tdf.risk_pts.median()), 2))
    json.dump(summary, open(os.path.join(OUT, 'summary.json'), 'w'), indent=1, default=str)
    print('\nwrote', OUT)


if __name__ == '__main__':
    main()
