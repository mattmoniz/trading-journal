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
            'g_min', 'n_to_next', 'n_fomc_day', 'e_r5', 'e_r30', 'e_imb30', 'e_div5', 'e_div30', 'c12_tokyo_rel', 'c12_eu_rel', 'c12_seg']
MOM_GLX = ['p_r5', 'p_r30', 'p_r120', 'v_sigfast_ratio', 'g_min']


def extend_mirror_map():
    """Add the new columns to eval_head2's class lists IN PLACE (EH.mirror reads them at call time)."""
    add = lambda lst, cols: lst.extend(c for c in cols if c not in lst)
    add(EH.NEG, C9_NEG + C10_NEG + IX_BOTH + IX_RTH + ['c9_ib_break', 'c11_first30', 's_onvwap'])
    add(EH.ONE_MINUS, ['p_poson'])
    add(EH.UNSIGNED, C8 + C9_UNS + C10_UNS + ['c11_vr120', 'v_onrng_adr', 'g_london', 'g_min', 'c12_tokyo_rel', 'c12_eu_rel', 'c12_seg'])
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
        fn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'dir_new_rth.parquet')).drop_duplicates(['date', 'dec_sec'])
        df = ev[['date', 'dec_sec', 'kind', 'sigma', 'close']].merge(f1, on=['date', 'dec_sec', 'kind']).merge(f2, on=['date', 'dec_sec']) \
            .merge(f2sf, on=['date', 'dec_sec']).merge(fh, on=['date', 'dec_sec']).merge(fn, on=['date', 'dec_sec'])
        lib = [c for c in EH.FLOW_ES_SF] + NEW_RTH
        mom = EH.MOM
    else:
        ev = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'events', 'events_glx.parquet'))
        ev = ev[(ev.date >= '2023-03-07') & (ev.date <= '2025-05-16') & ~ev.evening_missing & ~ev.roll_session]
        fg = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'dir_glx.parquet')).drop_duplicates(['date', 'dec_sec'])
        fn = pd.read_parquet(os.path.join(ROOT, 'scratch', 'msm', 'features', 'dir_new_glx.parquet')).drop_duplicates(['date', 'dec_sec'])
        df = ev[['date', 'dec_sec', 'kind', 'sigma', 'close']].merge(fg, on=['date', 'dec_sec']).merge(fn, on=['date', 'dec_sec'])
        uu = pd.read_parquet(os.path.join(OUT, 'u_glx.parquet'))          # seasonal barrier units, no outcome (labels_glx.py)
        df = df.merge(uu, on=['date', 'dec_sec', 'kind'], how='inner')
        lib = GLX_BASE + NEW_BOTH
        mom = MOM_GLX
    del mn
    gc.collect()
    # data exclusions fixed before any label read (design v2 section 5): prior-day VA contract mismatch (both models);
    # Globex: roll / H-L / contract / holiday-adjacent flags from audit_globex_hl.py
    excl = set(open(os.path.join(OUT, 'va_mismatch_prior_sessions.txt')).read().split())
    if model == 'GLX':
        excl |= set(pd.read_csv(os.path.join(OUT, 'globex_exclusions.csv')).date)
    n0 = df.date.nunique()
    df = df[~df.date.isin(excl)]
    EH.say(f'excluded {n0 - df.date.nunique()} sessions by the data rules')
    df = add_interactions(df, model == 'RTH')
    assert not df.duplicated(['date', 'dec_sec', 'kind']).any(), 'duplicate events after the feature merge'
    return df, lib, mom, moves


CELLS = {'RTH': [(60, 3), (60, 2)], 'GLX': [(120, 2), (60, 3)]}   # first = primary (design v2 section 2)
PLANT = {'RTH': 'c10_r0.5_leg', 'GLX': 'c9_fdiff30'}             # harness: a NEW input, so M_full must recover it and M_mom should not


def u_col(df, model, H):
    if model == 'GLX' and f'u{H}' in df.columns:
        return df[f'u{H}'].values
    return (df['sigma'] * np.sqrt(H) * df['close']).values      # labels.py / labels_h2: u = sigma_t x sqrt(H) x close (points)


def synth(X, mode, rng, model):
    """Synthetic outcomes (no label read): Sigma ~ N(-4, 100) USD, D_u ~ N(0, 1.2) (+ 0.3 x clipped z of a new input when
    planted); dL - dS = 2 u D_u so that D = (dL - dS) / (2 u) recovers D_u exactly."""
    u = X['u'].values
    sig = rng.normal(-4, 100, len(X))
    d = rng.normal(0, 1.2, len(X))
    if mode == 'planted':
        z = X[PLANT[model]].values.astype(float)
        z = np.clip((z - np.nanmean(z)) / np.nanstd(z), -3, 3)
        d = d + 0.3 * np.nan_to_num(z)
    return sig / 2 + d * u, sig / 2 - d * u


