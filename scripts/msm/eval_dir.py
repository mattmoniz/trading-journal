"""Evaluator for the setup-free direction models D-RTH / D-GLX (docs/DIRECTION_MODELS_RTH_GLX_PLAN_20261130.md v2).
Reuses the eval_head2 machinery itself (hr-022): fit_fold (mirror augmentation, antisymmetric score, inner-CV class pick,
inner-OOF scale), run_wf (monthly expanding walk-forward), thresholds / fires (rolling P10 / P90 of the prior 60 dates),
stats (S1-S5), boot_mean, antisymmetry_check. This module only (a) extends eval_head2's mirror classes with the new
columns, (b) swaps the hybrid base list (MOM) for Globex, (c) measures S1 in risk units: D = (dL - dS) / (2 u) with u in
points (Opus critique M5; S3 stays USD), (d) adds the session-own up / down split and, for D-RTH, the look-414
walk-forward comparator.
Modes: --synthetic noise|planted|weak|pathnull (no label file opened, no look); --labels-file SYNTH.parquet (DRY run of the
counted path on synthetic labels); counted (no flag): verify the freeze (prereg + code + inputs), log the look FIRST, then
join the labels; --gate-b (feature-only drift check, explore fit); --holm (Gate S Holm over the models that spent);
--freeze PREREG / --freeze-add sealed (pin the hashes).
Usage: scripts/msm/guard.sh 2600 scratch/.venv/bin/python -W ignore scripts/msm/eval_dir.py --model RTH|GLX [--window explore|sealed] [mode]"""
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
FREEZE = os.environ.get('DIR_FREEZE_PATH', os.path.join(OUT, 'prereg_freeze.json'))   # prereg + code + input hashes (MF-2); absent until frozen; env override for tests only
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


WINDOWS = {'explore': dict(tag='', era_to='2025-05-16', eval_from='2023-09-01', eval_to='2025-05-16'),
           'sealed': dict(tag='_sealed', era_to='2026-06-14', eval_from='2025-05-17', eval_to='2026-06-14')}
CELLS = {'RTH': [(60, 3), (60, 2)], 'GLX': [(120, 2), (60, 3)]}   # first = primary (design v2 section 2)
PLANT = {'RTH': 'c10_r0.5_leg', 'GLX': 'c9_fdiff30'}             # harness: a NEW input
PLANT_COEF = {'planted': 0.3, 'weak': 0.06}                       # weak ~ the explore MDE scale (Opus review SF-3b)
N_FLIP = 10000
N_TRIALS_PRIOR = 120                                              # cumulative explore 60-min direction trials before this family (critique S11)
CODE_FILES = ['scripts/msm/eval_dir.py', 'scripts/msm/eval_head2.py', 'scripts/msm/eval_head1.py', 'scripts/msm/cv.py', 'scripts/msm/labels.py',
              'scripts/msm/fills.py', 'scripts/msm/features.py', 'scripts/msm/features2.py', 'scripts/msm/features_h2.py',
              'scripts/msm/features_2g.py', 'scripts/msm/features_dir.py', 'scripts/msm/features_glx.py', 'scripts/msm/events.py',
              'scripts/msm/events_glx.py', 'scripts/msm/seasonal_u.py', 'scripts/msm/labels_glx.py', 'scripts/msm/labels_h2.py',
              'scripts/msm/store.py', 'scripts/fire_sim/va_ib_regime.py', 'scripts/ml_meta_labeling/deflated_sharpe.py']
# every module the run imports AND every builder of an input file (features2 / features_h2 / labels_h2 build the RTH inputs)


def _p(*a):
    return os.path.join(ROOT, *a)


