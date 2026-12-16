#!/usr/bin/env python3
"""Held-back check of RTH_FLUSH & GLOBEX_FLUSH (docs/FLUSH_HELD_BACK_PREREG_20261215.md).
Stages:
  check             cv-111 parity check on explore window 2024-01-01..2025-05-16 vs Look 1567 parquets.
  run --user-go     ONE sealed spend on 2025-05-17..2026-12-14.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/flush_held_back.py check|run"""
import argparse
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
for p in (HERE, os.path.join(ROOT, 'scripts', 'quant')):
    sys.path.insert(0, p)
import flush_loss_shape as FL  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import poc_join_clean_test as CT  # noqa: E402
import validate as QV  # noqa: E402

Q, R2 = V.Q, FL.R2
FAMILY = CLAIM = 'flush_held_back_20261215'
PREREG = 'docs/FLUSH_HELD_BACK_PREREG_20261215.md'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'flush_held_back')
CHECK_FILE = os.path.join(OUT, 'check_ok.json')
HELD = ('2025-05-17', '2026-12-14')
SPLIT = V.SEALED[1]
REF_FROM = '2025-01-01'
CHECK_WIN = ('2024-01-01', '2025-05-16')
CHECK_REF_FROM = '2023-06-01'
NBOOT, SEED = 2000, 590_001


def file_hash():
    return hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()


def build_win(ref_from, lo, hi, held):
    B = S.load('NQ', ref_from, hi, held=held)
    rth_df, gbx_df, arrays = FL.build_events(B)
    rth_w = rth_df[(rth_df.trade_date >= pd.Timestamp(lo)) & (rth_df.trade_date <= pd.Timestamp(hi))].reset_index(drop=True)
    gbx_w = gbx_df[(gbx_df.trade_date >= pd.Timestamp(lo)) & (gbx_df.trade_date <= pd.Timestamp(hi))].reset_index(drop=True)
    rth_w = FL.score_df(rth_w, arrays, hard_end_min=955)
    gbx_w = FL.score_df(gbx_w, arrays, hard_end_min=565)
    return rth_w, gbx_w


def stat_arm(df, col):
    ok = np.isfinite(df[col].to_numpy(float))
    sub = df[ok].reset_index(drop=True)
    if len(sub) == 0:
        return dict(n=0)
    y = sub[col].to_numpy(float)
    day = sub.trade_date.to_numpy()
    mu, p2, ci = CT.day_boot_mean(y, day, nboot=NBOOT, seed=SEED)
    p1 = p2 / 2.0 if mu > 0 else 1.0 - p2 / 2.0
    u_act = 2.0 * (y * sub.adr.to_numpy(float) - float(Q.COST))
    u_638 = 2.0 * (y * R2.ADRS[0] - float(Q.COST))
    dt = pd.to_datetime(sub.trade_date)
    d_ser = pd.Series(u_act).groupby(dt).sum()
    m_ser = pd.Series(u_act).groupby(dt.dt.to_period('M')).sum()
    dd = float((d_ser.cumsum() - d_ser.cumsum().cummax()).min())
    return dict(
        n=int(len(sub)), days=int(len(d_ser)), mean_y=float(mu), p_one=float(p1), ci90=ci,
        usd_act=float(u_act.mean()), tot_act=float(u_act.sum()), usd_638=float(u_638.mean()),
        wr=float((u_act > 0).mean()), day_wr=float((d_ser > 0).mean()), mon_wr=float((m_ser > 0).mean()),
        dd_act=dd, worst_day=float(d_ser.min()), best_day=float(d_ser.max()),
    )


def check():
    os.makedirs(OUT, exist_ok=True)
    rth_w, gbx_w = build_win(CHECK_REF_FROM, CHECK_WIN[0], CHECK_WIN[1], held=False)
    rth_ref = pd.read_parquet(os.path.join(FL.OUT, 'rth_flush.parquet'))
    rth_ref = rth_ref[(rth_ref.trade_date >= pd.Timestamp(CHECK_WIN[0])) & (rth_ref.trade_date <= pd.Timestamp(CHECK_WIN[1]))].reset_index(drop=True)
    gbx_ref = pd.read_parquet(os.path.join(FL.OUT, 'gbx_flush.parquet'))
    gbx_ref = gbx_ref[(gbx_ref.trade_date >= pd.Timestamp(CHECK_WIN[0])) & (gbx_ref.trade_date <= pd.Timestamp(CHECK_WIN[1]))].reset_index(drop=True)

    mr = rth_ref.merge(rth_w, on='ns', suffixes=('_r', '_n'))
    mg = gbx_ref.merge(gbx_w, on='ns', suffixes=('_r', '_n'))
    ok_r = len(mr) == len(rth_ref) == len(rth_w) and bool(np.allclose(mr['y_struct_60_r'], mr['y_struct_60_n'], atol=1e-9, equal_nan=True))
    ok_g = len(mg) == len(gbx_ref) == len(gbx_w) and bool(np.allclose(mg['y_struct_120_r'], mg['y_struct_120_n'], atol=1e-9, equal_nan=True))
    print(f'CHECK explore {CHECK_WIN[0]}..{CHECK_WIN[1]}: RTH {len(mr)}/{len(rth_ref)} ({ok_r}) | GBX {len(mg)}/{len(gbx_ref)} ({ok_g})')
    assert ok_r and ok_g, 'PARITY CHECK FAILED'
    json.dump(dict(hash=file_hash(), at=pd.Timestamp.now().isoformat()), open(CHECK_FILE, 'w'))
    print('CHECK PASSED; script hash recorded.')


