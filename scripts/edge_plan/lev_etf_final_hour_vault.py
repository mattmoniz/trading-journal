#!/usr/bin/env python3
"""ONE-SHOT VAULT (2011-01-04..2016-09-08) check of #1: High-Vol Final-Hour Leveraged-ETF Flow on NQ (15:00->15:58).

Prereg: docs/LEV_ETF_FINAL_HOUR_VAULT_PREREG_20261217.md (ONE counted test).
Stages: check (cv-111 on EXPLORE) | count_vault (outcome-free) | look_vault | run_vault (ONCE only).
"""
import json, math, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
ROLL_DIR = os.path.join(ROOT, 'scratch', 'quant', 'roll')
STORE_DIR = os.path.join(ROOT, 'scratch', 'lab', 'store')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'lev_etf_final_hour_vault')
MK = os.path.join(OUT, 'look_vault.txt')
RES_P = os.path.join(OUT, 'vault_result.json')

FAMILY = CLAIM = 'lev_etf_final_hour_vault_20261217'
PREREG = 'docs/LEV_ETF_FINAL_HOUR_VAULT_PREREG_20261217.md'
SCRIPT = 'scripts/edge_plan/lev_etf_final_hour_vault.py'

EXPLORE = ('2016-09-09', '2025-05-16')
VAULT = ('2011-01-04', '2016-09-08')
HALF = {'explore': pd.Timestamp('2021-01-01'), 'vault': pd.Timestamp('2013-11-01')}
COST_PTS = 1.0
TODAY_ADR = 698.2
COST_TODAY = COST_PTS / TODAY_ADR
BOOT = 2000


def load_iv_causal(max_date):
    iv = pd.read_parquet(os.path.join(STORE_DIR, 'iv_daily.parquet'))
    iv = iv[iv['trade_date'] <= pd.Timestamp(max_date)].pivot_table(index='trade_date', columns='symbol', values='close').sort_index()
    f = pd.DataFrame(index=iv.index)
    f['VIX'] = iv['VIX']
    f['vix9d_vix'] = iv['VIX9D'] / iv['VIX']
    f['VIX_pct'] = f['VIX'].rolling(250, min_periods=60).apply(lambda a: (a[:-1] < a[-1]).mean(), raw=True)
    f = f.reset_index().sort_values('trade_date')
    f['avail_date'] = f['trade_date'] + pd.Timedelta(days=1)
    return f.drop(columns=['trade_date'])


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
        for c in (900, 958):
            ix = np.flatnonzero((rm >= c) & (rm <= c + 2))
            rec[f'm_{c}'] = float(ro[ix[0]]) if len(ix) else np.nan
        rows.append(rec)

    g = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
    g['adr20'] = g['day_rng'].shift(1).rolling(20, min_periods=15).mean()
    g['pd_close'] = g['m_958'].shift(1)
    g['day_mv'] = (g['m_900'] - g['pd_close']) / g['adr20']
    g['year'] = pd.to_datetime(g['trade_date']).dt.year

    iv = load_iv_causal(b)
    g = pd.merge_asof(g.sort_values('trade_date'), iv, left_on='trade_date', right_on='avail_date', direction='backward')
    g['hi_vol'] = (g['vix9d_vix'] >= 1.0) | (g['VIX_pct'] >= 0.67)
    g['trig'] = (~g['roll']) & g['hi_vol'].fillna(False) & np.isfinite(g['day_mv']) & (np.abs(g['day_mv']) >= 0.50)
    g['lo_trig'] = (~g['roll']) & (~g['hi_vol'].fillna(True)) & np.isfinite(g['day_mv']) & (np.abs(g['day_mv']) >= 0.50)

    if include_outcomes:
        side = np.sign(g['day_mv'])
        gross = side * (g['m_958'] - g['m_900'])
        g['side'] = side
        g['r_today'] = gross / g['adr20'] - COST_TODAY
        g['r_hist'] = (gross - COST_PTS) / g['adr20']
        g['raw_r'] = (g['m_958'] - g['m_900']) / g['adr20']
    else:
        g = g.drop(columns=['m_958'])

    return g[(g['trade_date'] >= pd.Timestamp(a)) & (g['trade_date'] <= pd.Timestamp(b))].reset_index(drop=True)


