#!/usr/bin/env python3
"""ONE-shot VAULT (2010-03-11..2016-09-08) validation of Multi-Scale Down-Week & DnWk+UpDay AM->PM Carry.

Prereg: docs/MULTISCALE_DNWK_CARRY_VAULT_PREREG_20261217.md (THREE counted tests, Holm at 0.05).
Stages:
  check       : cv-111 verification on 2016-09-09..2025-05-16 EXPLORE (already seen)
  count_vault : outcome-free event count on 2010-03-11..2016-09-08 VAULT (reads prior week/day + 09:30..11:30 trigger ONLY, ZERO 11:30..15:58 outcomes!)
  look_vault  : logs ONE VAULT look (tests=3, Holm) and writes look_vault.txt
  run_vault   : ONCE only; refuses without look_vault.txt or if vault_result.json already exists!
"""
import json, math, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
ROLL_DIR = os.path.join(ROOT, 'scratch', 'quant', 'roll')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'multiscale_dnwk_carry_vault')
MK = os.path.join(OUT, 'look_vault.txt')
RES_P = os.path.join(OUT, 'vault_result.json')

FAMILY = CLAIM = 'multiscale_dnwk_carry_vault_20261217'
PREREG = 'docs/MULTISCALE_DNWK_CARRY_VAULT_PREREG_20261217.md'
SCRIPT = 'scripts/edge_plan/multiscale_dnwk_carry_vault.py'

EXPLORE = ('2016-09-09', '2025-05-16')
VAULT = ('2010-03-11', '2016-09-08')
HALF = {'explore': pd.Timestamp('2021-01-01'), 'vault': pd.Timestamp('2013-06-01')}
AM_THR = 0.25
COST_PTS = 1.0
TODAY_ADR = 698.2
COST_TODAY = COST_PTS / TODAY_ADR
BOOT = 2000


def load_sessions(root, a, b, include_outcomes=True):
    path = os.path.join(ROLL_DIR, f'stitched_1m_{root}.parquet')
    warm_a = (pd.Timestamp(a) - pd.Timedelta(days=65)).strftime('%Y-%m-%d')
    df = pd.read_parquet(
        path,
        columns=['open', 'high', 'low', 'trade_date', 'roll'],
        filters=[('trade_date', '>=', pd.Timestamp(warm_a)), ('trade_date', '<=', pd.Timestamp(b))],
    )
    assert df['trade_date'].max() <= pd.Timestamp(b), 'upper date leak!'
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
        ib_m = (rm >= 570) & (rm < 630)
        rec = {'trade_date': uniq_td[i], 'roll': bool(roll[sl].any()),
               'day_rng': float(np.nanmax(rh) - np.nanmin(rl))}
        for c in (570, 690, 958):
            ix = np.flatnonzero((rm >= c) & (rm <= c + 2))
            rec[f'm_{c}'] = float(ro[ix[0]]) if len(ix) else np.nan
        if include_outcomes:
            ib_hi = float(np.nanmax(rh[ib_m])) if ib_m.any() else np.nan
            ib_lo = float(np.nanmin(rl[ib_m])) if ib_m.any() else np.nan
            bo_side = 0; bo_px = np.nan
            if np.isfinite(ib_hi) and np.isfinite(ib_lo) and np.isfinite(rec['m_958']):
                for k_bar in sl[(rm >= 630) & (rm <= 900)]:
                    if hi[k_bar] > ib_hi:
                        bo_side = 1; bo_px = ib_hi; break
                    if lo[k_bar] < ib_lo:
                        bo_side = -1; bo_px = ib_lo; break
            rec['ib_bo_side'] = bo_side; rec['ib_bo_px'] = bo_px
        rows.append(rec)

    g = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
    dt = pd.to_datetime(g['trade_date'])
    g['year'] = dt.dt.year
    g['ym'] = dt.dt.to_period('M').astype(str)
    iso = dt.dt.isocalendar()
    g['yw'] = iso.year.astype(str) + '-W' + iso.week.astype(str).str.zfill(2)

    g['adr20'] = g['day_rng'].shift(1).rolling(20, min_periods=15).mean()
    m_prev = g.groupby('ym', sort=True)['m_958'].last().pct_change().shift(1)
    w_prev = g.groupby('yw', sort=True)['m_958'].last().pct_change().shift(1)
    g['prior_mo_ret'] = g['ym'].map(m_prev)
    g['prior_wk_ret'] = g['yw'].map(w_prev)
    g['ret_1d'] = g['m_958'].shift(1) - g['m_958'].shift(2)
    g['am_mv'] = (g['m_690'] - g['m_570']) / g['adr20']
    g['carry_trig'] = (~g['roll']) & np.isfinite(g['am_mv']) & (np.abs(g['am_mv']) >= AM_THR) & np.isfinite(g['prior_wk_ret']) & np.isfinite(g['ret_1d'])

    if include_outcomes:
        side = np.sign(g['am_mv'])
        gross_pts = side * (g['m_958'] - g['m_690'])
        g['carry_side'] = side
        g['carry_r_today'] = gross_pts / g['adr20'] - COST_TODAY
        g['carry_r_hist'] = (gross_pts - COST_PTS) / g['adr20']
        g['pm_raw_r'] = (g['m_958'] - g['m_690']) / g['adr20']
        g['ib_bo_r_today'] = np.where(g['ib_bo_side'] != 0, (g['ib_bo_side'] * (g['m_958'] - g['ib_bo_px'])) / g['adr20'] - COST_TODAY, np.nan)
        g['rth_long_today'] = (g['m_958'] - g['m_570']) / g['adr20'] - COST_TODAY
    else:
        g = g.drop(columns=['m_958'])

    g = g[(g['trade_date'] >= pd.Timestamp(a)) & (g['trade_date'] <= pd.Timestamp(b))].reset_index(drop=True)
    return g