def extra_stats(D, side, moves, eval_dates, nb):
    """Session-own up / down split of u-S1 and u-S1 without the 5 best days (design v2 section 6)."""
    f = side != 0
    if f.sum() < 10:
        return {}
    Df, s = D[f], side[f]
    x1, w, dts = s * Df.D.values / 2, Df.w.values, Df.date.values
    up = np.array([moves.get(d, 0.0) > 0 for d in dts])
    o = {'S1_up_sessions': EH.boot_mean(dts[up], x1[up], w[up], 2000)[:2] if up.sum() > 10 else None,
         'S1_down_sessions': EH.boot_mean(dts[~up], x1[~up], w[~up], 2000)[:2] if (~up).sum() > 10 else None}
    day = pd.Series(x1 * w).groupby(dts).sum()
    keep = ~pd.Series(dts).isin(set(day.nlargest(5).index)).values
    o['S1_without_top5_days'] = EH.boot_mean(dts[keep], x1[keep], w[keep], 2000)[0]
    return o


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', choices=['RTH', 'GLX'], required=True)
    ap.add_argument('--synthetic', choices=['noise', 'planted'])
    ap.add_argument('--seed', type=int, default=None)
    ap.add_argument('--nb', type=int, default=4000)
    ap.add_argument('--cells', choices=['primary', 'all'], default='primary')
    A = ap.parse_args()
    if not A.synthetic:
        if not os.path.exists(FREEZE):
            sys.exit('COUNTED MODE REFUSED: no frozen prereg (scratch/msm/dir/prereg_freeze.json). Synthetic harness only until then.')
        fz = json.load(open(FREEZE))
        if hashlib.sha256(open(fz['prereg'], 'rb').read()).hexdigest() != fz['prereg_sha256']:
            sys.exit('prereg changed since the freeze: stopping')
        sys.exit('counted mode: wire the ledger look + label join when the prereg is frozen (not before)')
    os.makedirs(OUT, exist_ok=True)
    extend_mirror_map()
    df, lib, mom, moves = load_frame(A.model)
    check_classes(lib)
    EH.MOM = mom                                   # the hybrid base list fit_fold / refit_like read at call time
    rng = np.random.default_rng(cv.SEED if A.seed is None else A.seed)
    tag = f'{A.model}_synthetic_{A.synthetic}' + (f'_seed{A.seed}' if A.seed is not None else '')
    EH.say('eval_dir', tag, datetime.datetime.now().isoformat(timespec='seconds'), 'rows', len(df), df.groupby('kind').size().to_dict(),
           'dates', df.date.nunique(), 'library', len(lib))
    res = {'mode': A.synthetic, 'model': A.model, 'seed': A.seed, 'library': lib, 'cells': {}}
    for H, k in (CELLS[A.model] if A.cells == 'all' else CELLS[A.model][:1]):
        key = f'H{H}_k{k}'
        pops = {}
        for kind in ('CUSUM', 'RANDOM'):
            X = df[df.kind == kind].sort_values(['date', 'dec_sec']).reset_index(drop=True)
            X['u'] = u_col(X, A.model, H)
            X['dL'], X['dS'] = synth(X, A.synthetic, rng, A.model)
            X['sL'], X['sS'] = X.dL - 4, X.dS - 4
            X = X[np.isfinite(X.u) & (X.u > 0)].dropna(subset=['dL', 'dS']).reset_index(drop=True)
            X['D'] = (X.dL - X.dS) / (2 * X.u)
            X['w'] = cv.uniqueness(X, H)
            pops[kind] = X
        D, R = pops['CUSUM'], pops['RANDOM']
        EH.antisymmetry_check(D, cols=lib)
        models = {'M_mom': (mom, False), 'M_full': (lib, False)}
        P = EH.run_wf(D, R, models)
        cres = {}
        for m in models:
            th = EH.thresholds(D, P[m][0])
            evd = sorted(d for d, t in th.items() if np.isfinite(t[0]))
            side = EH.fires(D, P[m][0], th)
            st = EH.stats(D, side, P[m][0], H, A.nb, evd)
            st.pop('pnl_by_day', None)
            st.update(extra_stats(D, side, moves, evd, A.nb))
            st['classes'] = P[m][2]
            cres[m] = st
            if 'S1' in st:
                EH.say(f"  {key} {m}: fires {st['n_fires']} long {st['long_share']:.2f} | u-S1 {st['S1']['mean']:+.4f} "
                       f"{np.round(st['S1']['ci95'], 4)} p {st['S1']['p']:.4f} | halves {np.round(st['S1']['halves'], 4)} | "
                       f"S3 USD {st['S3']['mean']:+.2f} | up {st.get('S1_up_sessions')} down {st.get('S1_down_sessions')}")
        res['cells'][key] = cres
        pd.DataFrame({'date': D.date, 'dec_sec': D.dec_sec, **{f'wf_{m}': P[m][0] for m in P}}).to_parquet(os.path.join(OUT, f'oof_{tag}_{key}.parquet'))
    json.dump(res, open(os.path.join(OUT, f'results_{tag}.json'), 'w'), indent=1, default=float)
    open(os.path.join(OUT, f'output_{tag}.txt'), 'w').write('\n'.join(EH.LOG) + '\n')


if __name__ == '__main__':
    main()
