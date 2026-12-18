#!/usr/bin/env python3
"""ONE-SHOT VAULT (2010-03-11..2016-09-08) validation of Mid-Month 401(k) Payroll Inflow:
  Primary (1 counted test): ES first non-roll trading day with dom >= 15 -> RTH Long (09:30->15:58).
  Described mirrors: NQ and RTY on exact same VAULT window + Excl-OPEX-Friday split.

Prereg: docs/MIDMONTH_401K_INFLOW_VAULT_PREREG_20261217.md (ONE counted test, alpha = 0.05).
Stages: check | count_vault | look_vault | run_vault (ONCE only). NEVER touches SEALED.
"""
import json, math, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
ROLL_DIR = os.path.join(ROOT, 'scratch', 'quant', 'roll')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'midmonth_401k_vault')
MK = os.path.join(OUT, 'look_vault.txt')
RES_P = os.path.join(OUT, 'vault_result.json')

FAMILY = CLAIM = 'midmonth_401k_inflow_vault_20261217'
PREREG = 'docs/MIDMONTH_401K_INFLOW_VAULT_PREREG_20261217.md'
SCRIPT = 'scripts/edge_plan/midmonth_401k_vault.py'

EXPLORE = ('2016-09-09', '2025-05-16')
VAULT = ('2010-03-11', '2016-09-08')
HALF = {'explore': pd.Timestamp('2021-01-01'), 'vault': pd.Timestamp('2013-06-01')}
COST_PTS = {'ES': 0.25, 'NQ': 1.0, 'RTY': 0.2}
TODAY_ADR = {'ES': 80.0, 'NQ': 698.2, 'RTY': 42.0}
BOOT = 2000


def load_window(root, a, b, include_outcomes=True):
    path = os.path.join(ROLL_DIR, f'stitched_1m_{root}.parquet')
    warm_a = (pd.Timestamp(a) - pd.Timedelta(days=45)).strftime('%Y-%m-%d')
    df = pd.read_parquet(
        path, columns=['open', 'high', 'low', 'trade_date', 'roll'],
        filters=[('trade_date', '>=', pd.Timestamp(warm_a)), ('trade_date', '<=', pd.Timestamp(b))],
    )
    if len(df) == 0:
        return pd.DataFrame(columns=['trade_date', 'roll', 'year', 'dom', 'dow', 'adr20', 'is_midmo_1st', 'is_opex_fri', 'trig', 'rth_r_today', 'rth_r_hist'])
    assert df['trade_date'].max() <= pd.Timestamp(b), 'window upper bound violated!'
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
        for c in (570, 958):
            ix = np.flatnonzero((rm >= c) & (rm <= c + 2))
            rec[f'm_{c}'] = float(ro[ix[0]]) if len(ix) else np.nan
        rows.append(rec)

    g = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
    dt = pd.to_datetime(g['trade_date'])
    g['year'] = dt.dt.year; g['dom'] = dt.dt.day; g['dow'] = dt.dt.dayofweek
    g['ym'] = dt.dt.to_period('M')
    g['adr20'] = g['day_rng'].shift(1).rolling(20, min_periods=15).mean()
    g['is_midmo_1st'] = (g['dom'] >= 15) & (g.groupby('ym')['dom'].shift(1).fillna(0) < 15)
    g['is_opex_fri'] = (g['dow'] == 4) & (g['dom'] >= 15) & (g['dom'] <= 21)
    g['trig'] = (~g['roll']) & g['is_midmo_1st'] & np.isfinite(g['adr20'])

    cost = COST_PTS[root]
    cost_today = cost / TODAY_ADR[root]
    if include_outcomes:
        g['rth_r_today'] = (g['m_958'] - g['m_570']) / g['adr20'] - cost_today
        g['rth_r_hist'] = (g['m_958'] - g['m_570'] - cost) / g['adr20']
    else:
        g = g.drop(columns=['m_570', 'm_958'])

    return g[(g['trade_date'] >= pd.Timestamp(a)) & (g['trade_date'] <= pd.Timestamp(b))].reset_index(drop=True)


def score_arm(sub, r_col, rh_col, bench_all, win, seed=1):
    sub = sub[np.isfinite(sub[r_col])].reset_index(drop=True)
    x = sub[r_col].to_numpy(float); xh = sub[rh_col].to_numpy(float)
    d = pd.to_datetime(sub['trade_date']).to_numpy(); yrs = sub['year'].to_numpy()
    n = len(x)
    if n < 10:
        return dict(n=n, note='insufficient N')
    mu = float(x.mean()); sd = float(x.std(ddof=1))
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
    by_yr = {int(y): [int((yrs == y).sum()), round(float(x[yrs == y].mean()), 4), round(float(x[yrs == y].sum()), 2)]
             for y in sorted(set(yrs.tolist()))}
    yp = sum(1 for v in by_yr.values() if v[2] > 0)
    ex5 = float(x.sum() - np.sort(x)[-5:].sum()) if n > 10 else float(x.sum())
    return dict(
        n=n, mean_r_today=round(mu, 4), mean_r_hist=round(float(xh.mean()), 4),
        bench_all_days_r=round(float(bench_all), 4), excess_over_bench_r=round(mu - float(bench_all), 4),
        t_stat=round(t, 2), sharpe=round(sh, 2), wr=round(100.0 * float((x > 0).mean()), 1),
        ci90_r=ci90, p_one=round(p_one, 4), halves_r=[round(h1, 4), round(h2, 4)],
        yrs_pos=yp, yrs_n=len(by_yr), by_year=by_yr, ex_top5_r=round(ex5, 2),
    )


