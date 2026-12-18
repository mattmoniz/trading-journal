"""Reporting & confluence analysis for Market Depth Walls v2 (look 1685).
Explore days ONLY (<= 2026-10-30). Held-back Nov-Dec data is strictly excluded.
"""
import glob
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import depth_walls_v2 as V2  # noqa: E402
import flash_lines as FL  # noqa: E402
from book_signatures import EXPLORE_END  # noqa: E402


def load_explore(root):
    fs = sorted(f for f in glob.glob(os.path.join(V2.OUT, root, '*.parquet'))
                if os.path.basename(f)[:10] <= EXPLORE_END)
    df = pd.concat([pd.read_parquet(f) for f in fs], ignore_index=True)
    df['is_rth'] = df.sess != 'globex'
    df['lvl'] = np.where(df.known4 | df.round100 | df.round50, 'level', 'none')
    return df


def day_diff(A, B, col):
    """Day-clustered paired difference A - B on col; returns (mean_A, mean_B, diff, t, ahead, ndays, h1_diff, h2_diff)."""
    ga = A.groupby('date')[col].mean()
    gb = B.groupby('date')[col].mean()
    j = pd.concat([ga, gb], axis=1, keys=['a', 'b']).dropna().sort_index()
    if len(j) < 5:
        return (A[col].mean(), B[col].mean(), np.nan, np.nan, 0, len(j), np.nan, np.nan)
    dd = j.a - j.b
    se = dd.std(ddof=1) / np.sqrt(len(dd)) if len(dd) > 1 else np.nan
    t = dd.mean() / se if (se and se > 0) else np.nan
    mid = len(dd) // 2
    h1 = dd.iloc[:mid].mean() if mid > 0 else np.nan
    h2 = dd.iloc[mid:].mean() if mid > 0 else np.nan
    return (A[col].mean(), B[col].mean(), dd.mean(), t, int((dd > 0).sum()), len(j), h1, h2)


def fmt_cmp(lbl, A, B, unit):
    if len(A) < 10:
        return f'  {lbl:42s} n={len(A):5d} (too small)'
    ma, mb, dd, t, ah, nd, h1, h2 = day_diff(A, B, 'usd_br15')
    da, db, ddd, dt, dah, dnd, _, _ = day_diff(A, B, 'dir300')
    fp_a = 50.0 * (1.0 + A.fp05.mean())
    fp_b = 50.0 * (1.0 + B.fp05.mean()) if len(B) else np.nan
    return (f'  {lbl:42s} n={len(A):6d} ({A.date.nunique():2d}d) '
            f'FP05 {fp_a:4.1f}% vs {fp_b:4.1f}% | DIR300 {da:+5.2f} vs {db:+5.2f} (t{dt:+4.1f}) | '
            f'${unit} {ma:+6.2f} vs {mb:+6.2f} (diff {dd:+5.2f} t{t:+4.1f} {ah:2d}/{nd:2d}d H1{h1:+5.1f} H2{h2:+5.1f})')


