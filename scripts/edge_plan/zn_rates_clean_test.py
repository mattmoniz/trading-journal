#!/usr/bin/env python3
"""Preregistered ZN (10Y Treasury) clean test: calibration (2016-09-09..2025-05-16) + held-back (2025-05-17..2026-12-03).
Stages: calib | held_back.
Run: scratch/.venv/bin/python -I -W ignore scripts/edge_plan/zn_rates_clean_test.py calib|held_back"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant')):
    sys.path.insert(0, p)
import good_list as G  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402

OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'zn_rates_clean_test')
PREREG = 'docs/ZN_RATES_CLEAN_TEST_PREREG_20261215.md'
FAMILY = CLAIM = 'zn_rates_clean_test_20261215'
P_OPEN, P_CLOSE = 500, 900  # 08:20 - 15:00 ET CBOT
NBOOT, SEED = 2000, 591_001


def walk_stop(j0, j_end, side, epx, stop_pts, h, l, c, kk, k0):
    for j in range(j0 + 1, j_end + 1):
        if kk[j] != k0:
            return side * (c[j - 1] - epx), False
        adv = (epx - l[j]) if side == 1 else (h[j] - epx)
        if adv >= stop_pts:
            return -stop_pts, True
    return side * (c[j_end] - epx), False


def build_events(B, lo_td=None, hi_td=None):
    sm, Ss = G.sessions(B)
    o = B['open'].to_numpy(float)
    h = B['high'].to_numpy(float)
    l = B['low'].to_numpy(float)
    c = B['close'].to_numpy(float)
    kk = B.contract.to_numpy()
    adr_s = V.Q.adr20(B)
    adr_map = dict(zip(adr_s.index.to_numpy(), adr_s.to_numpy(float)))

    tds = [pd.Timestamp(s['td']) for s in Ss]
    ym_list = [(t.year, t.month) for t in tds]
    dom_rank = []
    for i, ym in enumerate(ym_list):
        dom_rank.append(1 if (i == 0 or ym != ym_list[i - 1]) else dom_rank[-1] + 1)
    is_last = [i == len(ym_list) - 1 or ym_list[i] != ym_list[i + 1] for i in range(len(ym_list))]

    tom_rows, pdhl_rows = [], []
    prev_hi = prev_lo = np.nan
    prev_k = None
    for i, s in enumerate(Ss):
        A = adr_map.get(s['td'], np.nan)
        idx_all = np.concatenate([s['on'], s['r']])
        td = pd.Timestamp(s['td'])
        in_win = (lo_td is None or td >= lo_td) and (hi_td is None or td <= hi_td)
        if not (s['ok'] and not s['thin'] and np.isfinite(A) and A > 0 and i >= 20 and len(idx_all) >= 200):
            if len(idx_all) >= 60:
                prev_hi, prev_lo = float(h[idx_all].max()), float(l[idx_all].min())
                prev_k = kk[idx_all[-1]]
            continue
        m_all = sm[idx_all]
        pit_idx = idx_all[(m_all >= P_OPEN) & (m_all <= P_CLOSE)]
        if len(pit_idx) < 90:
            prev_hi, prev_lo = float(h[idx_all].max()), float(l[idx_all].min())
            prev_k = kk[idx_all[-1]]
            continue
        j_po, j_pc, k0 = int(pit_idx[0]), int(pit_idx[-1]), kk[int(pit_idx[0])]

        if in_win:
            # T1: Turn-of-Month LONG
            if is_last[i] or dom_rank[i] <= 3:
                pts, hit = walk_stop(j_po, j_pc, 1, o[j_po], 0.75 * A, h, l, c, kk, k0)
                tom_rows.append(dict(td=td, side=1, adr=A, pts=pts, hit=hit, is_last=is_last[i], dom=dom_rank[i]))

            # T2: PDH/PDL Break GO
            if prev_k == k0 and np.isfinite(prev_hi):
                for k_i in range(5, len(pit_idx) - 30):
                    ji = int(pit_idx[k_i])
                    if c[ji] > prev_hi or c[ji] < prev_lo:
                        sd = 1 if c[ji] > prev_hi else -1
                        pts, hit = walk_stop(ji, j_pc, sd, c[ji], 0.30 * A, h, l, c, kk, k0)
                        pdhl_rows.append(dict(td=td, side=sd, adr=A, pts=pts, hit=hit))
                        break

        prev_hi, prev_lo = float(h[idx_all].max()), float(l[idx_all].min())
        prev_k = kk[idx_all[-1]]

    return pd.DataFrame(tom_rows), pd.DataFrame(pdhl_rows)


def boot_p(vals, tds, seed=SEED):
    by_d = pd.Series(vals).groupby(tds).sum().to_numpy()
    n = len(by_d)
    if n < 5:
        return 1.0
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(NBOOT, n))
    means = by_d[idx].mean(axis=1)
    return float((means <= 0.0).mean())


def score(df, name, mult, fee, seed):
    u = df['pts'].to_numpy(float) * mult - fee
    eq = np.cumsum(u)
    dd = float(np.min(eq - np.maximum.accumulate(np.insert(eq, 0, 0.0))[1:]))
    by_d = pd.Series(u).groupby(df['td']).sum()
    yr = pd.to_datetime(df['td']).dt.year
    by_y = pd.Series(u).groupby(yr).sum()
    ym = pd.to_datetime(df['td']).dt.to_period('M')
    by_m = pd.Series(u).groupby(ym).sum()
    wins, losses = u[u > 0], u[u <= 0]
    h1 = df['td'] < pd.Timestamp('2021-01-01')
    h2 = df['td'] >= pd.Timestamp('2021-01-01')
    p = boot_p(u, df['td'], seed)
    return dict(
        name=name, n=int(len(df)), mean=float(u.mean()), tot=float(u.sum()),
        wr=float((u > 0).mean() * 100), stop_rate=float(df['hit'].mean() * 100),
        med_win=float(np.median(wins)) if len(wins) else 0.0,
        med_loss=float(np.median(losses)) if len(losses) else 0.0,
        worst_day=float(by_d.min()), dd=dd,
        g_yr=f"{int((by_y > 0).sum())}/{len(by_y)}",
        g_mo=float((by_m > 0).mean() * 100),
        h1=float(u[h1].mean()) if h1.any() else None,
        h2=float(u[h2].mean()) if h2.any() else None,
        p=p,
    )


def holm(ps):
    m = len(ps)
    order = np.argsort(ps)
    adj = np.empty(m)
    prev = 0.0
    for rank, i in enumerate(order):
        v = min(1.0, max(prev, ps[i] * (m - rank)))
        adj[i] = v
        prev = v
    return adj.tolist()


def main():
    os.makedirs(OUT, exist_ok=True)
    stage = sys.argv[1]
    if stage == 'calib':
        lid = S.log_look(dict(
            family=FAMILY, dataWindow='2016-09-09..2025-05-16 ZN 1-min bars (calibration only)',
            kind='EXPLORE', tests=2,
            label='Preregistered ZN rates clean test: T1_ZN_TOM_LONG & T2_ZN_PDHL_BREAK_GO (Holm 0.10 over 2)',
            script='scripts/edge_plan/zn_rates_clean_test.py', prereg=PREREG, claimSlug=CLAIM,
            ref=f'{FAMILY}_calib', notes=dict(mult_zn=1000.0, fee_zn=2.5, mult_micro=100.0, fee_micro=2.0),
        ))
        print('Logged calib look:', lid, flush=True)
        B = V.frame('ZN', 'calib')
        tom, pdhl = build_events(B)
        r1_zn = score(tom, 'T1_ZN_TOM_LONG (ZN)', 1000.0, 2.5, SEED)
        r2_zn = score(pdhl, 'T2_ZN_PDHL_BREAK_GO (ZN)', 1000.0, 2.5, SEED + 1)
        qs = holm([r1_zn['p'], r2_zn['p']])
        r1_zn['holm_q'], r2_zn['holm_q'] = qs[0], qs[1]
        r1_mi = score(tom, 'T1_ZN_TOM_LONG (Micro 1/10)', 100.0, 2.0, SEED + 2)
        r2_mi = score(pdhl, 'T2_ZN_PDHL_BREAK_GO (Micro 1/10)', 100.0, 2.0, SEED + 3)
        res = dict(look_id=lid, zn=[r1_zn, r2_zn], micro=[r1_mi, r2_mi])
        json.dump(res, open(os.path.join(OUT, 'calib_result.json'), 'w'), indent=2)
        for grp, rows in [('FULL ZN ($1000/pt, $2.5 RT)', [r1_zn, r2_zn]), ('MICRO 10Y ($100/pt, $2.0 RT)', [r1_mi, r2_mi])]:
            print(f'\n=== CALIB {grp} ===')
            for r in rows:
                qstr = f" | holm_q={r['holm_q']:.4f}" if 'holm_q' in r else ''
                print(f"  {r['name']:32s} | n={r['n']:4d} | $/tr={r['mean']:+6.1f} | tot=${r['tot']:+8.0f} | WR={r['wr']:4.1f}% | stop={r['stop_rate']:4.1f}% | medW=${r['med_win']:+5.0f} medL=${r['med_loss']:+5.0f} | gYr={r['g_yr']} gMo={r['g_mo']:4.0f}% | DD=${r['dd']:7.0f} wDay=${r['worst_day']:6.0f} | H1:{r['h1']:+.1f}/H2:{r['h2']:+.1f} | p={r['p']:.4f}{qstr}")
    elif stage == 'held_back':
        lid = S.log_look(dict(
            family=FAMILY, dataWindow='2025-05-17..2026-12-03 ZN 1-min bars (held-back, user-authorized)',
            kind='SEALED', tests=2,
            label='Preregistered ZN rates held-back replication: T1_ZN_TOM_LONG & T2_ZN_PDHL_BREAK_GO',
            script='scripts/edge_plan/zn_rates_clean_test.py', prereg=PREREG, claimSlug=CLAIM,
            ref=f'{FAMILY}_held_back', notes=dict(user_authorized=True),
        ))
        print('Logged held-back look:', lid, flush=True)
        B = S.load('ZN', '2025-01-01', '2026-12-14', held=True)
        tom, pdhl = build_events(B, lo_td=pd.Timestamp('2025-05-17'), hi_td=pd.Timestamp('2026-12-14'))
        r1_zn = score(tom, 'T1_ZN_TOM_LONG (ZN)', 1000.0, 2.5, SEED + 10)
        r2_zn = score(pdhl, 'T2_ZN_PDHL_BREAK_GO (ZN)', 1000.0, 2.5, SEED + 11)
        qs = holm([r1_zn['p'], r2_zn['p']])
        r1_zn['holm_q'], r2_zn['holm_q'] = qs[0], qs[1]
        r1_mi = score(tom, 'T1_ZN_TOM_LONG (Micro 1/10)', 100.0, 2.0, SEED + 12)
        r2_mi = score(pdhl, 'T2_ZN_PDHL_BREAK_GO (Micro 1/10)', 100.0, 2.0, SEED + 13)
        res = dict(look_id=lid, zn=[r1_zn, r2_zn], micro=[r1_mi, r2_mi])
        json.dump(res, open(os.path.join(OUT, 'held_back_result.json'), 'w'), indent=2)
        for grp, rows in [('HELD-BACK FULL ZN ($1000/pt, $2.5 RT)', [r1_zn, r2_zn]), ('HELD-BACK MICRO 10Y ($100/pt, $2.0 RT)', [r1_mi, r2_mi])]:
            print(f'\n=== {grp} ===')
            for r in rows:
                qstr = f" | holm_q={r['holm_q']:.4f}" if 'holm_q' in r else ''
                print(f"  {r['name']:32s} | n={r['n']:4d} | $/tr={r['mean']:+6.1f} | tot=${r['tot']:+8.0f} | WR={r['wr']:4.1f}% | stop={r['stop_rate']:4.1f}% | medW=${r['med_win']:+5.0f} medL=${r['med_loss']:+5.0f} | gYr={r['g_yr']} gMo={r['g_mo']:4.0f}% | DD=${r['dd']:7.0f} wDay=${r['worst_day']:6.0f} | p={r['p']:.4f}{qstr}")


if __name__ == '__main__':
    main()
