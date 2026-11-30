"""Evaluator for the setup-free direction models D-RTH / D-GLX (docs/DIRECTION_MODELS_RTH_GLX_PLAN_20261130.md v2).
Reuses the eval_head2 machinery itself (hr-022): fit_fold (mirror augmentation, antisymmetric score, inner-CV class pick,
inner-OOF scale), run_wf (monthly expanding walk-forward), thresholds / fires (rolling P10 / P90 of the prior 60 dates),
stats (S1-S5), boot_mean, antisymmetry_check. This module only (a) extends eval_head2's mirror classes with the new
columns, (b) swaps the hybrid base list (MOM) for Globex, (c) measures S1 in risk units: D = (dL - dS) / (2 u) with u in
points (Opus critique M5; S3 stays USD), (d) adds the session-own up / down split and, for D-RTH, the look-414
walk-forward comparator.
Modes: --synthetic noise|planted (no label file is opened, no look); the counted mode refuses to run until the prereg
named in FREEZE exists with a matching sha (written when the prereg is frozen).
Usage: scripts/msm/guard.sh 2600 scratch/.venv/bin/python -W ignore scripts/msm/eval_dir.py --model RTH|GLX --synthetic noise|planted [--seed N]"""
import argparse
import datetime
import gc
import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cv  # noqa: E402
import eval_head1 as E1  # noqa: E402
import eval_head2 as EH  # noqa: E402
import store  # noqa: E402

ROOT = store.ROOT
OUT = os.path.join(ROOT, 'scratch', 'msm', 'dir')
FREEZE = os.path.join(OUT, 'prereg_freeze.json')   # {'prereg': path, 'prereg_sha256': ...}; absent until the prereg is frozen
R_SW = ('0.5', '1.5')

# ---- new columns and their mirror classes (critique M3; every column must be classified) ----
C8 = ['c8_vix1d_vix_pct60', 'c8_vix9d_vix', 'c8_vix_chg1_z60', 'c8_vix_chg5_z60', 'c8_vxn_pct60', 'c8_vvix_pct60']
C9_NEG = ['c9_exp', 'c9_fdiff30', 'c9_fdiff60']
C9_UNS = ['c9_in_pdva', 'c9_fsum30', 'c9_fsum60']
C10_NEG = [f'c10_r{r}_{c}' for r in R_SW for c in ('age_diff', 'leg', 'dd_leg', 'hhll')]
C10_UNS = [f'c10_r{r}_{c}' for r in R_SW for c in ('age_min', 'n_sw120', 'hhll_sum')]
C10_PAIRS = [(f'c10_r{r}_dist_sh', f'c10_r{r}_dist_sl') for r in R_SW]
IX_BOTH = ['ix_r30_vix', 'ix_leg_vr']
IX_RTH = ['ix_first30_last', 'ix_pdc_last']
NEW_BOTH = C8 + C9_NEG + C9_UNS + C10_NEG + C10_UNS + [a for p in C10_PAIRS for a in p] + ['c11_vr120'] + IX_BOTH
NEW_RTH = NEW_BOTH + ['c9_ib_break', 'c11_first30'] + IX_RTH
# Globex C1-C6 (features_glx.py); n_since_last is dropped (constant: no release falls inside the decision window)
GLX_BASE = ['p_r5', 'p_r30', 'p_r120', 'p_pos1', 'p_pos5', 'p_pos20', 'p_poson', 'p_eff30', 'p_eff120', 'v_sigfast_ratio', 'v_garch',
            'v_onrng_adr', 'f_imb1', 'f_imb5', 'f_imb30', 'f_vpin', 'f_kyle30_sf', 'f_kyle120_sf', 'f_hawkes10', 'f_hawkes60', 's_pdh',
            's_pdl', 's_pdc', 's_pvah', 's_pval', 's_ppoc', 's_onh', 's_onl', 's_onvwap', 's_pwh', 's_pwl', 's_touched', 'g_london',
            'g_min', 'n_to_next', 'n_fomc_day', 'e_r5', 'e_r30', 'e_imb30', 'e_div5', 'e_div30']
MOM_GLX = ['p_r5', 'p_r30', 'p_r120', 'v_sigfast_ratio', 'g_min']


