"""OVERNIGHT_ORDERFLOW detections over the 10-year stitched NQ minute bars (2016-09..), OUTCOME-BLIND: which nights qualify and
which side, counts and live parity only; no entry, exit or P&L is computed here.
Order-flow universe step 1 (J184 scoping, user 2026-12-02). The rule is the live one, server/services/overnightOrderflowEntryDetector.js:
>= OVN_MIN_LEGS (6) rotation legs of ROTATION_R_PTS (65) in the 18:00-00:00 ET bars (detect_rotation_legs, the exact port in
ovn_orderflow_full_review.py, hr-022), direction = the sign of ask vs bid volume 18:00-21:00 ET (share > 0.5 = LONG), entry bar = the 23:59 ET bar (its START stamp is
fired_at, cv-118); the leg window is bars with min-since-18:00 <= 360, as live. Live parity: active_setups OVERNIGHT_ORDERFLOW_* rows (trade_date, side) since 2026-07-09 (reads setup_type and
dates only, never actual_pnl).
Usage: scratch/.venv/bin/python -W ignore scripts/fire_sim/ovn_orderflow_history_10y.py -> scratch/fire_sim/ovn_orderflow_10y.parquet"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import ovn_orderflow_full_review as OVN  # noqa: E402

STITCH = os.path.join(ROOT, 'scratch', 'stat_model', 'stitched_1m_NQ.parquet')
ROLL = os.path.join(ROOT, 'scratch', 'stat_model', 'roll_NQ.parquet')
OUT = os.path.join(ROOT, 'scratch', 'fire_sim', 'ovn_orderflow_10y.parquet')
PARITY_FROM = '2026-07-09'


def detections(to):
    st = pd.read_parquet(STITCH, columns=['high', 'low', 'bid_volume', 'ask_volume', 'trade_date', 'contract'])
    st['d'] = pd.DatetimeIndex(st['trade_date']).strftime('%Y-%m-%d')
    # J185 fix: no thin_front skip (live has no holiday / volume gate; it fired on Thanksgiving 2026-11-26)
    et = st.index.tz_convert('America/New_York')
    hm = et.hour * 60 + et.minute
    # minutes since the 18:00 ET open of the session (evening bars belong to the next trade_date in the stitch)
    st['m6'] = np.where(hm >= 1080, hm - 1080, hm + 360)
    rows = []
    for d, g in st[st['m6'] <= 360].groupby('d', sort=True):
        if d > to:
            continue
        g = g.sort_index()
        b12 = g[g['m6'] <= 360]                     # live: bars.filter(b => b.min <= 360) (overnightOrderflowEntryDetector.js)
        if len(b12) < 10:
            continue
        legs = OVN.detect_rotation_legs(b12['high'].to_numpy(float), b12['low'].to_numpy(float), OVN.ROTATION_R_PTS)
        b9 = g[g['m6'] <= 180]                       # live: b.min <= 180
        if len(b9) < 5:
            continue
        ask, bid = float(b9['ask_volume'].sum()), float(b9['bid_volume'].sum())
        share = ask / (ask + bid) if ask + bid > 0 else 0.5
        rows.append(dict(trade_date=d, n_legs=len(legs), qualifies=len(legs) >= OVN.OVN_MIN_LEGS, share9pm=round(share, 4),
                         side='LONG' if share > 0.5 else 'SHORT', contract=g['contract'].iloc[-1], n_bars_12=len(b12)))
    return pd.DataFrame(rows)


def live_rows():
    conn = OVN._pg_connect()
    try:
        q = """SELECT trade_date::text AS fired_d, setup_type, origin_status
               FROM active_setups WHERE setup_type IN ('OVERNIGHT_ORDERFLOW_LONG', 'OVERNIGHT_ORDERFLOW_SHORT') AND trade_date >= %s"""
        return pd.read_sql(q, conn, params=(PARITY_FROM,))
    finally:
        conn.close()


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--to', default='2026-12-01')       # a complete session only (no partial current day)
    det = detections(ap.parse_args().to)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    det.to_parquet(OUT, index=False)
    det['year'] = det['trade_date'].str.slice(0, 4)
    q = det[det['qualifies']]
    print(f'{len(det)} sessions scanned ({det.trade_date.min()}..{det.trade_date.max()}), {len(q)} qualifying nights -> {OUT}')
    print('COUNTS ONLY (no outcomes): qualifying nights by year x side')
    print(q.groupby(['year', 'side']).size().unstack(fill_value=0).to_string())
    print('legs by 00:00 ET, median by year:', det.groupby('year')['n_legs'].median().to_dict())
    lv = live_rows()
    # live fired_at is the 23:59 ET entry-bar START (cv-118); trade_date is the session date
    lv['side'] = np.where(lv['setup_type'].str.endswith('LONG'), 'LONG', 'SHORT')
    a = q[q['trade_date'] >= PARITY_FROM][['trade_date', 'side']].rename(columns={'trade_date': 'd'})
    b = lv.rename(columns={'fired_d': 'd'})[['d', 'side', 'origin_status']].drop_duplicates(['d', 'side'])
    m = a.merge(b, on=['d', 'side'], how='outer', indicator=True)
    print('LIVE PARITY since', PARITY_FROM, json.dumps({'rebuilt': int(len(a)), 'live': int(len(b)),
          'matched': int((m['_merge'] == 'both').sum()), 'rebuilt_only': m.loc[m['_merge'] == 'left_only', 'd'].tolist(),
          'live_only': m.loc[m['_merge'] == 'right_only', 'd'].tolist()}, indent=1))


if __name__ == '__main__':
    main()
