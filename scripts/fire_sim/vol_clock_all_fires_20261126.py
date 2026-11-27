#!/usr/bin/env python3
"""B_K20_M010 (volatility-clock exit) scored on EVERY eligible fire, each fire on its own (no book / position interaction).
Sizes the fast forward check the user chose 2026-11-26. Reuses the J115 engine (hr-022). Read-only."""
import os, sys, math
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sigma_time_exit_analysis as SA  # noqa: E402  (imports the same modules J115 used)
STE, FSE, FSE_RUN, TITE, T, SD = SA.STE, SA.FSE, SA.FSE_RUN, SA.TITE, SA.T, SA.SD

def main(window_start='2026-07-09', window_end='2026-11-25', k=2.0, m=0.10):
    df = FSE_RUN.load_j110_dataset(window_start=window_start, window_end=window_end)
    if 'mae_pts_LIVE' not in df.columns:
        mae_df = pd.read_parquet(SD.resolve_data_path('scratch/fire_sim/fire_sim_outcomes.parquet'), columns=['id', 'mae_pts_LIVE'])
        df = df.merge(mae_df, on='id', how='left')
    bars_df = FSE_RUN._load_bars_from_pg(bar_start='2026-06-15', bar_end='2026-11-26 23:59:59')
    bar_idx = STE.build_vol_clock_bar_index(bars_df)
    tick_cache = FSE.TickSessionCache(); mae_cache = {}
    all_days = sorted(df['eff_session_date'].astype(str).unique().tolist())
    blind = T.compute_blind_mask(df)
    records = FSE.prepare_fire_records(df, tick_cache)
    mae_vals = pd.to_numeric(df['mae_pts_LIVE'], errors='coerce').fillna(0.0).values
    for i, rec in enumerate(records): rec['orig_mae_pts'] = float(mae_vals[i])
    pools = STE._build_causal_pools_by_day(df, all_days, tick_cache)
    denom = STE.compute_causal_vol_clock_denom_by_day(df, all_days, tick_cache, bar_idx, pools=pools)
    rows = []
    eligible = 0
    for i, rec in enumerate(records):
        if blind[i] or rec['is_demoted'] or not rec['filled'] or rec['is_exempt_tell']:
            continue
        eligible += 1
        d_rec = denom.get((rec['unit_dir'], rec['eff_d']))
        d_pts = d_rec['d_pts'] if d_rec else None
        if d_pts is None:
            continue
        cr = STE.find_vol_clock_crossings(rec, d_pts, bar_idx, k_values=(k,))
        st = cr.get(k) if isinstance(cr, dict) else None
        if not st or not math.isfinite(st.get('r_mfe', float('nan'))) or st['r_mfe'] >= m:
            continue
        ex_bar = FSE.next_bar_open_ns(st['t_ns'])
        new_y, new_et, new_bk, _, new_mae, mod = TITE.resim_exit_with_mae(tick_cache, mae_cache, rec, ex_bar)
        if not mod: continue
        rows.append({'eff_d': rec['eff_d'], 'sess': ('GLX' if str(rec['unit_dir']).endswith('|GLX') else 'RTH'), 'unit': rec['unit_dir'], 'orig': float(rec['orig_y']), 'new': float(new_y)})
    r = pd.DataFrame(rows)
    sessions = len(all_days)
    print(f'eligible fires {eligible} over {sessions} sessions; exits {len(r)} = {len(r)/sessions:.2f} per session')
    if len(r):
        r['delta'] = r['new'] - r['orig']
        mid = all_days[len(all_days)//2]
        g = r.groupby('eff_d').delta.sum()
        rng = np.random.default_rng(1); b = np.array([g.values[rng.integers(0, len(g), len(g))].sum() for _ in range(4000)])
        print(f"delta vs holding: total ${r.delta.sum():,.0f}  per exit ${r.delta.mean():.2f}  CI80 [{np.percentile(b,10):,.0f}, {np.percentile(b,90):,.0f}]  winners cut {(r.orig>0).sum()} / losers saved {(r.orig<=0).sum()}")
        print(f"halves: H1 ${r[r.eff_d<mid].delta.sum():,.0f} ({(r.eff_d<mid).sum()} exits) | H2 ${r[r.eff_d>=mid].delta.sum():,.0f} ({(r.eff_d>=mid).sum()} exits)")
        print('by session:', r.groupby('sess').delta.agg(['count','sum']).round(0).to_dict('index'))
        top = r.groupby('unit').delta.agg(['count','sum']).sort_values('sum'); print('worst units:', top.head(3).round(0).to_dict('index')); print('best units:', top.tail(3).round(0).to_dict('index'))

if __name__ == '__main__':
    main()