def extend_mirror_map():
    """Add the new columns to eval_head2's class lists IN PLACE (EH.mirror reads them at call time)."""
    add = lambda lst, cols: lst.extend(c for c in cols if c not in lst)
    add(EH.NEG, C9_NEG + C10_NEG + IX_BOTH + IX_RTH + ['c9_ib_break', 'c11_first30', 's_onvwap'])
    add(EH.ONE_MINUS, ['p_poson'])
    add(EH.UNSIGNED, C8 + C9_UNS + C10_UNS + ['c11_vr120', 'v_onrng_adr', 'g_london', 'g_min'])
    for p in C10_PAIRS:
        if p not in EH.PAIRS:
            EH.PAIRS.append(p)


def check_classes(lib):
    cls = EH.NEG + EH.ONE_MINUS + [a for p in EH.PAIRS for a in p] + EH.UNSIGNED
    dup = sorted({c for c in lib if cls.count(c) > 1})
    missing = [c for c in lib if c not in cls]
    assert not dup and not missing, f'mirror classes: duplicate {dup} missing {missing}'


def add_interactions(df, rth):
    """The four pre-specified signed x unsigned interactions (design v2 section 3; fixed before any label read)."""
    df['ix_r30_vix'] = df['p_r30'] * (df['c8_vix1d_vix_pct60'] - 0.5)
    df['ix_leg_vr'] = df['c10_r0.5_leg'] * (df['c11_vr120'] - 1.0)
    if rth:
        last = (df['dec_sec'] >= 75600 - 60 * 15).astype(float)   # decisions from 14:45 ET (the window ends at 15:00; H60 runs to 16:00)
        df['ix_first30_last'] = df['c11_first30'] * last
        df['ix_pdc_last'] = df['s_pdc'] * last
    return df


def session_moves(mn, rth):
    """Session-own move in points per date (critique M4 / S8): RTH 09:30-16:00; Globex 18:00 open to the 09:30 open."""
    if rth:
        b = mn[(mn.sec >= store.RTH_OPEN_S) & (mn.sec < store.RTH_CLOSE_S)]
    else:
        b = mn[mn.sec < store.RTH_OPEN_S]
    g = b.sort_values(['date', 'sec']).groupby('date')
    return (g.c.last() - g.o.first()).to_dict()


def load_frame(model):
    mn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    moves = session_moves(mn, model == 'RTH')
    if model == 'RTH':
        ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'events_rth.parquet'))
        ev = ev[(ev.date >= '2023-03-07') & (ev.date <= '2025-05-16')]
        bad, unsafe, roll, thin = E1.exclusions(mn)
        ev = ev[~ev.date.isin(bad | unsafe | roll | thin)]
        f1 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'head1_rth.parquet'))
        f2 = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'step2_rth.parquet'))
        f2sf = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'step2_sf_rth.parquet'))
        fh = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'head2', 'features_h2_sf_rth.parquet'))
        fn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'dir_new_rth.parquet'))
        df = ev[['date', 'dec_sec', 'kind', 'sigma', 'close']].merge(f1, on=['date', 'dec_sec', 'kind']).merge(f2, on=['date', 'dec_sec']) \
            .merge(f2sf, on=['date', 'dec_sec']).merge(fh, on=['date', 'dec_sec']).merge(fn, on=['date', 'dec_sec'])
        lib = [c for c in EH.FLOW_ES_SF] + NEW_RTH
        mom = EH.MOM
    else:
        ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'events_glx.parquet'))
        ev = ev[(ev.date >= '2023-03-07') & (ev.date <= '2025-05-16') & ~ev.evening_missing & ~ev.roll_session]
        fg = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'dir_glx.parquet'))
        fn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'dir_new_glx.parquet'))
        df = ev[['date', 'dec_sec', 'kind', 'sigma', 'close']].merge(fg, on=['date', 'dec_sec']).merge(fn, on=['date', 'dec_sec'])
        lib = GLX_BASE + NEW_BOTH
        mom = MOM_GLX
    del mn
    gc.collect()
    df = add_interactions(df, model == 'RTH')
    assert not df.duplicated(['date', 'dec_sec', 'kind']).any(), 'duplicate events after the feature merge'
    return df, lib, mom, moves