def score(sub, win, seed=1765):
    sub = sub[np.isfinite(sub['r_today'])].reset_index(drop=True)
    x = sub['r_today'].to_numpy(float); xh = sub['r_hist'].to_numpy(float)
    d = pd.to_datetime(sub['trade_date']).to_numpy(); yrs = sub['year'].to_numpy()
    side = sub['side'].to_numpy()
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
    prng = np.random.default_rng(seed + 100)
    fl = prng.choice([-1.0, 1.0], size=(400, n))
    pl_m = (fl * sub['raw_r'].to_numpy(float)[None, :] - COST_TODAY).mean(axis=1)
    p_pl = float((1 + np.sum(pl_m >= mu)) / 401.0)
    if mu > 0 and p_one <= 0.05 and h1 > 0 and h2 > 0:
        verd = 'HELD ON 2011-2016' if win == 'vault' else 'IN-SAMPLE REF: PASS'
    elif mu > 0:
        verd = 'POSITIVE, NOT CLEAR'
    else:
        verd = 'NOT SHOWN'
    return dict(
        window=win, verdict=verd, n=n, mean_r_today=round(mu, 4), usd_today=round(mu * TODAY_ADR * 2.0, 2),
        mean_r_hist=round(float(xh.mean()), 4), t_stat=round(t, 2), sharpe=round(sh, 2),
        wr=round(100.0 * float((x > 0).mean()), 1), ci90_r=ci90, p_one=round(p_one, 4), p_dir_placebo=round(p_pl, 4),
        halves_r=[round(h1, 4), round(h2, 4)], yrs_pos=yp, yrs_n=len(by_yr), by_year=by_yr,
        ex_top5_r=round(ex5, 2),
        long=[int((side > 0).sum()), round(float(x[side > 0].mean()), 4)],
        short=[int((side < 0).sum()), round(float(x[side < 0].mean()), 4)],
    )


def check():
    g = load_window('NQ', *EXPLORE, include_outcomes=True)
    print('=== CV-111 CHECK ON EXPLORE (2016-2025) ===')
    print(json.dumps(score(g[g['trig']], 'explore'), indent=1))


def count_vault():
    g = load_window('NQ', *VAULT, include_outcomes=False)
    tr = g[g['trig']]
    print(json.dumps(dict(
        vault_days=len(g), n_hi_vol_events=len(tr),
        halves=[int((tr['trade_date'] < HALF['vault']).sum()), int((tr['trade_date'] >= HALF['vault']).sum())],
        long=int((tr['day_mv'] > 0).sum()), short=int((tr['day_mv'] < 0).sum()),
    ), indent=1))


def look_vault():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'):
        sys.exit('vault look already logged: ' + open(MK).read().strip())
    lk = dict(
        family=FAMILY, dataWindow='VAULT 2011-01-04..2016-09-08 stitched 1m NQ + VIX/VIX9D (NEVER SEALED)',
        kind='EXPLORE', tests=1,
        label='VAULT ONE-SHOT (2011-2016): High-Vol Final-Hour Lev-ETF Flow on NQ (15:00->15:58 WITH >=0.5 ADR move)',
        script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY, notes={'vault_one_shot': True},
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
    g = load_window('NQ', *VAULT, include_outcomes=True)
    prim = score(g[g['trig']], 'vault')
    lo_c = score(g[g['lo_trig']], 'vault', seed=1766)
    v9_only = score(g[(~g['roll']) & (g['vix9d_vix'] >= 1.0) & (np.abs(g['day_mv']) >= 0.50)], 'vault', seed=1767)
    es = load_window('ES', *VAULT, include_outcomes=True)
    es_r = es[es['trig']]['r_today'].dropna()
    out = dict(
        look=open(MK).read().strip(), primary=prim,
        described=dict(
            low_vol_contrast=dict(n=lo_c['n'], mean_r_today=lo_c['mean_r_today'], halves=lo_c['halves_r']),
            vix9d_only=dict(n=v9_only['n'], mean_r_today=v9_only['mean_r_today'], halves=v9_only['halves_r'], p_one=v9_only['p_one']),
            ES_hi_vol_mirror=dict(n=int(len(es_r)), mean_r_today=round(float(es_r.mean()), 4) if len(es_r) else None),
        ),
    )
    json.dump(out, open(RES_P, 'w'), indent=1, default=float)
    print('=== ONE-SHOT VAULT RESULT (2011-01-04 .. 2016-09-08) ===')
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    a = sys.argv[1:]
    st = dict(check=check, count_vault=count_vault, look_vault=look_vault, run_vault=run_vault)
    if len(a) == 1 and a[0] in st:
        st[a[0]]()
    else:
        print(__doc__)
