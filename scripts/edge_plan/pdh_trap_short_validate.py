#!/usr/bin/env python3
"""ONE-SHOT Validation of First-Hour PDH Trap Short (10:30->15:58):
  Stage 1: ES VAULT (2010-03-11..2016-09-08) — look_vault | run_vault
  Stage 2: RTY SEALED (2025-05-17..2026-06-14, END=2026-06-14) — count_sealed | spend_sealed | run_sealed

Prereg: docs/PDH_TRAP_SHORT_VALIDATE_PREREG_20261217.md
"""
import json, math, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
ROLL_DIR = os.path.join(ROOT, 'scratch', 'quant', 'roll')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'pdh_trap_short_validate')

MK_V = os.path.join(OUT, 'look_vault.txt')
RES_V = os.path.join(OUT, 'vault_result.json')
MK_S = os.path.join(OUT, 'look_sealed.txt')
RES_S = os.path.join(OUT, 'sealed_result.json')

PREREG = 'docs/PDH_TRAP_SHORT_VALIDATE_PREREG_20261217.md'
SCRIPT = 'scripts/edge_plan/pdh_trap_short_validate.py'

VAULT = ('2010-03-11', '2016-09-08')
SEALED = ('2025-05-17', '2026-06-14')
VAULT_HALF = pd.Timestamp('2013-06-01')
COST_PTS = {'ES': 0.25, 'RTY': 0.20}
TODAY_ADR = {'ES': 80.0, 'RTY': 42.0}
BOOT = 2000


def load_window(sym, a, b, include_outcomes=True):
    path = os.path.join(ROLL_DIR, f'stitched_1m_{sym}.parquet')
    warm_a = (pd.Timestamp(a) - pd.Timedelta(days=45)).strftime('%Y-%m-%d')
    df = pd.read_parquet(
        path, columns=['open', 'high', 'low', 'trade_date', 'roll'],
        filters=[('trade_date', '>=', pd.Timestamp(warm_a)), ('trade_date', '<=', pd.Timestamp(b))],
    )
    assert df['trade_date'].max() <= pd.Timestamp(b), f'{sym} upper bound {b} violated!'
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
        rth_m = (rm >= 570) & (rm <= 958)
        if rth_m.sum() < 30:
            continue
        h1_m = (rm >= 570) & (rm < 630)
        rec = {
            'trade_date': uniq_td[i], 'roll': bool(roll[sl].any()),
            'day_rng': float(np.nanmax(rh) - np.nanmin(rl)),
            'rth_hi': float(np.nanmax(rh[rth_m])), 'rth_lo': float(np.nanmin(rl[rth_m])),
            'h1_hi': float(np.nanmax(rh[h1_m])) if h1_m.any() else np.nan,
            'h1_lo': float(np.nanmin(rl[h1_m])) if h1_m.any() else np.nan,
        }
        for tag, c in [('p1h', 630), ('pend', 958)]:
            ix = np.flatnonzero((rm >= c) & (rm <= c + 2))
            rec[tag] = float(ro[ix[0]]) if len(ix) else np.nan
        rows.append(rec)

    g = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
    dt = pd.to_datetime(g['trade_date'])
    g['year'] = dt.dt.year
    g['adr20'] = g['day_rng'].shift(1).rolling(20, min_periods=15).mean()
    g['pdh'] = g['rth_hi'].shift(1)
    g['pdl'] = g['rth_lo'].shift(1)
    g['trig'] = (
        (~g['roll']) & np.isfinite(g['adr20']) & np.isfinite(g['pdh']) & np.isfinite(g['pdl'])
        & (g['h1_hi'] > g['pdh']) & (g['p1h'] < g['pdh']) & (g['h1_lo'] > g['pdl'])
    )

    cost = COST_PTS[sym]
    cost_today = cost / TODAY_ADR[sym]
    if include_outcomes:
        g['short_r_today'] = (g['p1h'] - g['pend']) / g['adr20'] - cost_today
        g['short_r_hist'] = (g['p1h'] - g['pend'] - cost) / g['adr20']
        g['short_pts'] = (g['p1h'] - g['pend']) - cost
    else:
        g = g.drop(columns=['pend'])

    return g[(g['trade_date'] >= pd.Timestamp(a)) & (g['trade_date'] <= pd.Timestamp(b))].reset_index(drop=True)


