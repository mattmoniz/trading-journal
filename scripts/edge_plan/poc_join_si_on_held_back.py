#!/usr/bin/env python3
"""Held-back check of Silver (SI / SIL) Overnight POC Rotation Join (docs/POC_JOIN_SI_ON_HELD_BACK_PREREG_20261215.md).
Stages:
  check             cv-111 parity check on explore window 2024-01-01..2025-05-16 vs Look 1562's fires_SI.parquet.
  run --user-go     ONE sealed spend on 2025-05-17..2026-12-14 (sealed year + post-sealed months), refused without check hash & user-go.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/poc_join_si_on_held_back.py check|run"""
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
import good_list_r2b as R2B  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import poc_join_clean_test as CT  # noqa: E402
import poc_join_multi_instrument as MI  # noqa: E402

FAMILY = CLAIM = 'poc_join_si_on_held_back_20261215'
PREREG = 'docs/POC_JOIN_SI_ON_HELD_BACK_PREREG_20261215.md'
OUT = os.path.join(ROOT, 'scratch', 'edge_plan', 'poc_join_si_on_held_back')
CHECK_FILE = os.path.join(OUT, 'check_ok.json')
SPEC = [s for s in MI.SPECS if s['root'] == 'SI'][0]
HELD = ('2025-05-17', '2026-12-14')
SPLIT = V.SEALED[1]                 # 2026-06-14
REF_FROM = '2025-01-01'
CHECK_WIN = ('2024-01-01', '2025-05-16')
CHECK_REF_FROM = '2023-06-01'
NBOOT, SEED = 2000, 587_001


def file_hash():
    return hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()


def load_si(ref_from, hi, held):
    a, b = pd.Timestamp(ref_from), pd.Timestamp(hi)
    s0, s1 = pd.Timestamp(V.SEALED[0]), pd.Timestamp(V.SEALED[1])
    assert held or b < s0 or a > s1, 'refused: check path may not touch sealed year'
    p = os.path.join(MI.STAT_DIR, 'stitched_1m_SI.parquet')
    d = pd.read_parquet(
        p,
        columns=['contract', 'open', 'high', 'low', 'close', 'volume', 'bid_volume', 'ask_volume', 'trade_date'],
        filters=[('trade_date', '>=', a), ('trade_date', '<=', b)],
    )
    return V.frame_from(d, ())


def build_window(ref_from, lo, hi, held):
    B = load_si(ref_from, hi, held=held)
    E, sm, Ss = MI.poc_events_inst(B, SPEC)
    W = E[(E.trade_date >= pd.Timestamp(lo)) & (E.trade_date <= pd.Timestamp(hi))].reset_index(drop=True)
    W['y_clean'] = R2B.live_exit_each(B, W, stop=MI.STOP_ADR, minutes=MI.HOLD_MIN)
    W = W[np.isfinite(W.y_clean)].reset_index(drop=True)
    return W


def pnl_summary(df, label):
    if len(df) == 0:
        return dict(label=label, n=0)
    y = df['y_clean'].to_numpy(float)
    pts = y * df['adr'].to_numpy(float)
    usd = pts * SPEC['usd_pt'] - SPEC['cost']
    day = df['trade_date'].to_numpy()
    daily = pd.Series(usd).groupby(day).sum()
    cum = daily.cumsum()
    max_dd = float((cum - cum.cummax()).min())
    top5 = float(daily.nlargest(5).sum() / daily.sum()) if daily.sum() > 0 else float('nan')
    return dict(
        label=label, n=int(len(df)), days=int(len(daily)),
        mean_y=float(y.mean()),
        usd_actual_per_trade=float(usd.mean()), usd_actual_total=float(usd.sum()),
        gross_per_trade=float((pts * SPEC['usd_pt']).mean()),
        win_rate=float((usd > 0).mean()),
        stop_rate=float(np.isclose(y, -MI.STOP_ADR).mean()),
        max_dd=max_dd, worst_day=float(daily.min()), best_day=float(daily.max()),
        top5_share=top5,
    )


def apply_caps(df):
    df = df.sort_values('ns').reset_index(drop=True)
    no_ov, one_day = [], []
    free_ns = -1
    seen = set()
    for r in df.itertuples():
        if r.ns >= free_ns:
            no_ov.append(r.Index)
            free_ns = r.ns + (MI.HOLD_MIN + 1) * V.NS
        if r.trade_date not in seen:
            one_day.append(r.Index)
            seen.add(r.trade_date)
    return df.iloc[no_ov].reset_index(drop=True), df.iloc[one_day].reset_index(drop=True)


def check():
    os.makedirs(OUT, exist_ok=True)
    W = build_window(CHECK_REF_FROM, CHECK_WIN[0], CHECK_WIN[1], held=False)
    L = pd.read_parquet(os.path.join(MI.OUT, 'fires_SI.parquet'))
    L = L[(L.trade_date >= pd.Timestamp(CHECK_WIN[0])) & (L.trade_date <= pd.Timestamp(CHECK_WIN[1]))].reset_index(drop=True)
    M = L.merge(W, on='ns', suffixes=('_ref', '_new'), how='inner')
    same_n = len(M) == len(L) == len(W)
    same_y = bool(np.allclose(M['y_clean_ref'], M['y_clean_new'], rtol=0, atol=1e-9, equal_nan=True))
    same_m = bool((M['main_ref'] == M['main_new']).all())
    print(f'CHECK explore {CHECK_WIN[0]}..{CHECK_WIN[1]}: ref={len(L)}, new={len(W)}, matched={len(M)} | y={same_y} main={same_m}')
    assert same_n and same_y and same_m, 'PARITY CHECK FAILED'
    json.dump(dict(hash=file_hash(), at=pd.Timestamp.now().isoformat(), n=len(W)), open(CHECK_FILE, 'w'))
    print('CHECK PASSED; script hash recorded.')


