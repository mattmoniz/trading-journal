"""Tell + trade-flow call FORWARD log (docs/TRADE_FLOW_CUE_FORWARD_PREREG_20261130.md; register row 223; user 2026-11-30: "1 and 2 yes do both").
Nightly (scripts/msm/nightly.sh, after the tick store, NQ_minutes and sigma_live include the day):
  1. --build-pauses: the pause builder itself (scripts/pause_anatomy/build_events.py, look 652's code) over the last 60 sessions through the day
     -> scratch/trade_flow_cue/live_pauses.parquet (a windowed build equals the full build on every wake feature; checked 2026-11-30);
  2. the look-654 call rule at each LIVE traded tell fire of the day (amt_tell_trades, book V1, bar_rule split): scripts/trade_flow_cue/read.py
     wake_flags / recent_pause / calls_from, the same functions the explore read used (hr-022);
  3. the market's move after the fire (depth_held_low/tell_cue_read.py unit_at / moves: 60 minutes and rest of day, in U) -> table tell_flow_calls.
Reporting rule: COUNTS ONLY until the frozen reads (the outcome columns are stored, never summarised before them).
Usage: scratch/.venv/bin/python scripts/trade_flow_cue/forward_log.py --day 2026-12-01 [--build-pauses]"""
import argparse
import datetime
import importlib.util
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
spec = importlib.util.spec_from_file_location('tfc_read', os.path.join(HERE, 'read.py'))
R = importlib.util.module_from_spec(spec)
sys.modules['tfc_read'] = R
spec.loader.exec_module(R)
TC = R.TC

FORWARD_FROM = '2026-12-01'
PAUSES = os.path.join(ROOT, 'scratch', 'trade_flow_cue', 'live_pauses.parquet')
WINDOW_SESSIONS = 60


def build_pauses(day):
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'), columns=['date', 'sec'])
    days = sorted(mn[(mn.date <= day) & (mn.sec == R.RTH0)].date.unique())
    d0 = days[max(0, len(days) - WINDOW_SESSIONS)]
    cmd = [os.path.join(ROOT, 'scratch', '.venv', 'bin', 'python'), '-W', 'ignore', os.path.join(ROOT, 'scripts', 'pause_anatomy', 'build_events.py'),
           '--from', d0, '--to', day, '--sigma', 'sigma_live.parquet', '--out', PAUSES]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        sys.exit('pause build failed: ' + r.stderr[-500:])
    print(r.stdout.strip().splitlines()[0] if r.stdout else 'pauses built', flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--day', default=datetime.date.today().isoformat())
    ap.add_argument('--build-pauses', action='store_true')
    A = ap.parse_args()
    d = A.day
    if A.build_pauses:
        build_pauses(d)
    from ml_meta_labeling.db import get_connection
    conn = get_connection()
    with conn.cursor() as cur:
        cur.execute("""SELECT id, direction, entry_at, entry_price::float FROM amt_tell_trades WHERE book = 'V1' AND bar_rule = 'split' AND trade_date = %s
                       AND entry_at IS NOT NULL AND entry_price IS NOT NULL ORDER BY entry_at""", (d,))
        fires = cur.fetchall()
    if not fires:
        print(f'{d}: no live V1 split tell fires')
        return
    E = pd.read_parquet(PAUSES).sort_values(['date', 'P']).reset_index(drop=True)
    if d not in set(E.date) and E.date.max() < d:
        sys.exit(f'{d}: the pause file ends {E.date.max()}; run with --build-pauses')
    E['flag'] = R.wake_flags(E)
    E['score'] = E['score'] if 'score' in E else np.nan
    d0 = datetime.datetime.fromisoformat(d) - datetime.timedelta(days=1) + datetime.timedelta(hours=18)
    F = pd.DataFrame([dict(tell_id=int(i), date=d, dir=int(s), entry_at=t, entry=float(p), t_e=(t - d0).total_seconds()) for i, s, t, p in fires])
    F = F[(F.t_e >= R.RTH0) & (F.t_e < R.RTH1)].reset_index(drop=True)
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'), columns=['date', 'sec', 'h', 'l', 'c'])
    mn = mn[mn.date == d].sort_values('sec')
    if not len(mn):
        sys.exit(f'{d}: no NQ_minutes bars yet (the nightly minute build must run first)')
    bars = {d: (mn.sec.to_numpy(), mn.h.to_numpy(float), mn.l.to_numpy(float))}
    side, flag = E.side.to_numpy(float), E.flag.to_numpy(float)
    pidx = R.recent_pause(F, E, bars)
    struct, call = R.calls_from(pidx, side, flag)
    sg = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'sigma_live.parquet'), columns=['date', 'sec', 'sigma'])
    pre = mn[['date', 'sec', 'c']].merge(sg[sg.date == d], on=['date', 'sec'], how='left')
    U = TC.unit_at(F, {d: (pre.sec.to_numpy(), pre.c.to_numpy(float), pre.sigma.to_numpy(float))})
    rth = mn[(mn.sec >= R.RTH0) & (mn.sec < R.RTH1)]
    p60, pday = TC.moves(F, {d: (rth.sec.to_numpy(), rth.c.to_numpy(float))})
    rows = []
    for i, f in F.iterrows():
        j = int(pidx[i])
        rows.append((int(f.tell_id), d, f.entry_at, round(float(f.t_e), 3), int(f.dir), round(float(f.entry), 2), int(struct[i]),
                     None if call[i] != call[i] else int(call[i]), int(E.at[j, 'P']) if j >= 0 else None, int(E.at[j, 'side']) if j >= 0 else None,
                     float(E.at[j, 'score']) if j >= 0 and E.at[j, 'score'] == E.at[j, 'score'] else None,
                     None if j < 0 or flag[j] != flag[j] else bool(flag[j] == 1), None if U[i] != U[i] else round(float(U[i]), 3),
                     float((p60[i] - f.entry) / U[i]) if U[i] == U[i] and U[i] > 0 else None,
                     float((pday[i] - f.entry) / U[i]) if U[i] == U[i] and U[i] > 0 else None, d >= FORWARD_FROM))
    with conn.cursor() as cur:
        for r in rows:
            cur.execute("""INSERT INTO tell_flow_calls (tell_id, trade_date, entry_at, t_e_sec, tell_dir, entry_price, struct_side, call_side, pause_p_sec, pause_side,
                           pause_score, pause_woken, u, move60_u, move_day_u, forward) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                           ON CONFLICT (tell_id) DO UPDATE SET struct_side = EXCLUDED.struct_side, call_side = EXCLUDED.call_side, pause_p_sec = EXCLUDED.pause_p_sec,
                           pause_side = EXCLUDED.pause_side, pause_score = EXCLUDED.pause_score, pause_woken = EXCLUDED.pause_woken, u = EXCLUDED.u,
                           move60_u = EXCLUDED.move60_u, move_day_u = EXCLUDED.move_day_u, logged_at = NOW()""", r)
    conn.commit()
    n_call = sum(1 for r in rows if r[7] not in (None, 0))
    print(f'{d}: {len(rows)} live tell fires logged; {sum(1 for r in rows if r[6] != 0)} with a defended pause; {n_call} called '
          f'({sum(1 for r in rows if r[7] == 1)} long / {sum(1 for r in rows if r[7] == -1)} short); counts only (no outcome summary before the read)')


if __name__ == '__main__':
    main()