def look_vault():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(MK_V) and open(MK_V).read().strip() not in ('', 'None'):
        sys.exit('vault look already logged: ' + open(MK_V).read().strip())
    lk = dict(
        family='es_pdh_trap_short_vault_20261217',
        dataWindow='VAULT 2010-03-11..2016-09-08 stitched 1m ES; NEVER SEALED',
        kind='EXPLORE', tests=1,
        label='VAULT ONE-SHOT (2010-2016): ES 1st-Hour PDH Trap Short (10:30->15:58)',
        script=SCRIPT, prereg=PREREG, claimSlug='es_pdh_trap_short_vault_20261217',
        ref='es_pdh_trap_short_vault_20261217', notes={'vault_one_shot': True},
    )
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
    open(MK_V, 'w').write(str(lid) + '\n')
    print('vault_look', lid)


def run_vault():
    assert os.path.exists(MK_V) and open(MK_V).read().strip() not in ('', 'None')
    if os.path.exists(RES_V):
        sys.exit('VAULT already spent')
    g = load_window('ES', *VAULT, include_outcomes=True)
    cl = g[~g['roll'] & np.isfinite(g['short_r_today'])]
    bench = float(cl['short_r_today'].mean())
    sub = g[g['trig'] & np.isfinite(g['short_r_today'])].reset_index(drop=True)
    x = sub['short_r_today'].to_numpy(float); xh = sub['short_r_hist'].to_numpy(float)
    d = pd.to_datetime(sub['trade_date']).to_numpy(); yrs = sub['year'].to_numpy()
    n = len(x); mu = float(x.mean()); sd = float(x.std(ddof=1))
    t = float(mu / (sd / math.sqrt(n)))
    rng = np.random.default_rng(1774)
    bm = x[rng.integers(0, n, size=(BOOT, n))].mean(axis=1)
    p_one = float((bm <= 0).mean())
    # Excess p-value vs random non-roll days
    pool = cl['short_r_today'].to_numpy(float)
    pl_m = np.array([pool[rng.choice(len(pool), size=n, replace=False)].mean() for _ in range(1000)])
    p_ex = float((1 + np.sum(pl_m >= mu)) / 1001.0)
    h1 = float(x[d < VAULT_HALF].mean()); h2 = float(x[d >= VAULT_HALF].mean())
    yp = sum(1 for y in set(yrs.tolist()) if x[yrs == y].sum() > 0)
    ex5 = float(x.sum() - np.sort(x)[-5:].sum())
    verdict = 'HELD ON 2010-2016' if (mu > 0 and mu > bench and p_one <= 0.05 and h1 > 0 and h2 > 0) else (
        'EXCESS POSITIVE, NOT CLEAR' if (mu > bench) else 'NOT SHOWN')
    out = dict(
        look=open(MK_V).read().strip(), window=f'{VAULT[0]}..{VAULT[1]}', verdict=verdict,
        n=n, mean_r_today=round(mu, 4), mean_r_hist=round(float(xh.mean()), 4),
        bench_short_r=round(bench, 4), excess_r=round(mu - bench, 4),
        wr=round(100.0 * float((x > 0).mean()), 1), t_stat=round(t, 2),
        p_one=round(p_one, 4), p_vs_random_days=round(p_ex, 4),
        halves_r=[round(h1, 4), round(h2, 4)], yrs_pos=f'{yp}/{len(set(yrs.tolist()))}', ex_top5_r=round(ex5, 2),
    )
    json.dump(out, open(RES_V, 'w'), indent=1, default=float)
    print('=== STEP 1: ES VAULT (2010-2016) ===')
    print(json.dumps(out, indent=1))


def count_sealed():
    g = load_window('RTY', *SEALED, include_outcomes=False)
    tr = g[g['trig']]
    print(json.dumps(dict(window=f'{SEALED[0]}..{SEALED[1]}', total_days=len(g), n_events=len(tr)), indent=1))


def spend_sealed():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(MK_S) and open(MK_S).read().strip() not in ('', 'None'):
        sys.exit('SEALED look already spent: ' + open(MK_S).read().strip())
    lk = dict(
        family='rty_pdh_trap_short_sealed_20261217',
        dataWindow=f'SEALED {SEALED[0]}..{SEALED[1]} stitched 1m RTY (+ ES described)',
        kind='SEALED', tests=1,
        label='ONE-SHOT SEALED (2025-05-17..2026-06-14): RTY 1st-Hour PDH Trap Short (10:30->15:58, 1 M2K, 0.2 pt cost)',
        script=SCRIPT, prereg=PREREG, claimSlug='rty_pdh_trap_short_sealed_20261217',
        ref='rty_pdh_trap_short_sealed_20261217_sealed',
        notes={'user_go': '2026-12-17 16:49 ET ("Do 1-3 in order")', 'end_date': SEALED[1]},
    )
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
    assert lid is not None, 'spendSealedLook returned null'
    open(MK_S, 'w').write(str(lid) + '\n')
    print('sealed_look', lid)


