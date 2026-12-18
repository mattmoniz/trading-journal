#!/usr/bin/env python3
"""ONE-shot VAULT (2010-03-11..2016-09-08) validation of Lead #1: Broad-ES Big Day -> Fade NQ Next RTH.

Prereg: docs/ES_TO_NQ_NEXTDAY_FADE_VAULT_PREREG_20261217.md (ONE counted test).
Stages (strictly enforced):
  check       : cv-111 end-to-end verification on 2016-09-09..2025-05-16 EXPLORE (already seen)
  count_vault : outcome-free event count on 2010-03-11..2016-09-08 VAULT (reads ES signal only, ZERO NQ outcomes!)
  look_vault  : logs ONE VAULT look into research_looks and writes look_vault.txt
  run_vault   : ONCE only; refuses without look_vault.txt or if vault_result.json already exists!
"""
import json, math, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
ROLL_DIR = os.path.join(ROOT, 'scratch', 'quant', 'roll')
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'es_to_nq_nextday_fade_vault')
MK = os.path.join(OUT, 'look_vault.txt')
RES_P = os.path.join(OUT, 'vault_result.json')

FAMILY = CLAIM = 'es_to_nq_nextday_fade_20261217'
PREREG = 'docs/ES_TO_NQ_NEXTDAY_FADE_VAULT_PREREG_20261217.md'
SCRIPT = 'scripts/edge_plan/es_to_nq_nextday_fade_vault.py'

EXPLORE = ('2016-09-09', '2025-05-16')
VAULT = ('2010-03-11', '2016-09-08')
HALF = {'explore': pd.Timestamp('2021-01-01'), 'vault': pd.Timestamp('2013-06-01')}
THR_PRIMARY = 0.65
COST_PTS = 1.0          # $1 Lucid RT fee (0.5 pt) + 1 tick/side slippage (0.5 pt) = 1.0 pt MNQ
TODAY_ADR = 698.2       # reference cash ADR20 for today's-dollar comparison
BOOT = 2000


def load_daily(root, a, b):
    """Load canonical stitched 1m bars for [a, b] and build strictly causal daily RTH clock table."""
    path = os.path.join(ROLL_DIR, f'stitched_1m_{root}.parquet')
    # Load extra 35 calendar days before 'a' purely for causal ADR20 warmup (capped <= b; never touches SEALED!)
    warm_a = (pd.Timestamp(a) - pd.Timedelta(days=40)).strftime('%Y-%m-%d')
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
        rec = {'trade_date': uniq_td[i], 'roll': bool(roll[sl].any()),
               'day_rng': float(np.nanmax(rh) - np.nanmin(rl))}
        for c in (570, 690, 958):
            ix = np.flatnonzero((rm >= c) & (rm <= c + 2))
            rec[f'm_{c}'] = float(ro[ix[0]]) if len(ix) else np.nan
        rows.append(rec)

    g = pd.DataFrame(rows).sort_values('trade_date').reset_index(drop=True)
    g['adr20'] = g['day_rng'].shift(1).rolling(20, min_periods=15).mean()
    # Strictly prior trading day's completed RTH return in its own causal ADR20 units
    g['pd_rth_ret'] = (g['m_958'].shift(1) - g['m_570'].shift(1)) / g['adr20']
    g['pd_roll'] = g['roll'].shift(1).fillna(False).astype(bool)
    g = g[(g['trade_date'] >= pd.Timestamp(a)) & (g['trade_date'] <= pd.Timestamp(b))].reset_index(drop=True)
    return g


def build_joined(win, include_nq_outcomes=True):
    a, b = EXPLORE if win == 'explore' else VAULT
    es = load_daily('ES', a, b)[['trade_date', 'roll', 'pd_roll', 'pd_rth_ret']].rename(
        columns={'roll': 'es_roll', 'pd_roll': 'es_pd_roll', 'pd_rth_ret': 'es_pd'}
    )
    if not include_nq_outcomes:
        # Outcome-free VAULT event count: reads ES signal + NQ calendar/roll ONLY (no NQ prices!)
        nq = load_daily('NQ', a, b)[['trade_date', 'roll', 'adr20']]
        m = nq.merge(es, on='trade_date', how='inner')
        m = m[(~m['roll']) & (~m['es_roll']) & (~m['es_pd_roll']) & np.isfinite(m['es_pd']) & np.isfinite(m['adr20'])].reset_index(drop=True)
        return m

    nq = load_daily('NQ', a, b)
    m = nq.merge(es, on='trade_date', how='inner')
    m = m[(~m['roll']) & (~m['es_roll']) & (~m['es_pd_roll']) & np.isfinite(m['es_pd'])
          & np.isfinite(m['adr20']) & np.isfinite(m['m_570']) & np.isfinite(m['m_958'])].reset_index(drop=True)
    m['year'] = pd.to_datetime(m['trade_date']).dt.year
    return m


