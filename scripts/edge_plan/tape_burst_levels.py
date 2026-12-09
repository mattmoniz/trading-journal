"""Register row 418: THE BURST AT A LEVEL THE DAY ALREADY MARKED.
Prereg: docs/TAPE_BURST_PREREG_20261209.md, section 'Addendum, row 418'; family tape_burst_20261209.

Reuses tape_burst.py (signals, mean_test, flip_p, log_look, adr20, V.holm, constants) and
breadth_xray.py (session_levels, nq_raw) without modifying them.
Stages: counts (outcome-blind) | null (40-seed random walk) | handcheck (3 BREAK + 3 BOUNCE from 2018) | run (search half, once).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/tape_burst_levels.py counts|null|handcheck|run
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

RES_PATH = os.path.join(T.OUTD, 'result_levels_disc.json')
EVT_PATH = os.path.join(T.OUTD, 'level_events_disc.parquet')
LEVEL_NAMES = ('onh', 'onl', 'pdh', 'pdl')
HURDLE = T.BAR_HURDLE  # 0.012 ADR20


def classify_burst(s, e, hi, lo, d, lvls):
    """Classify one burst against (onh, onl, pdh, pdl).
    BREAK: s and e on opposite sides of a level and d points through it.
    BOUNCE: s and e on same side, extreme on level's side within 0.25 R of level (or pierced), d away from level.
    BREAK wins over BOUNCE; first matching level in LEVEL_NAMES order breaks ties.
    """
    R = hi - lo
    if R <= 0 or d == 0:
        return 'NO_LEVEL', None, np.nan
    for name in LEVEL_NAMES:
        L = lvls.get(name, np.nan)
        if not np.isfinite(L):
            continue
        if (d > 0 and s < L < e) or (d < 0 and s > L > e):
            return 'BREAK', name, float(L)
    for name in LEVEL_NAMES:
        L = lvls.get(name, np.nan)
        if not np.isfinite(L):
            continue
        if s > L and e > L and d > 0 and lo <= L + 0.25 * R:
            return 'BOUNCE', name, float(L)
        if s < L and e < L and d < 0 and hi >= L - 0.25 * R:
            return 'BOUNCE', name, float(L)
    return 'NO_LEVEL', None, np.nan


def collect_events(S, levels_df, window=T.DISC, kind='burst', compute_outcomes=True):
    """Collect burst events in [RTH_A, RTH_B] spaced by T.BAR_GAP bars, classified against session levels."""
    rows = []
    sub = S[(S.date >= window[0]) & (S.date <= window[1])]
    for dt, g in sub.groupby('date', sort=True):
        ts = pd.Timestamp(dt)
        if ts not in levels_df.index:
            continue
        lv_row = levels_df.loc[ts]
        lvls = {k: float(lv_row[k]) if np.isfinite(lv_row[k]) else np.nan for k in LEVEL_NAMES}
        sec = g.sec.to_numpy()
        o, h, l, c = g.o.to_numpy(), g.h.to_numpy(), g.l.to_numpy(), g.c.to_numpy()
        dd = g.d.to_numpy()
        A = float(g.adr.iloc[0])
        n = len(g)
        flag = (g.fast & g.lop if kind == 'burst' else g.lop & ~g.fast).to_numpy() & g.ok.to_numpy() & (sec >= T.RTH_A) & (sec <= T.RTH_B)
        jc = int(np.searchsorted(sec, T.CLOSE_S, side='right')) - 1 if compute_outcomes else -1
        nxt = -1
        for i in np.flatnonzero(flag):
            if i < nxt or i < 2 or i + T.PATH_POST >= n:
                continue
            s, e = float(o[i - 2]), float(c[i])
            hi, lo = float(h[i - 2:i + 1].max()), float(l[i - 2:i + 1].min())
            R = hi - lo
            d = float(dd[i])
            bkind, lname, lval = classify_burst(s, e, hi, lo, d, lvls)
            nxt = i + T.BAR_GAP
            row = dict(date=dt, sec=float(sec[i]), d=d, kind=bkind, level=lname, level_val=lval,
                       s=s, e=e, hi=hi, lo=lo, R=R, adr=A)
            if compute_outcomes:
                entry = float(o[i + 1])
                j30 = int(np.searchsorted(sec, sec[i] + T.HOLD_S, side='right')) - 1
                row['y10'] = d * (float(c[i + 10]) - entry) / A
                row['y20'] = d * (float(c[i + 20]) - entry) / A
                row['y30m'] = d * (float(c[j30]) - entry) / A if j30 >= i + 1 else np.nan
                row['yclose'] = d * (float(c[jc]) - entry) / A if jc >= i + 1 else np.nan
            rows.append(row)
    return pd.DataFrame(rows)


def load_disc_signals_and_levels():
    B = pd.read_parquet(T.BARS)
    B = B[(B.date >= T.DISC[0]) & (B.date <= T.DISC[1])]
    L = X.session_levels(X.nq_raw())
    L = L.loc[(L.index >= pd.Timestamp(T.DISC[0])) & (L.index <= pd.Timestamp(T.DISC[1]))]
    S = T.signals(B, T.adr20())
    return S, L


def stage_counts():
    S, L = load_disc_signals_and_levels()
    E = collect_events(S, L, T.DISC, kind='burst', compute_outcomes=False)
    by_kind = E.kind.value_counts().to_dict()
    sess_by_kind = E.groupby('kind')['date'].nunique().to_dict()
    by_level = E[E.kind != 'NO_LEVEL'].groupby(['kind', 'level']).size().unstack(fill_value=0).to_dict('index')
    out = dict(
        total_events=len(E),
        total_sessions=int(E.date.nunique()),
        by_kind={k: int(v) for k, v in by_kind.items()},
        sessions_by_kind={k: int(v) for k, v in sess_by_kind.items()},
        by_level=by_level,
    )
    print(json.dumps(out, indent=1))
    return out


def stage_null(n_seeds=40):
    n_sess, n_bars, sub_steps = 250, 800, 20
    dates = pd.bdate_range('2017-01-02', periods=n_sess)
    date_strs = [d.strftime('%Y-%m-%d') for d in dates]
    adr = pd.Series(100.0, index=dates)
    t1_hits, t2_hits = 0, 0
    t1_ps, t2_ps = [], []
    for seed in range(n_seeds):
        rng = np.random.default_rng(1000 + seed)
        steps = rng.normal(0.0, 1.0, size=(n_sess, n_bars * sub_steps))
        path = 10000.0 + np.cumsum(steps, axis=1).reshape(n_sess, n_bars, sub_steps)
        o = np.concatenate([np.full((n_sess, 1), 10000.0), path[:, :-1, -1]], axis=1)
        h = np.maximum(o, path.max(axis=2))
        l = np.minimum(o, path.min(axis=2))
        c = path[:, :, -1]
        dur = rng.lognormal(mean=np.log(28.0), sigma=0.7, size=(n_sess, n_bars))
        sec = 54000.0 + np.cumsum(dur, axis=1)
        up = np.clip(rng.normal(250.0, 70.0, size=(n_sess, n_bars)), 0.0, float(T.VB))
        dn = float(T.VB) - up

        B = pd.DataFrame({
            'date': np.repeat(date_strs, n_bars),
            'sec': sec.ravel(),
            'dur': dur.ravel(),
            'o': o.ravel(),
            'h': h.ravel(),
            'l': l.ravel(),
            'c': c.ravel(),
            'up': up.ravel(),
            'dn': dn.ravel(),
        })
        L = pd.DataFrame({
            'onh': h[:, :100].max(axis=1),
            'onl': l[:, :100].min(axis=1),
            'pdh': np.nan,
            'pdl': np.nan,
        }, index=dates)
        S = T.signals(B, adr)
        E = collect_events(S, L, (date_strs[0], date_strs[-1]), kind='burst', compute_outcomes=True)
        r1 = T.mean_test(E[E.kind == 'BREAK'], 'y20', 1.0)
        r2 = T.mean_test(E[E.kind == 'BOUNCE'], 'y20', 1.0)
        p1, p2 = r1.get('p'), r2.get('p')
        if p1 is not None and p1 < 0.05:
            t1_hits += 1
        if p2 is not None and p2 < 0.05:
            t2_hits += 1
        t1_ps.append(p1)
        t2_ps.append(p2)
    out = dict(
        seeds=n_seeds,
        t1_break_p_lt_005=t1_hits,
        t2_bounce_p_lt_005=t2_hits,
        t1_valid_seeds=sum(p is not None for p in t1_ps),
        t2_valid_seeds=sum(p is not None for p in t2_ps),
    )
    print(json.dumps(out, indent=1))
    return out


def stage_handcheck():
    S, L = load_disc_signals_and_levels()
    E = collect_events(S, L, ('2018-01-01', '2018-12-31'), kind='burst', compute_outcomes=False)
    cols = ['date', 'sec', 's', 'e', 'R', 'd', 'kind', 'level', 'level_val']
    brk = E[E.kind == 'BREAK'][cols].head(3)
    bnc = E[E.kind == 'BOUNCE'][cols].head(3)
    out = dict(BREAK=brk.to_dict('records'), BOUNCE=bnc.to_dict('records'))
    print(json.dumps(out, indent=1))
    return out


def stage_run():
    if os.path.exists(RES_PATH):
        sys.exit(f'{RES_PATH} already exists; this look is spent')
    S, L = load_disc_signals_and_levels()
    look = T.log_look(2, 'row 418 burst at a level: break / bounce, next 20 bars, search half', f'{T.DISC[0]}..{T.DISC[1]}')
    E = collect_events(S, L, T.DISC, kind='burst', compute_outcomes=True)
    E.to_parquet(EVT_PATH, index=False)

    split = T.SPLIT['disc']
    no_lvl = T.mean_test(E[E.kind == 'NO_LEVEL'], 'y20', 1.0)
    tests = {}
    for tname, kname in (('T1_break_continues', 'BREAK'), ('T2_bounce_continues', 'BOUNCE')):
        D = E[E.kind == kname]
        r = T.mean_test(D, 'y20', 1.0)
        r['parts'] = [
            T.mean_test(D[D.date < split], 'y20', 1.0),
            T.mean_test(D[D.date >= split], 'y20', 1.0),
        ]
        r['flip_placebo_p'] = T.flip_p(D, 'y20', 1.0) if len(D) > 30 else None
        r['diff_vs_no_level'] = round(r['mean_adr'] - no_lvl['mean_adr'], 4) if (r['mean_adr'] is not None and no_lvl['mean_adr'] is not None) else None
        tests[tname] = r
    ps = [tests[k]['p'] if tests[k].get('p') is not None else 1.0 for k in tests]
    for k, hp in zip(tests, T.V.holm(ps)):
        tests[k]['holm_p'] = float(hp)
        r = tests[k]
        p0, p1 = r['parts'][0].get('mean_adr'), r['parts'][1].get('mean_adr')
        r['passes_search_half'] = bool(
            hp < 0.05
            and p0 is not None and p0 > 0
            and p1 is not None and p1 > 0
            and r['flip_placebo_p'] is not None and r['flip_placebo_p'] < 0.05
            and r['mean_adr'] is not None and r['mean_adr'] >= HURDLE
            and r['diff_vs_no_level'] is not None and r['diff_vs_no_level'] > 0
        )

    ycols = ['y10', 'y20', 'y30m', 'yclose']
    by_kind = E.groupby('kind')[ycols].agg(['count', 'mean']).round(5)
    by_kind_dict = {
        k: {yc: dict(n=int(by_kind.loc[k, (yc, 'count')]), mean_adr=float(by_kind.loc[k, (yc, 'mean')])) for yc in ycols}
        for k in by_kind.index
    }
    by_level = E[E.kind != 'NO_LEVEL'].groupby(['kind', 'level'])[ycols].mean().round(5).reset_index().to_dict('records')
    by_dir = E.groupby(['kind', 'd'])[ycols].mean().round(5).reset_index().to_dict('records')

    L_evt = collect_events(S, L, T.DISC, kind='lop', compute_outcomes=True)
    lop_means = L_evt.groupby('kind')[ycols].agg(['count', 'mean']).round(5)
    lop_dict = {
        k: {yc: dict(n=int(lop_means.loc[k, (yc, 'count')]), mean_adr=float(lop_means.loc[k, (yc, 'mean')])) for yc in ycols}
        for k in lop_means.index
    }

    res = dict(
        look=look,
        window=T.DISC,
        hurdle_adr=HURDLE,
        events=len(E),
        sessions=int(E.date.nunique()),
        counts=E.kind.value_counts().to_dict(),
        no_level_y20=no_lvl,
        tests=tests,
        describe=dict(
            by_kind=by_kind_dict,
            by_level=by_level,
            by_direction=by_dir,
            control_lopsided_not_fast=lop_dict,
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
        sys.exit('usage: tape_burst_levels.py counts | null | handcheck | run')
