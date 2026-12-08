"""One context tagger for every live setup's paper log (the user 2026-12-08: 'we're tagging all of our setups as we go, so even if there's a pattern ... we can glean it later').
Break and run's paper advisor tags its own trades (break_run_advisor_forward.py); this adds the SAME readings to strong open (open_half_hour_forward, NQ) and the retest add-on
(break_retest_long_forward). Readings only, all known before the entry; NO outcome column is read here (strong open is a blind stream: counts only).
  run_up_30m   range of the 30 minutes before the reading bar / ADR20 (break_run_context_table's pre30 definition), and its third in the break book's cuts (look 1075)
  day_move, swing_ratio, day_type, with_day   break_run_move_position.readings (look 1076), with that look's buckets
  clock        ET minute of the reading bar's close; weekday
  vix_prior, vix1d_vix_prior, vxn_vix_prior   the latest close BEFORE the trade date (iv_daily_history; the map's causal definition)
Writes scratch/edge_plan/context_tags/{strong_open,retest}.parquet (rebuilt whole on each `log`). Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/context_tags.py log|show"""
import datetime
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import break_run_forward as BRF  # noqa: E402
import break_run_move_position as BMP  # noqa: E402
ROOT = BRF.ROOT; OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'context_tags'); MIN = 60_000_000_000
RUNUP_CUTS = json.load(open(os.path.join(ROOT, 'scratch', 'edge_plan', 'break_run_context_table', 'result.json')))['market_entry']['run_up']['cuts']
MP_CUTS = json.load(open(os.path.join(BMP.OUT, 'result.json')))['cuts']


def bucket(v, cuts, names):
    return 'na' if v is None or not np.isfinite(v) else names[int(np.searchsorted(cuts, v, side='left'))]


def vix_prior():
    import psycopg2
    env = {}
    for line in open(os.path.join(ROOT, '.env')):
        if '=' in line and not line.lstrip().startswith('#'):
            k, v = line.strip().split('=', 1); env[k] = v.strip().strip('"').strip("'")
    conn = psycopg2.connect(host=env.get('DB_HOST', 'localhost'), port=env.get('DB_PORT', 5432), user=env['DB_USER'], password=env['DB_PASSWORD'], dbname=env['DB_NAME'])
    V = pd.read_sql("SELECT trade_date, symbol, close::float AS close FROM iv_daily_history WHERE symbol IN ('VIX','VIX1D','VXN') AND trade_date >= '2026-06-15'", conn)
    S = pd.read_sql("SELECT root, trade_date, decision_ns, side, entry_price FROM open_half_hour_forward WHERE root = 'NQ' ORDER BY trade_date", conn)   # no outcome columns
    conn.close(); P = V.pivot(index='trade_date', columns='symbol', values='close').sort_index(); P.index = pd.to_datetime(P.index); return P, S


def tag(B, Z, P):
    """Z: ns (the last bar closed before the entry), trade_date, side, entry. Returns one row of readings per Z row."""
    A = BMP.adr20_table(B); R = BMP.readings(B, Z[['ns', 'trade_date', 'side', 'entry']], A); ns, h, l, clk = (B[x].to_numpy() for x in ('ns', 'high', 'low', 'clock')); out = []
    for k, z in enumerate(Z.itertuples(index=False)):
        a, b = np.searchsorted(ns, z.ns - 30 * MIN), np.searchsorted(ns, z.ns); adr = A.get(pd.Timestamp(z.trade_date), np.nan)
        ru = float((h[a:b].max() - l[a:b].min()) / adr) if b > a and np.isfinite(adr) else np.nan
        prev = P[P.index < pd.Timestamp(z.trade_date)]; last = prev.iloc[-1] if len(prev) else None
        g = lambda s: float(last[s]) if last is not None and s in last and np.isfinite(last[s]) else np.nan   # noqa: E731
        r = R.iloc[k]; kb = int(np.searchsorted(ns, z.ns))
        out.append(dict(run_up_30m=ru, ctx_run_up=bucket(ru, RUNUP_CUTS, ('quiet', 'middle', 'big')), day_move=float(r.day_move), ctx_day_move=bucket(float(r.day_move), [.25, .5, .75], ('0-25%', '25-50%', '50-75%', '75%+')),
                        swing_ratio=float(r.swing_ratio), ctx_swing=bucket(float(r.swing_ratio), MP_CUTS['swing_ratio'], ('1st quarter', '2nd', '3rd', '4th')),
                        day_type=float(r.day_type), ctx_day_type=bucket(float(r.day_type), MP_CUTS['day_type'], ('quiet', 'normal', 'wild')), with_day=float(r.with_day),
                        clock=int(clk[kb]) if kb < len(clk) else -1, weekday=pd.Timestamp(z.trade_date).dayofweek, vix_prior=g('VIX'),
                        vix1d_vix_prior=g('VIX1D') / g('VIX') if np.isfinite(g('VIX1D')) and g('VIX') > 0 else np.nan, vxn_vix_prior=g('VXN') / g('VIX') if np.isfinite(g('VXN')) and g('VIX') > 0 else np.nan))
    return pd.DataFrame(out)


def log():
    os.makedirs(OUT, exist_ok=True); P, S = vix_prior()
    B = BRF.OHF.load_window(BRF.SYM, BRF.HIST_FROM, pd.Timestamp(datetime.date.today())); assert B is not None
    R = pd.read_parquet(os.path.join(ROOT, 'scratch', 'edge_plan', 'break_retest_long_forward', 'log.parquet'))
    if len(R):
        Z = pd.DataFrame(dict(ns=R.ns.to_numpy(np.int64), trade_date=pd.to_datetime(R.trade_date), side=1, entry=R.H.to_numpy(float)))
        T = pd.concat([R[['trade_date', 'cell', 'ns', 'fill']].reset_index(drop=True), tag(B, Z, P)], axis=1); T.to_parquet(os.path.join(OUT, 'retest.parquet'))
    else:
        T = pd.DataFrame()
    if len(S):
        Z = pd.DataFrame(dict(ns=S.decision_ns.to_numpy(np.int64), trade_date=pd.to_datetime(S.trade_date), side=S.side.to_numpy(int), entry=S.entry_price.to_numpy(float)))
        U = pd.concat([S[['trade_date', 'side']].reset_index(drop=True), tag(B, Z, P)], axis=1); U.to_parquet(os.path.join(OUT, 'strong_open.parquet'))
    else:
        U = pd.DataFrame()
    print(json.dumps(dict(bars_through=str(pd.Timestamp(B.trade_date.max()).date()), retest_rows=len(T), strong_open_rows=len(U))))


def show():
    for nm in ('strong_open', 'retest'):
        p = os.path.join(OUT, f'{nm}.parquet')
        if os.path.exists(p):
            print('==', nm); print(pd.read_parquet(p).drop(columns=['ns'], errors='ignore').to_string(index=False, max_colwidth=12))


if __name__ == '__main__':
    {'log': log, 'show': show}.get(sys.argv[1] if len(sys.argv) > 1 else '', lambda: sys.exit(__doc__))()
