"""Register row 420: THE 500-VOLUME BURST BY TIME OF DAY AND BY RELATIVE VOLUME.
Prereg: docs/TAPE_BURST_PREREG_20261209.md, section 'Addendum, row 420'; family tape_burst_20261209.

Reuses tape_burst.py (signals, mean_test, log_look, adr20, V.holm, constants) without modifying it.
Stages: counts (outcome-blind) | null (200-rep noise null) | handcheck (5 events from 2019) | run (one pass, 2016-10-03..2025-05-16).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/tape_burst_when.py counts|null|handcheck|run
"""
import json
import os
import sys

import numpy as np
import pandas as pd
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tape_burst as T  # noqa: E402

RES_PATH = os.path.join(T.OUTD, 'result_when.json')
EVT_PATH = os.path.join(T.OUTD, 'when_events.parquet')

RTH_OPEN_S = 55800.0
DESC_LO_S = 56100.0
TEST_LO_S = 57600.0
TEST_HI_S = 75600.0
HALF_SPLIT = '2021-01-01'

RVOL_LOOKBACK = 20
RVOL_MIN_SESS = 10
Q_LOOKBACK_SESS = 120
Q_MIN_SESS = 40

TOD_BUCKETS = (
    ('TOD_1', '10:00-11:00', 57600.0, 61200.0, False),
    ('TOD_2', '11:00-12:30', 61200.0, 66600.0, False),
    ('TOD_3', '12:30-14:00', 66600.0, 72000.0, False),
    ('TOD_4', '14:00-15:00', 72000.0, 75600.0, True),
)

HURDLE_YCLOSE = 0.03
HURDLE_Y20 = 0.012


def assign_tod_bucket(sec):
    """Assign a test-window burst sec in [57600, 75600] to TOD_1..TOD_4."""
    for name, _, lo, hi, inclusive_hi in TOD_BUCKETS:
        if (sec >= lo) and (sec <= hi if inclusive_hi else sec < hi):
            return name
    return None


def _build_rth_sec_index(B):
    """Map each date in bars500.parquet to sorted numpy array of RTH bar close sec (>= 55800)."""
    rth = B[B.sec >= RTH_OPEN_S]
    dates_ordered = sorted(B.date.unique().tolist())
    rth_secs = {}
    for d, g in rth.groupby('date', sort=False):
        arr = np.sort(g.sec.to_numpy(float))
        rth_secs[d] = arr
    for d in dates_ordered:
        if d not in rth_secs:
            rth_secs[d] = np.empty(0, dtype=float)
    return dates_ordered, rth_secs


