"""Statistical Edge Model, decision points (docs/STAT_MODEL_DESIGN_20261130.md section 11 item 1; AFML 2.5.2.1).
A symmetric CUSUM filter on 1-minute close changes of the stitched front month, in ADR20 units (prior 20 full sessions, causal), reset at every session
start and contract change; threshold H_ADR (chosen from reports/stat_model_no_outcome_checks_NQ.json: ~28 RTH / ~19 Globex events per session, stable
2016-2026). An event fires at the CLOSE of the bar that crosses: decision time = bar start + 60 s (bars are stamped at their start, cv-118), so every
feature may use that bar and nothing later. Thin-front sessions are dropped. Reads prices only, no outcome.
Writes scratch/stat_model/events_<ROOT>.parquet: decision_ts (UTC), bar_ts (start of the crossing bar), trade_date, contract, session (RTH / GLOBEX),
cusum_side (+1 up move / -1 down move: what triggered it, a feature, not a trade direction), close, adr20.
Usage: scratch/.venv/bin/python scripts/stat_model/events.py --root NQ"""
import argparse
import os

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SM = os.path.join(ROOT, 'scratch', 'stat_model')
H_ADR = 0.10


def adr20_by_session(st):
    rng = st.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min'))
    return (rng.h - rng.l).shift(1).rolling(20, min_periods=20).mean().rename('adr20')


def cusum(close, adr, td, ct, h):
    n = len(close)
    side = np.zeros(n, np.int8)
    sp = sn = 0.0
    for i in range(1, n):
        if td[i] != td[i - 1] or ct[i] != ct[i - 1]:
            sp = sn = 0.0
            continue
        d = (close[i] - close[i - 1]) / adr[i]
        sp = max(0.0, sp + d)
        sn = min(0.0, sn + d)
        if sp > h:
            side[i] = 1
            sp = 0.0
        elif sn < -h:
            side[i] = -1
            sn = 0.0
    return side


def build(root, h=H_ADR):
    st = pd.read_parquet(os.path.join(SM, f'stitched_1m_{root}.parquet'), columns=['high', 'low', 'close', 'trade_date', 'contract'])
    cal = pd.read_parquet(os.path.join(SM, f'roll_{root}.parquet'), columns=['trade_date', 'thin_front'])
    st = st.join(adr20_by_session(st), on='trade_date')
    st = st[st.trade_date.isin(cal.trade_date[~cal.thin_front]) & st.adr20.notna()]
    side = cusum(st.close.to_numpy(float), st.adr20.to_numpy(float), st.trade_date.to_numpy(), st.contract.to_numpy(object), h)
    ev = st[side != 0].copy()
    ev['cusum_side'] = side[side != 0]
    ev['bar_ts'] = ev.index
    ev['decision_ts'] = ev.index + pd.Timedelta(seconds=60)
    et = ev.index.tz_convert('America/New_York')
    m = et.hour * 60 + et.minute
    ev['session'] = np.where((m >= 570) & (m < 960), 'RTH', 'GLOBEX')
    ev = ev.reset_index(drop=True)[['decision_ts', 'bar_ts', 'trade_date', 'contract', 'session', 'cusum_side', 'close', 'adr20']]
    ev.to_parquet(os.path.join(SM, f'events_{root}.parquet'), index=False)
    return ev


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='NQ')
    e = build(ap.parse_args().root)
    print(len(e), 'events', e.trade_date.min().date(), '..', e.trade_date.max().date(), e.session.value_counts().to_dict(), 'up/down', e.cusum_side.value_counts().to_dict())
