#!/usr/bin/env python3
"""Held-back check of NQ POC Rotation Join C4_IMPLIED_WIDE (docs/POC_JOIN_C4_HELD_BACK_PREREG_20261215.md).
Stages:
  check             cv-111 parity check on explore window 2024-01-01..2025-05-16 vs Look 1559's part_a_fires.parquet.
  run --user-go     ONE sealed spend on 2025-05-17..2026-12-14 (sealed year + post-sealed months), refused without check hash & user-go.
Run: scripts/msm/guard.sh 2000 scratch/.venv/bin/python -I -W ignore scripts/edge_plan/poc_join_c4_held_back.py check|run"""
import argparse
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'quant'))
import good_list_r2b as R2B  # noqa: E402
import opening_half_hour_sealed as S  # noqa: E402
import opening_half_hour_vault as V  # noqa: E402
import poc_join_clean_test as CT  # noqa: E402
import poc_join_day_context as P581  # noqa: E402
import zn_auction_concession as ZN  # noqa: E402

Q, R2 = V.Q, R2B.R2
FAMILY = CLAIM = 'poc_join_c4_held_back_20261215'
PREREG = 'docs/POC_JOIN_C4_HELD_BACK_PREREG_20261215.md'
OUT = os.path.join(V.ROOT, 'scratch', 'edge_plan', 'poc_join_c4_held_back')
CHECK_FILE = os.path.join(OUT, 'check_ok.json')
HELD = ('2025-05-17', '2026-12-14')
SPLIT = V.SEALED[1]                 # 2026-06-14
REF_FROM = '2021-01-01'
CHECK_WIN = ('2024-01-01', '2025-05-16')
CHECK_REF_FROM = '2016-09-09'       # full calib start so causal 1500-fire buffer matches Look 1559 identically
NBOOT, SEED = 2000, 584_101


def file_hash():
    return hashlib.sha256(open(os.path.abspath(__file__), 'rb').read()).hexdigest()


def build_window(ref_from, lo, hi, held, tag):
    """Load stitched NQ [ref_from, hi], run real detectSignalEvents, compute C4_IMPLIED_WIDE causally, and score Y_clean ONLY on [lo, hi]."""
    B = S.load('NQ', ref_from, hi, held=held)
    E = R2B.poc_events(B, tag=tag).sort_values('ns').reset_index(drop=True)
    # Entry price = next bar's open (identical to V.rides)
    ns = B.ns.to_numpy()
    o = B.open.to_numpy(float)
    j1 = np.searchsorted(ns, E.ns.to_numpy()) + 1
    ok_e = (j1 < len(ns)) & (ns[np.clip(j1, 0, len(ns) - 1)] - E.ns.to_numpy() == V.NS)
    E = E[ok_e].reset_index(drop=True)
    j1 = np.searchsorted(ns, E.ns.to_numpy()) + 1
    E['entry'] = o[j1]
    # Causal VXN_expected / ADR20
    td = pd.DatetimeIndex(E.trade_date)
    vxn_s = ZN.iv_close('VXN')
    ix = vxn_s.index.searchsorted(td, 'left') - 1
    vxn = np.where(ix >= 0, vxn_s.to_numpy()[np.clip(ix, 0, None)], np.nan)
    E['C4_IMPLIED_WIDE'] = vxn / 100.0 / np.sqrt(252.0) * E.entry.to_numpy(float) / E.adr.to_numpy(float)
    E['C4_IMPLIED_WIDE_pct'] = CT.causal_pct_by_group(E['C4_IMPLIED_WIDE'].to_numpy(), E.mag.to_numpy().astype(int), win=CT.REF_WIN_SESS)
    # Slice strictly to [lo, hi] BEFORE computing outcomes
    W = E[(E.trade_date >= pd.Timestamp(lo)) & (E.trade_date <= pd.Timestamp(hi))].reset_index(drop=True)
    W['y_clean'] = R2B.live_exit_each(B, W, stop=0.12, minutes=120)
    W['y_live'] = R2B.live_exit_each(B, W, stop=0.04, minutes=60)
    W = W[np.isfinite(W.y_clean)].reset_index(drop=True)
    return W


