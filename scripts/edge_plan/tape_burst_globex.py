"""Register row 421: THE 500-VOLUME BURST OVERNIGHT (GLOBEX).
Prereg: docs/TAPE_BURST_PREREG_20261209.md, section 'Addendum, row 421'; family tape_burst_20261209.

Reuses tape_burst.py (signals, mean_test, log_look, V.holm, constants),
tape_burst_levels.py (classify_burst), tape_burst_when.py (_rvol_welch_test, _two_sided_from_one, _same_sign),
and breadth_xray.py (session_levels, nq_raw) without modifying them.

Stages: counts (outcome-blind) | null (200-rep noise null) | handcheck (2019 BREAK/BOUNCE/SHARP) | run (one pass, 2016-10-03..2025-05-16).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/tape_burst_globex.py counts|null|handcheck|run
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import breadth_xray as X  # noqa: E402
import tape_burst as T  # noqa: E402
import tape_burst_levels as TL  # noqa: E402
import tape_burst_when as TW  # noqa: E402

RES_PATH = os.path.join(T.OUTD, 'result_globex.json')
EVT_PATH = os.path.join(T.OUTD, 'globex_events.parquet')

GLX_LO_S = 7200.0     # 20:00 ET (seconds since 18:00 ET)
GLX_HI_S = 54000.0    # 09:00 ET
RTH_OPEN_S = 55800.0  # 09:30 ET
HALF_SPLIT = '2021-01-01'

RVOL_LOOKBACK = 20
RVOL_MIN_SESS = 10
Q_LOOKBACK_SESS = 120
Q_MIN_SESS = 40

WIN_BUCKETS = (
    ('WIN_1', '20:00-00:00', 7200.0, 21600.0, False),
    ('WIN_2', '00:00-03:00', 21600.0, 32400.0, False),
    ('WIN_3', '03:00-07:00', 32400.0, 46800.0, False),
    ('WIN_4', '07:00-09:00', 46800.0, 54000.0, True),
)

HURDLE_Y0930 = 0.03
HURDLE_Y20 = 0.012


def assign_win_bucket(sec):
    """Assign an overnight burst sec in [7200, 54000] to WIN_1..WIN_4."""
    for name, _, lo, hi, inclusive_hi in WIN_BUCKETS:
        if (sec >= lo) and (sec <= hi if inclusive_hi else sec < hi):
            return name
    return None


def _build_session_sec_index(B):
    """Map each date in bars500.parquet to sorted numpy array of session bar close sec (>= 0)."""
    dates_ordered = sorted(B.date.unique().tolist())
    sess_secs = {}
    for d, g in B[B.sec >= 0].groupby('date', sort=False):
        sess_secs[d] = np.sort(g.sec.to_numpy(float))
    for d in dates_ordered:
        if d not in sess_secs:
            sess_secs[d] = np.empty(0, dtype=float)
    return dates_ordered, sess_secs


def load_all():
    """Load bars500.parquet [FIRST..LAST], session levels, and compute T.signals in one call."""
    B = pd.read_parquet(T.BARS)
    B = B[(B.date >= T.FIRST) & (B.date <= T.LAST)].reset_index(drop=True)
    L = X.session_levels(X.nq_raw())
    S = T.signals(B, L.adr20)
    return B, S, L


def collect_events(B, S, levels_df, compute_outcomes=False):
    """Collect overnight [7200, 54000] bursts spaced by T.GAP_S with causal RVOL, SHARP, and pdh/pdl classification."""
    dates_ordered, sess_secs = _build_session_sec_index(B)
    date_to_idx = {d: idx for idx, d in enumerate(dates_ordered)}

    rows = []
    for d, g in S[(S.date >= T.FIRST) & (S.date <= T.LAST)].groupby('date', sort=True):
        ts = pd.Timestamp(d)
        if ts in levels_df.index:
            lv_row = levels_df.loc[ts]
            lvls = {
                'pdh': float(lv_row['pdh']) if np.isfinite(lv_row['pdh']) else np.nan,
                'pdl': float(lv_row['pdl']) if np.isfinite(lv_row['pdl']) else np.nan,
            }
        else:
            lvls = {'pdh': np.nan, 'pdl': np.nan}

        sec = g.sec.to_numpy(float)
        o = g.o.to_numpy(float)
        h = g.h.to_numpy(float)
        l = g.l.to_numpy(float)
        c = g.c.to_numpy(float)
        dd = g.d.to_numpy(float)
        sp = g.speed.to_numpy(float)
        A = float(g.adr.iloc[0])
        n = len(g)
        j9 = int(np.searchsorted(sec, RTH_OPEN_S, side='left')) - 1

        d_idx = date_to_idx[d]
        prior_dates = dates_ordered[max(0, d_idx - RVOL_LOOKBACK):d_idx]
        today_secs = sess_secs[d]
        prior_secs = [sess_secs[pd_i] for pd_i in prior_dates]

        flag = (g.fast & g.lop).to_numpy() & g.ok.to_numpy() & (sec >= GLX_LO_S) & (sec <= GLX_HI_S)
        nxt = -1e18
        for i in np.flatnonzero(flag):
            if sec[i] < nxt or i < 2 or i + 20 >= n or sec[i + 20] >= RTH_OPEN_S or j9 <= i + 1:
                continue
            nxt = sec[i] + T.GAP_S
            s_i = sec[i]

            s_val = float(o[i - 2])
            e_val = float(c[i])
            hi_val = float(h[i - 2:i + 1].max())
            lo_val = float(l[i - 2:i + 1].min())
            R = hi_val - lo_val
            d_val = float(dd[i])
            bkind, lname, lval = TL.classify_burst(s_val, e_val, hi_val, lo_val, d_val, lvls)

            n_today = int(np.searchsorted(today_secs, s_i, side='right'))
            ref_counts = [int(np.searchsorted(pr, s_i, side='right')) for pr in prior_secs]
            if len(ref_counts) >= RVOL_MIN_SESS:
                med = float(np.median(ref_counts))
                rvol = float(n_today / med) if med > 0 else np.nan
            else:
                rvol = np.nan

            row = dict(
                date=d,
                date_idx=d_idx,
                sec=s_i,
                d=d_val,
                adr=A,
                kind=bkind,
                level=lname,
                level_val=lval,
                s=s_val,
                e=e_val,
                R=R,
                window=assign_win_bucket(s_i),
                n_today=n_today,
                ref_counts=ref_counts,
                rvol=rvol,
                speed=float(sp[i]),
                secs20=float(sec[i + 20] - s_i),
            )
            if compute_outcomes:
                entry = float(o[i + 1])
                row['y20'] = float(d_val * (c[i + 20] - entry) / A)
                row['y0930'] = float(d_val * (c[j9] - entry) / A)
            rows.append(row)

    E = pd.DataFrame(rows)

    # Causal RVOL cut points (1/3, 2/3) and SHARP median speed over previous 120 sessions (strictly earlier dates, >= 40 sessions)
    rvol_by_didx = {}
    speed_by_didx = {}
    for row in E.itertuples(index=False):
        if np.isfinite(row.rvol):
            rvol_by_didx.setdefault(row.date_idx, []).append(row.rvol)
        if np.isfinite(row.speed):
            speed_by_didx.setdefault(row.date_idx, []).append(row.speed)

    q_lo_arr = np.full(len(E), np.nan, dtype=float)
    q_hi_arr = np.full(len(E), np.nan, dtype=float)
    third_arr = np.full(len(E), None, dtype=object)
    speed_med_arr = np.full(len(E), np.nan, dtype=float)
    sharp_arr = np.full(len(E), None, dtype=object)

    rvol_cache = {}
    speed_cache = {}
    for idx, row in enumerate(E.itertuples(index=False)):
        di = row.date_idx
        lo_di = max(0, di - Q_LOOKBACK_SESS)

        if di not in rvol_cache:
            sess_r, pool_r = 0, []
            for p_di in range(lo_di, di):
                vals = rvol_by_didx.get(p_di)
                if vals:
                    sess_r += 1
                    pool_r.extend(vals)
            if sess_r >= Q_MIN_SESS and len(pool_r) > 0:
                ql, qh = np.quantile(pool_r, [1.0 / 3.0, 2.0 / 3.0])
                rvol_cache[di] = (float(ql), float(qh))
            else:
                rvol_cache[di] = (np.nan, np.nan)
        ql, qh = rvol_cache[di]
        q_lo_arr[idx] = ql
        q_hi_arr[idx] = qh
        if np.isfinite(row.rvol) and np.isfinite(ql) and np.isfinite(qh):
            if row.rvol > qh:
                third_arr[idx] = 'HIGH'
            elif row.rvol < ql:
                third_arr[idx] = 'LOW'
            else:
                third_arr[idx] = 'MID'

        if di not in speed_cache:
            sess_s, pool_s = 0, []
            for p_di in range(lo_di, di):
                vals = speed_by_didx.get(p_di)
                if vals:
                    sess_s += 1
                    pool_s.extend(vals)
            if sess_s >= Q_MIN_SESS and len(pool_s) > 0:
                speed_cache[di] = float(np.median(pool_s))
            else:
                speed_cache[di] = np.nan
        smed = speed_cache[di]
        speed_med_arr[idx] = smed
        if np.isfinite(row.speed) and np.isfinite(smed):
            sharp_arr[idx] = 'SHARP' if row.speed > smed else 'MILD'

    E['q_lo'] = q_lo_arr
    E['q_hi'] = q_hi_arr
    E['rvol_third'] = third_arr
    E['speed_ref_median'] = speed_med_arr
    E['sharp'] = sharp_arr
    return E


def _mean_test_two(df, col, include_halves=True):
    r = T.mean_test(df, col, 1.0)
    r['p_two'] = TW._two_sided_from_one(r.get('p'))
    if include_halves:
        h1 = T.mean_test(df[df.date < HALF_SPLIT], col, 1.0)
        h1['p_two'] = TW._two_sided_from_one(h1.get('p'))
        h2 = T.mean_test(df[df.date >= HALF_SPLIT], col, 1.0)
        h2['p_two'] = TW._two_sided_from_one(h2.get('p'))
        r['parts'] = [h1, h2]
    return r


def run_nine_tests(E, include_halves=True):
    tests = {}
    tests['LVL_BREAK'] = _mean_test_two(E[E.kind == 'BREAK'], 'y20', include_halves)
    tests['LVL_BOUNCE'] = _mean_test_two(E[E.kind == 'BOUNCE'], 'y20', include_halves)

    for wname, _, _, _, _ in WIN_BUCKETS:
        tests[wname] = _mean_test_two(E[E.window == wname], 'y0930', include_halves)

    for tname, col in (('RVOL_y20', 'y20'), ('RVOL_y0930', 'y0930')):
        r = TW._rvol_welch_test(E, col)
        r['p_two'] = r.get('p')
        if include_halves:
            h1 = TW._rvol_welch_test(E[E.date < HALF_SPLIT], col)
            h1['p_two'] = h1.get('p')
            h2 = TW._rvol_welch_test(E[E.date >= HALF_SPLIT], col)
            h2['p_two'] = h2.get('p')
            r['parts'] = [h1, h2]
        tests[tname] = r

    sharp_r = _mean_test_two(E[E.sharp == 'SHARP'], 'y20', include_halves)
    if include_halves:
        mild_r = _mean_test_two(E[E.sharp == 'MILD'], 'y20', include_halves)
        sharp_r['mild_mean_adr'] = mild_r.get('mean_adr')
        sharp_r['mild_n'] = mild_r.get('n')
        if sharp_r.get('mean_adr') is not None and mild_r.get('mean_adr') is not None:
            sharp_r['diff_sharp_minus_mild'] = round(sharp_r['mean_adr'] - mild_r['mean_adr'], 4)
        else:
            sharp_r['diff_sharp_minus_mild'] = None
    tests['SHARP_y20'] = sharp_r

    keys = ['LVL_BREAK', 'LVL_BOUNCE', 'WIN_1', 'WIN_2', 'WIN_3', 'WIN_4', 'RVOL_y20', 'RVOL_y0930', 'SHARP_y20']
    ps = [tests[k]['p_two'] if tests[k].get('p_two') is not None else 1.0 for k in keys]
    for k, hp in zip(keys, T.V.holm(ps)):
        r = tests[k]
        r['holm_p'] = float(hp)
        if include_halves:
            if k in ('RVOL_y20', 'RVOL_y0930'):
                hurdle = HURDLE_Y20 if k == 'RVOL_y20' else HURDLE_Y0930
                w = r.get('diff')
                p0 = r['parts'][0].get('diff')
                p1 = r['parts'][1].get('diff')
                mh, ml = r.get('mean_high'), r.get('mean_low')
                win_mean = (mh if abs(mh) >= abs(ml) else ml) if (mh is not None and ml is not None) else None
                r['passes'] = bool(
                    hp < 0.05
                    and TW._same_sign(w, p0, p1)
                    and win_mean is not None
                    and abs(win_mean) >= hurdle
                )
            else:
                hurdle = HURDLE_Y0930 if k.startswith('WIN_') else HURDLE_Y20
                w = r.get('mean_adr')
                p0 = r['parts'][0].get('mean_adr')
                p1 = r['parts'][1].get('mean_adr')
                r['passes'] = bool(
                    hp < 0.05
                    and TW._same_sign(w, p0, p1)
                    and w is not None
                    and abs(w) >= hurdle
                )
    return tests


def stage_counts():
    B, S, L = load_all()
    E = collect_events(B, S, L, compute_outcomes=False)
    rvol_valid = E.rvol.dropna()
    out = dict(
        total_events=int(len(E)),
        total_sessions=int(E.date.nunique()),
        by_kind={k: int(v) for k, v in E.kind.value_counts().items()},
        by_window={k: int(v) for k, v in E.window.value_counts().sort_index().items()},
        by_rvol_third={str(k): int(v) for k, v in E.rvol_third.fillna('NA').value_counts().items()},
        by_sharp={str(k): int(v) for k, v in E.sharp.fillna('NA').value_counts().items()},
        by_half={
            'before_2021': int((E.date < HALF_SPLIT).sum()),
            'from_2021': int((E.date >= HALF_SPLIT).sum()),
        },
        by_kind_and_half=E.assign(half=np.where(E.date < HALF_SPLIT, 'before_2021', 'from_2021'))
        .groupby(['kind', 'half']).size().unstack(fill_value=0).to_dict('index'),
        rvol_valid_n=int(len(rvol_valid)),
        rvol_median=round(float(rvol_valid.median()), 4),
    )
    print(json.dumps(out, indent=1))
    return out


def stage_null(n_reps=200):
    B, S, L = load_all()
    E = collect_events(B, S, L, compute_outcomes=False)
    rng = np.random.default_rng(20261209)
    keys = ['LVL_BREAK', 'LVL_BOUNCE', 'WIN_1', 'WIN_2', 'WIN_3', 'WIN_4', 'RVOL_y20', 'RVOL_y0930', 'SHARP_y20']
    hits = {k: 0 for k in keys}
    n_ev = len(E)
    event_counts = {
        'LVL_BREAK': int((E.kind == 'BREAK').sum()),
        'LVL_BOUNCE': int((E.kind == 'BOUNCE').sum()),
        'WIN_1': int((E.window == 'WIN_1').sum()),
        'WIN_2': int((E.window == 'WIN_2').sum()),
        'WIN_3': int((E.window == 'WIN_3').sum()),
        'WIN_4': int((E.window == 'WIN_4').sum()),
        'RVOL_y20': int(E.rvol_third.isin(['HIGH', 'LOW']).sum()),
        'RVOL_y0930': int(E.rvol_third.isin(['HIGH', 'LOW']).sum()),
        'SHARP_y20': int((E.sharp == 'SHARP').sum()),
    }
    for _ in range(n_reps):
        E['y20'] = rng.normal(0.0, 0.1, size=n_ev)
        E['y0930'] = rng.normal(0.0, 0.1, size=n_ev)
        res = run_nine_tests(E, include_halves=False)
        for k in keys:
            p_two = res[k].get('p_two')
            if p_two is not None and p_two < 0.05:
                hits[k] += 1
    out = dict(reps=n_reps, event_counts=event_counts, hits_p_lt_005=hits)
    print(json.dumps(out, indent=1))
    return out


def stage_handcheck():
    B, S, L = load_all()
    E = collect_events(B, S, L, compute_outcomes=False)
    sub = E[(E.date >= '2019-01-01') & (E.date <= '2019-12-31')]
    cols = ['date', 'sec', 's', 'e', 'R', 'd', 'level', 'speed', 'speed_ref_median', 'rvol']
    out = dict(
        BREAK=sub[sub.kind == 'BREAK'][cols].head(3).to_dict('records'),
        BOUNCE=sub[sub.kind == 'BOUNCE'][cols].head(3).to_dict('records'),
        SHARP=sub[sub.sharp == 'SHARP'][cols].head(3).to_dict('records'),
    )
    print(json.dumps(out, indent=1))
    return out


def stage_run():
    if os.path.exists(RES_PATH):
        sys.exit(f'{RES_PATH} already exists; this look is spent')
    B, S, L = load_all()
    look = T.log_look(9, 'row 421 burst overnight: level, window, relative volume, sharpest: one pass', '2016-10-03..2025-05-16')
    E = collect_events(B, S, L, compute_outcomes=True)

    E_save = E.drop(columns=['ref_counts'])
    E_save.to_parquet(EVT_PATH, index=False)

    tests = run_nine_tests(E, include_halves=True)

    y20_by_window = (
        E.groupby('window')['y20']
        .agg(n='count', mean_adr='mean')
        .round(5)
        .reset_index()
        .to_dict('records')
    )
    no_lvl = T.mean_test(E[E.kind == 'NO_LEVEL'], 'y20', 1.0)
    by_direction = (
        E.groupby('d')[['y20', 'y0930']]
        .agg(['count', 'mean'])
        .round(5)
    )
    by_dir_dict = {
        str(int(dv)): dict(
            n=int(by_direction.loc[dv, ('y20', 'count')]),
            y20_mean_adr=float(by_direction.loc[dv, ('y20', 'mean')]),
            y0930_mean_adr=float(by_direction.loc[dv, ('y0930', 'mean')]),
        )
        for dv in by_direction.index
    }
    sharp_x_window = (
        E[E.sharp.notna()]
        .groupby(['sharp', 'window'])[['y20', 'y0930']]
        .agg(['count', 'mean'])
        .round(5)
    )
    sharp_x_win_list = [
        dict(
            sharp=sh,
            window=wn,
            n=int(sharp_x_window.loc[(sh, wn), ('y20', 'count')]),
            y20_mean_adr=float(sharp_x_window.loc[(sh, wn), ('y20', 'mean')]),
            y0930_mean_adr=float(sharp_x_window.loc[(sh, wn), ('y0930', 'mean')]),
        )
        for sh, wn in sharp_x_window.index
    ]
    med_secs20_by_win = (
        E.groupby('window')['secs20']
        .agg(n='count', median_s='median')
        .round(2)
        .reset_index()
        .to_dict('records')
    )

    res = dict(
        look=look,
        window=[T.FIRST, T.LAST],
        events=int(len(E)),
        sessions=int(E.date.nunique()),
        tests=tests,
        describe=dict(
            y20_by_window=y20_by_window,
            no_level_y20=no_lvl,
            by_direction=by_dir_dict,
            sharp_x_window=sharp_x_win_list,
            median_secs20_by_window=med_secs20_by_win,
        ),
    )
    with open(RES_PATH, 'w') as f:
        json.dump(res, f, indent=1, default=str)
    print(json.dumps(res, indent=1, default=str))
    return res


if __name__ == '__main__':
    stage = sys.argv[1] if len(sys.argv) > 1 else ''
    if stage == 'counts':
        stage_counts()
    elif stage == 'null':
        stage_null()
    elif stage == 'handcheck':
        stage_handcheck()
    elif stage == 'run':
        stage_run()
    else:
        sys.exit('usage: tape_burst_globex.py counts | null | handcheck | run')