def run(user_go):
    os.makedirs(OUT, exist_ok=True)
    rp = os.path.join(OUT, 'sealed_result.json')
    mk = os.path.join(OUT, 'look_sealed.txt')
    if os.path.exists(rp):
        sys.exit('refused: held-back result already exists')
    if not user_go:
        sys.exit('refused: needs --user-go')
    chk = json.load(open(CHECK_FILE)) if os.path.exists(CHECK_FILE) else {}
    if chk.get('hash') != file_hash():
        sys.exit('refused: run `check` first')

    if os.path.exists(mk):
        look_str = open(mk).read().strip()
    else:
        notes = dict(user_go=user_go, code_sha256=file_hash(), prereg=PREREG)
        a = S.log_look(dict(
            family=FAMILY, dataWindow=f'{V.SEALED[0]}..{V.SEALED[1]}', kind='SEALED', tests=3,
            label='RTH_FLUSH & GLOBEX_FLUSH (3 Holm survivors from Look 1567) on sealed year 2025-05-17..2026-06-14, Holm 0.10 over 3',
            script='scripts/edge_plan/flush_held_back.py', prereg=PREREG, claimSlug=CLAIM,
            ref=f'{FAMILY}_sealed', notes=notes,
        ))
        b = S.log_look(dict(
            family=FAMILY, dataWindow=f'2026-06-15..{HELD[1]} NQ 1-min bars (post-sealed months)', kind='EXPLORE', tests=0,
            label='Same held-back check on post-sealed months 2026-06-15..2026-12-14',
            script='scripts/edge_plan/flush_held_back.py', prereg=PREREG, claimSlug=CLAIM,
            ref=f'{FAMILY}_post_sealed', notes=notes,
        ))
        look_str = f'sealed look {a}, post-sealed look {b}'
        open(mk, 'w').write(look_str + '\n')
    print('Logged:', look_str, flush=True)

    rth_w, gbx_w = build_win(REF_FROM, HELD[0], HELD[1], held=True)
    rth_w.to_parquet(os.path.join(OUT, 'held_back_rth.parquet'), index=False)
    gbx_w.to_parquet(os.path.join(OUT, 'held_back_gbx.parquet'), index=False)
    gbx_c = gbx_w[gbx_w['mode'] == 'CONT'].reset_index(drop=True)
    gbx_r = gbx_w[gbx_w['mode'] == 'REV'].reset_index(drop=True)

    t1 = stat_arm(rth_w, 'y_struct_60')
    t2 = stat_arm(gbx_c, 'y_struct_120')
    t3 = stat_arm(gbx_c, 'y_0.10_120')
    counted = [('RTH_STRUCT_60m', t1), ('GBX_STRUCT_120m', t2), ('GBX_TIGHT_120m', t3)]
    qs = QV.holm([x[1]['p_one'] for x in counted])

    print(f'\n=== FLUSH HELD-BACK ({HELD[0]}..{HELD[1]}, 1 MNQ actual net $) ===')
    for (nm, r), q in zip(counted, qs):
        r['holm'] = float(q)
        r['passed'] = bool(q < 0.10 and r['usd_act'] > 0)
        print(f"  [COUNTED] {nm:16s}: n={r['n']:3d} ({r['days']:3d}d) y={r['mean_y']:+.5f} p1={r['p_one']:.4f} holm={q:.4f} | act ${r['usd_act']:+6.2f}/tr (tot ${r['tot_act']:+7,.0f}, @638 ${r['usd_638']:+6.2f}) | WR {r['wr']:.0%} mon {r['mon_wr']:.0%} | DD ${r['dd_act']:,.0f} worst ${r['worst_day']:+,.0f} | {'PASS' if r['passed'] else 'no'}")

    print('\n--- DESCRIBED SPLITS ---')
    for nm, df, col in [
        ('RTH_STRUCT_60m sealed_yr', rth_w[rth_w.trade_date <= pd.Timestamp(SPLIT)], 'y_struct_60'),
        ('RTH_STRUCT_60m post_seal', rth_w[rth_w.trade_date > pd.Timestamp(SPLIT)], 'y_struct_60'),
        ('RTH_STRUCT_360m (EOD)', rth_w, 'y_struct_360'),
        ('RTH_STRUCT_60m LONG', rth_w[rth_w.s == 1], 'y_struct_60'),
        ('RTH_STRUCT_60m SHORT', rth_w[rth_w.s == -1], 'y_struct_60'),
        ('GBX_STRUCT_60m', gbx_c, 'y_struct_60'),
        ('GBX_STRUCT_120m sealed_yr', gbx_c[gbx_c.trade_date <= pd.Timestamp(SPLIT)], 'y_struct_120'),
        ('GBX_STRUCT_120m post_seal', gbx_c[gbx_c.trade_date > pd.Timestamp(SPLIT)], 'y_struct_120'),
        ('GBX_STRUCT_120m LONG', gbx_c[gbx_c.s == 1], 'y_struct_120'),
        ('GBX_STRUCT_120m SHORT', gbx_c[gbx_c.s == -1], 'y_struct_120'),
        ('GBX_REV_120m', gbx_r, 'y_struct_120'),
        ('GBX_REV_360m', gbx_r, 'y_struct_360'),
    ]:
        s = stat_arm(df, col)
        if s['n'] > 0:
            print(f"  {nm:26s}: n={s['n']:3d} | act ${s['usd_act']:+6.2f}/tr (tot ${s['tot_act']:+7,.0f}) | WR {s['wr']:.0%} mon {s['mon_wr']:.0%} | DD ${s['dd_act']:,.0f} worst ${s['worst_day']:+,.0f}")

    json.dump(dict(look=look_str, window=list(HELD), counted=dict(counted), user_go=user_go), open(rp, 'w'), indent=1, default=float)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['check', 'run'])
    ap.add_argument('--user-go', default=None)
    a = ap.parse_args()
    if a.stage == 'check':
        check()
    else:
        run(a.user_go)
