#!/usr/bin/env python3
"""ONE-SHOT SEALED CHECK (2025-05-17..2026-06-14) of Post-OPEX Monday NQ Long.

Prereg: docs/POST_OPEX_MONDAY_SEALED_PREREG_20261217.md (ONE counted test).
Enforces hr-023: spendSealedLook() via scripts/msm/log_look.mjs (kind='SEALED'), END = 2026-06-14.
Stages: count_sealed (outcome-free) | spend_look | run_sealed (ONCE only).
"""
import json, math, os, subprocess, sys
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import vix_spike_and_post_opex_vault as V  # noqa: E402 (reuse exact same causal loader, hr-022!)

OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'post_opex_monday_sealed')
MK = os.path.join(OUT, 'look_sealed.txt')
RES_P = os.path.join(OUT, 'sealed_result.json')

FAMILY = CLAIM = 'post_opex_monday_nq_long_sealed_20261217'
PREREG = 'docs/POST_OPEX_MONDAY_SEALED_PREREG_20261217.md'
SCRIPT = 'scripts/edge_plan/post_opex_monday_sealed.py'
SEALED_A, SEALED_B = '2025-05-17', '2026-06-14'
COST_PTS = 1.0
BOOT = 2000


def count_sealed():
    """Outcome-free count on 2025-05-17..2026-06-14 (calendar + non-roll + prior ADR20 ONLY)."""
    g = V.load_window('NQ', SEALED_A, SEALED_B, include_outcomes=False)
    tr = g[g['t2_trig']]
    print(json.dumps(dict(
        window=f'{SEALED_A}..{SEALED_B}',
        total_days=len(g), n_events=len(tr),
        dates=[str(d.date()) for d in pd.to_datetime(tr['trade_date'])],
    ), indent=1))