def collect_events(B, S, compute_outcomes=False):
    """Collect test-window [57600, 75600] and description [56100, 57600) bursts with causal RVOL and cut points."""
    dates_ordered, rth_secs = _build_rth_sec_index(B)
    date_to_idx = {d: idx for idx, d in enumerate(dates_ordered)}

    test_rows = []
    desc_rows = []

    for d, g in S[(S.date >= T.FIRST) & (S.date <= T.LAST)].groupby('date', sort=True):
        sec = g.sec.to_numpy(float)
        o = g.o.to_numpy(float)
        c = g.c.to_numpy(float)
        dd = g.d.to_numpy(float)
        A = float(g.adr.iloc[0])
        n = len(g)
        jc = int(np.searchsorted(sec, T.CLOSE_S, side='right')) - 1

        d_idx = date_to_idx[d]
        prior_dates = dates_ordered[max(0, d_idx - RVOL_LOOKBACK):d_idx]
        today_rth = rth_secs[d]
        prior_rths = [rth_secs[pd_i] for pd_i in prior_dates]

        base_flag = (g.fast & g.lop).to_numpy() & g.ok.to_numpy()

        # Test window [57600, 75600]
        nxt_test = -1e18
        for i in np.flatnonzero(base_flag & (sec >= TEST_LO_S) & (sec <= TEST_HI_S)):
            if sec[i] < nxt_test or i + 20 >= n or jc <= i + 1:
                continue
            nxt_test = sec[i] + T.GAP_S
            s_i = sec[i]
            n_today = int(np.searchsorted(today_rth, s_i, side='right'))
            ref_counts = [int(np.searchsorted(pr, s_i, side='right')) for pr in prior_rths]
            if len(ref_counts) >= RVOL_MIN_SESS:
                med = float(np.median(ref_counts))
                rvol = float(n_today / med) if med > 0 else np.nan
            else:
                rvol = np.nan

            row = dict(
                date=d,
                date_idx=d_idx,
                sec=s_i,
                d=float(dd[i]),
                adr=A,
                tod=assign_tod_bucket(s_i),
                n_today=n_today,
                ref_counts=ref_counts,
                rvol=rvol,
            )
            if compute_outcomes:
                entry = o[i + 1]
                row['y20'] = float(dd[i] * (c[i + 20] - entry) / A)
                row['yclose'] = float(dd[i] * (c[jc] - entry) / A)
            test_rows.append(row)

        # Description window [56100, 57600), kept separately
        nxt_desc = -1e18
        for i in np.flatnonzero(base_flag & (sec >= DESC_LO_S) & (sec < TEST_LO_S)):
            if sec[i] < nxt_desc or i + 20 >= n or jc <= i + 1:
                continue
            nxt_desc = sec[i] + T.GAP_S
            row = dict(
                date=d,
                sec=sec[i],
                d=float(dd[i]),
                adr=A,
                tod='TOD_0',
            )
            if compute_outcomes:
                entry = o[i + 1]
                row['y20'] = float(dd[i] * (c[i + 20] - entry) / A)
                row['yclose'] = float(dd[i] * (c[jc] - entry) / A)
            desc_rows.append(row)

    E = pd.DataFrame(test_rows)
    D_early = pd.DataFrame(desc_rows)

    # Causal RVOL cut points over test-window bursts in the previous 120 sessions (strictly earlier dates)
    valid_by_didx = {}
    for row in E[E.rvol.notna()].itertuples(index=False):
        valid_by_didx.setdefault(row.date_idx, []).append(row.rvol)

    q_lo_arr = np.full(len(E), np.nan, dtype=float)
    q_hi_arr = np.full(len(E), np.nan, dtype=float)
    third_arr = np.full(len(E), None, dtype=object)

    cut_cache = {}
    for idx, row in enumerate(E.itertuples(index=False)):
        di = row.date_idx
        if di not in cut_cache:
            lo_di = max(0, di - Q_LOOKBACK_SESS)
            sess_with_bursts = 0
            pool = []
            for p_di in range(lo_di, di):
                vals = valid_by_didx.get(p_di)
                if vals:
                    sess_with_bursts += 1
                    pool.extend(vals)
            if sess_with_bursts >= Q_MIN_SESS and len(pool) > 0:
                ql, qh = np.quantile(pool, [1.0 / 3.0, 2.0 / 3.0])
                cut_cache[di] = (float(ql), float(qh))
            else:
                cut_cache[di] = (np.nan, np.nan)
        ql, qh = cut_cache[di]
        q_lo_arr[idx] = ql
        q_hi_arr[idx] = qh
        if np.isfinite(row.rvol) and np.isfinite(ql) and np.isfinite(qh):
            if row.rvol > qh:
                third_arr[idx] = 'HIGH'
            elif row.rvol < ql:
                third_arr[idx] = 'LOW'
            else:
                third_arr[idx] = 'MID'

    E['q_lo'] = q_lo_arr
    E['q_hi'] = q_hi_arr
    E['rvol_third'] = third_arr
    return E, D_early


def load_all():
    B = pd.read_parquet(T.BARS)
    B = B[(B.date >= T.FIRST) & (B.date <= T.LAST)].reset_index(drop=True)
    S = T.signals(B, T.adr20())
    return B, S


def _two_sided_from_one(p_one):
    if p_one is None or not np.isfinite(p_one):
        return None
    return float(2.0 * min(p_one, 1.0 - p_one))


def _rvol_welch_test(df, col):
    hi_df = df[df.rvol_third == 'HIGH'].dropna(subset=[col])
    lo_df = df[df.rvol_third == 'LOW'].dropna(subset=[col])
    hi_sess = hi_df.groupby('date')[col].mean().dropna().to_numpy(float)
    lo_sess = lo_df.groupby('date')[col].mean().dropna().to_numpy(float)
    if len(hi_sess) < 10 or len(lo_sess) < 10:
        return dict(
            n_high=int(len(hi_df)), n_low=int(len(lo_df)),
            sessions_high=len(hi_sess), sessions_low=len(lo_sess),
            mean_high=None, mean_low=None, diff=None, t=None, p=None,
        )
    res = stats.ttest_ind(hi_sess, lo_sess, equal_var=False)
    mh = float(hi_sess.mean())
    ml = float(lo_sess.mean())
    return dict(
        n_high=int(len(hi_df)),
        n_low=int(len(lo_df)),
        sessions_high=int(len(hi_sess)),
        sessions_low=int(len(lo_sess)),
        mean_high=round(mh, 4),
        mean_low=round(ml, 4),
        event_mean_high=round(float(hi_df[col].mean()), 4),
        event_mean_low=round(float(lo_df[col].mean()), 4),
        diff=round(mh - ml, 4),
        t=round(float(res.statistic), 2),
        p=float(res.pvalue),
    )