def pnl_summary(df, label):
    if len(df) == 0:
        return dict(label=label, n=0)
    pts = df['y_clean'].to_numpy(float) * df['adr'].to_numpy(float)
    usd_act = 2.0 * (pts - float(Q.COST))
    usd_638 = 2.0 * (df['y_clean'].to_numpy(float) * R2.ADRS[0] - float(Q.COST))
    usd_910 = 2.0 * (df['y_clean'].to_numpy(float) * R2.ADRS[1] - float(Q.COST))
    day = df['trade_date'].to_numpy()
    daily = pd.Series(usd_act).groupby(day).sum()
    cum = daily.cumsum()
    max_dd = float((cum - cum.cummax()).min())
    top5 = float(daily.nlargest(5).sum() / daily.sum()) if daily.sum() > 0 else float('nan')
    return dict(
        label=label, n=int(len(df)), days=int(len(daily)),
        mean_y=float(df['y_clean'].mean()),
        usd_actual_per_trade=float(usd_act.mean()), usd_actual_total=float(usd_act.sum()),
        usd638_per_trade=float(usd_638.mean()), usd910_per_trade=float(usd_910.mean()),
        win_rate=float((usd_act > 0).mean()),
        stop_rate=float(np.isclose(df['y_clean'].to_numpy(float), -0.12).mean()),
        max_dd_actual=max_dd, worst_day_actual=float(daily.min()), best_day_actual=float(daily.max()),
        top5_share=top5,
    )


def apply_caps(df):
    """Non-overlapping (1 open trade at a time, 120m hold) and 1-trade-per-day caps on chronological fires."""
    df = df.sort_values('ns').reset_index(drop=True)
    no_ov, one_day = [], []
    free_ns = -1
    seen_days = set()
    for r in df.itertuples():
        if r.ns >= free_ns:
            no_ov.append(r.Index)
            free_ns = r.ns + 121 * V.NS
        if r.trade_date not in seen_days:
            one_day.append(r.Index)
            seen_days.add(r.trade_date)
    return df.iloc[no_ov].reset_index(drop=True), df.iloc[one_day].reset_index(drop=True)


