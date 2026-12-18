#!/usr/bin/env python3
"""ONE-SHOT VAULT (2010-03-11..2016-09-08) validation of:
  T1: T+1 Morning Bounce after VIX +12% Red Day (NQ 09:30->11:00 LONG)
  T2: Post-OPEX Monday Unpinning (NQ 09:30->15:58 LONG)

Prereg: docs/VIX_SPIKE_AM_AND_POST_OPEX_VAULT_PREREG_20261217.md (TWO counted tests, Holm at 0.05).
Stages: check | count_vault | look_vault | run_vault (ONCE only).
"""
import json, math, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
ROLL_DIR = os.path.join(ROOT, 'scratch', 'quant', 'roll')
STORE_DIR = os.path.join(ROOT, 'scratch', 'lab', 'store')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'vix_spike_and_post_opex_vault')
MK = os.path.join(OUT, 'look_vault.txt')
RES_P = os.path.join(OUT, 'vault_result.json')

FAMILY = CLAIM = 'vix_spike_and_post_opex_vault_20261217'
PREREG = 'docs/VIX_SPIKE_AM_AND_POST_OPEX_VAULT_PREREG_20261217.md'
SCRIPT = 'scripts/edge_plan/vix_spike_and_post_opex_vault.py'

EXPLORE = ('2016-09-09', '2025-05-16')
VAULT = ('2010-03-11', '2016-09-08')
HALF = {'explore': pd.Timestamp('2021-01-01'), 'vault': pd.Timestamp('2013-06-01')}
COST_PTS = 1.0
TODAY_ADR = 698.2
COST_TODAY = COST_PTS / TODAY_ADR
BOOT = 2000


def load_vix_causal(max_date):
    iv = pd.read_parquet(os.path.join(STORE_DIR, 'iv_daily.parquet'))
    iv = iv[(iv['symbol'] == 'VIX') & (iv['trade_date'] <= pd.Timestamp(max_date))].sort_values('trade_date').copy()
    iv['vix_1d_chg'] = (iv['close'] - iv['close'].shift(1)) / iv['close'].shift(1)
    iv['avail_date'] = iv['trade_date'] + pd.Timedelta(days=1)
    return iv[['avail_date', 'close', 'vix_1d_chg']].rename(columns={'close': 'vix_prev'})


def load_window(root, a, b, include_outcomes=True):
    path = os.path.join(ROLL_DIR, f'stitched_1m_{root}.parquet')
    warm_a = (pd.Timestamp(a) - pd.Timedelta(days=45)).strftime('%Y-%m-%d')
    df = pd.read_parquet(
        path, columns=['open', 'high', 'low', 'trade_date', 'roll'],
        filters=[('trade_date', '>=', pd.Timestamp(warm_a)), ('trade_date', '<=', pd.Timestamp(b))],
    )
    assert df['trade_date'].max() <= pd.Timestamp(b)
    ts_ny = df.index.tz_convert('America/New_York')
    et = (ts_ny.hour * 60 + ts_ny.minute).to_numpy(np.int16)
    td = pd.to_datetime(df['trade_date']).to_numpy()
    op = df['open'].to_numpy(float); hi = df['high'].to_numpy(float)
    lo = df['low'].to_numpy(float); roll = df['roll'].fillna(False).to_numpy(bool)

    uniq_td, inv = np.unique(td, return_inverse=True)
    order = np.argsort(inv, kind='mergesort')
    inv_s = inv[order]
    starts = np.searchsorted(inv_s, np.arange(len(uniq_td)), side='left')
    ends = np.searchsorted(inv_s, np.arange(len(uniq_td)), side='right')

    rows = []
    for i in range(len(uniq_td)):
        sl = order[starts[i]:ends[i]]
        if len(sl) < 60:
            continue
        rm = et[sl]; ro = op[sl]; rh = hi[sl]; rl = lo[sl]
        rec = {'trade_date': uniq_td[i], 'roll': bool(roll[sl].any()),
               'day_rng': float(np.nanmax(rh) - np.nanmin(rl))}
        for c in (570, 660, 958):
            ix = np.flatnonzero((rm >= c) & (rm <= c + 2))
            rec[f'm_{c}'] = float(ro[ix[0]]) if len(ix) else np.nan
        rows.append(rec)

    g = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
    dt = pd.to_datetime(g['trade_date'])
    g['year'] = dt.dt.year; g['dom'] = dt.dt.day; g['dow'] = dt.dt.dayofweek
    g['adr20'] = g['day_rng'].shift(1).rolling(20, min_periods=15).mean()
    g['ret_1d'] = g['m_958'].shift(1) - g['m_958'].shift(2)

    vix = load_vix_causal(b)
    g = pd.merge_asof(g.sort_values('trade_date'), vix, left_on='trade_date', right_on='avail_date', direction='backward')
    g['t1_trig'] = (~g['roll']) & (g['vix_1d_chg'] >= 0.12) & (g['ret_1d'] < 0) & np.isfinite(g['adr20'])
    is_opex_fri = (g['dow'] == 4) & (g['dom'] >= 15) & (g['dom'] <= 21)
    g['t2_trig'] = (~g['roll']) & is_opex_fri.shift(1).fillna(False).astype(bool) & np.isfinite(g['adr20'])

    if include_outcomes:
        g['am_r_today'] = (g['m_660'] - g['m_570']) / g['adr20'] - COST_TODAY
        g['am_r_hist'] = (g['m_660'] - g['m_570'] - COST_PTS) / g['adr20']
        g['rth_r_today'] = (g['m_958'] - g['m_570']) / g['adr20'] - COST_TODAY
        g['rth_r_hist'] = (g['m_958'] - g['m_570'] - COST_PTS) / g['adr20']
    else:
        g = g.drop(columns=['m_570', 'm_660', 'm_958'])

    return g[(g['trade_date'] >= pd.Timestamp(a)) & (g['trade_date'] <= pd.Timestamp(b))].reset_index(drop=True)


