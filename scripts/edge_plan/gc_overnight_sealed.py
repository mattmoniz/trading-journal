#!/usr/bin/env python3
"""ONE-SHOT SEALED CHECK (2025-05-17..2026-06-14) of Gold (GC) Post-COMEX Overnight Long (13:30->Next 08:20 ET).

Prereg: docs/GC_POST_COMEX_OVERNIGHT_SEALED_PREREG_20261217.md (ONE counted test).
Enforces hr-023: spendSealedLook() via scripts/msm/log_look.mjs (kind='SEALED'), END = 2026-06-14.
Stages: check_explore | count_sealed (outcome-free) | spend_look | run_sealed (ONCE only).
"""
import json, math, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
STAT_DIR = os.path.join(ROOT, 'scratch', 'stat_model')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'gc_overnight_sealed')
MK = os.path.join(OUT, 'look_sealed.txt')
RES_P = os.path.join(OUT, 'sealed_result.json')

FAMILY = CLAIM = 'gc_post_comex_overnight_sealed_20261217'
PREREG = 'docs/GC_POST_COMEX_OVERNIGHT_SEALED_PREREG_20261217.md'
SCRIPT = 'scripts/edge_plan/gc_overnight_sealed.py'

EXP_A, EXP_B = '2016-09-09', '2025-05-16'
SEALED_A, SEALED_B = '2025-05-17', '2026-06-14'
COST_PTS = {'GC': 0.20, 'SI': 0.01}
MGC_MULT = 10.0  # $10 per point on Micro Gold (MGC)
BOOT = 2000


def load_window(sym, a, b, include_outcomes=True):
    path = os.path.join(STAT_DIR, f'stitched_1m_{sym}.parquet')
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
        rec = {'trade_date': uniq_td[i], 'roll': bool(roll[sl].any()),
               'day_rng': float(np.nanmax(rh) - np.nanmin(rl))}
        for c in (500, 810):
            ix = np.flatnonzero((rm >= c) & (rm <= c + 2))
            rec[f'm_{c}'] = float(ro[ix[0]]) if len(ix) else np.nan
        rows.append(rec)

    g = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
    dt = pd.to_datetime(g['trade_date'])
    g['year'] = dt.dt.year
    g['adr20'] = g['day_rng'].shift(1).rolling(20, min_periods=15).mean()
    g['next_roll'] = g['roll'].shift(-1).fillna(True).astype(bool)
    g['next_date'] = g['trade_date'].shift(-1)
    # Must ensure exit date is also strictly <= b!
    g['trig'] = (~g['roll']) & (~g['next_roll']) & (g['next_date'] <= pd.Timestamp(b)) & np.isfinite(g['adr20'])

    cost = COST_PTS[sym]
    if include_outcomes:
        g['next_500'] = g['m_500'].shift(-1)
        g['ovn_pts'] = (g['next_500'] - g['m_810']) - cost
        g['ovn_r'] = g['ovn_pts'] / g['adr20']
        g['pit_pts'] = (g['m_810'] - g['m_500']) - cost
        g['pit_r'] = g['pit_pts'] / g['adr20']
    else:
        g = g.drop(columns=['m_500', 'm_810'])

    return g[(g['trade_date'] >= pd.Timestamp(a)) & (g['trade_date'] <= pd.Timestamp(b))].reset_index(drop=True)


def check_explore():
    """Compare GC Overnight vs Pit Daytime on EXPLORE (2016-2025) for context."""
    g = load_window('GC', EXP_A, EXP_B, include_outcomes=True)
    sub = g[g['trig'] & np.isfinite(g['ovn_r']) & np.isfinite(g['pit_r'])]
    print('=== EXPLORE (2016-2025) GC OVERNIGHT vs PIT DAYTIME ===')
    print(f"  N={len(sub)}")
    print(f"  Overnight (13:30->08:20): mean_r={sub['ovn_r'].mean():+.4f}  sum_r={sub['ovn_r'].sum():+.2f}  WR={(sub['ovn_r']>0).mean()*100:.1f}%")
    print(f"  Pit Day   (08:20->13:30): mean_r={sub['pit_r'].mean():+.4f}  sum_r={sub['pit_r'].sum():+.2f}  WR={(sub['pit_r']>0).mean()*100:.1f}%")


def count_sealed():
    g = load_window('GC', SEALED_A, SEALED_B, include_outcomes=False)
    tr = g[g['trig']]
    print(json.dumps(dict(
        window=f'{SEALED_A}..{SEALED_B}', total_days=len(g), n_nights=len(tr),
        first_night=str(tr['trade_date'].min().date()), last_night=str(tr['trade_date'].max().date()),
    ), indent=1))