def check():
    """cv-111 parity check on explore window 2024-01-01..2025-05-16 vs Look 1559's saved part_a_fires.parquet."""
    os.makedirs(OUT, exist_ok=True)
    W = build_window(CHECK_REF_FROM, CHECK_WIN[0], CHECK_WIN[1], held=False, tag='_c4chk')
    L = pd.read_parquet(os.path.join(CT.OUT, 'part_a_fires.parquet'))
    L = L[(L.trade_date >= pd.Timestamp(CHECK_WIN[0])) & (L.trade_date <= pd.Timestamp(CHECK_WIN[1]))].reset_index(drop=True)
    M = L.merge(W, on='ns', suffixes=('_ref', '_new'), how='inner')
    same_n = len(M) == len(L) == len(W)
    same_c4 = bool(np.allclose(M['C4_IMPLIED_WIDE_ref'], M['C4_IMPLIED_WIDE_new'], rtol=0, atol=1e-9, equal_nan=True))
    same_pct = bool(np.allclose(M['C4_IMPLIED_WIDE_pct_ref'], M['C4_IMPLIED_WIDE_pct_new'], rtol=0, atol=1e-9, equal_nan=True))
    same_y = bool(np.allclose(M['y_clean_ref'], M['y_clean_new'], rtol=0, atol=1e-9, equal_nan=True))
    print(f'CHECK explore {CHECK_WIN[0]}..{CHECK_WIN[1]}: ref={len(L)}, new={len(W)}, matched={len(M)} | C4={same_c4} pct={same_pct} y={same_y}')
    assert same_n and same_c4 and same_pct and same_y, 'PARITY CHECK FAILED'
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
            label='NQ POC Rotation Join C4_IMPLIED_WIDE (0.12 ADR20 / 120m) on sealed year 2025-05-17..2026-06-14, 1 counted one-sided test',
            script='scripts/edge_plan/poc_join_c4_held_back.py', prereg=PREREG, claimSlug=CLAIM,
            ref=f'{FAMILY}_sealed', notes=notes,
        ))
        b = S.log_look(dict(
            family=FAMILY, dataWindow=f'2026-06-15..{HELD[1]} NQ 1-min bars (post-sealed months)', kind='EXPLORE', tests=0,
            label='Same held-back check on post-sealed months 2026-06-15..2026-12-14 (read together with sealed year as one result)',
            script='scripts/edge_plan/poc_join_c4_held_back.py', prereg=PREREG, claimSlug=CLAIM,
            ref=f'{FAMILY}_post_sealed', notes=notes,
        ))
        look_str = f'sealed look {a}, post-sealed look {b}'
        open(mk, 'w').write(look_str + '\n')
        print('Logged:', look_str, flush=True)

    W = build_window(REF_FROM, HELD[0], HELD[1], held=True, tag='_c4hb')
    W.to_parquet(os.path.join(OUT, 'held_back_fires.parquet'))

    p_ = W['C4_IMPLIED_WIDE_pct'].to_numpy()
    ok = np.isfinite(p_)
    top = ok & (p_ > 2 / 3)
    mid = ok & (p_ >= 1 / 3) & (p_ <= 2 / 3)
    bot = ok & (p_ < 1 / 3)
    y = W['y_clean'].to_numpy(float)
    day = W['trade_date'].to_numpy()

    D, p2, ci = P581.day_boot_diff(y, top, bot, day, nboot=NBOOT, seed=SEED)
    p1 = p2 / 2.0 if D > 0 else 1.0 - p2 / 2.0
    passed = bool(p1 < 0.05 and y[top].mean() > 0)

    print(f'\n=== HELD-BACK RESULT ({HELD[0]}..{HELD[1]}, n={len(W)}, days={W.trade_date.nunique()}, med ADR20={W.adr.median():.0f}) ===')
    print(f'COUNTED TEST (All-hours TOP vs BOT C4_IMPLIED_WIDE): D {D:+.5f} (90% {ci[0]:+.5f}..{ci[1]:+.5f}), one-sided p {p1:.4f} | top {y[top].mean():+.5f} (n={top.sum()}), mid {y[mid].mean():+.5f} (n={mid.sum()}), bot {y[bot].mean():+.5f} (n={bot.sum()}) -> {"PASS" if passed else "NOT CONFIRMED"}')

    splits = {}
    cash_m = W.mag.to_numpy() == 1
    on_m = W.mag.to_numpy() == 0
    s_yr = W.trade_date <= pd.Timestamp(SPLIT)
    for name, mask in [
        ('all_top', top), ('all_mid', mid), ('all_bot', bot),
        ('cash_top', top & cash_m), ('cash_mid', mid & cash_m), ('cash_bot', bot & cash_m),
        ('on_top', top & on_m), ('on_bot', bot & on_m),
        ('sealed_yr_all_top', top & s_yr), ('sealed_yr_all_bot', bot & s_yr),
        ('post_sealed_all_top', top & ~s_yr), ('post_sealed_all_bot', bot & ~s_yr),
        ('sealed_yr_cash_top', top & cash_m & s_yr), ('post_sealed_cash_top', top & cash_m & ~s_yr),
        ('cash_top_long', top & cash_m & (W.s.to_numpy() == 1)), ('cash_top_short', top & cash_m & (W.s.to_numpy() == -1)),
    ]:
        s = pnl_summary(W[mask], name)
        splits[name] = s
        if s['n'] > 0:
            print(f"  {name:22s}: n={s['n']:4d} ({s['days']:3d}d) | y={s['mean_y']:+.5f} | act ${s['usd_actual_per_trade']:+6.2f}/tr (tot ${s['usd_actual_total']:+7.0f}) | @638 ${s['usd638_per_trade']:+6.2f} | WR {s['win_rate']:.1%} stop {s['stop_rate']:.1%} | DD ${s['max_dd_actual']:,.0f} worst ${s['worst_day_actual']:+,.0f}")

    # Caps on Cash TOP and All TOP
    caps = {}
    for base_name, mask in [('cash_top', top & cash_m), ('all_top', top)]:
        no_ov, one_day = apply_caps(W[mask])
        for cname, cdf in [(f'{base_name}_no_overlap', no_ov), (f'{base_name}_1perday', one_day)]:
            s = pnl_summary(cdf, cname)
            caps[cname] = s
            if s['n'] > 0:
                print(f"  [CAP] {cname:22s}: n={s['n']:4d} ({s['days']:3d}d) | act ${s['usd_actual_per_trade']:+6.2f}/tr (tot ${s['usd_actual_total']:+7.0f}) | WR {s['win_rate']:.1%} | DD ${s['max_dd_actual']:,.0f} worst ${s['worst_day_actual']:+,.0f}")

    res = dict(
        look=look_str, window=list(HELD), n=int(len(W)), days=int(W.trade_date.nunique()),
        median_adr=float(W.adr.median()),
        D=D, p_one=p1, p_two=p2, ci90=ci, passed=passed,
        y_top=float(y[top].mean()), y_mid=float(y[mid].mean()), y_bot=float(y[bot].mean()),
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