def input_files(model, window):
    t = WINDOWS[window]['tag']
    if model == 'RTH':
        fs = [_p('scratch', 'msm', 'events', f'events_rth{t}.parquet'), _p('scratch', 'msm', 'features', f'head1_rth{t}.parquet'),
              _p('scratch', 'msm', 'features', f'step2_rth{t}.parquet'), _p('scratch', 'msm', 'features', f'step2_sf_rth{t}.parquet'),
              _p('scratch', 'msm', 'features', f'dir_new_rth{t}.parquet'), _p('scratch', 'msm', 'head2', 'features_h2_sf_rth.parquet')]
        if t:   # the sealed walk-forward trains on explore rows too: explore Hawkes / KDE file + the sealed-window build of the SAME code
            fs.append(_p('scratch', 'msm', 'head2', 'features_h2_sf_rth_sealed_2025-05-17_2026-06-14.parquet'))
        lab = _p('scratch', 'msm', 'head2', f'labels_h2_rth{t}.parquet')
    else:
        fs = [_p('scratch', 'msm', 'events', f'events_glx{t}.parquet'), _p('scratch', 'msm', 'features', f'dir_glx{t}.parquet'),
              _p('scratch', 'msm', 'features', f'dir_new_glx{t}.parquet'), _p('scratch', 'msm', 'dir', f'u_glx{t}.parquet'),
              _p('scratch', 'msm', 'dir', 'globex_exclusions.csv')]
        lab = _p('scratch', 'msm', 'dir', f'labels_glx{t}.parquet')
    return fs + [_p('scratch', 'msm', 'dir', 'va_mismatch_prior_sessions.txt')], lab


def es_missing_sessions(dates, model):
    """Sessions whose ES ticks are missing (C6 would be NaN; never seen in training): excluded from training AND evaluation
    (design v2 section 5 / Opus review SF-6). RTH needs the session's own ES file; Globex also the evening (prior day) file."""
    have = set(f[:10] for f in os.listdir(_p('scratch', 'msm', 'ticks', 'ES')) if f.endswith('.parquet'))
    out = set()
    for d in dates:
        prev = (datetime.date.fromisoformat(d) - datetime.timedelta(days=1)).isoformat()
        if d not in have or (model == 'GLX' and prev not in have and datetime.date.fromisoformat(d).weekday() != 0):
            out.add(d)
    return out


def load_frame(model, window):
    W = WINDOWS[window]
    t = W['tag']
    fs, _ = input_files(model, window)
    mn = pd.read_parquet(_p('scratch', 'msm', 'minutes', 'NQ_minutes.parquet'))
    mn = mn[mn.date <= W['era_to']]
    moves = session_moves(mn, model == 'RTH')
    if model == 'RTH':
        ev = pd.read_parquet(fs[0])
        ev = ev[(ev.date >= '2023-03-07') & (ev.date <= W['era_to'])]
        bad, unsafe, roll, thin = E1.exclusions(mn)
        ev = ev[~ev.date.isin(bad | unsafe | roll | thin)]
        f1, f2, f2sf = (pd.read_parquet(f) for f in fs[1:4])
        fn = pd.read_parquet(fs[4]).drop_duplicates(['date', 'dec_sec'])
        fh = pd.concat([pd.read_parquet(f) for f in fs[5:-1]], ignore_index=True)   # Hawkes / KDE: explore (+ sealed window)
        df = ev[['date', 'dec_sec', 'kind', 'sigma', 'close']].merge(f1, on=['date', 'dec_sec', 'kind']).merge(f2, on=['date', 'dec_sec']) \
            .merge(f2sf, on=['date', 'dec_sec']).merge(fh.drop_duplicates(['date', 'dec_sec']), on=['date', 'dec_sec']).merge(fn, on=['date', 'dec_sec'])
        lib, mom = [c for c in EH.FLOW_ES_SF] + NEW_RTH, EH.MOM
    else:
        ev = pd.read_parquet(fs[0])
        ev = ev[(ev.date >= '2023-03-07') & (ev.date <= W['era_to']) & ~ev.evening_missing & ~ev.roll_session]
        fg = pd.read_parquet(fs[1]).drop_duplicates(['date', 'dec_sec'])
        fn = pd.read_parquet(fs[2]).drop_duplicates(['date', 'dec_sec'])
        df = ev[['date', 'dec_sec', 'kind', 'sigma', 'close']].merge(fg, on=['date', 'dec_sec']).merge(fn, on=['date', 'dec_sec'])
        df = df.merge(pd.read_parquet(fs[3]), on=['date', 'dec_sec', 'kind'], how='inner')   # seasonal barrier units, no outcome
        lib, mom = GLX_BASE + NEW_BOTH, MOM_GLX
    del mn
    gc.collect()
    df = add_interactions(df, model == 'RTH')
    excl = set(open(fs[-1]).read().split())
    if model == 'GLX':
        excl |= set(pd.read_csv(fs[4]).date)
    excl |= es_missing_sessions(sorted(df.date.unique()), model)
    n0 = df.date.nunique()
    df = df[~df.date.isin(excl)]
    EH.say(f'{model} {window}: excluded {n0 - df.date.nunique()} sessions by the data rules; {df.date.nunique()} remain')
    assert not df.duplicated(['date', 'dec_sec', 'kind']).any(), 'duplicate events after the feature merge'
    return df, lib, mom, moves