def eval_arm(sub, win, seed=1):
    sub = sub[np.isfinite(sub['carry_r_today'])].reset_index(drop=True)
    x = sub['carry_r_today'].to_numpy(float)
    xh = sub['carry_r_hist'].to_numpy(float)
    d = pd.to_datetime(sub['trade_date']).to_numpy()
    yrs = sub['year'].to_numpy()
    side = sub['carry_side'].to_numpy()
    n = len(x)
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
    by_yr = {int(y): [int((yrs == y).sum()), round(float(x[yrs == y].mean()), 4), round(float(x[yrs == y].sum()), 2)] for y in sorted(set(yrs.tolist()))}
    yp = sum(1 for v in by_yr.values() if v[2] > 0)
    ex5 = float(x.sum() - np.sort(x)[-5:].sum()) if n > 10 else float(x.sum())
    # 400x random-direction placebo on exact same days
    raw = sub['pm_raw_r'].to_numpy(float)
    prng = np.random.default_rng(seed + 500)
    fl = prng.choice([-1.0, 1.0], size=(400, n))
    pl_m = (fl * raw[None, :] - COST_TODAY).mean(axis=1)
    p_pl = float((1 + np.sum(pl_m >= mu)) / 401.0)
    return dict(
        n=n, mean_r_today=round(mu, 4), usd_today=round(mu * TODAY_ADR * 2.0, 2),
        mean_r_hist=round(float(xh.mean()), 4),
        t_stat=round(t, 2), sharpe=round(sh, 2), wr=round(100.0 * float((x > 0).mean()), 1),
        ci90_r=ci90, p_one=round(p_one, 4), p_dir_placebo=round(p_pl, 4),
        halves_r=[round(h1, 4), round(h2, 4)], yrs_pos=yp, yrs_n=len(by_yr), by_year=by_yr,
        ex_top5_r=round(ex5, 2),
        long=[int((side > 0).sum()), round(float(x[side > 0].mean()), 4)],
        short=[int((side < 0).sum()), round(float(x[side < 0].mean()), 4)],
    )


