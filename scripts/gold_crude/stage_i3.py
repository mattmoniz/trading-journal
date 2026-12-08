"""Gold / crude oil stage I3: heavy one-second delta from tick files at market-made level touches.
DISCOVERY 2011-03-01..2018-12-31, described only.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/gold_crude/stage_i3.py <selftest|run GC|run CL|report>"""
from collections import deque
from datetime import datetime, timezone
import json, os, sys
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
MAIN_REPO = '/home/mmoniz/trading-journal'
sys.path.insert(0, os.path.join(REPO, 'scripts', 'gold_crude'))
sys.path.insert(0, os.path.join(REPO, 'scripts', 'stat_model'))
import stage_ab, stage_c  # noqa: E402
if not os.path.exists(f'{stage_ab.SC}/stitched_1m_GC.parquet'):
    stage_ab.SC = f'{MAIN_REPO}/scratch/stat_model'
from stage_c import load_bars, build_grid, C2_BLOCKS, HALVES  # noqa: E402
from stage_d import find_touch, assign_thirds, summarize_series, flat_row, FLOW_START  # noqa: E402
from stage_g import compute_levels, find_break, LEVELS, KIND_GROUP  # noqa: E402
from stage_i import calc_rotation, H_OUT  # noqa: E402
from ingest_scid import EPOCH_SHIFT_US, open_records  # noqa: E402

SCID_DIR = '/mnt/c/SierraChart-DTC/Data'
LOOK = f'{MAIN_REPO}/scratch/gold_crude/stage_i_look.txt'
PART_DIR = f'{MAIN_REPO}/scratch/gold_crude'
OUT = f'{REPO}/reports/gold_crude_stage_i3_2026-12-08'
NY = ZoneInfo('America/New_York')
CUT_2019_US = int(datetime(2019, 1, 1, 0, 0, tzinfo=timezone.utc).timestamp() * 1_000_000)
EXPECTED_TOUCHES = {'GC': (6370, 6242), 'CL': (6955, 6835)}


def session_open_utc_us(td):
    p = (pd.Timestamp(td) - pd.Timedelta(days=1)).date()
    return int(datetime(p.year, p.month, p.day, 18, 0, tzinfo=NY).astimezone(timezone.utc).timestamp() * 1_000_000)

def slice_session_ticks(recs, open_us, close_us):
    dts = recs['dt']
    lo = int(np.searchsorted(dts, open_us + EPOCH_SHIFT_US - 60_000_000, side='left'))
    hi = int(np.searchsorted(dts, close_us + EPOCH_SHIFT_US + 60_000_000, side='right'))
    sl = np.asarray(recs[lo:hi])
    if len(sl) > 0:
        assert int(sl['dt'][-1]) - EPOCH_SHIFT_US < CUT_2019_US, 'Tick slice >= 2019-01-01 UTC'
    dt_us = sl['dt'] - EPOCH_SHIFT_US
    m = (dt_us >= open_us) & (dt_us < close_us)
    return sl[m], dt_us[m]