def spend_look():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'):
        sys.exit('SEALED look already spent: ' + open(MK).read().strip())
    lk = dict(
        family=FAMILY,
        dataWindow=f'SEALED {SEALED_A}..{SEALED_B} stitched 1m GC (+ SI described)',
        kind='SEALED', tests=1,
        label='ONE-SHOT SEALED (2025-05-17..2026-06-14): GC Post-COMEX Overnight Long (13:30->Next 08:20 ET, 1 MGC, 0.2 pt cost)',
        script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_sealed',
        notes={'user_go': '2026-12-17 16:56 ET ("Check out gold overnighy")', 'end_date': SEALED_B},
    )
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-400:]
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
    assert lid is not None, 'spendSealedLook returned null'
    open(MK, 'w').write(str(lid) + '\n')
    print('sealed_look', lid)


def run_sealed():
    assert os.path.exists(MK) and open(MK).read().strip() not in ('', 'None')
    if os.path.exists(RES_P):
        sys.exit('SEALED already spent: ' + RES_P)
    g = load_window('GC', SEALED_A, SEALED_B, include_outcomes=True)
    assert g['trade_date'].max() <= pd.Timestamp(SEALED_B)
    sub = g[g['trig'] & np.isfinite(g['ovn_r'])].reset_index(drop=True)
    r = sub['ovn_r'].to_numpy(float)
    pts = sub['ovn_pts'].to_numpy(float)
    usd = pts * MGC_MULT
    pit = sub['pit_r'].dropna().to_numpy(float)
    pit_pts = sub['pit_pts'].dropna().to_numpy(float)
    n = len(r)
    mu = float(r.mean()); sd = float(r.std(ddof=1))
    t = float(mu / (sd / math.sqrt(n)))
    sh = float(mu / sd * math.sqrt(252.0))
    rng = np.random.default_rng(1778)
    bm = r[rng.integers(0, n, size=(BOOT, n))].mean(axis=1)
    p_one = float((bm <= 0).mean())
    ci90 = [round(float(np.quantile(bm, 0.05)), 4), round(float(np.quantile(bm, 0.95)), 4)]

    # Split into 2 halves of SEALED (~6.5 months each)
    mid_d = pd.Timestamp('2025-12-01')
    d = pd.to_datetime(sub['trade_date']).to_numpy()
    h1 = float(r[d < mid_d].mean()); h2 = float(r[d >= mid_d].mean())

    cum = np.cumsum(usd)
    dd = float(np.max(np.maximum(0.0, np.maximum.accumulate(np.insert(cum, 0, 0.0))[1:] - cum)))
    ex5 = float(r.sum() - np.sort(r)[-5:].sum())
    pit_mu = float(pit.mean())

    if mu > 0 and p_one <= 0.05 and ex5 > 0 and mu > pit_mu:
        verdict = 'HELD ON SEALED'
    elif mu > 0 and p_one <= 0.05 and ex5 > 0:
        verdict = 'POSITIVE, DRIFT-CONFOUNDED'
    elif mu > 0:
        verdict = 'POSITIVE, NOT CLEAR'
    else:
        verdict = 'FAILED ON SEALED'

    # Described: SI mirror on exact same SEALED window
    si = load_window('SI', SEALED_A, SEALED_B, include_outcomes=True)
    si_sub = si[si['trig'] & np.isfinite(si['ovn_r'])]

    out = dict(
        look=open(MK).read().strip(), window=f'{SEALED_A}..{SEALED_B}', verdict=verdict,
        n=n, mean_r=round(mu, 4), sum_r=round(float(r.sum()), 2),
        pts_per_night=round(float(pts.mean()), 2), total_pts=round(float(pts.sum()), 1),
        usd_mgc_per_night=round(float(usd.mean()), 2), total_usd_mgc=round(float(usd.sum()), 2),
        max_dd_usd_mgc=round(dd, 2), worst_night_usd_mgc=round(float(usd.min()), 2),
        wr=round(100.0 * float((pts > 0).mean()), 1),
        t_stat=round(t, 2), sharpe=round(sh, 2), ci90_r=ci90, p_one=round(p_one, 4),
        halves_r=[round(h1, 4), round(h2, 4)], ex_top5_r=round(ex5, 2),
        described=dict(
            GC_Pit_Daytime_0820_1330=dict(
                n=int(len(pit)), mean_r=round(pit_mu, 4), sum_r=round(float(pit.sum()), 2),
                pts_per_day=round(float(pit_pts.mean()), 2), total_pts=round(float(pit_pts.sum()), 1),
                wr=round(100.0 * float((pit_pts > 0).mean()), 1),
            ),
            SI_Overnight_1330_0820=dict(
                n=int(len(si_sub)), mean_r=round(float(si_sub['ovn_r'].mean()), 4),
                wr=round(100.0 * float((si_sub['ovn_pts'] > 0).mean()), 1),
            ),
        ),
    )
    json.dump(out, open(RES_P, 'w'), indent=1, default=float)
    print('=== ONE-SHOT SEALED VERDICT: GC OVERNIGHT (2025-05-17 .. 2026-06-14) ===')
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    a = sys.argv[1:]
    st = dict(check_explore=check_explore, count_sealed=count_sealed, spend_look=spend_look, run_sealed=run_sealed)
    if len(a) == 1 and a[0] in st:
        st[a[0]]()
    else:
        print(__doc__)