def run_win(win):
    a, b = EXPLORE if win == 'explore' else VAULT
    es = load_window('ES', a, b, include_outcomes=True)
    bench_es = float(es[~es['roll']]['rth_r_today'].dropna().mean())
    prim = score_arm(es[es['trig']], 'rth_r_today', 'rth_r_hist', bench_es, win, seed=1770)

    if prim['mean_r_today'] > 0 and prim['excess_over_bench_r'] > 0 and prim['p_one'] <= 0.05 and all(h > 0 for h in prim['halves_r']):
        prim['verdict'] = 'HELD ON 2010-2016' if win == 'vault' else 'IN-SAMPLE REF: PASS'
    elif prim['mean_r_today'] > 0:
        prim['verdict'] = 'POSITIVE, NOT CLEAR'
    else:
        prim['verdict'] = 'NOT SHOWN'

    es_no_opex = es[es['trig'] & (~es['is_opex_fri'])]
    nq = load_window('NQ', a, b, include_outcomes=True)
    bench_nq = float(nq[~nq['roll']]['rth_r_today'].dropna().mean())
    nq_s = score_arm(nq[nq['trig']], 'rth_r_today', 'rth_r_hist', bench_nq, win, seed=1771)

    rty = load_window('RTY', a, b, include_outcomes=True)
    if len(rty):
        bench_rty = float(rty[~rty['roll']]['rth_r_today'].dropna().mean())
        rty_s = score_arm(rty[rty['trig']], 'rth_r_today', 'rth_r_hist', bench_rty, win, seed=1772)
    else:
        rty_s = dict(n=0, note='no RTY data in VAULT (starts 2017)')

    return dict(
        window=win,
        counted_ES=prim,
        described=dict(
            ES_excl_OPEX_Fri=dict(n=int(len(es_no_opex)), mean_r_today=round(float(es_no_opex['rth_r_today'].mean()), 4),
                                  wr=round(100.0 * float((es_no_opex['rth_r_today'] > 0).mean()), 1)),
            NQ_mirror=nq_s,
            RTY_mirror=rty_s,
        ),
    )


def check():
    r = run_win('explore')
    print('=== CV-111 CHECK ON EXPLORE (2016-2025) ===')
    print('ES primary:', json.dumps(r['counted_ES']))
    print('NQ mirror: ', json.dumps({k: v for k, v in r['described']['NQ_mirror'].items() if k != 'by_year'}))
    print('RTY mirror:', json.dumps({k: v for k, v in r['described']['RTY_mirror'].items() if k != 'by_year'}))


def count_vault():
    for sym in ('ES', 'NQ', 'RTY'):
        g = load_window(sym, *VAULT, include_outcomes=False)
        if len(g) == 0:
            print(f"{sym}: vault_days=0 (no VAULT data)")
            continue
        tr = g[g['trig']]
        print(f"{sym}: vault_days={len(g)}, n_events={len(tr)}, halves={[int((tr['trade_date'] < HALF['vault']).sum()), int((tr['trade_date'] >= HALF['vault']).sum())]}")


def look_vault():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'):
        sys.exit('vault look already logged: ' + open(MK).read().strip())
    lk = dict(
        family=FAMILY, dataWindow='VAULT 2010-03-11..2016-09-08 stitched 1m ES (+ NQ/RTY described); NEVER SEALED',
        kind='EXPLORE', tests=1,
        label='VAULT ONE-SHOT (2010-2016): Mid-Month 401k Inflow (1st trading day dom>=15) -> ES RTH Long (09:30-15:58)',
        script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY, notes={'vault_one_shot': True, 'alpha': 0.05},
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
    print(f"\n[ES PRIMARY] -> {r['counted_ES']['verdict']}")
    print(json.dumps(r['counted_ES'], indent=1))
    print('\n=== DESCRIBED MIRRORS ===')
    print('ES_excl_OPEX_Fri:', json.dumps(r['described']['ES_excl_OPEX_Fri']))
    print('NQ_mirror:', json.dumps({k: v for k, v in r['described']['NQ_mirror'].items() if k != 'by_year'}))
    print('RTY_mirror:', json.dumps({k: v for k, v in r['described']['RTY_mirror'].items() if k != 'by_year'}))


if __name__ == '__main__':
    a = sys.argv[1:]
    st = dict(check=check, count_vault=count_vault, look_vault=look_vault, run_vault=run_vault)
    if len(a) == 1 and a[0] in st:
        st[a[0]]()
    else:
        print(__doc__)