def report_market(root):
    df = load_explore(root)
    unit = 'MNQ' if root == 'NQ' else 'MES'
    days = df.date.nunique()
    print('=' * 130)
    print(f'MARKET: {root}  ({days} explore days: {df.date.min()} .. {df.date.max()}, total events={len(df):,})')
    print('=' * 130)

    # 1. Wall class breakdown (proof of why side-purity & un-sawed matter)
    for styp, sname in ((1, 'SETUP A: DEFENDED WALL (HOLD/TURN)'), (2, 'SETUP B: SWEPT WALL & RECLAIM')):
        print(f'\n--- {sname} (clean un-broken prior_brk == 0 unless noted) ---')
        S0 = df[(df.setup == styp) & (df.prior_brk == 0)]
        B_all = S0[S0.wcls == 'NONE']
        for wc in ('WALL', 'FLIP', 'CHOP', 'SMALL', 'NONE'):
            sub = S0[S0.wcls == wc]
            print(fmt_cmp(f'class={wc} (all sessions)', sub, B_all, unit))
        print(fmt_cmp('class=WALL + prior_brk==1 (sawed thru)', df[(df.setup == styp) & (df.prior_brk == 1) & (df.wcls == 'WALL')],
                      df[(df.setup == styp) & (df.prior_brk == 1) & (df.wcls == 'NONE')], unit))

        # Session split (mandatory hr-002 / hr-039)
        print('  [Session split: WALL vs NONE]')
        for sess_lbl, m in (('RTH (incl close)', lambda X: X.is_rth),
                            ('RTH ex-close', lambda X: X.sess == 'rth'),
                            ('Close (15:50-16:10)', lambda X: X.sess == 'close'),
                            ('Globex', lambda X: X.sess == 'globex')):
            W_s = S0[(S0.wcls == 'WALL') & m(S0)]
            B_s = S0[(S0.wcls == 'NONE') & m(S0)]
            print(fmt_cmp(f'  {sess_lbl}', W_s, B_s, unit))

        # Clean held re-approaches & Tape truth (split RTH vs Globex)
        for sess_lbl, is_rth in (('RTH', True), ('GLOBEX', False)):
            print(f'  [{sess_lbl} nuances: WALL vs matched {sess_lbl} NONE]')
            W = S0[(S0.wcls == 'WALL') & (S0.is_rth == is_rth)]
            B = S0[(S0.wcls == 'NONE') & (S0.is_rth == is_rth)]
            if len(W) < 20:
                print(f'    (few events: {len(W)})'); continue
            print(fmt_cmp('    appr == 1 (1st touch)', W[W.clean_appr == 1], B[B.clean_appr == 1], unit))
            print(fmt_cmp('    appr 2-4 (clean held re-approach)', W[W.clean_appr.between(2, 4)], B[B.clean_appr.between(2, 4)], unit))
            print(fmt_cmp('    appr 5+', W[W.clean_appr >= 5], B[B.clean_appr >= 5], unit))
            if styp == 1:
                print(fmt_cmp('    TAPE: direct abs_ratio >= 1.0', W[W.abs_ratio >= 1.0], B, unit))
                print(fmt_cmp('    TAPE: direct abs_ratio >= 2.0', W[W.abs_ratio >= 2.0], B, unit))
                print(fmt_cmp('    TAPE: zone abs_ratio_z >= 1.0', W[W.abs_ratio_z >= 1.0], B, unit))
                print(fmt_cmp('    TAPE: zone abs_ratio_z >= 3.0', W[W.abs_ratio_z >= 3.0], B, unit))
                print(fmt_cmp('    TAPE: pulled/light (abs_z < 0.25)', W[W.abs_ratio_z < 0.25], B, unit))
                print(fmt_cmp('    TAPE: live at touch + abs_z >= 1.0', W[(W.live_at_touch == 1) & (W.abs_ratio_z >= 1.0)], B, unit))
                print(fmt_cmp('    TAPE: delta_z > 0 (defenders lifting)', W[W.delta_z > 0], B[B.delta_z > 0], unit))
                print(fmt_cmp('    TAPE: delta_z <= 0 (passive absorb)', W[W.delta_z <= 0], B[B.delta_z <= 0], unit))
            else:
                q67 = W.sweep_vol.quantile(0.67) if len(W) else 0
                print(fmt_cmp(f'    SWEEP: high sweep vol (>= {q67:.0f})', W[W.sweep_vol >= q67], B[B.sweep_vol >= q67], unit))
                print(fmt_cmp('    SWEEP: reloaded == 1', W[W.reloaded == 1], B, unit))
                print(fmt_cmp('    SWEEP: reclaim_delta > 0', W[W.reclaim_delta > 0], B[B.reclaim_delta > 0], unit))
                print(fmt_cmp('    SWEEP: reloaded & reclaim_delta > 0', W[(W.reloaded == 1) & (W.reclaim_delta > 0)], B[B.reclaim_delta > 0], unit))

            # Size, persistence, location, extended approach, multi-factor confluence
            q75_l = W.peak_lots.quantile(0.75); q75_d = W.dur_same.quantile(0.75)
            print(fmt_cmp(f'    SIZE: top quartile lots (>= {q75_l:.0f})', W[W.peak_lots >= q75_l], B, unit))
            print(fmt_cmp(f'    DUR: top quartile dur (>= {q75_d:.0f}s)', W[W.dur_same >= q75_d], B, unit))
            print(fmt_cmp('    STANDOUT >= 6.0', W[W.standout >= 6.0], B, unit))
            print(fmt_cmp('    PULSES >= 2 (true re-flashing wall)', W[W.n_pulses >= 2], B, unit))
            print(fmt_cmp('    LEVEL: known or 50/100 round', W[W.lvl == 'level'], B[B.lvl == 'level'], unit))
            print(fmt_cmp('    EXTENDED approach (>= 0.75 F5 in 60s)', W[W.approach_f5 >= 0.75], B[B.approach_f5 >= 0.75], unit))
            # Multiplicative confluence cells
            if styp == 1:
                c1 = W[(W.clean_appr >= 2) & (W.abs_ratio_z >= 1.0)]
                c2 = W[(W.lvl == 'level') & (W.abs_ratio_z >= 1.0)]
                c3 = W[(W.approach_f5 >= 0.75) & (W.abs_ratio_z >= 1.0)]
                c4 = W[(W.n_pulses >= 2) & (W.abs_ratio_z >= 1.0)]
                print(fmt_cmp('    CONF: appr>=2 + abs_z>=1', c1, B[B.clean_appr >= 2], unit))
                print(fmt_cmp('    CONF: level + abs_z>=1', c2, B[B.lvl == 'level'], unit))
                print(fmt_cmp('    CONF: extended + abs_z>=1', c3, B[B.approach_f5 >= 0.75], unit))
                print(fmt_cmp('    CONF: pulses>=2 + abs_z>=1', c4, B, unit))
            else:
                c1 = W[(W.lvl == 'level') & (W.reclaim_delta > 0)]
                c2 = W[(W.approach_f5 >= 0.75) & (W.reclaim_delta > 0)]
                c3 = W[(W.peak_lots >= q75_l) & (W.reclaim_delta > 0)]
                print(fmt_cmp('    CONF: level + reclaim_delta>0', c1, B[(B.lvl == 'level') & (B.reclaim_delta > 0)], unit))
                print(fmt_cmp('    CONF: extended + reclaim_delta>0', c2, B[(B.approach_f5 >= 0.75) & (B.reclaim_delta > 0)], unit))
                print(fmt_cmp('    CONF: big wall + reclaim_delta>0', c3, B[B.reclaim_delta > 0], unit))

    # 2. A4 Sequence Exit Management comparison (exact same entries!)
    print(f'\n--- A4 SEQUENCE EXIT MANAGEMENT (paired same-entry: SEQ minus PLAIN, $/{unit}) ---')
    for styp, sname in ((1, 'Setup A WALL'), (2, 'Setup B WALL')):
        for sess_lbl, is_rth in (('RTH', True), ('Globex', False)):
            W = df[(df.setup == styp) & (df.prior_brk == 0) & (df.wcls == 'WALL') & (df.is_rth == is_rth)]
            if len(W) < 20: continue
            for bcol, scol, tag in (('usd_br15', 'usd_seq15', '1.5R'), ('usd_br20', 'usd_seq20', '2.0R')):
                g = W.groupby('date').apply(lambda x: x[scol].mean() - x[bcol].mean(), include_groups=False)
                se = g.std(ddof=1) / np.sqrt(len(g)) if len(g) > 1 else np.nan
                t = g.mean() / se if (se and se > 0) else np.nan
                print(f'  {sname:14s} {sess_lbl:6s} {tag}: plain ${W[bcol].mean():+6.2f} -> seq ${W[scol].mean():+6.2f} '
                      f'(diff {g.mean():+5.2f}/d, t={t:+4.1f}, improved {(g>0).sum()}/{len(g)}d, '
                      f'win {100*(W[bcol]>0).mean():4.1f}% -> {100*(W[scol]>0).mean():4.1f}%)')
    return df