def run(user_go):
    os.makedirs(OUT, exist_ok=True)
    rp = os.path.join(OUT, 'sealed_result.json')
    mk = os.path.join(OUT, 'look_sealed.txt')
    if os.path.exists(rp):
        sys.exit('refused: held-back result already exists (' + rp + ')')
    if not user_go:
        sys.exit('refused: needs --user-go')
    chk = json.load(open(CHECK_FILE)) if os.path.exists(CHECK_FILE) else {}
    if chk.get('hash') != file_hash():
        sys.exit('refused: run `check` on this exact script first (cv-111)')

    if os.path.exists(mk):
        look_str = open(mk).read().strip()
        print('resuming under:', look_str, flush=True)
    else:
        notes = dict(user_go=user_go, code_sha256=file_hash(), prereg=PREREG)
        a = S.log_look(dict(
            family=FAMILY, dataWindow=f'{V.SEALED[0]}..{V.SEALED[1]}', kind='SEALED', tests=1,
            label='Silver (SI/SIL) Overnight POC Rotation Join (0.14 ADR20, 0.12/120m) on sealed year 2025-05-17..2026-06-14, 1 counted one-sided test',
            script='scripts/edge_plan/poc_join_si_on_held_back.py', prereg=PREREG, claimSlug=CLAIM,
            ref=f'{FAMILY}_sealed', notes=notes,
        ))
        b = S.log_look(dict(
            family=FAMILY, dataWindow=f'2026-06-15..{HELD[1]} SI 1-min bars (post-sealed months)', kind='EXPLORE', tests=0,
            label='Same held-back check on Silver post-sealed months 2026-06-15..2026-12-14 (read together with sealed year as one result)',
            script='scripts/edge_plan/poc_join_si_on_held_back.py', prereg=PREREG, claimSlug=CLAIM,
            ref=f'{FAMILY}_post_sealed', notes=notes,
        ))
        look_str = f'sealed look {a}, post-sealed look {b}'
        open(mk, 'w').write(look_str + '\n')
        print('Logged:', look_str, flush=True)

    W = build_window(REF_FROM, HELD[0], HELD[1], held=True)
    W.to_parquet(os.path.join(OUT, 'held_back_fires_SI.parquet'), index=False)

    on = W[W.main == 0].reset_index(drop=True)
    mu, p2, ci = CT.day_boot_mean(on['y_clean'].to_numpy(float), on['trade_date'].to_numpy(), nboot=NBOOT, seed=SEED)
    p1 = p2 / 2.0 if mu > 0 else 1.0 - p2 / 2.0
    on_s = pnl_summary(on, 'on_all')
    passed = bool(p1 < 0.05 and on_s['usd_actual_per_trade'] > 0)

    print(f"\n=== SILVER (SIL) HELD-BACK ({HELD[0]}..{HELD[1]}, med ADR20=${W.adr.median():.3f} = ${W.adr.median()*1000:.0f}/day) ===")
    print(f"COUNTED TEST (Overnight SI): n={on_s['n']} ({on_s['days']}d), y={mu:+.5f} (90% {ci[0]:+.5f}..{ci[1]:+.5f}), one-sided p={p1:.4f} | net ${on_s['usd_actual_per_trade']:+.2f}/SIL (gross ${on_s['gross_per_trade']:+.2f}, tot ${on_s['usd_actual_total']:+,.0f}) -> {'PASS' if passed else 'NOT CONFIRMED'}")

    splits = {}
    s_yr = W.trade_date <= pd.Timestamp(SPLIT)
    for name, mask in [
        ('on_all', W.main == 0),
        ('main_pit', W.main == 1),
        ('on_sealed_yr', (W.main == 0) & s_yr),
        ('on_post_sealed', (W.main == 0) & ~s_yr),
        ('on_long', (W.main == 0) & (W.s == 1)),
        ('on_short', (W.main == 0) & (W.s == -1)),
    ]:
        s = pnl_summary(W[mask], name)
        splits[name] = s
        if s['n'] > 0:
            print(f"  {name:18s}: n={s['n']:4d} ({s['days']:3d}d) | y={s['mean_y']:+.5f} | net ${s['usd_actual_per_trade']:+7.2f}/SIL (tot ${s['usd_actual_total']:+8,.0f}) | WR {s['win_rate']:.1%} stop {s['stop_rate']:.1%} | DD ${s['max_dd']:,.0f} worst ${s['worst_day']:+,.0f}")

    no_ov, one_day = apply_caps(on)
    caps = {}
    for cname, cdf in [('on_no_overlap', no_ov), ('on_1perday', one_day)]:
        s = pnl_summary(cdf, cname)
        caps[cname] = s
        if s['n'] > 0:
            print(f"  [CAP] {cname:14s}: n={s['n']:4d} ({s['days']:3d}d) | y={s['mean_y']:+.5f} | net ${s['usd_actual_per_trade']:+7.2f}/SIL (tot ${s['usd_actual_total']:+8,.0f}) | WR {s['win_rate']:.1%} | DD ${s['max_dd']:,.0f} worst ${s['worst_day']:+,.0f}")

    res = dict(
        look=look_str, window=list(HELD), median_adr=float(W.adr.median()),
        mean_y=mu, p_one=p1, p_two=p2, ci90=ci, passed=passed,
        splits=splits, caps=caps, user_go=user_go, code_sha256=file_hash(),
    )
    json.dump(res, open(rp, 'w'), indent=1, default=float)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('stage', choices=['check', 'run'])
    ap.add_argument('--user-go', default=None)
    a = ap.parse_args()
    if a.stage == 'check':
        check()
    else:
        run(a.user_go)