def score_arm(sub, r_col, rh_col, bench_all, win, seed=1):
    sub = sub[np.isfinite(sub[r_col])].reset_index(drop=True)
    x = sub[r_col].to_numpy(float); xh = sub[rh_col].to_numpy(float)
    d = pd.to_datetime(sub['trade_date']).to_numpy(); yrs = sub['year'].to_numpy()
    n = len(x); mu = float(x.mean()); sd = float(x.std(ddof=1))
    t = float(mu / (sd / math.sqrt(n))) if sd > 1e-9 else 0.0
    sh = float(mu / sd * math.sqrt(252.0)) if sd > 1e-9 else 0.0
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(BOOT, n))
    bm = x[idx].mean(axis=1)
    p_one = float((bm <= 0).mean())
    ci90 = [round(float(np.quantile(bm, 0.05)), 4), round(float(np.quantile(bm, 0.95)), 4)]
    hcut = HALF[win]
    h1 = float(x[d < hcut].mean()) if (d < hcut).any() else np.nan
    h2 = float(x[d >= hcut].mean()) if (d >= hcut).any() else np.nan
    by_yr = {int(y): [int((yrs == y).sum()), round(float(x[yrs == y].mean()), 4), round(float(x[yrs == y].sum()), 2)] for y in sorted(set(yrs.tolist()))}
    yp = sum(1 for v in by_yr.values() if v[2] > 0)
    ex5 = float(x.sum() - np.sort(x)[-5:].sum()) if n > 10 else float(x.sum())
    return dict(
        n=n, mean_r_today=round(mu, 4), usd_today=round(mu * TODAY_ADR * 2.0, 2),
        mean_r_hist=round(float(xh.mean()), 4), bench_all_days_r=round(float(bench_all), 4),
        excess_over_bench_r=round(mu - float(bench_all), 4),
        t_stat=round(t, 2), sharpe=round(sh, 2), wr=round(100.0 * float((x > 0).mean()), 1),
        ci90_r=ci90, p_one=round(p_one, 4), halves_r=[round(h1, 4), round(h2, 4)],
        yrs_pos=yp, yrs_n=len(by_yr), by_year=by_yr, ex_top5_r=round(ex5, 2),
    )