def spend_look():
    os.makedirs(OUT, exist_ok=True)
    if os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'):
        sys.exit('SEALED look already spent: ' + open(MK).read().strip())
    lk = dict(
        family=FAMILY,
        dataWindow=f'SEALED {SEALED_A}..{SEALED_B} stitched 1m NQ (+ ES described)',
        kind='SEALED', tests=1,
        label='ONE-SHOT SEALED (2025-05-17..2026-06-14): Post-OPEX Monday NQ RTH Long (09:30->15:58, 1 MNQ, 1 pt cost)',
        script=SCRIPT, prereg=PREREG, claimSlug=CLAIM, ref=f'{FAMILY}_sealed',
        notes={'user_go': '2026-12-17 16:15 ET ("1 and 3")', 'end_date': SEALED_B},
    )
    r = subprocess.run(['node', 'scripts/msm/log_look.mjs', json.dumps(lk)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('spendSealedLook failed: ' + r.stderr[-400:])
    lid = json.loads(r.stdout.strip().splitlines()[-1])['id']
    assert lid is not None, 'spendSealedLook returned null (ref already spent!)'
    open(MK, 'w').write(str(lid) + '\n')
    print('sealed_look', lid)


def run_sealed():
    assert os.path.exists(MK) and open(MK).read().strip() not in ('', 'None'), 'refused: call spend_look first'
    if os.path.exists(RES_P):
        sys.exit('SEALED result already written: ' + RES_P)

    g = V.load_window('NQ', SEALED_A, SEALED_B, include_outcomes=True)
    assert g['trade_date'].max() <= pd.Timestamp(SEALED_B), 'END bound violated!'
    clean = g[~g['roll'] & np.isfinite(g['rth_r_hist'])]
    bench_r = float(clean['rth_r_hist'].mean())

    sub = g[g['t2_trig'] & np.isfinite(g['rth_r_hist'])].reset_index(drop=True)
    r = sub['rth_r_hist'].to_numpy(float)
    pts = (sub['m_958'].to_numpy(float) - sub['m_570'].to_numpy(float)) - COST_PTS
    usd = pts * 2.0
    n = int(len(r))
    mu = float(r.mean())
    sd = float(r.std(ddof=1)) if n > 1 else 0.0
    t_stat = float(mu / (sd / math.sqrt(n))) if sd > 1e-9 else 0.0
    sh = float(mu / sd * math.sqrt(252.0)) if sd > 1e-9 else 0.0

    rng = np.random.default_rng(1768)
    idx = rng.integers(0, n, size=(BOOT, n))
    bm = r[idx].mean(axis=1)
    p_one = float((bm <= 0).mean())
    ci90 = [round(float(np.quantile(bm, 0.05)), 4), round(float(np.quantile(bm, 0.95)), 4)]

    # Random-date placebo: draw N non-roll days from same SEALED window 2000x
    pool = clean['rth_r_hist'].to_numpy(float)
    prng = np.random.default_rng(2026)
    p_idx = np.array([prng.choice(len(pool), size=n, replace=False) for _ in range(2000)])
    pl_m = pool[p_idx].mean(axis=1)
    p_vs_bench = float((1 + np.sum(pl_m >= mu)) / 2001.0)

    cum_usd = np.cumsum(usd)
    max_dd = float(np.max(np.maximum(0.0, np.maximum.accumulate(np.insert(cum_usd, 0, 0.0))[1:] - cum_usd))) if n else 0.0
    ex1_r = float(r.sum() - r.max()) if n > 2 else float(r.sum())
    ex2_r = float(r.sum() - np.sort(r)[-2:].sum()) if n > 3 else float(r.sum())

    if mu > 0 and mu > bench_r and p_one <= 0.05 and ex1_r > 0:
        verdict = 'HELD ON SEALED'
    elif mu > 0 and mu > bench_r:
        verdict = 'POSITIVE, CONSISTENT (LOW POWER)'
    elif mu > 0:
        verdict = 'POSITIVE, BELOW BENCHMARK'
    else:
        verdict = 'FAILED ON SEALED'

    # Described: ES mirror on exact same SEALED window
    es = V.load_window('ES', SEALED_A, SEALED_B, include_outcomes=True)
    es_clean = es[~es['roll'] & np.isfinite(es['rth_r_hist'])]
    es_sub = es[es['t2_trig'] & np.isfinite(es['rth_r_hist'])].reset_index(drop=True)
    es_r = es_sub['rth_r_hist'].to_numpy(float)
    es_pts = (es_sub['m_958'].to_numpy(float) - es_sub['m_570'].to_numpy(float)) - COST_PTS

    trades = [
        dict(date=str(pd.Timestamp(row.trade_date).date()),
             open_0930=round(float(row.m_570), 2), close_1558=round(float(row.m_958), 2),
             adr20=round(float(row.adr20), 1), pts=round(float(p), 2),
             usd_mnq=round(float(u), 2), r=round(float(rv), 4))
        for row, p, u, rv in zip(sub.itertuples(), pts, usd, r)
    ]

    out = dict(
        look=open(MK).read().strip(), window=f'{SEALED_A}..{SEALED_B}', verdict=verdict,
        n=n, mean_r=round(mu, 4), sum_r=round(float(r.sum()), 2),
        bench_all_days_r=round(bench_r, 4), excess_over_bench_r=round(mu - bench_r, 4),
        pts_per_trade=round(float(pts.mean()), 2),
        usd_per_trade=round(float(usd.mean()), 2), total_usd=round(float(usd.sum()), 2),
        max_dd_usd=round(max_dd, 2), wr=round(100.0 * float((pts > 0).mean()), 1),
        t_stat=round(t_stat, 2), sharpe=round(sh, 2),
        ci90_r=ci90, p_one=round(p_one, 4), p_vs_random_days=round(p_vs_bench, 4),
        ex_top1_r=round(ex1_r, 2), ex_top2_r=round(ex2_r, 2),
        described=dict(
            ES_PostOPEX_Mon=dict(
                n=int(len(es_r)),
                mean_r=round(float(es_r.mean()), 4) if len(es_r) else None,
                bench_all_days_r=round(float(es_clean['rth_r_hist'].mean()), 4),
                pts_per_trade=round(float(es_pts.mean()), 2) if len(es_pts) else None,
                wr=round(100.0 * float((es_pts > 0).mean()), 1) if len(es_pts) else None,
            ),
        ),
        trades=trades,
    )
    json.dump(out, open(RES_P, 'w'), indent=1, default=float)
    print('=== ONE-SHOT SEALED VERDICT (2025-05-17 .. 2026-06-14) ===')
    print(json.dumps({k: v for k, v in out.items() if k != 'trades'}, indent=1))
    print('\n--- TRADES ---')
    for tr in trades:
        print(f"  {tr['date']}: {tr['pts']:+7.2f} pts (${tr['usd_mnq']:+8.2f})  R={tr['r']:+.4f}  ADR20={tr['adr20']}")


if __name__ == '__main__':
    a = sys.argv[1:]
    st = dict(count_sealed=count_sealed, spend_look=spend_look, run_sealed=run_sealed)
    if len(a) == 1 and a[0] in st:
        st[a[0]]()
    else:
        print(__doc__)