def report_es_to_nq(es_df, nq_df):
    """Cross-market ES -> NQ analysis on overlapping explore days (2026-09-14..2026-10-30)."""
    common = sorted(set(es_df.date.unique()) & set(nq_df.date.unique()))
    print('\n' + '=' * 130)
    print(f'CROSS-MARKET ES -> NQ ({len(common)} overlapping explore days: {common[0]} .. {common[-1]})')
    print('=' * 130)

    # Arm 1: At every ES Setup A/B entry, measure NQ's forward return & F5-scaled bracket!
    nq_f5 = V2.fit_f5_series('NQ')
    rows = []
    for d in common:
        sp = os.path.join(FL.OUT, 'NQ', f'{d}.S.npy')
        if not os.path.exists(sp): continue
        S = np.load(sp)
        sec = S[:, 0].astype(np.int64); bb0 = S[:, 1].astype(float); ba0 = S[:, 2].astype(float)
        bb_lo = S[:, 3].astype(float); ba_hi = S[:, 4].astype(float); mid = (bb0 + ba0) / 2.0
        key = pd.DatetimeIndex(V2.M.EPOCH + pd.to_timedelta((sec // 60) * 60, unit='s')).as_unit(nq_f5.index.unit)
        f5_v = nq_f5['F5'].reindex(key).values
        f5_pts = np.where(np.isfinite(f5_v), f5_v, np.nanmedian(f5_v))
        f5_tk = np.maximum(4.0, f5_pts) / 0.25

        sub_es = es_df[(es_df.date == d) & (es_df.prior_brk == 0) & (es_df.wcls.isin(['WALL', 'NONE']))].copy()
        for r in sub_es.itertuples():
            j = int(np.searchsorted(sec, r.entry_sec)) + 1
            if j >= len(sec) - 5 or abs(sec[j] - r.entry_sec) > 5:
                continue
            s0 = sec[j]; sg = int(r.sg); f5 = float(f5_tk[j])
            x0 = (ba0[j] + 1.0) if sg == 1 else (bb0[j] - 1.0)
            k300 = int(np.searchsorted(sec, s0 + 300, side='right')) - 1
            d300 = sg * (mid[k300] - mid[j]) * 0.25 if s0 + 300 <= sec[-1] else np.nan
            # Symmetric 0.5*F5 bracket on NQ from ES trigger
            h = 0.5 * f5
            fp = 0.0; pnl = np.nan
            sp_px = x0 - sg * h; tg_px = x0 + sg * h
            for k in range(j + 1, len(sec)):
                if sec[k] - s0 > 1800:
                    pnl = sg * (mid[k - 1] - x0); break
                dm = sg * (mid[k] - mid[j])
                if fp == 0.0:
                    if dm >= h: fp = 1.0
                    elif dm <= -h: fp = -1.0
                if sg == 1:
                    if bb_lo[k] <= sp_px: pnl = (sp_px - 1.0) - x0; break
                    if ba_hi[k] - 1.0 >= tg_px: pnl = tg_px - x0; break
                else:
                    if ba_hi[k] >= sp_px: pnl = x0 - (sp_px + 1.0); break
                    if bb_lo[k] + 1.0 <= tg_px: pnl = x0 - tg_px; break
            if np.isnan(pnl): pnl = sg * (mid[-1] - x0)
            rows.append((d, r.setup, r.wcls, r.is_rth, r.clean_appr, r.abs_ratio_z, r.reclaim_delta,
                         d300, fp, pnl * 0.25 * 2.0 - 2.0))

    X = pd.DataFrame(rows, columns=['date', 'setup', 'wcls', 'is_rth', 'clean_appr', 'abs_ratio_z',
                                    'reclaim_delta', 'dir300', 'fp05', 'usd_br15'])
    print('\n--- ARM 1: ES WALL TRIGGERS NQ TRADE (0.5*F5 symmetric bracket, $/MNQ after cost) ---')
    for styp, sname in ((1, 'ES Setup A -> NQ'), (2, 'ES Setup B -> NQ')):
        for sess_lbl, is_rth in (('RTH', True), ('Globex', False)):
            W = X[(X.setup == styp) & (X.wcls == 'WALL') & (X.is_rth == is_rth)]
            B = X[(X.setup == styp) & (X.wcls == 'NONE') & (X.is_rth == is_rth)]
            print(fmt_cmp(f'{sname} ({sess_lbl}) all WALL', W, B, 'MNQ'))
            if styp == 1:
                print(fmt_cmp(f'{sname} ({sess_lbl}) abs_z >= 1.0', W[W.abs_ratio_z >= 1.0], B, 'MNQ'))
            else:
                print(fmt_cmp(f'{sname} ({sess_lbl}) reclaim_delta > 0', W[W.reclaim_delta > 0], B, 'MNQ'))

    # Arm 2: Dual confluence — NQ WALL fires within +-15 s of a same-side ES WALL!
    print('\n--- ARM 2: DUAL CONFLUENCE (NQ WALL + matching-side ES WALL within +-15 s) ---')
    nq_c = nq_df[(nq_df.date.isin(common)) & (nq_df.prior_brk == 0)].copy()
    es_w = es_df[(es_df.date.isin(common)) & (es_df.prior_brk == 0) & (es_df.wcls == 'WALL')]
    es_by_ds = {(d, int(sg)): np.sort(g.entry_sec.values) for (d, sg), g in es_w.groupby(['date', 'sg'])}
    has_es = np.zeros(len(nq_c), bool)
    for idx, r in enumerate(nq_c.itertuples()):
        arr = es_by_ds.get((r.date, int(r.sg)))
        if arr is None or len(arr) == 0: continue
        k = int(np.searchsorted(arr, r.entry_sec))
        if (k < len(arr) and abs(arr[k] - r.entry_sec) <= 15) or (k > 0 and abs(arr[k - 1] - r.entry_sec) <= 15):
            has_es[idx] = True
    nq_c['es_conf'] = has_es
    for styp, sname in ((1, 'Setup A'), (2, 'Setup B')):
        for sess_lbl, is_rth in (('RTH', True), ('Globex', False)):
            S0 = nq_c[(nq_c.setup == styp) & (nq_c.is_rth == is_rth)]
            W_both = S0[(S0.wcls == 'WALL') & S0.es_conf]
            W_only = S0[(S0.wcls == 'WALL') & (~S0.es_conf)]
            B_all = S0[S0.wcls == 'NONE']
            print(fmt_cmp(f'{sname} {sess_lbl}: NQ WALL + ES WALL', W_both, B_all, 'MNQ'))
            print(fmt_cmp(f'{sname} {sess_lbl}: NQ WALL alone', W_only, B_all, 'MNQ'))


if __name__ == '__main__':
    es_df = report_market('ES')
    nq_df = report_market('NQ')
    report_es_to_nq(es_df, nq_df)
