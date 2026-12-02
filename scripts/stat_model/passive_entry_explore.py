"""J168: Passive limit-entry explore on spent NQ v3 walk-forward fires (2019-12..2026-11).
Reuses labels_v2 / halt_calendar / fire_sim / fills machinery (hr-022) and next_tests.common
day-block bootstrap (block=5).
"""
import argparse
import json
import os
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(HERE, 'next_tests'))
sys.path.insert(0, os.path.join(ROOT, 'scripts', 'msm'))
sys.path.insert(0, HERE)

import common as NC  # noqa: E402
import fire_sim as FS  # noqa: E402
import fills  # noqa: E402
import halt_calendar as HC  # noqa: E402
import labels as LB  # noqa: E402
import store  # noqa: E402

SM = os.path.join(ROOT, 'scratch', 'stat_model')
store.TICKS = os.path.join(SM, 'ticks')

FREEZE = pd.Timestamp('2026-11-30')
W_ADR = 0.40
H_MIN = 120
POINT_USD_NQ = 2.0
TICK = fills.TICK  # 0.25
REALISTIC_BAND = fills.REALISTIC
GROSS_REALISTIC = fills.Band('REALISTIC_GROSS', REALISTIC_BAND.delay_s, 0, 0, REALISTIC_BAND.through_ticks)

LIMIT_KS = (0, 1, 2)
TIMEOUTS_S = (60, 180, 300)


def load_inputs():
    """Load v3 NQ fires, events metadata, and 250-session median ADR20."""
    T = pd.read_parquet(os.path.join(SM, 'v3', 'v3_trades_NQ_describe_full.parquet'))
    ev = pd.read_parquet(os.path.join(SM, 'events_NQ.parquet'))
    ev['eid'] = np.arange(len(ev), dtype=np.int64)
    adr_series = ev[ev.trade_date <= FREEZE].groupby('trade_date').adr20.first()
    adr_c = float(adr_series.iloc[-250:].median())

    df = T.merge(
        ev[['eid', 'adr20', 'session', 'close']],
        on='eid',
        how='left',
        validate='one_to_one',
    )
    df['d'] = pd.to_datetime(df['trade_date']).dt.strftime('%Y-%m-%d')
    et = pd.to_datetime(df['decision_ts'], utc=True).dt.tz_convert('America/New_York')
    df['et_hour'] = et.dt.hour.to_numpy()
    df['hour_block'] = np.where(np.isin(df['et_hour'], [8, 9, 10, 11]), '08-11', 'rest')
    return df, adr_c


def net_r(gross_pts, outcome, adr20, adr_c, entry_slip=True):
    """v3 net R under REALISTIC costs (1 tick exit slip unless TARGET_HIT, 1 tick entry slip if market, $2 RT comm)."""
    width = W_ADR * adr20
    se = REALISTIC_BAND.slip(True) if entry_slip else 0.0
    sx = 0.0 if outcome == 'TARGET_HIT' else REALISTIC_BAND.slip(True)
    comm = fills.COMMISSION_RT / POINT_USD_NQ
    cost = se + sx + comm
    return float(gross_pts) / float(width) - float(cost) / float(W_ADR * adr_c)


