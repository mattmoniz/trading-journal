"""Tick-level first-passage setup simulator for MSM Head 3 (reuses store.py + fills.py).
Simulates both REALISTIC (15s delay, 1-tick slip, 1-tick through) and STRESS (90s, 3-tick slip, 2-tick through)
on each fire's own entry zone, stop_level, t1_level, and min(expires_at, 16:00 ET).
Unfilled resting-limit fires yield $0.0 in both Take and Skip arms.

Usage:
  scripts/msm/guard.sh 1500 scratch/.venv/bin/python -W ignore scripts/msm/labels_head3.py
"""
import os
import sys
import json
import argparse
import subprocess
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import store
from fills import TICK, REALISTIC, STRESS, dollars

ROOT = store.ROOT
OUT = os.path.join(ROOT, 'scratch', 'msm', 'head3')


def _unfilled():
    return dict(
        filled=False, fill_mode='UNFILLED', outcome='UNFILLED',
        entry=np.nan, exit=np.nan, dollars=0.0,
        t_entry=np.nan, t_exit=np.nan, mae_pts=0.0, mfe_pts=0.0,
    )


def simulate_setup(sec, px, t_dec, t_exp_raw, side, entry_lo, entry_hi, stop_lvl, t1_lvl, band, rth=True):
    """Simulate a single setup fire on session tick arrays (sec, px)."""
    t_end = min(float(t_exp_raw), float(store.RTH_CLOSE_S))
    t_ent = float(t_dec) + band.delay_s
    if t_ent >= t_end:
        return _unfilled()

    ie = int(np.searchsorted(sec, t_ent, side='left'))
    if ie >= len(sec) or sec[ie] >= t_end:
        return _unfilled()

    iend = int(np.searchsorted(sec, t_end, side='left'))
    p0 = float(px[ie])
    slip = band.slip(rth)
    thr = band.through_ticks * TICK

    if entry_lo <= p0 <= entry_hi:
        i_fill = ie
        entry = p0 + side * slip
        fill_mode = 'IMMEDIATE'
    elif (side > 0 and p0 < entry_lo) or (side < 0 and p0 > entry_hi):
        i_fill = ie
        entry = p0 + side * slip
        fill_mode = 'IMMEDIATE_IMPROVED'
    else:
        w_ent = px[ie:iend]
        if side > 0:
            hits = np.flatnonzero(w_ent <= entry_hi - thr)
            lim_px = float(entry_hi)
        else:
            hits = np.flatnonzero(w_ent >= entry_lo + thr)
            lim_px = float(entry_lo)
        if len(hits) == 0:
            return _unfilled()
        i_fill = ie + int(hits[0])
        entry = lim_px
        fill_mode = 'LIMIT'

    w = px[i_fill + 1:iend]
    if side > 0:
        s_hit = np.flatnonzero(w <= stop_lvl)
        t_hit = np.flatnonzero(w >= t1_lvl + thr)
    else:
        s_hit = np.flatnonzero(w >= stop_lvl)
        t_hit = np.flatnonzero(w <= t1_lvl - thr)

    fs = int(s_hit[0]) if len(s_hit) else None
    ft = int(t_hit[0]) if len(t_hit) else None

    if fs is not None and (ft is None or fs <= ft):
        j = i_fill + 1 + fs
        exit_px = float(px[j]) - side * slip
        outcome = 'STOP_HIT'
    elif ft is not None:
        j = i_fill + 1 + ft
        exit_px = float(t1_lvl)
        outcome = 'TARGET_HIT'
    else:
        j = min(iend, len(px) - 1)
        exit_px = float(px[j]) - side * slip
        outcome = 'TIME_EXPIRED'

    dol = float(dollars(side, entry, exit_px))
    path = px[i_fill:j + 1]
    fav = side * (path - entry)
    mfe_pts = max(0.0, float(fav.max()))
    mae_pts = max(0.0, float(-fav.min()))

    return dict(
        filled=True, fill_mode=fill_mode, outcome=outcome,
        entry=float(entry), exit=float(exit_px), dollars=dol,
        t_entry=float(sec[i_fill]), t_exit=float(sec[j]),
        mae_pts=mae_pts, mfe_pts=mfe_pts,
    )


def _session_sec(ts_str, open18):
    return float((pd.Timestamp(ts_str) - open18).total_seconds())


