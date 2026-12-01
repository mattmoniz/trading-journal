"""T8 v2 ON RTH (docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md Addendum A + Amendment 1 M15 / S7; register row 236): v2's exact design on RTH
events through train_v2's TAGGED variant mode (session RTH: decisions 09:35-14:00 ET; labels `labels_v2_<root>_rth.parquet` built blind with
labels_v2 --session RTH: cap at the actual RTH close, early closes included, RTH slippage; RTH cost_pts; ET-hour Gate A; random pools from the
same eligible events). Steps, in this order:
  --freeze   freeze the RTH feature lists (feature_list_v2_<root>_RTH_frozen.json), no label read
  --dry      NQ RTH DRY (spent data): 10 shuffles + 5 plants at +0.03 R; ACCEPT iff <= 2 of 10 shuffles and >= 4 of 5 plants pass both gates (v2's rule)
  --run      NQ RTH description, then the ONE ES RTH skill look (train_v2 logs each look first), then this summary:
             PRIMARY (Holm key 'primary'): p = max(Gate A hour-cell p, Gate B p) (intersection-union: PASS needs both, as v2 did);
             reported: net R at STRESS and REALISTIC, halves, trades, hour 13 separately.
Usage: scratch/.venv/bin/python scripts/stat_model/next_tests/t8_rth.py --freeze | --dry | --run"""
import argparse
import json
import os
import subprocess
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common as C  # noqa: E402

TAG, LT = 't8', 'rth'
PY = os.path.join(C.ROOT, 'scratch', '.venv', 'bin', 'python')
BASE = ['--tag', TAG, '--session', 'RTH', '--labels-tag', LT]


def tv2(args):
    r = subprocess.run([PY, os.path.join(C.ROOT, 'scripts', 'stat_model', 'train_v2.py')] + args + BASE, cwd=C.ROOT, capture_output=True, text=True)
    print(r.stdout[-1200:], r.stderr[-800:] if r.returncode else '')
    if r.returncode:
        sys.exit(f'train_v2 {args} failed')
    return r.stdout


def dry():
    out = {}
    for kind, plant, seed in [('shuffle', 0.0, s) for s in range(1, 11)] + [('plant', 0.03, s) for s in range(11, 16)]:   # v2's DRY rule (code review)
        tv2(['--root', 'NQ', '--dry', kind, '--plant', str(plant), '--seed', str(seed)])
        tg = f'{TAG}_NQ_dry_{kind}_{plant if kind == "plant" else 0}_s{seed}'
        r = json.load(open(os.path.join(C.OUT, f'v2var_{tg}.json')))
        out[tg] = dict(p_gateA_hour=r.get('p_gateA'), p_gateB=r.get('p_gateB'), PASS=bool(r.get('p_gateA', 1) < 0.05 and r.get('p_gateB', 1) < 0.10))
    shuffle_ok = sum(v['PASS'] for k, v in out.items() if 'shuffle' in k) <= 2
    plants_ok = sum(v['PASS'] for k, v in out.items() if 'plant' in k) >= 4
    res = dict(runs=out, ACCEPT=bool(shuffle_ok and plants_ok))
    json.dump(res, open(os.path.join(C.OUT, 't8_dry.json'), 'w'), indent=1, default=float)
    print(json.dumps(res, default=float))


def summarise():
    rep = json.load(open(os.path.join(C.OUT, f'v2var_{TAG}_ES_skill.json')))
    T = pd.read_parquet(os.path.join(C.OUT, f'v2var_trades_{TAG}_ES_skill.parquet'))
    pa, pb = rep.get('p_gateA'), rep.get('p_gateB')
    et = pd.to_datetime(T.decision_ts).dt.tz_convert('America/New_York') if pd.to_datetime(T.decision_ts).dt.tz is not None else pd.to_datetime(T.decision_ts).dt.tz_localize('UTC').dt.tz_convert('America/New_York')
    res = dict(look_es=rep.get('look_id'), primary=dict(p=max(pa, pb) if pa is not None and pb is not None else None, p_gateA_hour=pa, p_gateB=pb,
                                                         ic_hour=rep.get('ic_hour')),
               stress=C.mean_ci(T.R_STRESS, T.trade_date), realistic=C.mean_ci(T.R_REALISTIC, T.trade_date),
               halves=C.halves_cal(T, 'R_STRESS', '2023-01-01'), trades=len(T), by_year=C.by_year(T, 'R_STRESS', group_col='fold'),
               hour13=dict(n=int((et.dt.hour == 13).sum()), mean_R=float(T.R_STRESS[(et.dt.hour == 13).to_numpy()].mean()) if (et.dt.hour == 13).any() else None))
    sys.path.insert(0, os.path.dirname(HERE)); import train_v2 as V
    V.set_variant(TAG, session='RTH', labels_tag=LT)
    res['slices'] = C.slice_table(T, 'R_STRESS', V.load('ES')[1], '2019-12-14')          # Addendum E (reported only)
    json.dump(res, open(os.path.join(C.OUT, 't8_rth_ES.json'), 'w'), indent=1, default=float)
    C.write_series('t8', 'v2 on RTH (T8, ES)', 'READ', T.trade_date, T.R_STRESS * C.mnq_usd_per_R(0.40), 'ES RTH trades, STRESS, $ per MNQ-equivalent')
    print(json.dumps(res['primary'], default=float))


def main():
    ap = argparse.ArgumentParser()
    for f in ('freeze', 'dry', 'run'):
        ap.add_argument(f'--{f}', action='store_true')
    a = ap.parse_args()
    if a.freeze:
        for root in ('NQ', 'ES'):
            tv2(['--root', root, '--freeze'])
    if a.dry:
        dry()
    if a.run:
        d = json.load(open(os.path.join(C.OUT, 't8_dry.json')))
        if not d.get('ACCEPT'):
            sys.exit('T8: the NQ RTH DRY was not accepted: no ES look')
        tv2(['--root', 'NQ', '--phase', 'describe'])
        tv2(['--root', 'ES', '--phase', 'skill'])
        summarise()


if __name__ == '__main__':
    main()
