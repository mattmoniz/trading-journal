"""Statistical Edge Model: the two no-outcome checks before any label is built (docs/STAT_MODEL_DESIGN_20261130.md section 11, order of work).
Reads prices only (no forward outcome of any trade or event), so no ledger look is needed.
  1. Cost vs barrier width: today's round-trip cost (commission + fire_sim REALISTIC / STRESS slippage, scripts/msm/fills.py) as a share of each candidate
     barrier width (k x ADR20), at today's ADR (primary, revision 2 item 4) and at each year's median ADR (historical-cost sensitivity).
  2. Event counts: a symmetric CUSUM filter (AFML 2.5.2.1) on 1-minute close changes in ADR20 units, reset at each session start and at every contract
     change, per session (RTH 09:30-16:00 ET / Globex = the rest) per year, for candidate thresholds h.
ADR20 = mean of the prior 20 full-session (18:00-17:00 ET) high-low ranges of the stitched front month (causal, shift 1). Thin-front sessions are excluded.
Writes reports/stat_model_no_outcome_checks_<ROOT>.json. Usage: scratch/.venv/bin/python scripts/stat_model/no_outcome_checks.py --root NQ [--root ES]"""
import argparse
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
import fills  # noqa: E402  (the one fill model: TICK, COMMISSION_RT, REALISTIC, STRESS)

SM = os.path.join(ROOT, 'scratch', 'stat_model')
WIDTHS = (0.05, 0.10, 0.20, 0.40)         # candidate barrier widths in ADR20 units (the menu is chosen from this table, then frozen in the prereg)
HS = (0.025, 0.05, 0.10, 0.20)            # candidate CUSUM thresholds in ADR20 units
POINT_USD = 2.0                            # MNQ $ per point (hr-005)


def rt_cost_points(band, rth):
    """Round trip in points: commission (in points) + entry slippage + exit slippage (stop exit, the costlier side)."""
    return fills.COMMISSION_RT / POINT_USD + 2 * band.slip(rth)


def load(root):
    st = pd.read_parquet(os.path.join(SM, f'stitched_1m_{root}.parquet'), columns=['high', 'low', 'close', 'trade_date', 'contract'])
    cal = pd.read_parquet(os.path.join(SM, f'roll_{root}.parquet'), columns=['trade_date', 'thin_front'])
    rng = st.groupby('trade_date').agg(h=('high', 'max'), l=('low', 'min'))
    adr = (rng.h - rng.l).shift(1).rolling(20, min_periods=20).mean().rename('adr20')
    st = st.join(adr, on='trade_date')
    st = st[st.trade_date.isin(cal.trade_date[~cal.thin_front]) & st.adr20.notna()]
    et = st.index.tz_convert('America/New_York')
    m = et.hour * 60 + et.minute
    st['rth'] = (m >= 570) & (m < 960)
    return st, adr.dropna()


def cusum_counts(st, h):
    """Events per (trade_date, rth) for threshold h (ADR units). Vectorised per session would need a loop anyway (the filter is path-dependent)."""
    x = st.close.to_numpy(float)
    a = st.adr20.to_numpy(float)
    td = st.trade_date.to_numpy()
    ct = st.contract.to_numpy(object)
    out = np.zeros(len(x), bool)
    sp = sn = 0.0
    for i in range(1, len(x)):
        if td[i] != td[i - 1] or ct[i] != ct[i - 1]:
            sp = sn = 0.0
            continue
        d = (x[i] - x[i - 1]) / a[i]
        sp = max(0.0, sp + d)
        sn = min(0.0, sn + d)
        if sp > h:
            out[i] = True
            sp = 0.0
        elif sn < -h:
            out[i] = True
            sn = 0.0
    ev = pd.DataFrame({'trade_date': td[out], 'rth': st.rth.to_numpy()[out]})
    return ev


def run(root):
    st, adr = load(root)
    today_adr = float(adr.iloc[-1])
    yr = pd.Series(adr.index.year, index=adr.index)
    year_adr = adr.groupby(yr).median()
    cost = {b.name: {'rth': rt_cost_points(b, True), 'globex': rt_cost_points(b, False)} for b in (fills.REALISTIC, fills.STRESS)}
    cost_table = []
    for w in WIDTHS:
        row = {'width_adr': w, 'width_pts_today': round(w * today_adr, 1)}
        for bn, c in cost.items():
            for s, cp in c.items():
                row[f'{bn}_{s}_cost_R_today'] = round(cp / (w * today_adr), 4)
                row[f'{bn}_{s}_cost_R_by_year'] = {int(y): round(cp / (w * v), 4) for y, v in year_adr.items()}
        cost_table.append(row)
    sessions = st.groupby('trade_date').rth.any()
    nyear = pd.Series(pd.to_datetime(sessions.index).year).value_counts().sort_index()
    ev_table = []
    for h in HS:
        ev = cusum_counts(st, h)
        ev['year'] = pd.to_datetime(ev.trade_date).dt.year
        g = ev.groupby(['year', 'rth']).size().unstack(fill_value=0)
        per = {int(y): {'rth_per_session': round(float(g.loc[y].get(True, 0)) / nyear[y], 1),
                        'globex_per_session': round(float(g.loc[y].get(False, 0)) / nyear[y], 1)} for y in g.index}
        ev_table.append({'h_adr': h, 'total_events': int(len(ev)), 'by_year': per})
    out = {'root': root, 'sessions': int(len(sessions)), 'first': str(sessions.index.min().date()), 'last': str(sessions.index.max().date()),
           'adr20_today_pts': round(today_adr, 1), 'adr20_median_by_year_pts': {int(k): round(float(v), 1) for k, v in year_adr.items()},
           'rt_cost_points': {k: {s: round(v, 2) for s, v in c.items()} for k, c in cost.items()},
           'cost_vs_width': cost_table, 'cusum_events': ev_table}
    p = os.path.join(ROOT, 'reports', f'stat_model_no_outcome_checks_{root}.json')
    json.dump(out, open(p, 'w'), indent=1)
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', action='append', required=True)
    for r in ap.parse_args().root:
        o = run(r)
        print(r, 'ADR20 today', o['adr20_today_pts'], 'pts; RT cost', o['rt_cost_points'])
        for c in o['cost_vs_width']:
            print(f"  width {c['width_adr']} ADR = {c['width_pts_today']} pts: cost/R REALISTIC rth {c['REALISTIC_rth_cost_R_today']} gbx {c['REALISTIC_globex_cost_R_today']}"
                  f" | STRESS rth {c['STRESS_rth_cost_R_today']} gbx {c['STRESS_globex_cost_R_today']}")
        for e in o['cusum_events']:
            ys = e['by_year']
            print(f"  h {e['h_adr']}: events/session RTH by year", {y: v['rth_per_session'] for y, v in ys.items()}, ' Globex', {y: v['globex_per_session'] for y, v in ys.items()})