def run_sealed():
    assert os.path.exists(MK_S) and open(MK_S).read().strip() not in ('', 'None')
    if os.path.exists(RES_S):
        sys.exit('SEALED already spent')
    g = load_window('RTY', *SEALED, include_outcomes=True)
    assert g['trade_date'].max() <= pd.Timestamp(SEALED[1])
    cl = g[~g['roll'] & np.isfinite(g['short_r_hist'])]
    bench = float(cl['short_r_hist'].mean())
    sub = g[g['trig'] & np.isfinite(g['short_r_hist'])].reset_index(drop=True)
    r = sub['short_r_hist'].to_numpy(float)
    pts = sub['short_pts'].to_numpy(float)
    usd_m2k = pts * 5.0
    n = len(r); mu = float(r.mean()); sd = float(r.std(ddof=1))
    t = float(mu / (sd / math.sqrt(n)))
    sh = float(mu / sd * math.sqrt(252.0))
    rng = np.random.default_rng(1775)
    bm = r[rng.integers(0, n, size=(BOOT, n))].mean(axis=1)
    p_one = float((bm <= 0).mean())
    ci90 = [round(float(np.quantile(bm, 0.05)), 4), round(float(np.quantile(bm, 0.95)), 4)]
    pool = cl['short_r_hist'].to_numpy(float)
    pl_m = np.array([pool[rng.choice(len(pool), size=n, replace=False)].mean() for _ in range(1000)])
    p_ex = float((1 + np.sum(pl_m >= mu)) / 1001.0)
    cum = np.cumsum(usd_m2k)
    dd = float(np.max(np.maximum(0.0, np.maximum.accumulate(np.insert(cum, 0, 0.0))[1:] - cum)))
    ex1 = float(r.sum() - r.max()); ex2 = float(r.sum() - np.sort(r)[-2:].sum())

    if mu > 0 and mu > bench and p_one <= 0.05 and ex1 > 0:
        verdict = 'HELD ON SEALED'
    elif mu > 0 and mu > bench:
        verdict = 'POSITIVE, CONSISTENT (LOW POWER)'
    elif mu > 0:
        verdict = 'POSITIVE, BELOW BENCHMARK'
    else:
        verdict = 'FAILED ON SEALED'

    es = load_window('ES', *SEALED, include_outcomes=True)
    es_cl = es[~es['roll'] & np.isfinite(es['short_r_hist'])]
    es_sub = es[es['trig'] & np.isfinite(es['short_r_hist'])]
    out = dict(
        look=open(MK_S).read().strip(), window=f'{SEALED[0]}..{SEALED[1]}', verdict=verdict,
        n=n, mean_r=round(mu, 4), sum_r=round(float(r.sum()), 2),
        bench_short_r=round(bench, 4), excess_r=round(mu - bench, 4),
        pts_per_trade=round(float(pts.mean()), 2),
        usd_m2k_per_trade=round(float(usd_m2k.mean()), 2), total_usd_m2k=round(float(usd_m2k.sum()), 2),
        max_dd_usd_m2k=round(dd, 2), wr=round(100.0 * float((pts > 0).mean()), 1),
        t_stat=round(t, 2), sharpe=round(sh, 2), ci90_r=ci90,
        p_one=round(p_one, 4), p_vs_random_days=round(p_ex, 4),
        ex_top1_r=round(ex1, 2), ex_top2_r=round(ex2, 2),
        described=dict(
            ES_PDH_Trap_Short=dict(
                n=int(len(es_sub)), mean_r=round(float(es_sub['short_r_hist'].mean()), 4),
                bench_short_r=round(float(es_cl['short_r_hist'].mean()), 4),
                wr=round(100.0 * float((es_sub['short_pts'] > 0).mean()), 1),
            )
        ),
    )
    json.dump(out, open(RES_S, 'w'), indent=1, default=float)
    print('\n=== STEP 2: RTY SEALED (2025-05-17 .. 2026-06-14) ===')
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    a = sys.argv[1:]
    st = dict(look_vault=look_vault, run_vault=run_vault, count_sealed=count_sealed, spend_sealed=spend_sealed, run_sealed=run_sealed)
    if len(a) == 1 and a[0] in st:
        st[a[0]]()
    else:
        print(__doc__)
