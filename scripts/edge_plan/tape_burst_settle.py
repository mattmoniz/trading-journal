"""Register row 423: STANDOUT BURST, SETTLE, THEN ANCHORED DELTA / VWAP DIRECTION.
Prereg: docs/TAPE_BURST_PREREG_20261209.md, section 'Addendum, row 423'; family tape_burst_20261209.

Reuses tape_burst.py (signals, mean_test, log_look, adr20, V.holm, constants) and
tape_burst_standout.py (collect_events for outcome-blind standout selection) without modifying them.
Stages: counts (outcome-blind) | null (200-rep noise null) | handcheck (4 events in 2025-03..2025-05) | run (one pass, 2016-10-03..2025-05-16).
Usage: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/tape_burst_settle.py counts|null|handcheck|run
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tape_burst as T  # noqa: E402
import tape_burst_standout as BS  # noqa: E402

RES_PATH = os.path.join(T.OUTD, 'result_settle.json')
EVT_PATH = os.path.join(T.OUTD, 'settle_events.parquet')

HALF_SPLIT = '2021-01-01'
SETTLE_MAX_BARS = 40
K_DEFAULT = 20
HURDLE_CLOSE = 0.03
NO_BURST_GAP_S = 1800.0


def _build_session_map(S):
    return {d: g.reset_index(drop=True) for d, g in S.groupby('date', sort=True)}


def _settle_and_anchor(g, i, K, close_sec, entry_max_sec, inclusive_close=True):
    """Outcome-blind settle + anchor calculation for burst bar i in session DataFrame g."""
    sec = g.sec.to_numpy(float)
    spd = g.speed.to_numpy(float)
    buy = g.buy.to_numpy(float)
    h = g.h.to_numpy(float)
    l = g.l.to_numpy(float)
    c = g.c.to_numpy(float)
    o = g.o.to_numpy(float)
    n = len(g)

    # First bar j in i+1..i+40 with finite speed[j] <= 0
    s = None
    j_end = min(i + SETTLE_MAX_BARS, n - 1)
    for j in range(i + 1, j_end + 1):
        if np.isfinite(spd[j]) and spd[j] <= 0.0:
            s = j
            break
    if s is None:
        return None, 'no_settle'

    if s + K + 1 >= n:
        return None, 'late_entry'

    if inclusive_close:
        jc = int(np.searchsorted(sec, close_sec, side='right')) - 1
    else:
        jc = int(np.searchsorted(sec, close_sec, side='left')) - 1

    if sec[s + K] > entry_max_sec or jc <= s + K + 1:
        return None, 'late_entry'

    sl = slice(s + 1, s + K + 1)
    bar_deltas = 2.0 * buy[sl] - float(T.VB)
    AD = float(np.sum(bar_deltas))
    D = float(np.sign(AD))
    if D == 0.0:
        return None, 'd_zero'

    AV = float(np.mean((h[sl] + l[sl] + c[sl]) / 3.0))
    c_end = float(c[s + K])
    PM = float(np.sign(c_end - float(c[s])))
    VW = float(np.sign(c_end - AV))
    e = float(o[s + K + 1])

    info = dict(
        i=int(i),
        s=int(s),
        bars_to_settle=int(s - i),
        burst_sec=float(sec[i]),
        settle_sec=float(sec[s]),
        anchor_end_sec=float(sec[s + K]),
        entry_bar_sec=float(sec[s + K + 1]),
        jc=int(jc),
        AD=AD,
        AV=AV,
        c_s=float(c[s]),
        c_end=c_end,
        D=D,
        PM=PM,
        VW=VW,
        e=e,
    )
    return info, 'ok'


def _compute_outcomes_row(g, info, A, K=K_DEFAULT):
    """Compute outcomes for an already-selected event."""
    c = g.c.to_numpy(float)
    h = g.h.to_numpy(float)
    l = g.l.to_numpy(float)
    s = info['s']
    jc = info['jc']
    D = info['D']
    e = info['e']
    j0 = s + K + 1

    yclose = float(D * (c[jc] - e) / A)
    j40 = s + K + 40
    y40 = float(D * (c[j40] - e) / A) if j40 <= jc else np.nan

    exc_hi = D * (h[j0:jc + 1] - e) / A
    exc_lo = D * (l[j0:jc + 1] - e) / A
    mfe = float(max(np.max(exc_hi), np.max(exc_lo)))
    mae = float(min(np.min(exc_hi), np.min(exc_lo)))
    return dict(yclose=yclose, y40=y40, mfe=mfe, mae=mae)


def collect_settle_events(S, E_standout, K=K_DEFAULT, close_sec=BS.CASH_CLOSE_S,
                          entry_max_sec=BS.CASH_TEST_HI_S, inclusive_close=True,
                          compute_outcomes=False):
    """Build settle+anchor event table from standout bursts (cash or overnight)."""
    sess_map = _build_session_map(S)
    rows = []
    counts = dict(standouts=int(len(E_standout)), no_settle=0, late_entry=0, d_zero=0, kept=0)

    for ev in E_standout.itertuples(index=False):
        g = sess_map[ev.date]
        info, status = _settle_and_anchor(
            g, int(ev.bar_idx), K=K, close_sec=close_sec,
            entry_max_sec=entry_max_sec, inclusive_close=inclusive_close,
        )
        if status != 'ok':
            counts[status] += 1
            continue
        counts['kept'] += 1
        row = dict(
            date=ev.date,
            adr=float(ev.adr),
            burst_d=float(ev.d),
            ctx=str(ev.ctx),
            scheduled=bool(ev.scheduled),
            **info,
        )
        if compute_outcomes:
            row.update(_compute_outcomes_row(g, info, float(ev.adr), K=K))
        rows.append(row)

    return pd.DataFrame(rows), counts


def run_three_tests(E, include_halves=True):
    """Run R1, R2, R3 one-sided tests with Holm correction over the three."""
    specs = (
        ('R1_all', E),
        ('R2_vw_agrees', E[E.VW == E.D]),
        ('R3_delta_against_price', E[(E.PM != 0.0) & (E.PM != E.D)]),
    )
    tests = {}
    for name, df in specs:
        r = T.mean_test(df, 'yclose', 1.0)
        if include_halves:
            h1 = T.mean_test(df[df.date < HALF_SPLIT], 'yclose', 1.0)
            h2 = T.mean_test(df[df.date >= HALF_SPLIT], 'yclose', 1.0)
            r['parts'] = [h1, h2]
        tests[name] = r

    keys = [s[0] for s in specs]
    ps = [tests[k]['p'] if tests[k].get('p') is not None else 1.0 for k in keys]
    for k, hp in zip(keys, T.V.holm(ps)):
        r = tests[k]
        r['holm_p'] = float(hp)
        if include_halves:
            w = r.get('mean_adr')
            p0 = r['parts'][0].get('mean_adr')
            p1 = r['parts'][1].get('mean_adr')
            r['passes'] = bool(
                hp < 0.05
                and p0 is not None and p0 > 0
                and p1 is not None and p1 > 0
                and w is not None and w >= HURDLE_CLOSE
            )
    return tests


def _blind_summary(E, counts):
    n = int(len(E))
    n_h1 = int((E.date < HALF_SPLIT).sum()) if n else 0
    n_h2 = int((E.date >= HALF_SPLIT).sum()) if n else 0
    r2_n = int((E.VW == E.D).sum()) if n else 0
    r3_n = int(((E.PM != 0.0) & (E.PM != E.D)).sum()) if n else 0
    pm_ne_d_n = int((E.PM != E.D).sum()) if n else 0
    q = E.bars_to_settle.quantile([0.25, 0.50, 0.75]) if n else pd.Series({0.25: np.nan, 0.50: np.nan, 0.75: np.nan})
    denom_settle = counts['standouts']
    return dict(
        standout_bursts=counts['standouts'],
        skipped_no_settle=counts['no_settle'],
        skipped_late_entry=counts['late_entry'],
        dropped_d_zero=counts['d_zero'],
        share_skipped_no_settle=round(counts['no_settle'] / denom_settle, 4) if denom_settle else None,
        events_R1=n,
        events_R2_vw_agrees=r2_n,
        events_R3_delta_against_price=r3_n,
        per_half=dict(before_2021=n_h1, from_2021=n_h2),
        settle_bars_quartiles=dict(
            p25=float(q.loc[0.25]) if n else None,
            median=float(q.loc[0.50]) if n else None,
            p75=float(q.loc[0.75]) if n else None,
        ),
        share_vw_eq_d=round(r2_n / n, 4) if n else None,
        share_pm_ne_d_incl_zero=round(pm_ne_d_n / n, 4) if n else None,
        share_pm_ne_d_nonzero=round(r3_n / n, 4) if n else None,
    )


def _no_burst_anchor(S, E_cash_standout, E_r1):
    """For each R1 event, use nearest bar on previous session to settle_sec if no standout within 1800s."""
    sess_dates = sorted(S.date.unique())
    date_to_idx = {d: idx for idx, d in enumerate(sess_dates)}
    sess_map = _build_session_map(S)
    standout_secs_by_date = {
        d: g.sec.to_numpy(float) for d, g in E_cash_standout.groupby('date', sort=False)
    }

    rows = []
    skipped = dict(no_prev_sess=0, near_standout=0, late_or_short=0, d_zero=0)
    for ev in E_r1.itertuples(index=False):
        idx = date_to_idx.get(ev.date, -1)
        if idx <= BS.REF_SESS:
            skipped['no_prev_sess'] += 1
            continue
        prev_d = sess_dates[idx - 1]
        g_prev = sess_map[prev_d]
        sec_p = g_prev.sec.to_numpy(float)
        if len(sec_p) == 0:
            skipped['no_prev_sess'] += 1
            continue
        s_fake = int(np.argmin(np.abs(sec_p - ev.settle_sec)))
        st_secs = standout_secs_by_date.get(prev_d)
        if st_secs is not None and np.any(np.abs(st_secs - sec_p[s_fake]) <= NO_BURST_GAP_S):
            skipped['near_standout'] += 1
            continue

        n_p = len(g_prev)
        jc_p = int(np.searchsorted(sec_p, BS.CASH_CLOSE_S, side='right')) - 1
        if s_fake + K_DEFAULT + 1 >= n_p or sec_p[s_fake + K_DEFAULT] > BS.CASH_TEST_HI_S or jc_p <= s_fake + K_DEFAULT + 1:
            skipped['late_or_short'] += 1
            continue

        buy_p = g_prev.buy.to_numpy(float)
        AD = float(np.sum(2.0 * buy_p[s_fake + 1:s_fake + K_DEFAULT + 1] - float(T.VB)))
        D = float(np.sign(AD))
        if D == 0.0:
            skipped['d_zero'] += 1
            continue

        o_p = g_prev.o.to_numpy(float)
        c_p = g_prev.c.to_numpy(float)
        A_p = float(g_prev.adr.iloc[0])
        e_p = float(o_p[s_fake + K_DEFAULT + 1])
        yclose = float(D * (c_p[jc_p] - e_p) / A_p)
        rows.append(dict(date=prev_d, adr=A_p, yclose=yclose))

    df = pd.DataFrame(rows)
    res = T.mean_test(df, 'yclose', 1.0) if len(df) else dict(n=0, mean_adr=None, t=None)
    res['skipped'] = skipped
    return res


def stage_counts():
    S = BS.load_signals()
    E_cash_st, _, _, _ = BS.collect_events(S, compute_outcomes=False, compute_paths=False)
    E, counts = collect_settle_events(S, E_cash_st, compute_outcomes=False)
    out = _blind_summary(E, counts)
    print(json.dumps(out, indent=1))
    return out


def stage_null(n_reps=200):
    S = BS.load_signals()
    E_cash_st, _, _, _ = BS.collect_events(S, compute_outcomes=False, compute_paths=False)
    E, _ = collect_settle_events(S, E_cash_st, compute_outcomes=False)
    rng = np.random.default_rng(20261209)
    keys = ['R1_all', 'R2_vw_agrees', 'R3_delta_against_price']
    hits = {k: 0 for k in keys}
    n_ev = len(E)
    for _ in range(n_reps):
        E['yclose'] = rng.normal(0.0, 0.3, size=n_ev)
        res = run_three_tests(E, include_halves=False)
        for k in keys:
            p = res[k].get('p')
            if p is not None and p < 0.05:
                hits[k] += 1
    out = dict(reps=n_reps, events=n_ev, hits_one_sided_p_lt_005=hits)
    print(json.dumps(out, indent=1))
    return out


def stage_handcheck():
    S = BS.load_signals()
    E_cash_st, _, _, _ = BS.collect_events(S, compute_outcomes=False, compute_paths=False)
    E, _ = collect_settle_events(S, E_cash_st, compute_outcomes=False)
    sub = E[(E.date >= '2025-03-01') & (E.date <= '2025-05-31')].reset_index(drop=True)
    if len(sub) < 4:
        sys.exit(f'Only {len(sub)} events in 2025-03..2025-05; need 4')

    chosen_idx = []
    for target_d, target_sec in (('2025-05-01', 62100.0), ('2025-05-14', 74040.0)):
        m = sub[sub.date == target_d]
        if len(m) > 0:
            best = int((m.burst_sec - target_sec).abs().idxmin())
            if best not in chosen_idx:
                chosen_idx.append(best)
    for cand in np.linspace(0, len(sub) - 1, 10, dtype=int):
        if len(chosen_idx) >= 4:
            break
        if int(cand) not in chosen_idx:
            chosen_idx.append(int(cand))

    pick = sub.iloc[sorted(chosen_idx)]
    sess_map = _build_session_map(S[S.date.isin(set(pick.date.tolist()))])

    records = []
    for row in pick.itertuples(index=False):
        g = sess_map[row.date]
        s = int(row.s)
        sl = slice(s + 1, s + K_DEFAULT + 1)
        deltas = [round(float(2.0 * v - T.VB), 2) for v in g.buy.iloc[sl]]
        records.append(dict(
            date=row.date,
            burst_bar_i=int(row.i),
            burst_time_et=BS._sec_to_et_str(row.burst_sec),
            settle_bar_s=s,
            settle_time_et=BS._sec_to_et_str(row.settle_sec),
            bars_to_settle=int(row.bars_to_settle),
            bar_deltas_20=deltas,
            AD_sum=round(float(row.AD), 2),
            sum_check=round(float(sum(deltas)), 2),
            AV=round(float(row.AV), 4),
            c_s=round(float(row.c_s), 2),
            c_s_plus_K=round(float(row.c_end), 2),
            D=int(row.D),
            PM=int(row.PM),
            VW=int(row.VW),
            entry_time_et=BS._sec_to_et_str(row.anchor_end_sec),
            entry_bar_close_et=BS._sec_to_et_str(row.entry_bar_sec),
            entry_price=round(float(row.e), 2),
        ))
    print(json.dumps(records, indent=1))
    return records


def stage_run():
    if os.path.exists(RES_PATH):
        sys.exit(f'{RES_PATH} already exists; this look is spent')
    S = BS.load_signals()
    look = T.log_look(
        3,
        'row 423 burst, settle, anchored delta / VWAP direction, hold to close: one pass',
        '2016-10-03..2025-05-16',
    )
    E_cash_st, E_glx_st, _, _ = BS.collect_events(S, compute_outcomes=False, compute_paths=False)
    E, counts = collect_settle_events(S, E_cash_st, K=K_DEFAULT, compute_outcomes=True)
    E.to_parquet(EVT_PATH, index=False)

    tests = run_three_tests(E, include_halves=True)

    # Description
    r2_df = E[E.VW == E.D]
    r3_df = E[(E.PM != 0.0) & (E.PM != E.D)]
    y40_desc = {
        k: dict(n=int(df.y40.notna().sum()), mean_adr=round(float(df.y40.mean()), 4) if df.y40.notna().sum() else None)
        for k, df in (('R1_all', E), ('R2_vw_agrees', r2_df), ('R3_delta_against_price', r3_df))
    }

    med_mfe = float(E.mfe.median())
    med_mae = float(E.mae.median())
    mfe_mae_desc = dict(
        median_mfe_adr=round(med_mfe, 4),
        median_mae_adr=round(med_mae, 4),
        mfe_abs_mae_ratio=round(med_mfe / abs(med_mae), 4) if med_mae != 0 else None,
    )

    # Price-only arm
    sess_map = _build_session_map(S)
    pm_rows = []
    for row in E[E.PM != 0.0].itertuples(index=False):
        g = sess_map[row.date]
        y_pm = float(row.PM * (g.c.iloc[int(row.jc)] - row.e) / row.adr)
        pm_rows.append(dict(date=row.date, adr=row.adr, y_pm=y_pm))
    pm_df = pd.DataFrame(pm_rows)
    price_only = dict(
        n=int(len(pm_df)),
        mean_adr=round(float(pm_df.y_pm.mean()), 4) if len(pm_df) else None,
    )

    # D == burst_d vs D != burst_d
    d_same = E[E.D == E.burst_d]
    d_opp = E[E.D != E.burst_d]
    d_vs_burst = dict(
        same=dict(n=int(len(d_same)), mean_adr=round(float(d_same.yclose.mean()), 4) if len(d_same) else None),
        opposite=dict(n=int(len(d_opp)), mean_adr=round(float(d_opp.yclose.mean()), 4) if len(d_opp) else None),
    )

    # K = 10 and K = 40 versions of R1
    k_variants = {}
    for kv in (10, 40):
        Ek, _ = collect_settle_events(S, E_cash_st, K=kv, compute_outcomes=True)
        rk = T.mean_test(Ek, 'yclose', 1.0)
        k_variants[f'K{kv}'] = dict(n=rk['n'], mean_adr=rk['mean_adr'], t=rk['t'])

    # Bars from burst to settle
    q = E.bars_to_settle.quantile([0.25, 0.50, 0.75])
    settle_stats = dict(
        p25=float(q.loc[0.25]),
        median=float(q.loc[0.50]),
        p75=float(q.loc[0.75]),
        skipped_no_settle=counts['no_settle'],
        standouts=counts['standouts'],
        share_skipped=round(counts['no_settle'] / counts['standouts'], 4) if counts['standouts'] else None,
    )

    # No-burst anchor
    no_burst = _no_burst_anchor(S, E_cash_st, E)

    # Overnight (window [7200, 54000], entry by 09:00 = 54000, outcome to last bar before 55800)
    E_ov, ov_counts = collect_settle_events(
        S, E_glx_st, K=K_DEFAULT,
        close_sec=BS.GLX_SEG_HI_S, entry_max_sec=BS.GLX_TEST_HI_S,
        inclusive_close=False, compute_outcomes=True,
    )
    ov_test = T.mean_test(E_ov, 'yclose', 1.0)
    overnight_desc = dict(n=ov_test['n'], mean_adr=ov_test['mean_adr'], t=ov_test['t'], counts=ov_counts)

    res = dict(
        look=look,
        window=[T.FIRST, T.LAST],
        params=dict(
            REF_SESS=BS.REF_SESS, Q_SPEED=BS.Q_SPEED, Q_TILT=BS.Q_TILT,
            GAP_S=T.GAP_S, SETTLE_MAX_BARS=SETTLE_MAX_BARS, K=K_DEFAULT, HURDLE_CLOSE=HURDLE_CLOSE,
        ),
        counts=_blind_summary(E, counts),
        tests=tests,
        describe=dict(
            y40=y40_desc,
            mfe_mae_R1=mfe_mae_desc,
            price_only_arm=price_only,
            d_vs_burst_d=d_vs_burst,
            k_variants=k_variants,
            bars_to_settle=settle_stats,
            no_burst_anchor=no_burst,
            overnight=overnight_desc,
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
        sys.exit('usage: tape_burst_settle.py counts | null | handcheck | run')