def u_col(df, model, H):
    if model == 'GLX' and f'u{H}' in df.columns:
        return df[f'u{H}'].values
    return (df['sigma'] * np.sqrt(H) * df['close']).values      # labels.py / labels_h2: u = sigma_t x sqrt(H) x close (points)


def path_null_D(X, H, rng, window):
    """Opus review SF-3a: a null that keeps the real overlap. Per session, a minute random walk with the session's own
    EWMA sigma path; D at each real event = the walk's move over the next H minutes in u units (u as the label uses)."""
    sg = pd.read_parquet(_p('scratch', 'msm', 'events', 'sigma' + WINDOWS[window]['tag'] + '.parquet'), columns=['date', 'sec', 'sigma'])
    sg = sg[sg.date.isin(set(X.date))]
    out = np.full(len(X), np.nan)
    for d, g in X.groupby('date'):
        s = sg[sg.date == d].sort_values('sec')
        if not len(s):
            continue
        secs, sig = s.sec.values, s.sigma.values
        cum = np.r_[0.0, np.cumsum(rng.normal(0.0, 1.0, len(sig)) * sig)]     # cum[k] = log move of minutes < index k
        k0 = np.searchsorted(secs, g.dec_sec.values, side='left')             # first minute starting at or after the decision
        k1 = np.minimum(k0 + H, len(sig))
        out[g.index.values] = (cum[k1] - cum[k0]) * g.close.values / g.u.values
    return out


def synth(X, mode, rng, model, H, window):
    """Synthetic outcomes (no label read). noise: D_u ~ N(0, 1.2) iid; planted / weak: + coef x clipped z of a new input;
    pathnull: the overlapping random-walk null. Sigma ~ N(-4, 100) USD; dL - dS = 2 u D so D = (dL - dS) / (2u) recovers it."""
    u = X['u'].values
    sig = rng.normal(-4, 100, len(X))
    if mode == 'pathnull':
        d = path_null_D(X, H, rng, window)
    else:
        d = rng.normal(0, 1.2, len(X))
        if mode in PLANT_COEF:
            z = X[PLANT[model]].values.astype(float)
            z = np.clip((z - np.nanmean(z)) / np.nanstd(z), -3, 3)
            d = d + PLANT_COEF[mode] * np.nan_to_num(z)
    return sig / 2 + d * u, sig / 2 - d * u


def sign_flip_p(D, side, n=N_FLIP, seed=642):
    """Gate S test (Opus review SF-4): day-level Rademacher sign flip of the uniqueness-weighted day sums of x1 = side x D / 2.
    Statistic S1 = sum_d a_d / sum_d b_d with a_d = sum over the day's fires of w x1, b_d = sum of w; p = (1 + #{S1* >= S1}) / (n + 1)."""
    f = side != 0
    g = pd.DataFrame({'d': D.date.values[f], 'a': side[f] * D.D.values[f] / 2 * D.w.values[f], 'b': D.w.values[f]}).groupby('d')[['a', 'b']].sum()
    if len(g) < 5:
        return None
    a, b = g.a.values, g.b.sum()
    obs = a.sum() / b
    eps = np.random.default_rng(seed).choice([-1.0, 1.0], size=(n, len(a)))
    return float((1 + ((eps @ a) / b >= obs).sum()) / (n + 1))