def _sim_limit_one(sec, px, open_us, t_dec, t_close, side, dist, adr20, adr_c, p_dec, k_ticks, timeout_s, delay_s=15.0):
    """Simulate passive limit L{k} with timeout_s and its L{k}_chase variant."""
    lim_px = p_dec - side * k_ticks * TICK
    t_ent = t_dec + delay_s
    t_lim_end = min(t_close - 1.0, t_ent + timeout_s)
    if t_ent >= t_close - 1.0:
        return dict(filled=False, R=0.0, outcome='MISSED', chase_filled=False, chase_R=0.0, chase_outcome='MISSED')

    ie = int(np.searchsorted(sec, t_ent, side='left'))
    ito = int(np.searchsorted(sec, t_lim_end, side='left'))
    w_ent = px[ie:ito]
    if side > 0:
        hits = np.flatnonzero(w_ent <= lim_px - TICK)
    else:
        hits = np.flatnonzero(w_ent >= lim_px + TICK)

    if len(hits) > 0:
        i_fill = ie + int(hits[0])
        t_fill = float(sec[i_fill])
        t_end = min(t_close - 1.0, t_fill + 60.0 * H_MIN)
        iend = int(np.searchsorted(sec, t_end, side='left'))
        out = FS._bracket_exit(
            sec, px, i_fill, iend, lim_px, 'LIMIT', 0.0, TICK,
            side, lim_px - side * dist, lim_px + side * dist,
        )
        g_pts = side * (out['exit'] - out['entry'])
        r_val = net_r(g_pts, out['outcome'], adr20, adr_c, entry_slip=False)
        return dict(
            filled=True,
            R=r_val,
            outcome=out['outcome'],
            entry=lim_px,
            exit=float(out['exit']),
            t_fill_us=open_us + round(t_fill * 1e6),
            t_exit_us=open_us + round(out['t_exit'] * 1e6),
            p_through=float(px[i_fill]),
            lim_px=lim_px,
            chase_filled=True,
            chase_R=r_val,
            chase_outcome=out['outcome'],
        )

    # Not filled by timeout -> chase at market at t_ent + timeout_s if before halt
    t_to = t_ent + timeout_s
    chase_filled = False
    chase_R = 0.0
    chase_outcome = 'MISSED'
    if t_to < t_close - 1.0:
        ic = int(np.searchsorted(sec, t_to, side='left'))
        if ic < len(sec) and sec[ic] < t_close - 1.0 and (sec[ic] - t_to) <= LB.MAX_ENTRY_GAP_S:
            ref = float(px[ic])
            t_end = min(t_close - 1.0, float(sec[ic]) + 60.0 * H_MIN)
            iend = int(np.searchsorted(sec, t_end, side='left'))
            out_c = FS._bracket_exit(
                sec, px, ic, iend, ref, 'CHASE_MKT', 0.0, TICK,
                side, ref - side * dist, ref + side * dist,
            )
            g_c = side * (out_c['exit'] - out_c['entry'])
            chase_filled = True
            chase_R = net_r(g_c, out_c['outcome'], adr20, adr_c, entry_slip=True)
            chase_outcome = out_c['outcome']

    return dict(
        filled=False,
        R=0.0,
        outcome='MISSED',
        entry=np.nan,
        exit=np.nan,
        t_fill_us=np.nan,
        t_exit_us=np.nan,
        p_through=np.nan,
        lim_px=lim_px,
        chase_filled=chase_filled,
        chase_R=chase_R,
        chase_outcome=chase_outcome,
    )