def eval_gap(sub_a, sub_b, win, seed=3):
    a = sub_a[np.isfinite(sub_a['carry_r_today'])].reset_index(drop=True)
    b = sub_b[np.isfinite(sub_b['carry_r_today'])].reset_index(drop=True)
    xa, da = a['carry_r_today'].to_numpy(float), pd.to_datetime(a['trade_date']).to_numpy()
    xb, db = b['carry_r_today'].to_numpy(float), pd.to_datetime(b['trade_date']).to_numpy()
    obs = float(xa.mean() - xb.mean())
    rng = np.random.default_rng(seed)
    ia = rng.integers(0, len(xa), size=(BOOT, len(xa)))
    ib = rng.integers(0, len(xb), size=(BOOT, len(xb)))
    bg = xa[ia].mean(axis=1) - xb[ib].mean(axis=1)
    p_one = float((bg <= 0).mean())
    ci90 = [round(float(np.quantile(bg, 0.05)), 4), round(float(np.quantile(bg, 0.95)), 4)]
    hcut = HALF[win]
    h1 = float(xa[da < hcut].mean() - xb[db < hcut].mean())
    h2 = float(xa[da >= hcut].mean() - xb[db >= hcut].mean())
    return dict(n_dn=len(xa), n_up=len(xb), dn_r=round(float(xa.mean()), 4), up_r=round(float(xb.mean()), 4),
                gap_r=round(obs, 4), ci90_r=ci90, p_one=round(p_one, 4), halves_r=[round(h1, 4), round(h2, 4)])


def score_all(win):
    a, b = EXPLORE if win == 'explore' else VAULT
    g = load_sessions('NQ', a, b, include_outcomes=True)
    tr = g[g['carry_trig']]
    dn = tr[tr['prior_wk_ret'] < 0]
    up = tr[tr['prior_wk_ret'] > 0]
    dn_up = dn[dn['ret_1d'] > 0]

    t1 = eval_arm(dn, win, seed=101)
    t2 = eval_arm(dn_up, win, seed=102)
    t3 = eval_gap(dn, up, win, seed=103)

    # Holm correction over the 3 counted tests
    tests = [('T1_PriorWk_DN_Carry', t1, t1['mean_r_today']),
             ('T2_DnWk_UpDay_Carry', t2, t2['mean_r_today']),
             ('T3_DnWk_minus_UpWk_Gap', t3, t3['gap_r'])]
    ps = [t[1]['p_one'] for t in tests]
    order = np.argsort(ps); run_h = 0.0
    for rank, idx in enumerate(order):
        run_h = max(run_h, min(1.0, (len(ps) - rank) * ps[idx]))
        nm, obj, val = tests[idx]
        obj['holm'] = round(run_h, 4)
        if val > 0 and run_h <= 0.05 and all(h > 0 for h in obj['halves_r']):
            obj['verdict'] = 'HELD ON 2010-2016' if win == 'vault' else 'IN-SAMPLE REF: PASS'
        elif val > 0:
            obj['verdict'] = 'POSITIVE, NOT CLEAR'
        else:
            obj['verdict'] = 'NOT SHOWN'

    # Described: ES mirror + IB_BO + UpMo_UpWk_DnDay RTH Long
    es = load_sessions('ES', a, b, include_outcomes=True)
    es_tr = es[es['carry_trig']]
    es_dn = es_tr[es_tr['prior_wk_ret'] < 0]; es_up = es_tr[es_tr['prior_wk_ret'] > 0]

    def _mini(s):
        v = s.dropna().to_numpy(float)
        return dict(n=int(len(v)), mean_r=round(float(v.mean()), 4)) if len(v) else dict(n=0, mean_r=None)

    nq_clean = g[~g['roll']]
    desc = dict(
        NQ_PriorWk_UP_Carry=eval_arm(up, win, seed=104),
        ES_PriorWk_DN_Carry=_mini(es_dn['carry_r_today']),
        ES_DnWk_UpDay_Carry=_mini(es_dn[es_dn['ret_1d'] > 0]['carry_r_today']),
        ES_PriorWk_UP_Carry=_mini(es_up['carry_r_today']),
        NQ_IB_BO_PriorWk_DN=_mini(nq_clean[nq_clean['prior_wk_ret'] < 0]['ib_bo_r_today']),
        NQ_IB_BO_DnWk_UpDay=_mini(nq_clean[(nq_clean['prior_wk_ret'] < 0) & (nq_clean['ret_1d'] > 0)]['ib_bo_r_today']),
        NQ_IB_BO_UpMo_UpWk=_mini(nq_clean[(nq_clean['prior_mo_ret'] > 0) & (nq_clean['prior_wk_ret'] > 0)]['ib_bo_r_today']),
        NQ_UpMo_UpWk_DnDay_RTH_Long=_mini(nq_clean[(nq_clean['prior_mo_ret'] > 0) & (nq_clean['prior_wk_ret'] > 0) & (nq_clean['ret_1d'] < 0)]['rth_long_today']),
    )
    return dict(window=win, first=a, last=b, counted=dict(T1=t1, T2=t2, T3=t3), described=desc)