def extra_stats(D, side, moves, nb):
    """Session-own up / down split of u-S1, u-S1 without the 5 best days, the 5-day block CI (reported) and the placebo p."""
    f = side != 0
    if f.sum() < 10:
        return {}
    Df, s = D[f], side[f]
    x1, w, dts = s * Df.D.values / 2, Df.w.values, Df.date.values
    up = np.array([moves.get(d, 0.0) > 0 for d in dts])
    day = pd.Series(x1 * w).groupby(dts).sum()
    keep = ~pd.Series(dts).isin(set(day.nlargest(5).index)).values
    return {'S1_up_sessions': EH.boot_mean(dts[up], x1[up], w[up], 2000)[:2] if up.sum() > 10 else None,
            'S1_down_sessions': EH.boot_mean(dts[~up], x1[~up], w[~up], 2000)[:2] if (~up).sum() > 10 else None,
            'S1_without_top5_days': EH.boot_mean(dts[keep], x1[keep], w[keep], 2000)[0],
            'S1_ci95_block5': EH.boot_mean(dts, x1, w, nb // 2, 5)[1], 'placebo_signflip_p': sign_flip_p(D, side)}


def monthly_table(D, pred, side, eval_dates):
    m = D.date.isin(set(eval_dates)).values
    t = pd.DataFrame({'mo': D.date.str[:7].values[m], 'p': pred[m], 'f': (side[m] != 0).astype(float)})
    return {mo: dict(n=int(len(g)), fire_rate=float(g.f.mean()), score_sd=float(np.nanstd(g.p))) for mo, g in t.groupby('mo')}


def pass_check(st, gate, model):
    """Mechanical verdicts (prereg sections 6 and 8). Gate S's S-1 uses the Holm-adjusted placebo p (set by --holm)."""
    if 'S1' not in st:
        return dict(PASS=False, why='fewer than 10 fires')
    up, dn = st.get('S1_up_sessions'), st.get('S1_down_sessions')
    ud = bool(up and dn and up[0] > 0 and dn[0] > 0)
    if gate == 'A':
        r = st.get('A4_random') or {}
        c = dict(A1_S1_gt_0=st['S1']['mean'] > 0, A2_halves_and_up_down_gt_0=all(v > 0 for v in st['S1']['halves']) and ud,
                 A3_S3_realistic_gt_0=st['S3']['mean'] > 0,
                 A4_random_same_sign=bool(r.get('n', 0) > 10 and np.sign(r['S1'][0]) == np.sign(st['S1']['mean'])))
        if model == 'RTH':
            a5 = st.get('A5_vs_look414') or {}
            c['A5_ge_look414_same_dates'] = bool(a5 and a5.get('model_S1') is not None and a5.get('look414_S1') is not None and a5['model_S1'] >= a5['look414_S1'])
    else:
        c = dict(S1_placebo_p_holm_lt_005=None, S2_S3_realistic_gt_0=st['S3']['mean'] > 0,
                 S3_halves_and_up_down_gt_0=all(v > 0 for v in st['S1']['halves']) and ud, S4_without_top5_gt_0=st['S1_without_top5_days'] > 0)
    c = {k: (bool(v) if v is not None else None) for k, v in c.items()}
    c['PASS'] = all(v for v in c.values() if v is not None) if gate == 'A' else None
    return c


def look414_comparator(D, eval_dates):
    """A5 (Opus critique M1 / review MF-1b): the look-414 walk-forward H60_k3_sf predictions re-scored in risk units with the
    same D, w, thresholds rule and evaluated dates as the new model."""
    o = pd.read_parquet(_p('scratch', 'msm', 'head2', 'oof_stage2_scalefree_H60_k3.parquet'), columns=['date', 'dec_sec', 'wf_M_full_sf'])
    p = D[['date', 'dec_sec']].merge(o, on=['date', 'dec_sec'], how='left')['wf_M_full_sf'].values
    th = EH.thresholds(D, p)
    side = EH.fires(D, p, th)
    side[~D.date.isin(set(eval_dates)).values] = 0
    return p, side


# ---- freeze (Opus review MF-2): the prereg text AND the code AND the input files are pinned before any counted read ----
def _sha(path):
    return hashlib.sha256(open(path, 'rb').read()).hexdigest()


def _rel(path):
    return os.path.relpath(path, ROOT)


def msm_clean():
    return subprocess.run(['git', 'diff', '--quiet', 'HEAD', '--', 'scripts/msm'] + CODE_FILES, cwd=ROOT).returncode == 0


def write_freeze(prereg, add_window=None):
    """--freeze PREREG: pins prereg + code + every existing input file. --freeze-add sealed: adds the sealed inputs (built
    later by the frozen code) to an existing freeze, after checking the code still matches."""
    if not msm_clean():
        sys.exit('scripts/msm has uncommitted changes: commit before freezing')
    if add_window:
        fz = json.load(open(FREEZE))
        bad = [f for f, h in fz['files'].items() if f in CODE_FILES and _sha(_p(f)) != h]
        if bad:
            sys.exit(f'code changed since the freeze: {bad}')
    else:
        fz = dict(prereg=_rel(prereg), prereg_sha256=_sha(prereg), files={f: _sha(_p(f)) for f in CODE_FILES},
                  git_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
                  frozen_at=datetime.datetime.now().isoformat(timespec='seconds'))
    for model in ('RTH', 'GLX'):
        for window in ([add_window] if add_window else ['explore']):
            fs, _ = input_files(model, window)
            for f in fs:
                if os.path.exists(f):
                    fz['files'][_rel(f)] = _sha(f)
    json.dump(fz, open(FREEZE, 'w'), indent=1)
    print('freeze written', FREEZE, len(fz['files']), 'files')


def verify_freeze(model, window):
    if not os.path.exists(FREEZE):
        sys.exit('COUNTED MODE REFUSED: no frozen prereg (scratch/msm/dir/prereg_freeze.json)')
    fz = json.load(open(FREEZE))
    if _sha(_p(fz['prereg'])) != fz['prereg_sha256']:
        sys.exit('prereg changed since the freeze')
    if not msm_clean():
        sys.exit('scripts/msm has uncommitted changes')
    fs, lab = input_files(model, window)
    for f in CODE_FILES + [_rel(x) for x in fs]:
        if f not in fz['files']:
            sys.exit(f'{f} is not in the freeze (run --freeze-add {window} after building it with the frozen code)')
        if _sha(_p(f)) != fz['files'][f]:
            sys.exit(f'{f} changed since the freeze')
    return fz


def log_counted_look(model, window, gate_b=False):
    sealed = window == 'sealed' and not gate_b
    o = dict(family=f'direction_{model.lower()}{"_sealed" if sealed else ("_gateb_fit" if gate_b else "")}_20261130',
             dataWindow=('2025-05-17..2026-06-14 (+ explore training)' if sealed else '2023-03-07..2025-05-16 (explore)'),
             kind='SEALED' if sealed else 'EXPLORE', tests=0 if gate_b else 1,
             label=f'D-{model} {"Gate S sealed spend" if sealed else ("Gate B explore fit, no statistic" if gate_b else "Gate A explore walk-forward")}',
             script='scripts/msm/eval_dir.py', prereg='docs/DIRECTION_MODELS_PREREG_20261130.md')
    r = subprocess.run(['node', os.path.join(HERE, 'log_look.mjs'), json.dumps(o)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        sys.exit('LOOK NOT LOGGED: ' + r.stderr)
    return json.loads(r.stdout.strip().splitlines()[-1])['id']


def join_labels(df, lab_path):
    lab = pd.read_parquet(lab_path)
    keep = ['date', 'dec_sec', 'kind'] + [c for c in lab.columns if c.startswith('d_')]
    n0 = len(df)
    out = df.merge(lab[keep], on=['date', 'dec_sec', 'kind'], how='inner')
    EH.say(f'labels joined: {len(out)} of {n0} event rows')
    assert not out.duplicated(['date', 'dec_sec', 'kind']).any(), 'duplicate events after the label merge'
    return out


def build_pops(df, model, H, k, mode, rng, window):
    pops = {}
    for kind in ('CUSUM', 'RANDOM'):
        X = df[df.kind == kind].sort_values(['date', 'dec_sec']).reset_index(drop=True)
        X['u'] = u_col(X, model, H)
        X = X[np.isfinite(X.u) & (X.u > 0)].reset_index(drop=True)
        if mode.startswith('synthetic'):
            X['dL'], X['dS'] = synth(X, mode.split('_')[1], rng, model, H, window)
            X['sL'], X['sS'] = X.dL - 4, X.dS - 4
        else:
            X['dL'], X['dS'], X['sL'], X['sS'] = X[f'd_R{H}_{k}L'], X[f'd_R{H}_{k}S'], X[f'd_S{H}_{k}L'], X[f'd_S{H}_{k}S']
        X = X.dropna(subset=['dL', 'dS']).reset_index(drop=True)
        X['D'] = (X.dL - X.dS) / (2 * X.u)
        X['w'] = cv.uniqueness(X, H)
        pops[kind] = X
    return pops['CUSUM'], pops['RANDOM']


def gate_b(model):
    """Prereg section 7 (Opus review SF-5): M_full of the PRIMARY cell refit on ALL explore CUSUM events (one fit_fold, the same
    inner-CV class pick), scoring the sealed-year CUSUM features (no sealed label is opened). Reference = the Gate A
    walk-forward M_full monthly score SD / fire rate and its score Spearman signs vs p_r120 and s_pdc on explore."""
    verify_freeze(model, 'sealed')
    look = log_counted_look(model, 'explore', gate_b=True)
    df, lib, mom, moves = load_frame(model, 'sealed')
    EH.MOM = mom
    H, k = CELLS[model][0]
    _, lab = input_files(model, 'explore')
    ex = join_labels(df[df.date <= '2025-05-16'], lab)
    T, _ = build_pops(ex, model, H, k, 'COUNTED', None, 'explore')
    S = df[(df.date >= '2025-05-17') & (df.kind == 'CUSUM')].sort_values(['date', 'dec_sec']).reset_index(drop=True)
    p = EH.fit_fold(T, S, lib, False)[0]
    th = EH.thresholds(S, p)
    side = EH.fires(S, p, th)
    evd = sorted(d for d, t in th.items() if np.isfinite(t[0]))
    mt = monthly_table(S, p, side, evd)
    ref = json.load(open(os.path.join(OUT, f'results_{model}_explore_COUNTED.json')))['cells'][f'H{H}_k{k}']['M_full']
    ref_sd = float(np.median([v['score_sd'] for v in ref['monthly'].values()]))
    sd_ratio = float(np.median([v['score_sd'] for v in mt.values()])) / ref_sd
    in_band = float(np.mean([0.10 <= v['fire_rate'] <= 0.32 for v in mt.values()]))
    from scipy.stats import spearmanr
    sign = {c: (float(np.sign(spearmanr(p, S[c], nan_policy='omit')[0])), ref['score_spearman'][c]) for c in ('p_r120', 's_pdc')}
    res = dict(look=look, monthly=mt, median_sd_ratio=sd_ratio, share_months_fire_rate_in_band=in_band, spearman_signs=sign,
               PASS=bool(0.8 <= sd_ratio <= 1.3 and in_band >= 0.75 and all(a == b for a, b in sign.values())))
    json.dump(res, open(os.path.join(OUT, f'gateB_{model}.json'), 'w'), indent=1, default=float)
    EH.say('Gate B', model, {k_: v for k_, v in res.items() if k_ != 'monthly'})


def holm():
    """Gate S S-1: Holm over the placebo p of the models that spent the sealed window."""
    res = {m: json.load(open(f)) for m in ('RTH', 'GLX') if os.path.exists(f := os.path.join(OUT, f'results_{m}_sealed_COUNTED.json'))}
    ps = {m: r['cells'][r['primary']]['M_full'].get('placebo_signflip_p') for m, r in res.items()}
    order = sorted(ps, key=lambda m: ps[m] if ps[m] is not None else 1.0)
    run = 0.0
    for i, m in enumerate(order):
        run = max(run, min(1.0, (len(order) - i) * (ps[m] if ps[m] is not None else 1.0)))
        st = res[m]['cells'][res[m]['primary']]['M_full']
        c = st['pass_checks']
        c['S1_placebo_p_holm'] = run
        c['S1_placebo_p_holm_lt_005'] = bool(run < 0.05 and st['S1']['mean'] > 0)
        c['PASS'] = all(v for kk, v in c.items() if isinstance(v, bool))
        json.dump(res[m], open(os.path.join(OUT, f'results_{m}_sealed_COUNTED.json'), 'w'), indent=1, default=float)
        EH.say('Gate S', m, c)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--model', choices=['RTH', 'GLX'])
    ap.add_argument('--window', choices=list(WINDOWS), default='explore')
    ap.add_argument('--synthetic', choices=['noise', 'planted', 'weak', 'pathnull'])
    ap.add_argument('--labels-file', default=None, help='DRY run of the counted path on a SYNTHETIC label file (no freeze check, no look)')
    ap.add_argument('--seed', type=int, default=None)
    ap.add_argument('--nb', type=int, default=4000)
    ap.add_argument('--cells', choices=['primary', 'all'], default='primary')
    ap.add_argument('--freeze', default=None, help='write prereg_freeze.json for this prereg path')
    ap.add_argument('--freeze-add', choices=['sealed'], default=None)
    ap.add_argument('--gate-b', action='store_true')
    ap.add_argument('--holm', action='store_true')
    A = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    extend_mirror_map()
    if A.freeze or A.freeze_add:
        return write_freeze(_p(A.freeze) if A.freeze else None, A.freeze_add)
    if A.holm:
        return holm()
    if A.gate_b:
        return gate_b(A.model)
    look = None
    if A.synthetic:
        mode = f'synthetic_{A.synthetic}' + (f'_seed{A.seed}' if A.seed is not None else '')
    elif A.labels_file:
        mode = 'DRY'
    else:
        verify_freeze(A.model, A.window)
        look = log_counted_look(A.model, A.window)
        mode = 'COUNTED'
    df, lib, mom, moves = load_frame(A.model, A.window)
    check_classes(lib)
    EH.MOM = mom                                   # the hybrid base list fit_fold / refit_like read at call time
    if not A.synthetic:
        df = join_labels(df, A.labels_file or input_files(A.model, A.window)[1])
    rng = np.random.default_rng(cv.SEED if A.seed is None else A.seed)
    W = WINDOWS[A.window]
    tag = f'{A.model}_{A.window}_{mode}'
    EH.say('eval_dir', tag, 'look', look, datetime.datetime.now().isoformat(timespec='seconds'), 'rows', len(df), df.groupby('kind').size().to_dict(),
           'dates', df.date.nunique(), 'library', len(lib))
    gate = 'A' if A.window == 'explore' else 'S'
    cells = CELLS[A.model] if A.cells == 'all' else CELLS[A.model][:1]
    res = {'mode': mode, 'model': A.model, 'window': A.window, 'look': look, 'seed': A.seed, 'library': lib, 'primary': f'H{cells[0][0]}_k{cells[0][1]}', 'cells': {}}
    for H, k in cells:
        key = f'H{H}_k{k}'
        D, R = build_pops(df, A.model, H, k, mode, rng, A.window)
        if A.synthetic:
            EH.antisymmetry_check(D, cols=lib)
        models = {'M_mom': (mom, False), 'M_full': (lib, False)}
        P = EH.run_wf(D, R, models)
        cres = {}
        for m in models:
            th = EH.thresholds(D, P[m][0])
            evd = sorted(d for d, t in th.items() if np.isfinite(t[0]) and W['eval_from'] <= d <= W['eval_to'])
            side = EH.fires(D, P[m][0], th)
            side[~D.date.isin(set(evd)).values] = 0
            st = EH.stats(D, side, P[m][0], H, A.nb, evd)
            byday = st.pop('pnl_by_day', None)
            st.update(extra_stats(D, side, moves, A.nb))
            st['classes'] = P[m][2]
            st['monthly'] = monthly_table(D, P[m][0], side, evd)
            ok = np.isfinite(P[m][0]) & D.date.isin(set(evd)).values
            from scipy.stats import spearmanr
            st['score_spearman'] = {c: float(np.sign(spearmanr(P[m][0][ok], D[c].values[ok], nan_policy='omit')[0])) for c in ('p_r120', 's_pdc')}
            sr = EH.fires(R, P[m][1], th)                                     # A4: RANDOM events under the CUSUM thresholds (eval_head2 S7)
            sr[~R.date.isin(set(evd)).values] = 0
            fr = sr != 0
            st['A4_random'] = dict(n=int(fr.sum()), S1=EH.boot_mean(R.date.values[fr], sr[fr] * R.D.values[fr] / 2, R.w.values[fr], 2000)) if fr.sum() > 10 else dict(n=int(fr.sum()))
            if m == 'M_full' and A.model == 'RTH' and A.window == 'explore':
                cp, cs = look414_comparator(D, evd)
                both = (side != 0) | (cs != 0)
                common = sorted(set(D.date.values[side != 0]) & set(D.date.values[cs != 0]))
                cm = D.date.isin(set(common)).values
                s1 = lambda s_: EH.boot_mean(D.date.values[(s_ != 0) & cm], (s_ * D.D.values / 2)[(s_ != 0) & cm], D.w.values[(s_ != 0) & cm], 1000)[0]
                st['A5_vs_look414'] = dict(n_common_dates=len(common), model_S1=s1(side), look414_S1=s1(cs), any_fire=int(both.sum()))
            if m == 'M_full' and A.model == 'GLX' and 'S1' in st:
                f = side != 0
                st['by_segment'] = {str(int(sg)): float(np.average((side[f] * D.D.values[f] / 2)[D.c12_seg.values[f] == sg], weights=D.w.values[f][D.c12_seg.values[f] == sg]))
                                    for sg in np.unique(D.c12_seg.values[f][np.isfinite(D.c12_seg.values[f])])}
            if byday is not None and m == 'M_full':
                try:
                    sys.path.insert(0, os.path.join(ROOT, 'scripts', 'ml_meta_labeling'))
                    import deflated_sharpe as DS
                    st['dsr_reported'] = DS.deflated_sharpe_ratio(byday['pnl'].reindex(evd, fill_value=0.0).values, N_TRIALS_PRIOR + 2)
                except Exception as e:
                    st['dsr_reported'] = dict(error=str(e))
            st['pass_checks'] = pass_check(st, gate, A.model) if m == 'M_full' else None
            cres[m] = st
            if 'S1' in st:
                EH.say(f"  {key} {m}: fires {st['n_fires']} long {st['long_share']:.2f} | u-S1 {st['S1']['mean']:+.4f} {np.round(st['S1']['ci95'], 4)} "
                       f"p {st['S1']['p']:.4f} flip-p {st.get('placebo_signflip_p')} | halves {np.round(st['S1']['halves'], 4)} | S3 USD {st['S3']['mean']:+.2f} | "
                       f"up {st.get('S1_up_sessions')} down {st.get('S1_down_sessions')} | A4 {st['A4_random']} | A5 {st.get('A5_vs_look414')} | pass {st['pass_checks']}")
        res['cells'][key] = cres
        pd.DataFrame({'date': D.date, 'dec_sec': D.dec_sec, **{f'wf_{m}': P[m][0] for m in P}}).to_parquet(os.path.join(OUT, f'oof_{tag}_{key}.parquet'))
    json.dump(res, open(os.path.join(OUT, f'results_{tag}.json'), 'w'), indent=1, default=float)
    open(os.path.join(OUT, f'output_{tag}.txt'), 'w').write('\n'.join(EH.LOG) + '\n')


if __name__ == '__main__':
    main()