def process_session(args):
    d, grp, adr_c, parity_only, delay_s = args
    s = store.load_session(d, 'NQ')
    if s is None or len(s) == 0:
        return []
    sec = s.sec.to_numpy(float)
    px = s.price.to_numpy(float)
    open_us = store.session_open_utc_us(d)
    caps = HC.halt_caps_s(d, open_us, sec)

    rows = []
    for r in grp.itertuples():
        t_dec = (r.decision_ts.value // 1000 - open_us) / 1e6
        dist = round(W_ADR * r.adr20 / TICK) * TICK
        t_close = HC.first_cap_after(caps, t_dec)
        if t_close is None or t_dec >= t_close:
            continue

        # M reference (exact labels_v2 + train_v3 REALISTIC parity)
        t_ent_m = t_dec + REALISTIC_BAND.delay_s
        ie_m = int(np.searchsorted(sec, t_ent_m, side='left'))
        if ie_m >= len(sec) or sec[ie_m] - t_ent_m > LB.MAX_ENTRY_GAP_S:
            continue
        t_end_m = min(t_close - 1.0, t_dec + 60.0 * H_MIN)
        out_m = FS.simulate_fire_anchored(sec, px, t_dec, t_end_m, int(r.side), dist, dist, GROSS_REALISTIC, rth=True)
        if not out_m['filled']:
            continue
        r_m = net_r(r.side * (out_m['exit'] - out_m['entry']), out_m['outcome'], r.adr20, adr_c, entry_slip=True)

        row = {
            'eid': int(r.eid),
            'side': int(r.side),
            'd': d,
            'session': r.session,
            'et_hour': int(r.et_hour),
            'hour_block': r.hour_block,
            'decision_ts': r.decision_ts,
            'R_M_stored': float(r.R_REALISTIC),
            'R_M_sim': r_m,
            'M_outcome': out_m['outcome'],
        }
        if parity_only:
            rows.append(row)
            continue

        i_dec = int(np.searchsorted(sec, t_dec, side='right')) - 1
        p_dec = float(px[i_dec]) if i_dec >= 0 else float(r.close)
        row['p_dec'] = p_dec

        for k in LIMIT_KS:
            for to in TIMEOUTS_S:
                res = _sim_limit_one(
                    sec, px, open_us, t_dec, t_close, int(r.side), dist,
                    r.adr20, adr_c, p_dec, k, to, delay_s=delay_s,
                )
                pfx = f'L{k}_{to}'
                row[f'{pfx}_filled'] = res['filled']
                row[f'{pfx}_R'] = res['R']
                row[f'{pfx}_outcome'] = res['outcome']
                row[f'{pfx}_lim_px'] = res['lim_px']
                row[f'{pfx}_entry'] = res['entry']
                row[f'{pfx}_exit'] = res['exit']
                row[f'{pfx}_t_fill_us'] = res['t_fill_us']
                row[f'{pfx}_t_exit_us'] = res['t_exit_us']
                row[f'{pfx}_p_through'] = res['p_through']
                row[f'{pfx}_chase_filled'] = res['chase_filled']
                row[f'{pfx}_chase_R'] = res['chase_R']
                row[f'{pfx}_chase_outcome'] = res['chase_outcome']
        rows.append(row)
    return rows


def run_sim(df, adr_c, workers=4, parity_only=False, delay_s=15.0):
    jobs = [(d, g, adr_c, parity_only, delay_s) for d, g in df.groupby('d', sort=True)]
    out = []
    with Pool(workers) as pool:
        for res in pool.imap_unordered(process_session, jobs, chunksize=8):
            out.extend(res)
    return pd.DataFrame(out).sort_values('decision_ts').reset_index(drop=True)


def summarize_arm(res_df, arm_col, days):
    """Compute fill rate, per-candidate R, per-fill R, adverse selection, R saved per fill, and p vs M."""
    filled = res_df[f'{arm_col}_filled'].to_numpy(bool)
    r_arm = res_df[f'{arm_col}_R'].to_numpy(float)
    r_m = res_df['R_M_stored'].to_numpy(float)
    n_cand = len(res_df)
    n_fill = int(filled.sum())
    n_miss = n_cand - n_fill
    fill_rate = n_fill / n_cand if n_cand else np.nan

    cand_ci = NC.mean_ci(r_arm, days)
    fill_ci = NC.mean_ci(r_arm[filled], days[filled]) if n_fill > 0 else {'mean': np.nan, 'lo95': np.nan, 'hi95': np.nan}
    m_fill_ci = NC.mean_ci(r_m[filled], days[filled]) if n_fill > 0 else {'mean': np.nan}
    m_miss_ci = NC.mean_ci(r_m[~filled], days[~filled]) if n_miss > 0 else {'mean': np.nan}

    adv_sel = float(m_fill_ci['mean'] - m_miss_ci['mean']) if (n_fill > 0 and n_miss > 0) else np.nan
    r_saved = float(np.mean(r_arm[filled] - r_m[filled])) if n_fill > 0 else np.nan
    diff_m = NC.diff_ci((r_arm, days), (r_m, days))

    return {
        'n_cand': n_cand,
        'n_fill': n_fill,
        'fill_rate': fill_rate,
        'cand_R': cand_ci['mean'],
        'cand_lo95': cand_ci['lo95'],
        'cand_hi95': cand_ci['hi95'],
        'fill_R': fill_ci['mean'],
        'M_on_fill': m_fill_ci['mean'],
        'M_on_miss': m_miss_ci['mean'],
        'adv_sel': adv_sel,
        'R_saved_per_fill': r_saved,
        'diff_vs_M': diff_m['diff'],
        'p_gt_M': diff_m['p'],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--parity-only', action='store_true')
    ap.add_argument('--delay-s', type=float, default=15.0)
    ap.add_argument('--out-json', default=os.path.join(SM, 'v3', 'j168_passive_entry_explore.json'))
    args = ap.parse_args()

    df, adr_c = load_inputs()
    print(f'Loaded {len(df)} v3 NQ fires across {df.d.nunique()} sessions (adr_c={adr_c:.2f})', flush=True)

    # (a) 200-fire parity sample
    rng = np.random.default_rng(42)
    sample_idx = rng.choice(len(df), size=min(200, len(df)), replace=False)
    sample_df = df.iloc[sample_idx].copy()
    p_res = run_sim(sample_df, adr_c, workers=args.workers, parity_only=True, delay_s=args.delay_s)
    max_abs_diff = float(np.max(np.abs(p_res['R_M_sim'] - p_res['R_M_stored'])))
    print(f'VERIFY(a) M parity on {len(p_res)}-fire sample: max_abs_diff = {max_abs_diff:.3e}', flush=True)
    assert max_abs_diff < 1e-9, f'Parity check failed: {max_abs_diff}'
    if args.parity_only:
        return

    # Full run
    res = run_sim(df, adr_c, workers=args.workers, parity_only=False, delay_s=args.delay_s)
    full_parity = float(np.max(np.abs(res['R_M_sim'] - res['R_M_stored'])))
    print(f'Full-run M parity ({len(res)} fires): max_abs_diff = {full_parity:.3e}', flush=True)

    days_all = res['d'].to_numpy()
    m_ci = NC.mean_ci(res['R_M_stored'].to_numpy(), days_all)
    print(f'M reference: N={len(res)}, mean_R={m_ci["mean"]:.5f} [{m_ci["lo95"]:.5f}, {m_ci["hi95"]:.5f}]', flush=True)

    # (b) Full-run table
    arms = []
    for k in LIMIT_KS:
        for to in TIMEOUTS_S:
            arms.append((f'L{k}', to, f'L{k}_{to}'))
    for k in LIMIT_KS:
        for to in TIMEOUTS_S:
            arms.append((f'L{k}_chase', to, f'L{k}_{to}_chase'))

    summary_rows = []
    for arm_name, to, col in arms:
        s_all = summarize_arm(res, col, days_all)
        s_all['arm'] = arm_name
        s_all['timeout_s'] = to
        s_all['slice'] = 'ALL'
        summary_rows.append(s_all)

        for slice_col, vals in (('session', ('RTH', 'GLOBEX')), ('hour_block', ('08-11', 'rest'))):
            for v in vals:
                sub = res[res[slice_col] == v]
                s_sub = summarize_arm(sub, col, sub['d'].to_numpy())
                s_sub['arm'] = arm_name
                s_sub['timeout_s'] = to
                s_sub['slice'] = f'{slice_col}={v}'
                summary_rows.append(s_sub)

    sum_df = pd.DataFrame(summary_rows)
    print('\nVERIFY(b) FULL-RUN TABLE (ALL):')
    all_tbl = sum_df[sum_df['slice'] == 'ALL'][
        ['arm', 'timeout_s', 'fill_rate', 'cand_R', 'fill_R', 'adv_sel', 'R_saved_per_fill', 'diff_vs_M', 'p_gt_M']
    ]
    print(all_tbl.to_string(index=False, float_format=lambda x: f'{x:.5f}'))

    # (c) 5 hand-checked fires (e.g., L1_180)
    print('\nVERIFY(c) 5 HAND-CHECKED FIRES (arm=L1, timeout=180s):')
    filled_l1 = res[res['L1_180_filled']].copy()
    picks = []
    for outc in ('TARGET_HIT', 'STOP_HIT', 'TIME_EXPIRED'):
        sub = filled_l1[filled_l1['L1_180_outcome'] == outc]
        if len(sub):
            picks.append(sub.iloc[0])
    # Add 2 more filled fires from different years/sessions if available
    for idx in (len(filled_l1) // 3, (2 * len(filled_l1)) // 3):
        if len(picks) < 5 and len(filled_l1) > idx:
            picks.append(filled_l1.iloc[idx])
    hand_rows = []
    for r in picks[:5]:
        t_fill_str = pd.to_datetime(int(r['L1_180_t_fill_us']), unit='us', utc=True).tz_convert('America/New_York').strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
        t_exit_str = pd.to_datetime(int(r['L1_180_t_exit_us']), unit='us', utc=True).tz_convert('America/New_York').strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
        dec_str = pd.to_datetime(r['decision_ts'], utc=True).tz_convert('America/New_York').strftime('%Y-%m-%d %H:%M:%S')
        hand_rows.append({
            'eid': int(r['eid']),
            'side': int(r['side']),
            'decision_ts_ET': dec_str,
            'p_dec': float(r['p_dec']),
            'lim_px': float(r['L1_180_lim_px']),
            'first_through_print_ET': t_fill_str,
            'p_through': float(r['L1_180_p_through']),
            'fill_px': float(r['L1_180_entry']),
            'exit_ts_ET': t_exit_str,
            'exit_px': float(r['L1_180_exit']),
            'outcome': r['L1_180_outcome'],
            'R_L1_180': float(r['L1_180_R']),
            'R_M': float(r['R_M_stored']),
        })
    hand_df = pd.DataFrame(hand_rows)
    print(hand_df.to_string(index=False))

    payload = {
        'parity_200_max_abs_diff': max_abs_diff,
        'parity_full_max_abs_diff': full_parity,
        'n_fires': int(len(res)),
        'delay_s': args.delay_s,
        'm_reference': m_ci,
        'slices': {
            'session=RTH': NC.mean_ci(res.loc[res['session'] == 'RTH', 'R_M_stored'].to_numpy(), res.loc[res['session'] == 'RTH', 'd'].to_numpy()),
            'session=GLOBEX': NC.mean_ci(res.loc[res['session'] == 'GLOBEX', 'R_M_stored'].to_numpy(), res.loc[res['session'] == 'GLOBEX', 'd'].to_numpy()),
            'hour_block=08-11': NC.mean_ci(res.loc[res['hour_block'] == '08-11', 'R_M_stored'].to_numpy(), res.loc[res['hour_block'] == '08-11', 'd'].to_numpy()),
            'hour_block=rest': NC.mean_ci(res.loc[res['hour_block'] == 'rest', 'R_M_stored'].to_numpy(), res.loc[res['hour_block'] == 'rest', 'd'].to_numpy()),
        },
        'results': summary_rows,
        'hand_checked': hand_rows,
    }
    os.makedirs(os.path.dirname(args.out_json), exist_ok=True)
    with open(args.out_json, 'w') as f:
        json.dump(payload, f, indent=2, default=float)
    print(f'\nSaved results to {args.out_json}', flush=True)


if __name__ == '__main__':
    main()