def log_dev_look(data_window):
    payload = {
        'family': 'msm_head3_dev_labels_20261118',
        'dataWindow': data_window,
        'kind': 'EXPLORE',
        'tests': 0,
        'label': 'Head 3 DEV tick labels (no statistic computed)',
        'script': 'scripts/msm/labels_head3.py',
    }
    r = subprocess.run(
        ['node', os.path.join(HERE, 'log_look.mjs'), json.dumps(payload)],
        capture_output=True, text=True, cwd=ROOT,
    )
    if r.returncode != 0:
        raise RuntimeError(f'log_look failed: {r.stderr or r.stdout}')
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def parity_check(df_labels, df_setups):
    """Verify tick REALISTIC resolution agreement and actual_pnl correlation vs active_setups (MUST 4 parity).
    Does NOT print any mean P&L or win rate."""
    sys.path.insert(0, os.path.join(ROOT, 'scripts'))
    from ml_meta_labeling.db import get_connection
    ids = df_labels['id'].astype(int).tolist()
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, resolution, actual_pnl::float FROM active_setups WHERE id = ANY(%s)",
        (ids,),
    )
    db_rows = cur.fetchall()
    conn.close()

    db_df = pd.DataFrame(db_rows, columns=['id', 'db_resolution', 'db_actual_pnl'])
    m = df_labels.merge(df_setups[['id', 'bet_class', 'bet_class_coarse']], on='id', how='left')
    m = m.merge(db_df, on='id', how='left')

    print('\n=== MUST 4 PARITY CHECK (REALISTIC tick sim vs active_setups) ===')
    print(f"{'bet_class':<24} {'n':>6} {'fill_rate':>10} {'res_n':>6} {'agree_rate':>11} {'pnl_corr':>9}")
    for bc, g in m.groupby('bet_class'):
        fill_rate = g['filled_R'].mean()
        comp = g[g['filled_R'] & g['db_resolution'].isin(['TARGET_HIT', 'STOP_HIT', 'TIME_EXPIRED'])]
        agree = (comp['outcome_R'] == comp['db_resolution']).mean() if len(comp) else np.nan
        corr_df = comp[comp['db_actual_pnl'].notna()]
        corr = corr_df['dollars_R'].corr(corr_df['db_actual_pnl']) if len(corr_df) > 2 else np.nan
        print(f"{bc:<24} {len(g):>6} {fill_rate:>10.3f} {len(comp):>6} {agree:>11.3f} {corr:>9.3f}")

    comp_all = m[m['filled_R'] & m['db_resolution'].isin(['TARGET_HIT', 'STOP_HIT', 'TIME_EXPIRED'])]
    agree_all = (comp_all['outcome_R'] == comp_all['db_resolution']).mean() if len(comp_all) else np.nan
    corr_all_df = comp_all[comp_all['db_actual_pnl'].notna()]
    corr_all = corr_all_df['dollars_R'].corr(corr_all_df['db_actual_pnl']) if len(corr_all_df) > 2 else np.nan
    print(f"{'ALL':<24} {len(m):>6} {m['filled_R'].mean():>10.3f} {len(comp_all):>6} {agree_all:>11.3f} {corr_all:>9.3f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--setups', default=os.path.join(OUT, 'setups_rth.parquet'))
    ap.add_argument('--out', default=os.path.join(OUT, 'labels_head3_rth.parquet'))
    ap.add_argument('--no-parity', action='store_true')
    args = ap.parse_args()

    setups = pd.read_parquet(args.setups)
    d_min, d_max = str(setups['date'].min()), str(setups['date'].max())
    if d_max >= '2026-11-18':
        raise RuntimeError(f'Refusing to run DEV labeler on prospective dates >= 2026-11-18 (max={d_max})')

    look_id = log_dev_look(f'{d_min}..{d_max}')
    print(f'Logged look id={look_id} for {d_min}..{d_max}')

    rows = []
    missing_days = []
    for d, g in setups.groupby('date', sort=True):
        s = store.load_session(d, 'NQ')
        if s is None or len(s) == 0:
            missing_days.append(d)
            continue
        sec = s['sec'].values
        px = s['price'].values
        open18 = pd.Timestamp(d) - pd.Timedelta(hours=6)

        for r in g.itertuples():
            t_dec = _session_sec(r.fired_at, open18)
            t_exp = _session_sec(r.expires_at, open18)
            side = 1 if int(r.is_long) == 1 else -1
            rec = dict(id=int(r.id), date=d, t_dec=t_dec, t_exp_capped=min(t_exp, float(store.RTH_CLOSE_S)))
            for band, tag in ((REALISTIC, 'R'), (STRESS, 'S')):
                res = simulate_setup(
                    sec, px, t_dec, t_exp, side,
                    float(r.entry_zone_low), float(r.entry_zone_high),
                    float(r.stop_level), float(r.t1_level),
                    band, rth=True,
                )
                rec[f'filled_{tag}'] = bool(res['filled'])
                rec[f'fill_mode_{tag}'] = res['fill_mode']
                rec[f'outcome_{tag}'] = res['outcome']
                rec[f'dollars_{tag}'] = float(res['dollars'])
                rec[f'mae_pts_{tag}'] = float(res['mae_pts'])
                rec[f'mfe_pts_{tag}'] = float(res['mfe_pts'])
            rows.append(rec)

    df_out = pd.DataFrame(rows)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    store.atomic_write(args.out, lambda t: df_out.to_parquet(t, index=False))
    print(f'Wrote {len(df_out)} label rows across {df_out.date.nunique()} dates (missing tick days: {len(missing_days)}) -> {args.out}')
    print('REALISTIC outcomes:', df_out['outcome_R'].value_counts().to_dict())
    print('STRESS outcomes:', df_out['outcome_S'].value_counts().to_dict())

    if not args.no_parity:
        parity_check(df_out, setups)


if __name__ == '__main__':
    main()
