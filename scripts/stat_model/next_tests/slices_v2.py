"""Addendum E reference slices for the already-read v2 trades (docs/STAT_MODEL_NEXT_TESTS_PREREG_20261201.md): ES skill and NQ description, mean
STRESS net R by hour / dow / week of month / month / rv_60, vb_speed_5_20, rvol_60 terciles (cut on 2016-2019 training years), with BH q.
Reported only; logs one tests=0 look (a new summary of read outcomes). Usage: scratch/.venv/bin/python scripts/stat_model/next_tests/slices_v2.py"""
import json
import os
import sys

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.dirname(HERE))
import common as C  # noqa: E402
import train_v2 as V  # noqa: E402

look = C.log_look('E', 'reference slices of the read v2 ES / NQ trades (Addendum E, reported only)', '2019-12-14..2026-11-30', tests=0)
out = dict(look=look)
for root, tag in (('ES', 'ES_skill'), ('NQ', 'NQ_describe')):
    T = pd.read_parquet(os.path.join(C.SM, f'v2_trades_{tag}.parquet'))
    out[root] = C.slice_table(T, 'R_STRESS', V.load(root)[1], '2019-12-14')
json.dump(out, open(os.path.join(C.OUT, 'slices_v2.json'), 'w'), indent=1, default=float)
print('wrote slices_v2.json look', look)
