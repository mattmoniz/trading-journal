"""Register row 422: STANDOUT BURSTS ONLY ON THE 500-VOLUME TAPE.
Prereg: docs/TAPE_BURST_PREREG_20261209.md, section 'Addendum, row 422'; family tape_burst_20261209.

Reuses tape_burst.py (signals, mean_test, log_look, adr20, V.holm, constants) without modifying it.
Stages: counts (outcome-blind) | null (200-rep noise null) | handcheck (5 cash standouts from 2019) | run (one pass, 2016-10-03..2025-05-16).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/tape_burst_standout.py counts|null|handcheck|run
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tape_burst as T  # noqa: E402

RES_PATH = os.path.join(T.OUTD, 'result_standout.json')
EVT_PATH = os.path.join(T.OUTD, 'standout_events.parquet')

HALF_SPLIT = '2021-01-01'
REF_SESS = 5
Q_SPEED = 0.95
Q_TILT = 0.90

SCHED_SECS = (52200.0, 57600.0, 72000.0)  # 08:30, 10:00, 14:00 ET in sec since 18:00 ET
SCHED_WIN_S = 120.0

# Clock in seconds since 18:00 ET
GLX_SEG_HI_S = 55800.0   # overnight segment: sec < 55800
CASH_SEG_LO_S = 55800.0  # cash segment: 55800 <= sec < 79200
CASH_SEG_HI_S = 79200.0

CASH_TEST_LO_S = 57600.0   # 10:00 ET
CASH_TEST_HI_S = 77400.0   # 15:30 ET
CASH_CLOSE_S = 79140.0     # 15:59 ET

GLX_TEST_LO_S = 7200.0     # 20:00 ET
GLX_TEST_HI_S = 54000.0    # 09:00 ET

PATH_PRE = 30
PATH_POST = 40

HURDLE_Y20 = 0.012
HURDLE_END = 0.03


def _two_sided_from_one(p_one):
    if p_one is None or not np.isfinite(p_one):
        return None
    return float(2.0 * min(p_one, 1.0 - p_one))


def _same_sign(a, b, c):
    if a is None or b is None or c is None:
        return False
    return (a > 0 and b > 0 and c > 0) or (a < 0 and b < 0 and c < 0)


def _sec_to_et_str(sec):
    """Format seconds-since-18:00-ET as HH:MM:SS.ss ET."""
    sec_mod = float(sec) % 86400.0
    total_et = (sec_mod + 18.0 * 3600.0) % 86400.0
    hh = int(total_et // 3600.0)
    mm = int((total_et % 3600.0) // 60.0)
    ss = total_et % 60.0
    return f'{hh:02d}:{mm:02d}:{ss:05.2f}'


def load_signals():
    """Load bars500.parquet [FIRST..LAST] and compute T.signals in one call."""
    B = pd.read_parquet(T.BARS)
    B = B[(B.date >= T.FIRST) & (B.date <= T.LAST)].reset_index(drop=True)
    S = T.signals(B, T.adr20())
    return S


def collect_events(S, compute_outcomes=False, compute_paths=False):
    """Collect STANDOUT events for cash and overnight segments using strictly prior 5-session references."""
    sess_groups = [(d, g.reset_index(drop=True)) for d, g in S.groupby('date', sort=True)]

    # Pre-extract non-NaN speed and abs(share) arrays per session and segment
    seg_refs = []
    for d, g in sess_groups:
        sec = g.sec.to_numpy(float)
        spd = g.speed.to_numpy(float)
        shr = g.share.to_numpy(float)

        m_cash = (sec >= CASH_SEG_LO_S) & (sec < CASH_SEG_HI_S)
        m_glx = sec < GLX_SEG_HI_S

        seg_refs.append({
            'cash_spd': spd[m_cash & np.isfinite(spd)],
            'cash_tlt': np.abs(shr[m_cash & np.isfinite(shr)]),
            'glx_spd': spd[m_glx & np.isfinite(spd)],
            'glx_tlt': np.abs(shr[m_glx & np.isfinite(shr)]),
        })

    cash_rows = []
    glx_rows = []
    cash_paths = []
    eligible_sessions = {'cash': 0, 'overnight': 0}
    total_sessions = len(sess_groups)

    for k, (d, g) in enumerate(sess_groups):
        if k < REF_SESS:
            continue

        prior_refs = seg_refs[k - REF_SESS:k]

        sec = g.sec.to_numpy(float)
        o = g.o.to_numpy(float)
        c = g.c.to_numpy(float)
        dd = g.d.to_numpy(float)
        ok = g.ok.to_numpy(bool)
        spd = g.speed.to_numpy(float)
        shr = g.share.to_numpy(float)
        ctx = g.ctx.to_numpy()
        A = float(g.adr.iloc[0])
        n = len(g)

        # --- Cash segment ---
        c_spd_pools = [r['cash_spd'] for r in prior_refs]
        c_tlt_pools = [r['cash_tlt'] for r in prior_refs]
        if all(len(p) > 0 for p in c_spd_pools) and all(len(p) > 0 for p in c_tlt_pools):
            eligible_sessions['cash'] += 1
            ref_speed95 = float(np.quantile(np.concatenate(c_spd_pools), Q_SPEED))
            ref_tilt90 = float(np.quantile(np.concatenate(c_tlt_pools), Q_TILT))

            jc = int(np.searchsorted(sec, CASH_CLOSE_S, side='right')) - 1
            flag_cash = (
                ok
                & (spd >= ref_speed95)
                & (np.abs(shr) >= ref_tilt90)
                & (dd != 0)
                & (sec >= CASH_TEST_LO_S)
                & (sec <= CASH_TEST_HI_S)
            )
            nxt = -1e18
            for i in np.flatnonzero(flag_cash):
                if sec[i] < nxt or i + 20 >= n or jc <= i + 1:
                    continue
                nxt = sec[i] + T.GAP_S
                row = dict(
                    segment='cash',
                    date=d,
                    bar_idx=int(i),
                    sec=float(sec[i]),
                    scheduled=bool(any(abs(sec[i] - s0) <= SCHED_WIN_S for s0 in SCHED_SECS)),
                    d=float(dd[i]),
                    ctx=str(ctx[i]),
                    adr=A,
                    speed=float(spd[i]),
                    share=float(shr[i]),
                    exp_speed=float(np.exp(spd[i])),
                    heavy_share=float(0.5 + abs(shr[i])),
                    ref_speed95=ref_speed95,
                    ref_tilt90=ref_tilt90,
                )
                if compute_outcomes:
                    entry = float(o[i + 1])
                    row['y20'] = float(dd[i] * (c[i + 20] - entry) / A)
                    row['yclose'] = float(dd[i] * (c[jc] - entry) / A)
                if compute_paths and (i - PATH_PRE >= 0) and (i + PATH_POST < n):
                    cash_paths.append(dd[i] * (c[i - PATH_PRE:i + PATH_POST + 1] - c[i]) / A)
                cash_rows.append(row)

        # --- Overnight segment ---
        g_spd_pools = [r['glx_spd'] for r in prior_refs]
        g_tlt_pools = [r['glx_tlt'] for r in prior_refs]
        if all(len(p) > 0 for p in g_spd_pools) and all(len(p) > 0 for p in g_tlt_pools):
            eligible_sessions['overnight'] += 1
            ref_speed95_g = float(np.quantile(np.concatenate(g_spd_pools), Q_SPEED))
            ref_tilt90_g = float(np.quantile(np.concatenate(g_tlt_pools), Q_TILT))

            j9 = int(np.searchsorted(sec, GLX_SEG_HI_S, side='left')) - 1
            flag_glx = (
                ok
                & (spd >= ref_speed95_g)
                & (np.abs(shr) >= ref_tilt90_g)
                & (dd != 0)
                & (sec >= GLX_TEST_LO_S)
                & (sec <= GLX_TEST_HI_S)
            )
            nxt = -1e18
            for i in np.flatnonzero(flag_glx):
                if sec[i] < nxt or i + 20 >= n or sec[i + 20] >= GLX_SEG_HI_S or j9 <= i + 1:
                    continue
                nxt = sec[i] + T.GAP_S
                row = dict(
                    segment='overnight',
                    date=d,
                    bar_idx=int(i),
                    sec=float(sec[i]),
                    scheduled=bool(any(abs(sec[i] - s0) <= SCHED_WIN_S for s0 in SCHED_SECS)),
                    d=float(dd[i]),
                    ctx=str(ctx[i]),
                    adr=A,
                    speed=float(spd[i]),
                    share=float(shr[i]),
                    exp_speed=float(np.exp(spd[i])),
                    heavy_share=float(0.5 + abs(shr[i])),
                    ref_speed95=ref_speed95_g,
                    ref_tilt90=ref_tilt90_g,
                )
                if compute_outcomes:
                    entry = float(o[i + 1])
                    row['y20'] = float(dd[i] * (c[i + 20] - entry) / A)
                    row['y0930'] = float(dd[i] * (c[j9] - entry) / A)
                glx_rows.append(row)

    E_cash = pd.DataFrame(cash_rows)
    E_glx = pd.DataFrame(glx_rows)
    meta = dict(total_sessions=total_sessions, eligible_sessions=eligible_sessions)
    P_cash = np.array(cash_paths) if cash_paths else np.empty((0, PATH_PRE + PATH_POST + 1))
    return E_cash, E_glx, meta, P_cash


def _seg_blind_summary(df, n_eligible):
    n_ev = int(len(df))
    n_sess_with = int(df.date.nunique()) if n_ev else 0
    if n_ev:
        es_q = df.exp_speed.quantile([0.25, 0.50, 0.75])
        hs_q = df.heavy_share.quantile([0.25, 0.50, 0.75])
        speed_stats = dict(
            p25=round(float(es_q.loc[0.25]), 4),
            median=round(float(es_q.loc[0.50]), 4),
            p75=round(float(es_q.loc[0.75]), 4),
        )
        tilt_stats = dict(
            p25=round(float(hs_q.loc[0.25]), 4),
            median=round(float(hs_q.loc[0.50]), 4),
            p75=round(float(hs_q.loc[0.75]), 4),
        )
    else:
        speed_stats = dict(p25=None, median=None, p75=None)
        tilt_stats = dict(p25=None, median=None, p75=None)

    return dict(
        events=n_ev,
        eligible_sessions=int(n_eligible),
        sessions_with_event=n_sess_with,
        events_per_session=round(n_ev / n_eligible, 4) if n_eligible else None,
        share_sessions_with_none=round(1.0 - (n_sess_with / n_eligible), 4) if n_eligible else None,
        exp_speed=speed_stats,
        heavy_side_share=tilt_stats,
    )


def run_four_tests(E_cash, E_glx, include_halves=True):
    specs = (
        ('CASH_y20', E_cash, 'y20', HURDLE_Y20),
        ('CASH_yclose', E_cash, 'yclose', HURDLE_END),
        ('GLX_y20', E_glx, 'y20', HURDLE_Y20),
        ('GLX_y0930', E_glx, 'y0930', HURDLE_END),
    )
    tests = {}
    for name, df, col, _ in specs:
        r = T.mean_test(df, col, 1.0)
        r['p_two'] = _two_sided_from_one(r.get('p'))
        if include_halves:
            h1 = T.mean_test(df[df.date < HALF_SPLIT], col, 1.0)
            h1['p_two'] = _two_sided_from_one(h1.get('p'))
            h2 = T.mean_test(df[df.date >= HALF_SPLIT], col, 1.0)
            h2['p_two'] = _two_sided_from_one(h2.get('p'))
            r['parts'] = [h1, h2]
        tests[name] = r

    keys = [s[0] for s in specs]
    ps = [tests[k]['p_two'] if tests[k].get('p_two') is not None else 1.0 for k in keys]
    for (name, _, _, hurdle), hp in zip(specs, T.V.holm(ps)):
        r = tests[name]
        r['holm_p'] = float(hp)
        if include_halves:
            w = r.get('mean_adr')
            p0 = r['parts'][0].get('mean_adr')
            p1 = r['parts'][1].get('mean_adr')
            r['passes'] = bool(
                hp < 0.05
                and _same_sign(w, p0, p1)
                and w is not None
                and abs(w) >= hurdle
            )
    return tests


def stage_counts():
    S = load_signals()
    E_cash, E_glx, meta, _ = collect_events(S, compute_outcomes=False, compute_paths=False)

    sess_dates = sorted(S.date.unique())[REF_SESS:]
    n_h1_sess = sum(1 for d in sess_dates if d < HALF_SPLIT)
    n_h2_sess = sum(1 for d in sess_dates if d >= HALF_SPLIT)

    out = dict(
        total_sessions=meta['total_sessions'],
        eligible_sessions=meta['eligible_sessions'],
        cash=_seg_blind_summary(E_cash, meta['eligible_sessions']['cash']),
        overnight=_seg_blind_summary(E_glx, meta['eligible_sessions']['overnight']),
        by_half=dict(
            before_2021=dict(
                cash=_seg_blind_summary(E_cash[E_cash.date < HALF_SPLIT], n_h1_sess),
                overnight=_seg_blind_summary(E_glx[E_glx.date < HALF_SPLIT], n_h1_sess),
            ),
            from_2021=dict(
                cash=_seg_blind_summary(E_cash[E_cash.date >= HALF_SPLIT], n_h2_sess),
                overnight=_seg_blind_summary(E_glx[E_glx.date >= HALF_SPLIT], n_h2_sess),
            ),
        ),
    )
    print(json.dumps(out, indent=1))
    return out


def stage_null(n_reps=200):
    S = load_signals()
    E_cash, E_glx, _, _ = collect_events(S, compute_outcomes=False, compute_paths=False)
    rng = np.random.default_rng(20261209)
    keys = ['CASH_y20', 'CASH_yclose', 'GLX_y20', 'GLX_y0930']
    hits = {k: 0 for k in keys}
    n_c = len(E_cash)
    n_g = len(E_glx)
    for _ in range(n_reps):
        E_cash['y20'] = rng.normal(0.0, 0.1, size=n_c)
        E_cash['yclose'] = rng.normal(0.0, 0.1, size=n_c)
        E_glx['y20'] = rng.normal(0.0, 0.1, size=n_g)
        E_glx['y0930'] = rng.normal(0.0, 0.1, size=n_g)
        res = run_four_tests(E_cash, E_glx, include_halves=False)
        for k in keys:
            p_two = res[k].get('p_two')
            if p_two is not None and p_two < 0.05:
                hits[k] += 1
    out = dict(reps=n_reps, cash_events=n_c, overnight_events=n_g, hits_p_lt_005=hits)
    print(json.dumps(out, indent=1))
    return out


def stage_handcheck():
    S = load_signals()
    E_cash, _, _, _ = collect_events(S, compute_outcomes=False, compute_paths=False)
    sub = E_cash[(E_cash.date >= '2019-01-01') & (E_cash.date <= '2019-12-31')].reset_index(drop=True)
    if len(sub) < 5:
        sys.exit(f'Only {len(sub)} cash standouts in 2019; need 5')
    pick = sub.iloc[np.linspace(0, len(sub) - 1, 5, dtype=int)]
    dates_needed = set(pick.date.tolist())
    sess_map = {d: g.reset_index(drop=True) for d, g in S[S.date.isin(dates_needed)].groupby('date', sort=False)}

    records = []
    for row in pick.itertuples(index=False):
        g = sess_map[row.date]
        i = int(row.bar_idx)
        d3 = g.dur.rolling(T.W).sum()
        usual_3bar = float(d3.shift(1).rolling(T.REF, min_periods=T.REF_MIN).median().iloc[i])
        records.append(dict(
            date=row.date,
            sec=round(float(row.sec), 2),
            et_time=_sec_to_et_str(row.sec),
            d=int(row.d),
            bar_durs_s=[round(float(g.dur.iloc[j]), 3) for j in (i - 2, i - 1, i)],
            sum_3bar_dur_s=round(float(d3.iloc[i]), 3),
            usual_3bar_time_s=round(usual_3bar, 3),
            exp_speed=round(float(row.exp_speed), 3),
            bar_up_vol=[round(float(g.up.iloc[j]), 1) for j in (i - 2, i - 1, i)],
            bar_dn_vol=[round(float(g.dn.iloc[j]), 1) for j in (i - 2, i - 1, i)],
            heavy_side_share=round(float(row.heavy_share), 4),
            ref_speed95=round(float(row.ref_speed95), 4),
            ref_tilt90=round(float(row.ref_tilt90), 4),
        ))
    print(json.dumps(records, indent=1))
    return records


def _seg_outcome_desc(df, outcome_cols):
    by_ctx = (
        df.groupby('ctx')['y20']
        .agg(n='count', mean_adr='mean')
        .round(5)
        .reset_index()
        .to_dict('records')
    )
    by_d = (
        df.groupby('d')['y20']
        .agg(n='count', mean_adr='mean')
        .round(5)
        .reset_index()
        .to_dict('records')
    )
    by_scheduled = {}
    for flag, label in ((True, 'scheduled'), (False, 'not_scheduled')):
        sub = df[df['scheduled'] == flag]
        entry = {'n': int(len(sub))}
        for col in outcome_cols:
            entry[f'{col}_mean'] = round(float(sub[col].mean()), 5) if len(sub) else None
        by_scheduled[label] = entry
    return dict(by_ctx=by_ctx, by_d=by_d, by_scheduled=by_scheduled)


def stage_run():
    if os.path.exists(RES_PATH):
        sys.exit(f'{RES_PATH} already exists; this look is spent')
    S = load_signals()
    look = T.log_look(4, 'row 422 standout bursts only: cash and overnight, one pass', '2016-10-03..2025-05-16')
    E_cash, E_glx, meta, P_cash = collect_events(S, compute_outcomes=True, compute_paths=True)

    E_all = pd.concat([E_cash, E_glx], ignore_index=True)
    E_all.to_parquet(EVT_PATH, index=False)

    tests = run_four_tests(E_cash, E_glx, include_halves=True)

    cash_desc = _seg_blind_summary(E_cash, meta['eligible_sessions']['cash'])
    cash_desc.update(_seg_outcome_desc(E_cash, ('y20', 'yclose')))

    glx_desc = _seg_blind_summary(E_glx, meta['eligible_sessions']['overnight'])
    glx_desc.update(_seg_outcome_desc(E_glx, ('y20', 'y0930')))

    if len(P_cash) > 0:
        path_cash = dict(
            n=int(len(P_cash)),
            offsets=list(range(-PATH_PRE, PATH_POST + 1)),
            mean=P_cash.mean(0).round(5).tolist(),
            se=(P_cash.std(0) / np.sqrt(len(P_cash))).round(5).tolist(),
        )
    else:
        path_cash = dict(n=0, offsets=list(range(-PATH_PRE, PATH_POST + 1)), mean=[], se=[])

    res = dict(
        look=look,
        window=[T.FIRST, T.LAST],
        params=dict(REF_SESS=REF_SESS, Q_SPEED=Q_SPEED, Q_TILT=Q_TILT, GAP_S=T.GAP_S, HURDLE_Y20=HURDLE_Y20, HURDLE_END=HURDLE_END),
        tests=tests,
        describe=dict(
            cash=cash_desc,
            overnight=glx_desc,
            cash_path=path_cash,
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
        sys.exit('usage: tape_burst_standout.py counts | null | handcheck | run')