def score_window(m, win, thr=THR_PRIMARY):
    sub = m[m['es_pd'].abs() >= thr].reset_index(drop=True)
    side = np.where(sub['es_pd'] >= thr, -1, 1)
    gross_pts = side * (sub['m_958'].to_numpy(float) - sub['m_570'].to_numpy(float))
    adr = sub['adr20'].to_numpy(float)
    net_pts = gross_pts - COST_PTS
    r_hist = net_pts / adr
    r_today = gross_pts / adr - (COST_PTS / TODAY_ADR)
    dates = pd.to_datetime(sub['trade_date']).to_numpy()
    years = sub['year'].to_numpy()

    n = int(len(r_hist))
    mean_r = float(r_hist.mean())
    sd = float(r_hist.std(ddof=1))
    t_stat = float(mean_r / (sd / math.sqrt(n))) if sd > 1e-9 else 0.0
    sharpe = float(mean_r / sd * math.sqrt(252.0)) if sd > 1e-9 else 0.0

    # Day-blocked bootstrap (1 trade/day here, 2,000 resamples)
    rng = np.random.default_rng(674)
    idx = rng.integers(0, n, size=(BOOT, n))
    bm = r_hist[idx].mean(axis=1)
    p_one = float((bm <= 0).mean())
    ci90 = [round(float(np.quantile(bm, 0.05)), 4), round(float(np.quantile(bm, 0.95)), 4)]

    hcut = HALF[win]
    h1 = float(r_hist[dates < hcut].mean()) if (dates < hcut).any() else np.nan
    h2 = float(r_hist[dates >= hcut].mean()) if (dates >= hcut).any() else np.nan

    # Verdict (frozen)
    if mean_r > 0 and p_one <= 0.05 and h1 > 0 and h2 > 0:
        verd = 'HELD ON 2010-2016' if win == 'vault' else 'IN-SAMPLE REF: PASS'
    elif mean_r > 0:
        verd = 'POSITIVE, NOT CLEAR'
    else:
        verd = 'NOT SHOWN'

    # 400x random-direction placebo on exact same days
    raw_mv = (sub['m_958'].to_numpy(float) - sub['m_570'].to_numpy(float))
    rl = (raw_mv - COST_PTS) / adr; rs = (-raw_mv - COST_PTS) / adr
    prng = np.random.default_rng(999)
    fl = prng.integers(0, 2, size=(400, n))
    pl_m = np.where(fl == 1, rl[None, :], rs[None, :]).mean(axis=1)
    p_pl = float((1 + np.sum(pl_m >= mean_r)) / 401.0)

    # Year-by-year + AM/PM + Long/Short + ex-top5
    by_yr = {}
    for y in sorted(set(years.tolist())):
        ym = (years == y)
        by_yr[int(y)] = [int(ym.sum()), round(float(r_hist[ym].mean()), 4), round(float(r_hist[ym].sum()), 2)]
    yrs_pos = sum(1 for v in by_yr.values() if v[2] > 0)
    ex5 = float(r_hist.sum() - np.sort(r_hist)[-5:].sum()) if n > 10 else float(r_hist.sum())

    am_ok = np.isfinite(sub['m_690'].to_numpy(float))
    am_r = float(((side[am_ok] * (sub['m_690'].to_numpy(float)[am_ok] - sub['m_570'].to_numpy(float)[am_ok]) - COST_PTS) / adr[am_ok]).mean()) if am_ok.any() else None
    pm_r = float(((side[am_ok] * (sub['m_958'].to_numpy(float)[am_ok] - sub['m_690'].to_numpy(float)[am_ok]) - COST_PTS) / adr[am_ok]).mean()) if am_ok.any() else None

    return dict(
        window=win, thr=thr, n=n,
        first=str(pd.Timestamp(dates[0]).date()), last=str(pd.Timestamp(dates[-1]).date()),
        verdict=verd,
        mean_r=round(mean_r, 4), mean_r_today_cost=round(float(r_today.mean()), 4),
        usd_per_trade_hist=round(float(net_pts.mean() * 2.0), 2),
        usd_per_trade_today_adr=round(float(r_today.mean() * TODAY_ADR * 2.0), 2),
        t_stat=round(t_stat, 2), sharpe=round(sharpe, 2),
        wr=round(100.0 * float((net_pts > 0).mean()), 1),
        ci90_r=ci90, p_one=round(p_one, 4), p_dir_placebo=round(p_pl, 4),
        halves_r=[round(h1, 4), round(h2, 4)],
        yrs_pos=yrs_pos, yrs_n=len(by_yr), by_year=by_yr,
        ex_top5_r=round(ex5, 2),
        long=[int((side == 1).sum()), round(float(r_hist[side == 1].mean()), 4)],
        short=[int((side == -1).sum()), round(float(r_hist[side == -1].mean()), 4)],
        always_long_same_days_r=round(float(rl.mean()), 4),
        am_0930_1130_r=round(am_r, 4) if am_r is not None else None,
        pm_1130_1558_r=round(pm_r, 4) if pm_r is not None else None,
    )


