"""T3 A-FULL (docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md section T3 + Amendment 1 M6 / S6; register row 231): v2 aimed at bigger moves,
W 0.80 ADR20 / H 240 min from the fill, Globex, the frozen v2 feature list, v2's folds and 15% fire rule, through train_v2's TAGGED variant mode
(outputs scratch/stat_model/next_tests/v2var_*_t3_*; no v2 file can be written).
  --precheck   direction-free outcome-type mix of the blind labels (both sides pooled: no direction, no P&L) and the TIME-exit share (S6)
  --run        NQ description, then the ONE ES look (train_v2 logs each look before reading labels), then this summary:
               PRIMARY (Holm key 'primary'): ES mean net R at STRESS fills, one-sided > 0 (5-day blocks). PASS also needs both calendar halves
               > 0 and Gate B (beats hour-matched random) p < 0.10. Reported: REALISTIC, Gate A on hour cells, the P&L share of exits after
               09:30 ET. ES at 0.40/120 was read on the same price paths: T3's ES is not fresh (stated).
Usage: scratch/.venv/bin/python scripts/stat_model/next_tests/t3_wide.py --precheck | --run"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common as C  # noqa: E402

TAG, W, H, LT = 't3', 0.80, 240, 'w080h240'
SESSION = 'GLOBEX'                                                     # --rth switches to T3R (Addendum F): tag t3r, labels rth_w080h240
PY = os.path.join(C.ROOT, 'scratch', '.venv', 'bin', 'python')


def precheck():
    C.log_look('T3R' if SESSION == 'RTH' else 'T3', f'precheck: direction-free outcome-type mix of the {LT} labels (both sides pooled)', '2016-10..2026-11-30', tests=0)
    for root in ('NQ', 'ES'):
        L = pd.read_parquet(os.path.join(C.SM, f'labels_v2_{root}_{LT}.parquet'), columns=['band', 'outcome', 'w_adr', 'h_min', 'session'])
        s = L[L.band == 'STRESS']
        mix = (s.outcome.value_counts(normalize=True).round(3)).to_dict()
        print(root, 'shape', s[['w_adr', 'h_min', 'session']].drop_duplicates().values.tolist(), '| outcome mix (both sides pooled):', mix)


def train(root, phase):
    cmd = [PY, os.path.join(C.ROOT, 'scripts', 'stat_model', 'train_v2.py'), '--root', root, '--phase', phase, '--tag', TAG, '--w', str(W),
           '--h', str(H), '--labels-tag', LT, '--session', SESSION]
    r = subprocess.run(cmd, cwd=C.ROOT, capture_output=True, text=True)
    print(r.stdout[-1500:], r.stderr[-800:] if r.returncode else '')
    if r.returncode:
        sys.exit(f'train_v2 {root} {phase} failed')


def summarise():
    rep = json.load(open(os.path.join(C.OUT, f'v2var_{TAG}_ES_skill.json')))
    T = pd.read_parquet(os.path.join(C.OUT, f'v2var_trades_{TAG}_ES_skill.parquet'))
    L = pd.read_parquet(os.path.join(C.SM, f'labels_v2_ES_{LT}.parquet'), columns=['eid', 'side', 'band', 't_exit_us'])
    ex = L[L.band == 'STRESS'].set_index(['eid', 'side']).t_exit_us.reindex(list(zip(T.eid, T.side))).to_numpy()
    et = pd.to_datetime(ex, unit='us', utc=True).tz_convert('America/New_York')
    after930 = ((et.hour * 60 + et.minute) >= 570) & ((et.hour * 60 + et.minute) < 1020)
    res = dict(look_es=rep.get('look_id'), primary=C.mean_ci(T.R_STRESS, T.trade_date), realistic=C.mean_ci(T.R_REALISTIC, T.trade_date),
               halves=C.halves_cal(T, 'R_STRESS', '2023-01-01'), p_gateB=rep.get('p_gateB'), ic_hour=rep.get('ic_hour'), p_gateA_hour=rep.get('p_gateA'),
               trades=len(T), pnl_share_exits_after_0930=float(T.R_STRESS[after930].sum() / T.R_STRESS.abs().sum()) if len(T) else None,
               exits_after_0930=int(after930.sum()), note='ES at 0.40/120 was read on the same price paths: not fresh',
               by_year=C.by_year(T, 'R_STRESS', group_col='fold'), primary_20d=C.mean_ci(T.R_STRESS, T.trade_date, block=20))
    sys.path.insert(0, os.path.dirname(HERE)); import train_v2 as V
    if SESSION == 'RTH':
        V.set_variant(TAG, w=W, h=H, session='RTH', labels_tag=LT)
    res['slices'] = C.slice_table(T, 'R_STRESS', V.load('ES')[1], '2019-12-14')          # Addendum E (reported only)
    json.dump(res, open(os.path.join(C.OUT, 't3_wide_rth_ES.json' if SESSION == 'RTH' else 't3_wide_ES.json'), 'w'), indent=1, default=float)
    C.write_series(TAG, f'v2 bigger moves 0.80 ADR / 240 min ({"T3R, RTH" if SESSION == "RTH" else "T3, Globex"}, ES)', 'READ', T.trade_date, T.R_STRESS * C.mnq_usd_per_R(W),
                   'ES trades, STRESS, $ per MNQ-equivalent')
    print(json.dumps({k: res[k] for k in ('primary', 'halves', 'p_gateB', 'trades')}, default=float))


def main():
    global TAG, LT, SESSION
    ap = argparse.ArgumentParser(); ap.add_argument('--precheck', action='store_true'); ap.add_argument('--run', action='store_true')
    ap.add_argument('--rth', action='store_true', help='T3R (Addendum F): RTH events, labels_v2_<root>_rth_w080h240, tag t3r'); a = ap.parse_args()
    if a.rth:
        TAG, LT, SESSION = 't3r', 'rth_w080h240', 'RTH'
    if a.precheck:
        precheck()
    if a.run:
        if SESSION == 'RTH':   # Addendum G / review MF1: no ES RTH look without an accepted RTH DRY (T3R is closed as underpowered)
            d = os.path.join(C.OUT, 't8_dry.json')
            if not (os.path.exists(d) and json.load(open(d)).get('ACCEPT')):
                sys.exit('T3R: no accepted RTH DRY (Addendum G: T3R closed as underpowered / superseded by v3): no ES look')
        train('NQ', 'describe')
        train('ES', 'skill')
        summarise()


if __name__ == '__main__':
    main()