def _same_sign(a, b, c):
    if a is None or b is None or c is None:
        return False
    return (a > 0 and b > 0 and c > 0) or (a < 0 and b < 0 and c < 0)


def run_six_tests(E, include_halves=True):
    tests = {}
    for tname, _, _, _, _ in TOD_BUCKETS:
        sub = E[E.tod == tname]
        r = T.mean_test(sub, 'yclose', 1.0)
        r['p_two'] = _two_sided_from_one(r.get('p'))
        if include_halves:
            h1 = T.mean_test(sub[sub.date < HALF_SPLIT], 'yclose', 1.0)
            h1['p_two'] = _two_sided_from_one(h1.get('p'))
            h2 = T.mean_test(sub[sub.date >= HALF_SPLIT], 'yclose', 1.0)
            h2['p_two'] = _two_sided_from_one(h2.get('p'))
            r['parts'] = [h1, h2]
        tests[tname] = r

    for tname, col in (('RVOL_y20', 'y20'), ('RVOL_yclose', 'yclose')):
        r = _rvol_welch_test(E, col)
        r['p_two'] = r.get('p')
        if include_halves:
            h1 = _rvol_welch_test(E[E.date < HALF_SPLIT], col)
            h1['p_two'] = h1.get('p')
            h2 = _rvol_welch_test(E[E.date >= HALF_SPLIT], col)
            h2['p_two'] = h2.get('p')
            r['parts'] = [h1, h2]
        tests[tname] = r

    keys = [t[0] for t in TOD_BUCKETS] + ['RVOL_y20', 'RVOL_yclose']
    ps = [tests[k]['p_two'] if tests[k].get('p_two') is not None else 1.0 for k in keys]
    for k, hp in zip(keys, T.V.holm(ps)):
        r = tests[k]
        r['holm_p'] = float(hp)
        if include_halves:
            if k.startswith('TOD_'):
                w = r.get('mean_adr')
                p0 = r['parts'][0].get('mean_adr')
                p1 = r['parts'][1].get('mean_adr')
                r['passes'] = bool(
                    hp < 0.05
                    and _same_sign(w, p0, p1)
                    and w is not None
                    and abs(w) >= HURDLE_YCLOSE
                )
            else:
                hurdle = HURDLE_Y20 if k == 'RVOL_y20' else HURDLE_YCLOSE
                w = r.get('diff')
                p0 = r['parts'][0].get('diff')
                p1 = r['parts'][1].get('diff')
                mh, ml = r.get('mean_high'), r.get('mean_low')
                win_mean = None
                if mh is not None and ml is not None:
                    win_mean = mh if abs(mh) >= abs(ml) else ml
                r['passes'] = bool(
                    hp < 0.05
                    and _same_sign(w, p0, p1)
                    and win_mean is not None
                    and abs(win_mean) >= hurdle
                )
    return tests


def stage_counts():
    B, S = load_all()
    E, D_early = collect_events(B, S, compute_outcomes=False)
    rvol_valid = E.rvol.dropna()
    out = dict(
        test_events=int(len(E)),
        test_sessions=int(E.date.nunique()),
        desc_0935_1000_events=int(len(D_early)),
        by_tod={k: int(v) for k, v in E.tod.value_counts().sort_index().items()},
        by_rvol_third={str(k): int(v) for k, v in E.rvol_third.fillna('NA').value_counts().items()},
        by_half={
            'before_2021': int((E.date < HALF_SPLIT).sum()),
            'from_2021': int((E.date >= HALF_SPLIT).sum()),
        },
        rvol_valid_n=int(len(rvol_valid)),
        rvol_median=round(float(rvol_valid.median()), 4),
        rvol_p05=round(float(rvol_valid.quantile(0.05)), 4),
        rvol_p95=round(float(rvol_valid.quantile(0.95)), 4),
    )
    print(json.dumps(out, indent=1))
    return out