def check():
    """cv-111: verify exact code path on 2016-2025 EXPLORE before opening VAULT."""
    m = build_joined('explore', include_nq_outcomes=True)
    r65 = score_window(m, 'explore', THR_PRIMARY)
    r50 = score_window(m, 'explore', 0.50)
    print('=== CV-111 CHECK ON EXPLORE (2016-2025) ===')
    print('PRIMARY >=0.65:', json.dumps(r65, indent=1))
    print('DESC    >=0.50:', json.dumps({k: r50[k] for k in ('n', 'mean_r', 't_stat', 'p_one', 'halves_r', 'yrs_pos', 'yrs_n', 'long', 'short')}, indent=1))


def count_vault():
    """Outcome-free event count on 2010-2016 VAULT (reads ES signal only, zero NQ outcomes)."""
    m = build_joined('vault', include_nq_outcomes=False)
    s65 = m[m['es_pd'].abs() >= THR_PRIMARY]
    s50 = m[m['es_pd'].abs() >= 0.50]
    print(json.dumps(dict(
        vault_days_usable=len(m), first=str(m['trade_date'].min().date()), last=str(m['trade_date'].max().date()),
        n_ge_065=len(s65), n_ge_065_long=int((s65['es_pd'] <= -THR_PRIMARY).sum()), n_ge_065_short=int((s65['es_pd'] >= THR_PRIMARY).sum()),
        n_ge_065_halves=[int((s65['trade_date'] < HALF['vault']).sum()), int((s65['trade_date'] >= HALF['vault']).sum())],
        n_ge_050=len(s50),
    ), indent=1))


def look_vault():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'):
        sys.exit('vault look already logged: ' + open(MK).read().strip())
    lk = dict(
        family=FAMILY,
        dataWindow='VAULT 2010-03-11..2016-09-08 stitched 1m ES + NQ (NEVER sealed)',
        kind='EXPLORE', tests=1,
        label='VAULT ONE-SHOT (2010-2016): |ES prior RTH| >= 0.65 ADR20 -> fade on NQ RTH 09:30..15:58 (1 MNQ, 1 pt cost)',
        script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=FAMILY,
        notes={'vault_one_shot': True, 'frozen_rule': '|es_pd|>=0.65 fade NQ 09:30->15:58, cost 1pt/ADR20, p<=0.05 & both halves>0'},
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
        sys.exit('VAULT already spent and saved: ' + RES_P)
    m = build_joined('vault', include_nq_outcomes=True)
    r65 = score_window(m, 'vault', THR_PRIMARY)
    r50 = score_window(m, 'vault', 0.50)
    out = dict(look=open(MK).read().strip(), primary_065=r65, described_050=r50)
    json.dump(out, open(RES_P, 'w'), indent=1, default=float)
    print('=== ONE-SHOT VAULT RESULT (2010-03-11 .. 2016-09-08) ===')
    print(json.dumps(r65, indent=1))
    print('\n=== DESCRIBED >= 0.50 (NOT COUNTED) ===')
    print(json.dumps({k: r50[k] for k in ('n', 'mean_r', 'mean_r_today_cost', 't_stat', 'p_one', 'halves_r', 'yrs_pos', 'yrs_n', 'long', 'short', 'ex_top5_r')}, indent=1))


if __name__ == '__main__':
    a = sys.argv[1:]
    st = dict(check=check, count_vault=count_vault, look_vault=look_vault, run_vault=run_vault)
    if len(a) == 1 and a[0] in st:
        st[a[0]]()
    else:
        print(__doc__)