def check():
    r = score_all('explore')
    print('=== CV-111 CHECK ON EXPLORE (2016-2025) ===')
    for k, v in r['counted'].items():
        print(f"  {k}: {json.dumps(v)}")


def count_vault():
    g = load_sessions('NQ', VAULT[0], VAULT[1], include_outcomes=False)
    tr = g[g['carry_trig']]
    dn = tr[tr['prior_wk_ret'] < 0]; up = tr[tr['prior_wk_ret'] > 0]; dn_up = dn[dn['ret_1d'] > 0]
    print(json.dumps(dict(
        vault_days=len(g), first=str(g['trade_date'].min().date()), last=str(g['trade_date'].max().date()),
        T1_PriorWk_DN_n=len(dn), T1_halves=[int((dn['trade_date'] < HALF['vault']).sum()), int((dn['trade_date'] >= HALF['vault']).sum())],
        T2_DnWk_UpDay_n=len(dn_up), T2_halves=[int((dn_up['trade_date'] < HALF['vault']).sum()), int((dn_up['trade_date'] >= HALF['vault']).sum())],
        PriorWk_UP_n=len(up),
    ), indent=1))


def look_vault():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'):
        sys.exit('vault look already logged: ' + open(MK).read().strip())
    lk = dict(
        family=FAMILY,
        dataWindow='VAULT 2010-03-11..2016-09-08 stitched 1m NQ (+ ES described); NEVER SEALED',
        kind='EXPLORE', tests=3,
        label='VAULT ONE-SHOT (2010-2016): T1 PriorWk_DN Carry, T2 DnWk+UpDay Carry, T3 DnWk-UpWk Regime Gap (11:30->15:58, Holm)',
        script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
        notes={'vault_one_shot': True, 'holm': 0.05},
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
    r = score_all('vault')
    r['look'] = open(MK).read().strip()
    json.dump(r, open(RES_P, 'w'), indent=1, default=float)
    print('=== ONE-SHOT VAULT RESULT (2010-03-11 .. 2016-09-08) ===')
    for k, v in r['counted'].items():
        print(f"\n[{k}] -> {v['verdict']}")
        print(json.dumps(v, indent=1))
    print('\n=== DESCRIBED (ES mirror + IB_BO + UpMo_UpWk_DnDay) ===')
    for k, v in r['described'].items():
        if k == 'NQ_PriorWk_UP_Carry':
            print(f"  {k}: n={v['n']} mean_r_today={v['mean_r_today']} mean_r_hist={v['mean_r_hist']} halves={v['halves_r']} L={v['long']} S={v['short']}")
        else:
            print(f"  {k}: {v}")


if __name__ == '__main__':
    a = sys.argv[1:]
    st = dict(check=check, count_vault=count_vault, look_vault=look_vault, run_vault=run_vault)
    if len(a) == 1 and a[0] in st:
        st[a[0]]()
    else:
        print(__doc__)
