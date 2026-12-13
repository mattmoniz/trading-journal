"""Line-for-line Python port of GoldMonthLevel.cpp (the Sierra study), for parity: run it on ONE gold contract's minute bars and it prints what the study
should draw (each month's seven levels, every first touch: FIRE or USED, entry / exit / net). Cross-checks the December levels against the paper log
(scratch/gold_crude/forward/levels.json, built by the study's research functions). Reads only bars already in the forward store (no outcome look: the
rule's history is row 392; this is plumbing).
Usage: scratch/.venv/bin/python -I scripts/gold_crude/sierra/gold_month_level_port.py [CONTRACT=GCG27] [selftest]"""
import json
import math
import os
import sys

import numpy as np
import pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
NAMES = ('MP', 'MR1', 'MS1', 'MR2', 'MS2', 'PMH', 'PML')


def off_of(h, m):
    return ((h * 60 + m - 1080) % 1440 + 1440) % 1440


def ticks(px, tick):
    return np.floor(np.asarray(px, dtype=np.float64) / tick + 0.5).astype(np.int64)


def run(bars, tick=0.1, pit=(820, 1330), min_bars=300, min_days=12, usd=10.0, cost=3.6, last_closed=None):
    et = bars.index.tz_convert('America/New_York')
    N = len(bars); last_closed = N - 1 if last_closed is None else last_closed
    off = ((et.hour * 60 + et.minute - 1080) % 1440).to_numpy()
    Ht, Lt, Ct = ticks(bars.high, tick), ticks(bars.low, tick), ticks(bars.close, tick)
    pit0, pit1 = off_of(pit[0] // 100, pit[0] % 100), off_of(pit[1] // 100, pit[1] % 100)
    dates = (et.normalize().tz_localize(None) + pd.to_timedelta((et.hour >= 18).astype(int), unit='D'))
    days, day_of = [], np.full(N, -1)
    for i in range(N):
        if off[i] >= 1380:
            continue
        td = dates[i]
        if td.dayofweek >= 5:
            continue
        if not days or days[-1]['td'] != td:
            days.append(dict(td=td, mk=td.year * 12 + td.month - 1, first=i, last=i, count=0, settle=-1, ht=-2**62, lt=2**62))
        d = days[-1]; d['last'] = i; d['count'] += 1; day_of[i] = len(days) - 1
        d['ht'] = max(d['ht'], Ht[i]); d['lt'] = min(d['lt'], Lt[i])
        if off[i] < pit1:
            d['settle'] = i
    mks = []
    for d in days:
        if not mks or mks[-1] != d['mk']:
            mks.append(d['mk'])
    levels, hlc = {}, {}
    for mk in mks:
        q = [k for k, d in enumerate(days) if d['mk'] == mk - 1 and d['count'] >= min_bars]
        if len(q) < min_days or days[q[-1]]['settle'] < 0:
            continue
        h, l, c = max(days[k]['ht'] for k in q) * tick, min(days[k]['lt'] for k in q) * tick, Ct[days[q[-1]]['settle']] * tick
        p = (h + l + c) / 3.0
        levels[mk] = [int(math.floor(v / tick + 0.5)) for v in (p, 2 * p - l, 2 * p - h, p + (h - l), p - (h - l), h, l)]; hlc[mk] = (h, l, c)
    fires = []
    for mk, lv in levels.items():
        for j, X in enumerate(lv):
            outside_before = False
            for k, d in enumerate(days):
                if d['mk'] != mk or d['first'] > last_closed:
                    continue
                tbp, touch, anyi = False, -1, -1
                for i in range(d['first'], min(d['last'], last_closed) + 1):
                    if day_of[i] != k:
                        continue
                    holds = Lt[i] <= X <= Ht[i]
                    if holds and anyi < 0:
                        anyi = i
                    if off[i] < pit0:
                        tbp = tbp or holds; continue
                    if off[i] >= pit1:
                        continue
                    if holds and i > d['first'] and day_of[i - 1] == k and Ct[i - 1] != X:
                        touch = i; break
                if touch >= 0:
                    side = 1 if Ct[touch - 1] < X else -1; fresh = not (outside_before or tbp)
                    ex, past = -1, False
                    for i in range(touch, min(d['last'], last_closed) + 1):
                        if day_of[i] != k:
                            continue
                        if off[i] < pit1:
                            ex = i
                        else:
                            past = True; break
                    closed = past or (k + 1 < len(days) and days[k + 1]['first'] <= last_closed)
                    pts = side * (Ct[ex] - Ct[touch]) * tick
                    fires.append(dict(month=f"{mk // 12}-{mk % 12 + 1:02d}", level=NAMES[j], px=round(X * tick, 4), date=str(d['td'].date()), touch_et=str(et[touch])[:16],
                                      side='LONG' if side > 0 else 'SHORT', fresh=fresh, entry=round(Ct[touch] * tick, 4), exit=round(Ct[ex] * tick, 4), closed=closed,
                                      pts=round(pts, 4), net=round(pts * usd - cost, 2)))
                    break
                if anyi >= 0:
                    outside_before = True
    return levels, hlc, fires


def selftest():
    # synthetic: Nov 2026 flat days 100.0-110.0 (C 105), Dec: day 1 01:00 touch of MR1, day 2 09:00 pit touch of MS1 from above (FIRE SHORT), 10:00 MR1 (USED)
    idx, rows = [], []
    for day in pd.bdate_range('2026-11-02', '2026-11-30'):
        for mn in range(-360, 1020):            # 18:00 prior evening .. 16:59
            t = (day + pd.Timedelta(minutes=mn)).tz_localize('America/New_York'); idx.append(t); rows.append((105.0, 110.0, 100.0, 105.0))
    P = (110 + 100 + 105) / 3; R1, S1 = 2 * P - 100, 2 * P - 110
    for di, day in enumerate(pd.bdate_range('2026-12-01', '2026-12-02')):
        for mn in range(-360, 1020):
            t = (day + pd.Timedelta(minutes=mn)).tz_localize('America/New_York'); px = 105.0
            if di == 0 and mn == 60:
                px = round(R1, 1)                 # 01:00 ET touch of MR1
            if di == 1 and mn == 9 * 60:
                px = round(S1, 1)                 # 09:00 ET touch of MS1 (and PML: same price here)
            if di == 1 and mn == 10 * 60:
                px = round(R1, 1)                 # 10:00 ET pit touch of MR1, already traded at 01:00 the day before -> USED
            idx.append(t); rows.append((px, px, px, px))
    b = pd.DataFrame(rows, columns=['open', 'high', 'low', 'close'], index=pd.DatetimeIndex(idx).tz_convert('UTC'))
    lv, hlc, fires = run(b)
    mk = 2026 * 12 + 11
    assert hlc[mk] == (110.0, 100.0, 105.0), hlc
    f = {x['level']: x for x in fires if x['month'] == '2026-12'}
    assert f['MR1']['fresh'] is False and f['MS1']['fresh'] is True and f['MS1']['side'] == 'SHORT', f
    assert abs(f['MS1']['pts'] - (round(S1, 1) - 105.0)) < 1e-9 and f['MS1']['exit'] == 105.0
    print('gold_month_level_port selftest PASSED')


if __name__ == '__main__':
    if 'selftest' in sys.argv:
        selftest(); sys.exit(0)
    con = next((a for a in sys.argv[1:] if a[:2] == 'GC'), 'GCG27')
    b = pd.read_parquet(f'{REPO}/scratch/gold_crude/forward/bars_1m/{con}.parquet', columns=['high', 'low', 'close'])
    lv, hlc, fires = run(b)
    for mk in sorted(lv):
        print(f"{mk // 12}-{mk % 12 + 1:02d} on {con}: last month H {hlc[mk][0]:.1f} L {hlc[mk][1]:.1f} C {hlc[mk][2]:.1f} | " + ', '.join(f"{n} {v * 0.1:.1f}" for n, v in zip(NAMES, lv[mk])))
    for f in fires:
        print(('FIRE ' if f['fresh'] else 'used ') + json.dumps(f))
    paper = json.load(open(f'{REPO}/scratch/gold_crude/forward/levels.json'))['board']
    if paper['contract'] == con:
        mk = int(paper['month'][:4]) * 12 + int(paper['month'][5:]) - 1
        want = {x['level']: x['px'] for x in paper['levels']}; got = dict(zip(NAMES, [round(v * 0.1, 1) for v in lv.get(mk, [])]))
        print(f"paper log {paper['month']} levels equal to the study port: {want == got}  (paper {want} | port {got})")