def stage_null(n_reps=200):
    B, S = load_all()
    E, _ = collect_events(B, S, compute_outcomes=False)
    rng = np.random.default_rng(20261209)
    keys = [t[0] for t in TOD_BUCKETS] + ['RVOL_y20', 'RVOL_yclose']
    hits = {k: 0 for k in keys}
    n_ev = len(E)
    for _ in range(n_reps):
        E['y20'] = rng.normal(0.0, 0.1, size=n_ev)
        E['yclose'] = rng.normal(0.0, 0.1, size=n_ev)
        res = run_six_tests(E, include_halves=False)
        for k in keys:
            p_two = res[k].get('p_two')
            if p_two is not None and p_two < 0.05:
                hits[k] += 1
    out = dict(reps=n_reps, hits_p_lt_005=hits)
    print(json.dumps(out, indent=1))
    return out


def stage_handcheck():
    B, S = load_all()
    E, _ = collect_events(B, S, compute_outcomes=False)
    sub = E[(E.date >= '2019-01-01') & (E.date <= '2019-12-31') & E.rvol_third.notna()]
    pick = sub.iloc[np.linspace(0, len(sub) - 1, 5, dtype=int)]
    cols = ['date', 'sec', 'n_today', 'ref_counts', 'rvol', 'q_lo', 'q_hi', 'rvol_third']
    out = pick[cols].to_dict('records')
    print(json.dumps(out, indent=1))
    return out


def stage_run():
    if os.path.exists(RES_PATH):
        sys.exit(f'{RES_PATH} already exists; this look is spent')
    B, S = load_all()
    look = T.log_look(6, 'row 420 burst by time of day and relative volume: one pass', f'{T.FIRST}..{T.LAST}')
    E, D_early = collect_events(B, S, compute_outcomes=True)

    # Drop list column ref_counts before saving parquet
    E_save = E.drop(columns=['ref_counts'])
    E_save.to_parquet(EVT_PATH, index=False)

    tests = run_six_tests(E, include_halves=True)

    # Description (means and counts only)
    y20_by_tod = (
        E.groupby('tod')['y20']
        .agg(n='count', mean_adr='mean')
        .round(5)
        .reset_index()
        .to_dict('records')
    )
    mid_df = E[E.rvol_third == 'MID']
    mid_third = dict(
        n=int(len(mid_df)),
        y20_mean_adr=round(float(mid_df.y20.mean()), 5),
        yclose_mean_adr=round(float(mid_df.yclose.mean()), 5),
    )
    tod_x_rvol = (
        E[E.rvol_third.notna()]
        .groupby(['tod', 'rvol_third'])['yclose']
        .agg(n='count', mean_adr='mean')
        .round(5)
        .reset_index()
        .to_dict('records')
    )
    by_direction = (
        E.groupby('d')[['y20', 'yclose']]
        .agg(['count', 'mean'])
        .round(5)
    )
    by_dir_dict = {
        str(int(d_val)): dict(
            n=int(by_direction.loc[d_val, ('yclose', 'count')]),
            y20_mean_adr=float(by_direction.loc[d_val, ('y20', 'mean')]),
            yclose_mean_adr=float(by_direction.loc[d_val, ('yclose', 'mean')]),
        )
        for d_val in by_direction.index
    }
    abs_yclose_by_rvol = (
        E[E.rvol_third.notna()]
        .assign(abs_yclose=lambda df: df.yclose.abs())
        .groupby('rvol_third')['abs_yclose']
        .agg(n='count', mean_abs_adr='mean')
        .round(5)
        .reset_index()
        .to_dict('records')
    )
    early_0935_1000 = dict(
        n=int(len(D_early)),
        sessions=int(D_early.date.nunique()) if len(D_early) else 0,
        y20_mean_adr=round(float(D_early.y20.mean()), 5) if len(D_early) else None,
        yclose_mean_adr=round(float(D_early.yclose.mean()), 5) if len(D_early) else None,
    )

    res = dict(
        look=look,
        window=[T.FIRST, T.LAST],
        events=int(len(E)),
        sessions=int(E.date.nunique()),
        tests=tests,
        describe=dict(
            y20_by_tod=y20_by_tod,
            mid_third=mid_third,
            tod_x_rvol_yclose=tod_x_rvol,
            by_direction=by_dir_dict,
            mean_abs_yclose_by_rvol=abs_yclose_by_rvol,
            early_0935_1000=early_0935_1000,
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
        sys.exit('usage: tape_burst_when.py counts | null | handcheck | run')