def agg_1s(sl, dt_us, open_us):
    vol_s, nd_s = np.zeros(82800, dtype=np.int64), np.zeros(82800, dtype=np.int64)
    if len(sl) == 0: return vol_s, nd_s
    sec = ((dt_us - open_us) // 1_000_000).astype(np.int64)
    np.add.at(vol_s, sec, sl['tv'].astype(np.int64))
    np.add.at(nd_s, sec, sl['av'].astype(np.int64) - sl['bv'].astype(np.int64))
    return vol_s, nd_s

def compute_heavy_threshold(buf):
    if len(buf) < 10: return np.nan
    arr = np.concatenate(list(buf))
    return float(np.quantile(arr, 0.99)) if len(arr) > 0 else np.nan


def touch_heavy_readings(vol_s, nd_s, k, e, s, thr):
    if np.isnan(thr):
        return (np.nan,) * 5
    s0_60, s1_60 = k * 60, (k + 1) * 60
    v60, nd60 = int(vol_s[s0_60:s1_60].sum()), nd_s[s0_60:s1_60]
    m60 = np.abs(nd60) >= thr
    n60, h60 = float(int(m60.sum())), (s * float(nd60[m60].sum()) / v60 if v60 > 0 else np.nan)
    if e is None:
        return np.nan, h60, np.nan, n60, np.nan
    s0_r = (e + 1) * 60
    vrot, ndrot = int(vol_s[s0_r:s1_60].sum()), nd_s[s0_r:s1_60]
    mrot = np.abs(ndrot) >= thr
    nrot = float(int(mrot.sum()))
    hrot = s * float(ndrot[mrot].sum()) / vrot if vrot > 0 else np.nan
    vsh = float(vol_s[s0_r:s1_60][mrot].sum()) / vrot if vrot > 0 else np.nan
    return hrot, h60, nrot, n60, vsh


def collect_touches(root):
    sp = stage_ab.spec(root)
    d = load_bars(root)
    r = stage_ab.sessions(root, d)
    r = r[(r.trade_date >= stage_c.D0) & (r.trade_date <= stage_c.D1)].sort_values('trade_date').reset_index(drop=True)
    _, of = stage_ab.clock(d.index)
    settle_off = stage_ab.off(13, 30) if root == 'GC' else stage_ab.off(14, 30)
    d_in = d[of < 1380]
    hl = d_in.groupby('trade_date').agg(H=('high', 'max'), L=('low', 'min'))
    c_settle = d_in[of[of < 1380] < settle_off].groupby('trade_date')['close'].last()
    sel = d.trade_date.isin(r.trade_date[r.usable]).to_numpy() & (of < 1380)
    g = build_grid(d.trade_date.to_numpy('datetime64[D]')[sel], of[sel],
                   *(d[k].to_numpy()[sel] for k in ('open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume')))
    del d, d_in, sel, of

    dates = g['dates']
    pit0, pit1 = next((a, b) for name, a, b in C2_BLOCKS[root] if name == 'pit')
    r_idx = {td: i for i, td in enumerate(r.trade_date)}
    touches, n_tot, n_rot = [], 0, 0
    for u, dt in enumerate(dates):
        if dt < stage_c.D_REP:
            continue
        adr = g['adr20'][u]
        if np.isnan(adr) or adr <= 0:
            continue
        P_u, H_u, L_u, AV_u, BV_u = g['P'][u], g['H'][u], g['L'][u], g['AV'][u], g['BV'][u]
        f_ok, i = dt >= FLOW_START[root], r_idx[dt]
        prev = r.iloc[i - 1]
        if prev.contract != r.iloc[i].contract or prev.bars < 300 or prev.trade_date not in hl.index or prev.trade_date not in c_settle.index:
            continue
        ptd = prev.trade_date
        lv = compute_levels(float(hl.at[ptd, 'H']), float(hl.at[ptd, 'L']), float(c_settle.at[ptd]), H_u, L_u, pit0)
        for lname in LEVELS:
            if lv[lname] is None:
                continue
            res = find_touch(P_u, H_u, L_u, lv[lname], pit0 + 60 if KIND_GROUP[lname] == 'first_hour' else pit0, pit1)
            if res is None or res[0] + 60 > 1379:
                continue
            k, s, _ = res
            n_tot += 1
            rot = calc_rotation(P_u, H_u, L_u, AV_u, BV_u, k, s, adr, sp['usd'], f_ok)
            n_rot += int(rot is not None)
            e = (k - int(rot['rot_len'])) if rot is not None else None
            rejs = {f'rej_{h}': -s * float(P_u[k + h] - P_u[k]) for h in H_OUT}
            m = find_break(P_u, H_u, k, s, lv[lname], pit1, sp['tick'])
            brks = {f'brk_{h}': (s * float(P_u[m + h] - P_u[m]) if m is not None else np.nan) for h in H_OUT}
            touches.append(dict(u=u, trade_date=pd.Timestamp(dt).strftime('%Y-%m-%d'), level=lname,
                                kind_group=KIND_GROUP[lname], k=int(k), s=int(s),
                                e=(int(e) if e is not None else np.nan), has_break=(m is not None), **rejs, **brks))
    exp_tot, exp_rot = EXPECTED_TOUCHES[root]
    assert (n_tot, n_rot) == (exp_tot, exp_rot), f'{root} touch count mismatch: {(n_tot, n_rot)} != {(exp_tot, exp_rot)}'
    print(f'{root} touch counts verified: total={n_tot}, with_rot={n_rot}', flush=True)
    return sp, g, r, r_idx, pd.DataFrame(touches).sort_values(['u', 'k', 'level']).reset_index(drop=True)


def process_ticks(root, g, r, r_idx, df_t):
    dates = g['dates']
    u_start = max(0, int(np.searchsorted(dates, FLOW_START[root])) - 20)
    by_u = {int(u): grp.index.to_numpy() for u, grp in df_t.groupby('u', sort=False)}
    for col in ('heavy_rot', 'heavy_60', 'n_heavy_rot', 'n_heavy_60', 'heavy_rot_vol_share'):
        df_t[col] = np.nan

    sess_by_c, sess_abs_nd, recs_by_u = {}, {}, {}
    for u in range(u_start, len(dates)):
        sess_by_c.setdefault(str(r.iloc[r_idx[dates[u]]].contract), []).append(u)
    min_agree, min_tot, sess_99, sess_tot = 0, 0, 0, 0
    for c, u_list in sess_by_c.items():
        recs, _ = open_records(os.path.join(SCID_DIR, f'{c}.scid'))
        for u in u_list:
            open_us = session_open_utc_us(dates[u])
            sl, dt_us = slice_session_ticks(recs, open_us, open_us + 82800 * 1_000_000)
            vol_s, nd_s = agg_1s(sl, dt_us, open_us)
            n_eq = int(((vol_s.reshape(1380, 60).sum(1) == g['V'][u].astype(np.int64)) & (
                nd_s.reshape(1380, 60).sum(1) == (g['AV'][u] - g['BV'][u]).astype(np.int64))).sum())
            min_agree += n_eq; min_tot += 1380; sess_tot += 1
            sess_99 += int(n_eq >= 0.99 * 1380)
            sess_abs_nd[u] = np.abs(nd_s[vol_s > 0])
            if u in by_u and dates[u] >= FLOW_START[root]:
                recs_by_u[u] = (vol_s, nd_s)
        del recs
    sh_min, sh_sess = (min_agree / min_tot if min_tot else 0.0), (sess_99 / sess_tot if sess_tot else 0.0)
    parity = dict(sessions_read=sess_tot, sessions_ge_99pct=sess_99, share_sessions_ge_99pct=sh_sess,
                  minutes_agree=min_agree, minutes_total=min_tot, share_minutes_agree=sh_min)
    print(f'{root} parity: sess_99={sh_sess:.6f} ({sess_99}/{sess_tot}), min_agree={sh_min:.6f}', flush=True)
    if sh_sess < 0.95:
        raise RuntimeError(f'{root} parity check FAILED: {sh_sess:.4f} < 0.95')

    buf, thr_rows = deque(maxlen=20), []
    for u in range(u_start, len(dates)):
        dt = dates[u]
        if dt >= FLOW_START[root]:
            thr = compute_heavy_threshold(buf)
            thr_rows.append((pd.Timestamp(dt).year, thr))
            if u in recs_by_u:
                vol_s, nd_s = recs_by_u.pop(u)
                for idx in by_u[u]:
                    ev = df_t.at[idx, 'e']
                    vals = touch_heavy_readings(vol_s, nd_s, int(df_t.at[idx, 'k']), None if np.isnan(ev) else int(ev), int(df_t.at[idx, 's']), thr)
                    for col, v in zip(('heavy_rot', 'heavy_60', 'n_heavy_rot', 'n_heavy_60', 'heavy_rot_vol_share'), vals):
                        df_t.at[idx, col] = v
        buf.append(sess_abs_nd.pop(u))

    thr_df = pd.DataFrame(thr_rows, columns=['year', 'thr']).dropna()
    thr_q = [dict(year=int(yr), sessions=int(len(grp)), p25=float(np.quantile(grp['thr'], 0.25)),
                  p50=float(np.quantile(grp['thr'], 0.50)), p75=float(np.quantile(grp['thr'], 0.75)))
             for yr, grp in thr_df.groupby('year', sort=True)]
    return parity, thr_q


def build_tables(root, df_t, dates, sp, adr20):
    usd = sp['usd']
    df_t['t_heavy_rot'] = assign_thirds(df_t, 'heavy_rot')
    df_t['t_heavy_60'] = assign_thirds(df_t, 'heavy_60')
    df_b = df_t[df_t['has_break']]
    all_r, all_b = np.ones(len(df_t), dtype=bool), np.ones(len(df_b), dtype=bool)
    kg_groups = [('all', all_r, all_b)] + [
        (kg, (df_t['kind_group'] == kg).to_numpy(), (df_b['kind_group'] == kg).to_numpy())
        for kg in ('prior_day', 'overnight', 'first_hour')]

    i3a = []
    for feat in ('heavy_rot', 'heavy_60'):
        tc = 't_' + feat
        for gname, mr, mb in kg_groups:
            for pfx, df_use, m_use in (('rej', df_t, mr), ('brk', df_b, mb)):
                for h in H_OUT:
                    col = f'{pfx}_{h}'
                    pair = {}
                    for tname, tv in (('top', 1.0), ('mid', 0.0), ('bot', -1.0)):
                        m = m_use & (df_use[tc] == tv).to_numpy()
                        row = flat_row(dict(feature=feat, kind_group=gname, outcome=col, third=tname),
                                       summarize_series(df_use.loc[m, col].to_numpy(), df_use.loc[m, 'u'].to_numpy(), dates, usd, adr20))
                        i3a.append(row)
                        pair[tname] = row
                    i3a.append(dict(feature=feat, kind_group=gname, outcome=col, third='top_minus_bot_plain',
                                    events=np.nan, dates=np.nan,
                                    mean_usd=pair['top']['mean_usd'] - pair['bot']['mean_usd'],
                                    share_pos=np.nan, ci90_lo=np.nan, ci90_hi=np.nan,
                                    h1_usd=pair['top']['h1_usd'] - pair['bot']['h1_usd'],
                                    h2_usd=pair['top']['h2_usd'] - pair['bot']['h2_usd'], mean_adr=np.nan))

    i3b = []
    for feat in ('heavy_rot', 'heavy_60'):
        for pfx, df_use in (('rej', df_t), ('brk', df_b)):
            v = df_use[feat].to_numpy()
            masks = [('with', v > 0), ('none', v == 0), ('against', v < 0)]
            for h in H_OUT:
                col = f'{pfx}_{h}'
                for sname, m in masks:
                    i3b.append(flat_row(dict(feature=feat, sign=sname, outcome=col),
                                        summarize_series(df_use.loc[m, col].to_numpy(), df_use.loc[m, 'u'].to_numpy(), dates, usd, adr20)))

    hr_ok, h6_ok = df_t['heavy_rot'].dropna(), df_t['heavy_60'].dropna()
    nhr = df_t.loc[hr_ok.index, 'n_heavy_rot'].to_numpy()
    vsh = df_t.loc[hr_ok.index, 'heavy_rot_vol_share'].to_numpy()
    i3c = dict(touches_total=int(len(df_t)), touches_with_heavy_rot_reading=int(len(hr_ok)),
               touches_with_heavy_60_reading=int(len(h6_ok)), touches_ge1_heavy_rot=int((df_t['n_heavy_rot'] >= 1).sum()),
               touches_ge1_heavy_60=int((df_t['n_heavy_60'] >= 1).sum()),
               n_heavy_rot_quartiles=[float(x) for x in np.quantile(nhr, [0.25, 0.5, 0.75])] if len(nhr) else [np.nan] * 3,
               heavy_rot_vol_share_quartiles=[float(x) for x in np.quantile(vsh, [0.25, 0.5, 0.75])] if len(vsh) else [np.nan] * 3)
    return i3a, i3b, i3c


def run_market(root):
    assert os.path.exists(LOOK), f'Missing look marker {LOOK}'
    sp, g, r, r_idx, df_t = collect_touches(root)
    parity, thr_q = process_ticks(root, g, r, r_idx, df_t)
    i3a, i3b, i3c = build_tables(root, df_t, g['dates'], sp, g['adr20'])
    pq_path = os.path.join(PART_DIR, f'i3_touches_{root}.parquet')
    os.makedirs(PART_DIR, exist_ok=True); df_t.to_parquet(pq_path, index=False)
    print(f'wrote {pq_path} ({len(df_t)} rows)', flush=True)
    part = dict(look=open(LOOK).read().strip(), spec=sp, parity=parity, threshold_quartiles=thr_q, i3a=i3a, i3b=i3b, i3c=i3c)
    part_path = os.path.join(PART_DIR, f'i3_partial_{root}.json')
    json.dump(part, open(part_path, 'w'), indent=2)
    print(f'wrote {part_path}', flush=True)

def fm(x):
    return '' if x is None or (isinstance(x, float) and np.isnan(x)) else (f'{x:.3g}' if isinstance(x, float) else str(x))

def tbl(rows):
    cols = list(rows[0].keys())
    return '\n'.join(['| ' + ' | '.join(cols) + ' |', '|' + '---|' * len(cols)] +
                     ['| ' + ' | '.join(fm(r.get(c)) for c in cols) + ' |' for r in rows]) + '\n'


def build_report():
    assert os.path.exists(LOOK), f'Missing look marker {LOOK}'
    J = dict(look=open(LOOK).read().strip(), window='2011-03-01..2018-12-31')
    for root in ('GC', 'CL'):
        J[root] = json.load(open(os.path.join(PART_DIR, f'i3_partial_{root}.json')))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(J, open(OUT + '.json', 'w'), indent=2)
    m = ['# Gold and crude oil: stage I3, heavy one-second delta from ticks (2011-03-01..2018-12-31, DISCOVERY)', '',
         f"Look `{J['look']}`. Described only, zero counted tests. Heavy seconds defined from 2012-01-01 (GC) and 2013-01-01 (CL); plain per-event means and halves.", '']
    for root in ('GC', 'CL'):
        R = J[root]
        m += [f'## {root}', '', '### Parity & Context (I3c)', '',
              f"```json\n{json.dumps({'parity': R['parity'], 'i3c': R['i3c']}, indent=2)}\n```", '',
              '### Heavy Threshold Quartiles by Year (|nd| contracts)', '', tbl(R['threshold_quartiles']),
              '### I3a: Outcomes by Heavy Delta Thirds (raw USD, plain top minus bottom)', '', tbl(R['i3a']),
              '### I3b: Outcomes by Heavy Delta Sign Split (pooled, raw USD)', '', tbl(R['i3b'])]
    open(OUT + '.md', 'w').write('\n'.join(m))
    print('wrote', OUT + '.json', OUT + '.md', flush=True)


def selftest():
    ok = []
    chk = lambda name, cond: (ok.append(bool(cond)), print(('PASS ' if cond else 'FAIL ') + name, flush=True))
    # 1. DST-aware session clock & 1s sums across EST/EDT change (2018-03-11)
    o_est = session_open_utc_us('2018-03-09')
    o_edt = session_open_utc_us('2018-03-12')
    t_est_pit = int(datetime(2018, 3, 9, 8, 20, 30, tzinfo=NY).astimezone(timezone.utc).timestamp() * 1_000_000)
    t_edt_pit = int(datetime(2018, 3, 12, 8, 20, 45, tzinfo=NY).astimezone(timezone.utc).timestamp() * 1_000_000)
    from ingest_scid import REC_DTYPE
    recs = np.zeros(3, dtype=REC_DTYPE)
    recs['dt'] = np.array([t_edt_pit, t_edt_pit + 200_000, t_edt_pit + 1_000_000], dtype=np.int64) + EPOCH_SHIFT_US
    recs['tv'], recs['av'], recs['bv'] = [10, 5, 8], [8, 1, 2], [2, 4, 6]
    sl, dt_us = slice_session_ticks(recs, o_edt, o_edt + 82800 * 1_000_000)
    vol_s, nd_s = agg_1s(sl, dt_us, o_edt)
    s0 = (t_edt_pit - o_edt) // 1_000_000
    chk('dst clock & 1s sums', (t_est_pit - o_est) // 60_000_000 == 860 and s0 // 60 == 860
        and vol_s[s0] == 15 and nd_s[s0] == 3 and vol_s[s0 + 1] == 8 and nd_s[s0 + 1] == -4)

    # 2. Heavy threshold uses earlier sessions only
    b_a = deque([np.full(100, float(i + 1)) for i in range(12)], maxlen=20)
    b_b = deque([np.full(100, float(i + 1)) for i in range(12)], maxlen=20)
    t1 = compute_heavy_threshold(b_a)
    b_b.append(np.full(100, 9999.0))
    chk('threshold causal (earlier sessions only)', abs(t1 - compute_heavy_threshold(deque(list(b_b)[:12], maxlen=20))) < 1e-9
        and np.isnan(compute_heavy_threshold(deque(list(b_a)[:9], maxlen=20))))
    # 3 & 4. heavy_rot & heavy_60 signs for s=+1/-1, and record after minute k changes nothing
    v_s, n_s, k, e = np.zeros(82800, dtype=np.int64), np.zeros(82800, dtype=np.int64), 865, 860
    v_s[(e + 1) * 60], n_s[(e + 1) * 60] = 10, 10
    v_s[k * 60], n_s[k * 60], v_s[k * 60 + 1], n_s[k * 60 + 1] = 10, -8, 20, 2
    hr_p, h6_p, nr_p, n6_p, _ = touch_heavy_readings(v_s, n_s, k, e, 1, 5.0)
    hr_m, h6_m, _, _, _ = touch_heavy_readings(v_s, n_s, k, e, -1, 5.0)
    v_s[(k + 1) * 60], n_s[(k + 1) * 60] = 500, 500
    hr_p2, h6_p2, _, _, _ = touch_heavy_readings(v_s, n_s, k, e, 1, 5.0)
    chk('heavy_rot/60 signs & post-k invariance',
        abs(hr_p - 2.0 / 40.0) < 1e-9 and abs(h6_p - (-8.0 / 30.0)) < 1e-9
        and abs(hr_p + hr_m) < 1e-9 and abs(h6_p + h6_m) < 1e-9
        and nr_p == 2.0 and n6_p == 1.0 and hr_p == hr_p2 and h6_p == h6_p2)
    # 5. 2019 guard raises on slice reaching 2019-01-01
    bad = np.zeros(1, dtype=REC_DTYPE)
    bad['dt'] = [CUT_2019_US + EPOCH_SHIFT_US]
    raised = False
    try:
        slice_session_ticks(bad, CUT_2019_US - 10_000_000, CUT_2019_US + 10_000_000)
    except AssertionError:
        raised = True
    chk('2019 guard raises', raised)
    print('SELFTEST', 'PASS' if all(ok) else 'FAIL', f'{sum(ok)}/{len(ok)}', flush=True)
    return all(ok)


if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'selftest': sys.exit(0 if selftest() else 1)
    elif cmd == 'run': run_market(sys.argv[2])
    elif cmd == 'report': build_report()
    else: raise ValueError(cmd)