def run_win(win):
    a, b = EXPLORE if win == 'explore' else VAULT
    g = load_window('NQ', a, b, include_outcomes=True)
    clean = g[~g['roll']]
    bench_am = float(clean['am_r_today'].dropna().mean())
    bench_rth = float(clean['rth_r_today'].dropna().mean())
    t1 = score_arm(g[g['t1_trig']], 'am_r_today', 'am_r_hist', bench_am, win, seed=1767)
    t2 = score_arm(g[g['t2_trig']], 'rth_r_today', 'rth_r_hist', bench_rth, win, seed=1768)

    # Holm across 2 counted tests
    items = [('T1_VixSpk12_AM_Long', t1), ('T2_PostOPEX_Mon_Long', t2)]
    ps = [x[1]['p_one'] for x in items]
    order = np.argsort(ps); run_h = 0.0
    for rank, idx in enumerate(order):
        run_h = max(run_h, min(1.0, (len(ps) - rank) * ps[idx]))
        obj = items[idx][1]
        obj['holm'] = round(run_h, 4)
        if obj['mean_r_today'] > 0 and obj['excess_over_bench_r'] > 0 and run_h <= 0.05 and all(h > 0 for h in obj['halves_r']):
            obj['verdict'] = 'HELD ON 2010-2016' if win == 'vault' else 'IN-SAMPLE REF: PASS'
        elif obj['mean_r_today'] > 0:
            obj['verdict'] = 'POSITIVE, NOT CLEAR'
        else:
            obj['verdict'] = 'NOT SHOWN'

    es = load_window('ES', a, b, include_outcomes=True)
    desc = dict(
        ES_T1_VixSpk12_AM=dict(n=int(es['t1_trig'].sum()), mean_r_today=round(float(es[es['t1_trig']]['am_r_today'].mean()), 4)),
        ES_T2_PostOPEX_Mon=dict(n=int(es['t2_trig'].sum()), mean_r_today=round(float(es[es['t2_trig']]['rth_r_today'].mean()), 4)),
    )
    return dict(window=win, counted=dict(T1=t1, T2=t2), described=desc)


def check():
    r = run_win('explore')
    print('=== CV-111 CHECK ON EXPLORE (2016-2025) ===')
    for k, v in r['counted'].items():
        print(f"  {k}: {json.dumps(v)}")


def count_vault():
    g = load_window('NQ', *VAULT, include_outcomes=False)
    t1 = g[g['t1_trig']]; t2 = g[g['t2_trig']]
    print(json.dumps(dict(
        vault_days=len(g),
        T1_vixSpk12_n=len(t1), T1_halves=[int((t1['trade_date'] < HALF['vault']).sum()), int((t1['trade_date'] >= HALF['vault']).sum())],
        T2_postOPEX_n=len(t2), T2_halves=[int((t2['trade_date'] < HALF['vault']).sum()), int((t2['trade_date'] >= HALF['vault']).sum())],
    ), indent=1))


def look_vault():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'):
        sys.exit('vault look already logged: ' + open(MK).read().strip())
    lk = dict(
        family=FAMILY, dataWindow='VAULT 2010-03-11..2016-09-08 stitched 1m NQ + VIX (+ ES described); NEVER SEALED',
        kind='EXPLORE', tests=2,
        label='VAULT ONE-SHOT (2010-2016): T1 VIX+12% red-day -> NQ AM Long (09:30-11:00) + T2 Post-OPEX Mon NQ Long (09:30-15:58), Holm',
        script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY, notes={'vault_one_shot': True, 'holm': 0.05},
    )
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('look not logged: ' + r.stderr[-400:])
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
    open(MK, 'w').write(str(lid) + '\n')
    print('vault_look', lid)


def run_vault():
    assert os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'), 'refused: run look_vault first'
    if os.path.exists(RES_P):
        sys.exit('VAULT already spent: ' + RES_P)
    r = run_win('vault')
    r['look'] = open(MK).read().strip()
    json.dump(r, open(RES_P, 'w'), indent=1, default=float)
    print('=== ONE-SHOT VAULT RESULT (2010-03-11 .. 2016-09-08) ===')
    for k, v in r['counted'].items():
        print(f"\n[{k}] -> {v['verdict']}")
        print(json.dumps(v, indent=1))
    print('\n=== DESCRIBED ES MIRROR ===')
    print(json.dumps(r['described'], indent=1))


if __name__ == '__main__':
    a = sys.argv[1:]
    st = dict(check=check, count_vault=count_vault, look_vault=look_vault, run_vault=run_vault)
    if len(a) == 1 and a[0] in st:
        st[a[0]]()
    else:
        print(__doc__)
